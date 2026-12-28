import os
import sys
import json
import hmac
import secrets
import socket
import logging
import signal
import threading
from pathlib import Path

# Add the directory and project root to sys.path to allow running directly from anywhere on the host
_host_dir = os.path.dirname(os.path.abspath(__file__))
_parent_dir = os.path.dirname(_host_dir)
for _p in [_parent_dir, _host_dir, "/opt/sentinel-panel"]:
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

_host_agent_core_progress = {
    "active": False,
    "percent": 0,
    "downloaded_bytes": 0,
    "total_bytes": 0,
    "speed": "0.0 KB/s",
    "eta": "--",
    "stage": "",
    "filename": "",
    "finished": False,
    "success": False,
    "error": "",
}


_panel_update_dispatch_lock = threading.Lock()
_active_panel_update_proc = None


def _is_panel_update_running() -> bool:
    """Return True if a host panel update child process or file lock is currently active."""
    global _active_panel_update_proc
    if _active_panel_update_proc is not None:
        if _active_panel_update_proc.poll() is None:
            return True
        _active_panel_update_proc = None
    try:
        from updater.panel.lock import is_panel_update_active

        return is_panel_update_active()
    except Exception:
        return False


def _update_host_core_progress(data: dict) -> None:
    global _host_agent_core_progress
    _host_agent_core_progress.update(data)
    if "active" not in data:
        _host_agent_core_progress["active"] = True


from agent import dispatch_agent_action


# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - [HostAgent] - %(levelname)s - %(message)s")

SOCKET_DIR = Path("/var/run/sentinel")
SOCKET_PATH = SOCKET_DIR / "agent.sock"
TOKEN_PATH = SOCKET_DIR / ".agent_token"


def _resolve_socket_gid():
    """Resolves shared GID (e.g., container appuser UID/GID 1000) for restricted IPC access."""
    env_gid = os.environ.get("SENTINEL_AGENT_GID", "").strip()
    if env_gid:
        try:
            return int(env_gid)
        except ValueError:
            pass
    try:
        import grp
        for grp_name in ("appuser", "sentinel"):
            try:
                return grp.getgrnam(grp_name).gr_gid
            except KeyError:
                continue
    except Exception:
        pass
    try:
        st_gid = SOCKET_DIR.stat().st_gid
        if st_gid and st_gid != 0:
            return st_gid
    except Exception:
        pass
    return None


def _apply_restricted_perms() -> None:
    """Restricts /var/run/sentinel (0750), .agent_token (0640), and agent.sock (0660)."""
    target_gid = _resolve_socket_gid()
    try:
        os.chmod(str(SOCKET_DIR), 0o750)
        if target_gid is not None and hasattr(os, "chown"):
            os.chown(str(SOCKET_DIR), 0, target_gid)
    except Exception as e:
        logging.warning(f"Could not adjust socket dir permissions: {e}")

    if TOKEN_PATH.exists():
        try:
            os.chmod(str(TOKEN_PATH), 0o640)
            if target_gid is not None and hasattr(os, "chown"):
                os.chown(str(TOKEN_PATH), 0, target_gid)
        except Exception as e:
            logging.warning(f"Could not adjust token file permissions: {e}")

    if SOCKET_PATH.exists():
        try:
            os.chmod(str(SOCKET_PATH), 0o660)
            if target_gid is not None and hasattr(os, "chown"):
                os.chown(str(SOCKET_PATH), 0, target_gid)
        except Exception as e:
            logging.warning(f"Could not adjust socket file permissions: {e}")


def get_agent_token() -> str:
    """Returns the shared HostAgent IPC authentication token."""
    env_tok = os.environ.get("SENTINEL_AGENT_TOKEN", "").strip()
    if env_tok:
        return env_tok
    if TOKEN_PATH.exists():
        try:
            return TOKEN_PATH.read_text(encoding="utf-8").strip()
        except Exception:
            pass
    return ""


def ensure_agent_token() -> str:
    """Ensures a persistent random shared secret exists for HostAgent socket clients."""
    existing = get_agent_token()
    if existing:
        _apply_restricted_perms()
        return existing
    token = secrets.token_hex(32)
    try:
        SOCKET_DIR.mkdir(parents=True, exist_ok=True)
        TOKEN_PATH.write_text(token + "\n", encoding="utf-8")
        _apply_restricted_perms()
    except Exception as e:
        logging.warning(f"Failed to persist HostAgent token file: {e}")
    return token

def _resolve_bin_dir() -> str:
    """Find the valid bin directory for sentinel-core."""
    candidates = [
        os.path.join(_parent_dir, "bin"),
        "/opt/sentinel-panel/bin",
        os.path.abspath("bin"),
    ]
    for c in candidates:
        if os.path.isdir(c):
            return c
    target = os.path.join(_parent_dir, "bin")
    os.makedirs(target, exist_ok=True)
    return target

def handle_client(conn):
    """Handles Unix socket client connection."""
    buffer = ""
    try:
        while True:
            data = conn.recv(4096)
            if not data:
                break
            buffer += data.decode("utf-8")
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    request = json.loads(line)
                    if not isinstance(request, dict):
                        conn.sendall(json.dumps({"success": False, "msg": "Invalid request payload"}).encode("utf-8") + b"\n")
                        continue

                    expected_token = get_agent_token()
                    provided_token = str(request.get("auth_token") or "")
                    if not expected_token or not hmac.compare_digest(provided_token, expected_token):
                        logging.warning("Rejected unauthorized HostAgent Unix socket request")
                        conn.sendall(json.dumps({"success": False, "msg": "Unauthorized"}).encode("utf-8") + b"\n")
                        continue

                    action = request.get("action")
                    logging.info(f"Received request for action: {action}")
                    
                    response = {"success": False, "msg": "Unknown action"}
                    
                    dispatched = dispatch_agent_action(action, request)
                    if dispatched is not None:
                        response = dispatched
                    elif action == "get_panel_update_status":
                        with _panel_update_dispatch_lock:
                            response = {"success": True, "active": _is_panel_update_running()}
                    elif action == "trigger_panel_update":
                        import subprocess
                        update_scripts = [
                            os.path.join(_parent_dir, "update.sh"),
                            "/opt/sentinel-panel/update.sh",
                            "update.sh",
                        ]
                        update_script = next((s for s in update_scripts if os.path.isfile(s)), None)
                        with _panel_update_dispatch_lock:
                            if _is_panel_update_running():
                                response = {
                                    "success": True,
                                    "already_running": True,
                                    "active": True,
                                    "msg": "Обновление панели уже выполняется на хост-сервере.",
                                }
                            elif update_script:
                                global _active_panel_update_proc
                                _active_panel_update_proc = subprocess.Popen(
                                    ["bash", update_script, "--auto"],
                                    start_new_session=True,
                                )
                                response = {
                                    "success": True,
                                    "already_running": False,
                                    "active": True,
                                    "msg": "Служба обновления запущена на хост-сервере.",
                                }
                            else:
                                response = {"success": False, "msg": "Скрипт обновления update.sh не найден."}
                    elif action == "get_core_version":
                        bin_dir = _resolve_bin_dir()
                        try:
                            from updater.core.sentinel_core import SentinelCoreManager
                            mgr = SentinelCoreManager(bin_dir=bin_dir, auto_mode=True)
                            is_installed, current_ver = mgr.get_installed_version()
                            response = {"success": True, "is_installed": is_installed, "version": current_ver}
                        except Exception as ce:
                            response = {"success": False, "msg": str(ce)}
                    elif action == "get_core_progress":
                        response = {"success": True, "progress": dict(_host_agent_core_progress)}
                    elif action == "trigger_core_update":
                        core_ver = str(request.get("version", "")).strip()
                        channel = str(request.get("channel", "stable") or "stable").strip().lower()
                        if channel not in ("stable", "beta"):
                            channel = "stable"
                        force = bool(request.get("force", False))
                        bin_dir = _resolve_bin_dir()
                        installed_ok = False
                        inst_ver = ""
                        err_msg = ""
                        _update_host_core_progress({
                            "active": True,
                            "percent": 0,
                            "stage": f"Подготовка к установке Sentinel-Core {core_ver or channel}...",
                            "finished": False,
                            "success": False,
                            "error": "",
                        })

                        # Attempt 1: Modular updater SentinelCoreManager
                        try:
                            from updater.core.sentinel_core import SentinelCoreManager
                            mgr = SentinelCoreManager(
                                bin_dir=bin_dir,
                                auto_mode=True,
                                force=force,
                                progress_callback=_update_host_core_progress,
                            )
                            if not core_ver:
                                stable_v, pre_v, latest_v = mgr.fetch_releases()
                                if channel == "beta":
                                    core_ver = latest_v or pre_v or stable_v
                                else:
                                    core_ver = stable_v or (latest_v if not pre_v else "")
                            if core_ver and mgr.download_core(core_ver):
                                _, inst_ver = mgr.get_installed_version()
                                installed_ok = True
                                response = {"success": True, "version": inst_ver or core_ver, "msg": f"Sentinel ядро {inst_ver or core_ver} успешно установлено."}
                                _update_host_core_progress({
                                    "active": False,
                                    "percent": 100,
                                    "finished": True,
                                    "success": True,
                                    "stage": "Sentinel-Core успешно установлен!",
                                })
                            else:
                                err_msg = "Не удалось загрузить ядро через SentinelCoreManager."
                        except Exception as ce:
                            err_msg = str(ce)
                            logging.warning(f"HostAgent SentinelCoreManager update error: {ce}")

                        # Attempt 2: Fallback to fetch_core.sh script
                        if not installed_ok:
                            fetch_candidates = [
                                os.path.join(_parent_dir, "installation", "fetch_core.sh"),
                                "/opt/sentinel-panel/installation/fetch_core.sh",
                                os.path.abspath("installation/fetch_core.sh"),
                            ]
                            fetch_script = next((s for s in fetch_candidates if os.path.isfile(s)), None)
                            if fetch_script:
                                try:
                                    import re
                                    import subprocess
                                    cmd = ["bash", fetch_script, bin_dir, "--auto"]
                                    if core_ver and re.match(r"^v?[A-Za-z0-9._-]+$", core_ver):
                                        cmd.extend(["--tag", core_ver])
                                    elif channel == "beta":
                                        cmd.append("--beta")
                                    if force:
                                        cmd.append("--force")
                                    sub_res = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
                                    if sub_res.returncode == 0:
                                        installed_ok = True
                                        detected_ver = ""
                                        try:
                                            from updater.core.sentinel_core import SentinelCoreManager
                                            _, detected_ver = SentinelCoreManager(bin_dir=bin_dir, auto_mode=True).get_installed_version()
                                        except Exception:
                                            pass
                                        final_ver = detected_ver or core_ver or "latest"
                                        response = {
                                            "success": True,
                                            "version": final_ver,
                                            "msg": f"Sentinel ядро {final_ver} успешно установлено через {os.path.basename(fetch_script)}.",
                                        }
                                        _update_host_core_progress({
                                            "active": False,
                                            "percent": 100,
                                            "finished": True,
                                            "success": True,
                                            "stage": "Sentinel-Core успешно установлен!",
                                        })
                                    else:
                                        err_out = sub_res.stderr or sub_res.stdout or err_msg
                                        response = {
                                            "success": False,
                                            "msg": f"Ошибка {fetch_script}: {err_out}",
                                        }
                                        _update_host_core_progress({
                                            "active": False,
                                            "finished": True,
                                            "success": False,
                                            "error": err_out,
                                        })
                                except Exception as fe:
                                    response = {"success": False, "msg": f"{err_msg}; fallback error: {fe}"}
                                    _update_host_core_progress({
                                        "active": False,
                                        "finished": True,
                                        "success": False,
                                        "error": str(fe),
                                    })
                            else:
                                response = {"success": False, "msg": err_msg or "Ошибка установки ядра"}
                                _update_host_core_progress({
                                    "active": False,
                                    "finished": True,
                                    "success": False,
                                    "error": err_msg or "Ошибка установки ядра",
                                })
                        
                    conn.sendall((json.dumps(response) + "\n").encode("utf-8"))
                except json.JSONDecodeError:
                    conn.sendall(json.dumps({"success": False, "msg": "Invalid JSON"}).encode("utf-8") + b"\n")
                except Exception as e:
                    logging.error(f"Error processing command: {e}")
                    conn.sendall(json.dumps({"success": False, "msg": str(e)}).encode("utf-8") + b"\n")
    except Exception as e:
        logging.error(f"Connection error: {e}")
    finally:
        conn.close()

def cleanup_socket():
    """Removes the socket file."""
    if SOCKET_PATH.exists():
        try:
            SOCKET_PATH.unlink()
            logging.info("Cleaned up UNIX socket file.")
        except Exception as e:
            logging.error(f"Failed to remove socket file: {e}")

def signal_handler(signum, frame):
    logging.info(f"Signal {signum} received. Shutting down...")
    cleanup_socket()
    sys.exit(0)

def main():
    if sys.platform != "linux":
        logging.error("HostAgent is only supported on Linux host systems.")
        sys.exit(1)

    # Register signals for clean exit
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Ensure socket directory exists and initialize shared auth token
    SOCKET_DIR.mkdir(parents=True, exist_ok=True)
    ensure_agent_token()
    cleanup_socket()

    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        server.bind(str(SOCKET_PATH))
        server.listen(5)

        # Restrict permissions so only root and panel group/user can access dir, token, and socket
        _apply_restricted_perms()
        logging.info("Restricted socket permissions applied (dir=0750, token=0640, sock=0660)")

        logging.info(f"UNIX socket listener started at {SOCKET_PATH}")
        
        # Handle connection loop
        while True:
            conn, addr = server.accept()
            threading.Thread(target=handle_client, args=(conn,), daemon=True).start()
            
    except Exception as e:
        logging.critical(f"HostAgent crashed: {e}")
    finally:
        server.close()
        cleanup_socket()

if __name__ == "__main__":
    main()
