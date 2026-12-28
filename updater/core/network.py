"""Network, Proxy & VPN Rotator Manager for Sentinel Updater."""

from __future__ import annotations

import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Dict, Optional

from .common import (
    BOLD,
    CYAN,
    DARK_GRAY,
    DIM,
    GREEN,
    RED,
    RESET,
    WHITE,
    YELLOW,
    free_port,
    log_banner,
    log_error,
    log_info,
    log_success,
    log_warn,
    ut,
)


def _set_pdeathsig():
    """Configures child process to terminate immediately if parent process exits or dies."""
    if sys.platform != "win32":
        try:
            import ctypes
            libc = ctypes.CDLL("libc.so.6")
            libc.prctl(1, signal.SIGKILL)
        except Exception:
            pass
        try:
            os.setsid()
        except Exception:
            pass


class NetworkManager:
    """Manages VPN rotator tunnels and HTTP/SOCKS5 proxy settings for Sentinel components."""

    def __init__(
        self,
        project_dir: str,
        proxy_arg: Optional[str] = None,
        no_proxy: bool = False,
        auto_mode: bool = False,
        allow_env: bool = False,
        engine_manager_factory=None,
    ) -> None:
        self.project_dir = project_dir
        self.custom_proxy: Optional[str] = proxy_arg
        self.configured_proxy: Optional[str] = None
        self.configured_vpn_node: Optional[str] = None
        self.no_proxy: bool = no_proxy
        self.auto_mode: bool = auto_mode
        self.allow_env: bool = allow_env
        self._engine_manager_factory = engine_manager_factory
        self.use_rotator: bool = True if not (no_proxy or proxy_arg) else False
        self.use_env_proxy: bool = False
        self.rotator_proc: Optional[subprocess.Popen] = None
        self._rotator_work_dir: Optional[str] = None
        self.active_proxy_url: Optional[str] = None

        import atexit
        atexit.register(self.cleanup)

        if self.allow_env:
            self._init_proxy_from_env()

    def _init_proxy_from_env(self) -> None:
        """Reads PROXY_URL from bot/config/.env or bot/.env (Controller only)."""
        env_paths = [
            os.path.join(self.project_dir, "bot", "config", ".env"),
            os.path.join(self.project_dir, "config", ".env"),
            os.path.join(self.project_dir, ".env"),
        ]
        for p in env_paths:
            if os.path.isfile(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if line.startswith("PROXY_URL="):
                                val = line.split("=", 1)[1].strip(" '\"")
                                if val:
                                    vpn_prefixes = (
                                        "ss://", "vless://", "trojan://", "hysteria2://",
                                        "hy2://", "vmess://", "tuic://", "wireguard://", "wg://"
                                    )
                                    if any(val.lower().startswith(pref) for pref in vpn_prefixes):
                                        self.configured_vpn_node = val
                                        self.use_env_proxy = True
                                    elif re.match(r"^(http|https|socks4|socks5|socks5h)://", val, re.IGNORECASE):
                                        self.configured_proxy = val
                                        self.use_env_proxy = True
                                    break
                except Exception:
                    pass
            if self.configured_vpn_node or self.configured_proxy:
                break

        if (not sys.stdin.isatty() or self.auto_mode) and not self.custom_proxy and not self.no_proxy:
            if self.configured_proxy:
                self.custom_proxy = self.configured_proxy
            elif self.configured_vpn_node:
                self.use_rotator = True

    def show_menu(self) -> None:
        """Displays interactive network selection menu if running in interactive TTY."""
        if not sys.stdin.isatty() or self.auto_mode or self.no_proxy or (self.custom_proxy and not self.use_env_proxy):
            return

        has_env = bool(self.allow_env and (self.configured_vpn_node or self.configured_proxy))

        log_banner(ut("net_banner_title"), ut("net_banner_sub"))

        if has_env:
            if self.configured_vpn_node:
                node_name = self.configured_vpn_node.split("#")[-1] if "#" in self.configured_vpn_node else self.configured_vpn_node[:30]
                proto = self.configured_vpn_node.split("://")[0]
                print(f"  {CYAN}1){RESET} {GREEN}🟢 {ut('net_proxy_from_env')}{RESET} {BOLD}{node_name}{RESET} ({proto}) {ut('recommended_default')}")
            else:
                print(f"  {CYAN}1){RESET} {GREEN}🟢 {ut('net_proxy_from_env')}{RESET} {BOLD}{self.configured_proxy}{RESET} {ut('recommended_default')}")

            print(f"  {CYAN}2){RESET} 🔄 {ut('net_opt_auto_rotator_search')}")
            print(f"  {CYAN}3){RESET} 🌐 {ut('net_opt_direct_cdn')}")
            print(f"  {CYAN}4){RESET} 🔌 {ut('net_opt_manual_proxy')}\n")

            while True:
                try:
                    raw_choice = input(f"  {BOLD}{ut('prompt_choose_1_4')}{RESET} ({ut('default_word')} 1): ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("")
                    raw_choice = "1"

                choice = re.sub(r"[^1-4]", "", raw_choice) or "1"

                if choice == "1":
                    if self.configured_vpn_node:
                        self.use_rotator = True
                        self.no_proxy = False
                    else:
                        self.custom_proxy = self.configured_proxy
                        self.use_rotator = False
                        self.no_proxy = False
                    break
                elif choice == "2":
                    self.configured_vpn_node = None
                    self.configured_proxy = None
                    self.custom_proxy = None
                    self.use_env_proxy = False
                    self.use_rotator = True
                    self.no_proxy = False
                    break
                elif choice == "3":
                    self.use_rotator = False
                    self.no_proxy = True
                    break
                elif choice == "4":
                    self.use_rotator = False
                    self.no_proxy = False
                    while True:
                        try:
                            p_input = input(ut("net_enter_proxy_url")).strip()
                        except (EOFError, KeyboardInterrupt):
                            print("")
                            p_input = ""

                        if re.match(r"^(http|https|socks4|socks5|socks5h)://", p_input, re.IGNORECASE):
                            self.custom_proxy = p_input
                            break
                        log_warn(ut("net_invalid_proxy_url"))
                    break
        else:
            print(f"  {CYAN}1){RESET} {GREEN}🟢 {ut('net_opt_auto_rotator')}{RESET} {ut('recommended_default')}")
            print(f"  {CYAN}2){RESET} 🌐 {ut('net_opt_direct_fallback')}")
            print(f"  {CYAN}3){RESET} 🔌 {ut('net_opt_manual_http_socks')}\n")

            while True:
                try:
                    raw_choice = input(f"  {BOLD}{ut('prompt_choose_1_3')}{RESET} ({ut('default_word')} 1): ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("")
                    raw_choice = "1"

                choice = re.sub(r"[^1-3]", "", raw_choice) or "1"

                if choice == "1":
                    self.use_rotator = True
                    self.no_proxy = False
                    break
                elif choice == "2":
                    self.use_rotator = False
                    self.no_proxy = True
                    break
                elif choice == "3":
                    self.use_rotator = False
                    self.no_proxy = False
                    while True:
                        try:
                            p_input = input(ut("net_enter_proxy_url")).strip()
                        except (EOFError, KeyboardInterrupt):
                            print("")
                            p_input = ""

                        if re.match(r"^(http|https|socks4|socks5|socks5h)://", p_input, re.IGNORECASE):
                            self.custom_proxy = p_input
                            break
                        log_warn(ut("net_invalid_proxy_url"))
                    break

    def _ensure_rotator_prerequisites(self) -> bool:
        """Verifies that libsentinel-core and sing-box/xray binaries exist.
        If missing, automatically downloads them via CDN mirrors."""
        bot_dir = os.path.join(self.project_dir, "bot")
        if os.path.isdir(bot_dir) and os.path.isfile(os.path.join(bot_dir, "main.py")):
            bin_dir = os.path.join(bot_dir, "bin")
        else:
            bin_dir = os.path.join(self.project_dir, "bin")
        os.makedirs(bin_dir, exist_ok=True)

        is_win = sys.platform == "win32"
        is_mac = sys.platform == "darwin"
        lib_ext = ".dll" if is_win else (".dylib" if is_mac else ".so")
        exe_ext = ".exe" if is_win else ""

        lib_names = [f"libsentinel-core{lib_ext}", f"sentinel-core{lib_ext}"]
        cli_names = [f"sentinel-core{exe_ext}"]
        lib_exists = any(os.path.isfile(os.path.join(bin_dir, n)) for n in lib_names)
        cli_exists = any(os.path.isfile(os.path.join(bin_dir, n)) for n in cli_names)

        engine_names = [f"sing-box{exe_ext}", f"singbox{exe_ext}", f"xray{exe_ext}"]
        engine_exists = any(os.path.isfile(os.path.join(bin_dir, n)) for n in engine_names)

        if lib_exists and cli_exists and engine_exists:
            return True

        log_info(ut("net_rotator_prep"))

        # 1. Download libsentinel-core + CLI if missing
        if not lib_exists or not cli_exists:
            try:
                from .sentinel_core import SentinelCoreManager
                core_mgr = SentinelCoreManager(bin_dir=bin_dir, proxy_url=None, auto_mode=True)
                _, _, latest_tag = core_mgr.fetch_releases()
                tag_to_use = latest_tag or "latest"
                log_info(ut("net_rotator_dl_core", tag=tag_to_use))
                core_mgr.download_core(tag_to_use)
            except Exception as e:
                log_warn(ut("net_rotator_dl_core_err", error=e))

        # 2. Download sing-box if missing
        if not engine_exists and self._engine_manager_factory is not None:
            try:
                engine_mgr = self._engine_manager_factory(bin_dir=bin_dir, proxy_url=None, auto_mode=True)
                log_info(ut("net_rotator_dl_sb"))
                engine_mgr.download_singbox()
            except Exception as e:
                log_warn(ut("net_rotator_dl_sb_err", error=e))

        # Re-check presence
        cli_ok = any(os.path.isfile(os.path.join(bin_dir, n)) for n in cli_names)
        engine_ok = any(os.path.isfile(os.path.join(bin_dir, n)) for n in engine_names)

        if not (cli_ok and engine_ok):
            log_warn(ut("net_rotator_missing_cores"))
            return False

        return True

    def _resolve_rotator_paths(self) -> tuple[str, str, str]:
        bot_dir = os.path.join(self.project_dir, "bot")
        if os.path.isdir(bot_dir) and os.path.isfile(os.path.join(bot_dir, "main.py")):
            bin_dir = os.path.join(bot_dir, "bin")
            cache_file = os.path.join(bot_dir, "config", "cached_vpn_nodes.json")
        else:
            bin_dir = os.path.join(self.project_dir, "bin")
            cache_file = os.path.join(self.project_dir, "config", "cached_vpn_nodes.json")
        exe_ext = ".exe" if sys.platform == "win32" else ""
        cli_bin = os.path.join(bin_dir, f"sentinel-core{exe_ext}")
        return cli_bin, bin_dir, cache_file

    def setup_network(self) -> Optional[str]:
        """Activates chosen proxy mode or starts automated Go rotator daemon."""
        if self.no_proxy:
            log_info(ut("net_using_direct"))
            return None

        if self.custom_proxy:
            self.active_proxy_url = self.custom_proxy
            log_info(f"{ut('net_using_proxy')} {BOLD}{self.active_proxy_url}{RESET}")
            return self.active_proxy_url

        if not self.use_rotator:
            return None

        if not self._ensure_rotator_prerequisites():
            self.use_rotator = False
            self.no_proxy = True
            log_info(ut("net_using_direct"))
            return None

        cli_bin, bin_dir, cache_file = self._resolve_rotator_paths()
        if not os.path.isfile(cli_bin):
            log_info(ut("net_rotator_missing_script"))
            return None

        if self.allow_env and self.configured_vpn_node:
            node_label = self.configured_vpn_node.split("#")[-1] if "#" in self.configured_vpn_node else self.configured_vpn_node[:30]
            log_info(f"{ut('net_rotator_start_tunnel')} {BOLD}{node_label}{RESET}...")
        else:
            log_info(ut("net_rotator_searching"))

        self.cleanup()
        self._rotator_work_dir = tempfile.mkdtemp(prefix="sentinel_rotator_")

        cmd = [
            cli_bin, "rotator",
            "--bin-dir", bin_dir,
            "--work-dir", self._rotator_work_dir,
            "--cache-file", cache_file,
            "--port", "10818",
            "--target-host", "cp.cloudflare.com",
            "--daemon",
        ]
        if self.allow_env and self.configured_vpn_node:
            cmd.extend(["--node", self.configured_vpn_node])
        else:
            cmd.append("--find-and-start")

        try:
            extra_kwargs = {}
            if sys.platform != "win32":
                extra_kwargs["preexec_fn"] = _set_pdeathsig

            self.rotator_proc = subprocess.Popen(
                cmd,
                cwd=self.project_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                **extra_kwargs,
            )
        except Exception as e:
            log_warn(ut("net_rotator_spawn_err", error=e))
            self.cleanup()
            return None

        import json
        line_q: "queue.Queue[Optional[str]]" = queue.Queue()
        proc = self.rotator_proc

        def _read_lines() -> None:
            try:
                if proc and proc.stdout:
                    for raw_line in iter(proc.stdout.readline, ""):
                        line_q.put(raw_line)
            except Exception:
                pass
            finally:
                line_q.put(None)

        threading.Thread(target=_read_lines, daemon=True).start()

        deadline = time.monotonic() + 60.0
        eof_seen = False

        while time.monotonic() < deadline:
            remaining = max(0.05, min(0.25, deadline - time.monotonic()))
            try:
                line = line_q.get(timeout=remaining)
            except queue.Empty:
                if self.rotator_proc and self.rotator_proc.poll() is not None and eof_seen:
                    log_warn(ut("net_rotator_exited_early"))
                    self.cleanup()
                    return None
                continue

            if line is None:
                eof_seen = True
                if self.rotator_proc and self.rotator_proc.poll() is not None:
                    log_warn(ut("net_rotator_exited_early"))
                    self.cleanup()
                    return None
                continue

            line_str = line.strip()
            if line_str:
                try:
                    parsed = json.loads(line_str) if line_str.startswith("{") else None
                except Exception:
                    parsed = None
                if isinstance(parsed, dict) and parsed.get("success") and parsed.get("proxyUrl"):
                    self.active_proxy_url = str(parsed["proxyUrl"])
                    log_success(f"{ut('net_rotator_ready')} {BOLD}{self.active_proxy_url}{RESET}!")

                    def _drain_rotator():
                        while True:
                            try:
                                if line_q.get(timeout=1.0) is None:
                                    break
                            except queue.Empty:
                                if not self.rotator_proc or self.rotator_proc.poll() is not None:
                                    break

                    threading.Thread(target=_drain_rotator, daemon=True).start()
                    return self.active_proxy_url
                if isinstance(parsed, dict) and parsed.get("error"):
                    log_warn(f"Go rotator error: {parsed.get('error')}")
                else:
                    print(f"    {DARK_GRAY}{line_str}{RESET}", flush=True)

        log_warn(ut("net_rotator_timeout"))
        self.cleanup()
        return None

    def get_env_dict(self) -> Dict[str, str]:
        """Returns environment dictionary configured with the active proxy."""
        env: Dict[str, str] = {}
        if self.active_proxy_url:
            env["http_proxy"] = self.active_proxy_url
            env["https_proxy"] = self.active_proxy_url
            env["all_proxy"] = self.active_proxy_url
            env["HTTP_PROXY"] = self.active_proxy_url
            env["HTTPS_PROXY"] = self.active_proxy_url
            env["ALL_PROXY"] = self.active_proxy_url
        return env

    def cleanup(self) -> None:
        """Terminates background Go rotator daemon process gracefully."""
        proc = getattr(self, "rotator_proc", None)
        if proc:
            try:
                self.rotator_proc = None
                proc.terminate()
                proc.wait(timeout=2.5)
            except Exception:
                try:
                    if sys.platform != "win32":
                        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                    else:
                        proc.kill()
                    proc.wait(timeout=1.0)
                except Exception:
                    pass
        work_dir = getattr(self, "_rotator_work_dir", None)
        if work_dir:
            self._rotator_work_dir = None
            shutil.rmtree(work_dir, ignore_errors=True)
