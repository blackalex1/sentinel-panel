"""Shared helpers for panel and sentinel-core update checking, HostAgent IPC, and progress telemetry."""

import logging
import os
import platform
import re
import socket
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from backend.infra.version import PANEL_VERSION
from backend.sentinel_core_bridge import (
    check_release_update,
    compare_versions,
    download_core_artifact,
    get_download_progress,
    get_loaded_core_version,
    invalidate_release_cache,
    is_prerelease_tag,
)

logger = logging.getLogger(__name__)

VALID_UPDATE_CHANNELS = ("stable", "beta")
_CORE_TAG_RE = re.compile(r"^v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")


def pkg_fn(name: str, fallback):
    """Resolves a facade attribute so test patches on the update package take effect."""
    import sys
    mod = sys.modules.get("backend.routes.system.settings_routes.update")
    return getattr(mod, name, fallback) if mod else fallback


def is_valid_core_tag(tag: str) -> bool:
    """Validates core release tag format to prevent argument/URL injection."""
    return True if not tag else bool(_CORE_TAG_RE.match(tag))


def normalize_update_channel(channel: Optional[str]) -> str:
    val = str(channel or "").strip().lower()
    return "beta" if val in ("beta", "prerelease", "pre-release", "pre", "all") else "stable"


def get_update_channel() -> str:
    try:
        from backend.database.crud.settings import get_setting
        return normalize_update_channel(get_setting("update_channel", "stable"))
    except Exception:
        return "stable"


def invalidate_update_caches() -> None:
    invalidate_release_cache()


def get_loaded_core_version_safe() -> Optional[str]:
    try:
        return get_loaded_core_version()
    except Exception:
        return None


def is_prerelease_tag_helper(v_str: str, prerelease_flag: bool = False) -> bool:
    return is_prerelease_tag(v_str, explicit_flag=prerelease_flag)


def is_newer_version(candidate: str, current: str) -> bool:
    res = compare_versions(candidate, current)
    return bool(res.get("is_newer", False))


def normalize_version_str(v_str: Optional[str]) -> str:
    if not v_str:
        return ""
    s = str(v_str).strip()
    if not re.search(r"\d", s):
        return ""
    match = re.search(r"v?(\d+\.\d+(?:\.\d+)?(?:-[0-9A-Za-z.-]+)?)", s)
    return match.group(1).lower() if match else s.lstrip("vV").lower()


def is_restart_required(is_installed: bool, disk_version: str, loaded_version: Optional[str]) -> bool:
    if not is_installed or loaded_version is None:
        return False
    disk_norm = normalize_version_str(disk_version)
    if str(loaded_version).strip().lower() == "dev":
        return bool(disk_norm)
    loaded_norm = normalize_version_str(loaded_version)
    return bool(disk_norm and loaded_norm and loaded_norm != disk_norm)


def get_bin_dir() -> str:
    panel_root = Path(__file__).resolve().parents[5]
    for c in (str(panel_root / "bin"), "/app/bin", "/opt/sentinel-panel/bin", os.path.abspath("bin")):
        if os.path.isdir(c):
            return c
    target = str(panel_root / "bin")
    os.makedirs(target, exist_ok=True)
    return target


def _load_host_agent_token(sock_path: str) -> str:
    env_tok = os.environ.get("SENTINEL_AGENT_TOKEN", "").strip()
    if env_tok:
        return env_tok
    token_path = os.path.join(os.path.dirname(sock_path), ".agent_token")
    if os.path.isfile(token_path):
        try:
            return Path(token_path).read_text(encoding="utf-8").strip()
        except Exception:
            pass
    return ""


def query_host_agent(
    payload: Dict[str, Any],
    timeout: float = 3.0,
    sock_path: str = "/var/run/sentinel/agent.sock",
) -> Optional[Dict[str, Any]]:
    """Sends a JSON command to HostAgent over its Unix socket."""
    if not hasattr(socket, "AF_UNIX") or not os.path.exists(sock_path):
        return None
    client = None
    try:
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        client.settimeout(timeout)
        client.connect(sock_path)
        req_payload = dict(payload)
        token = _load_host_agent_token(sock_path)
        if token and "auth_token" not in req_payload:
            req_payload["auth_token"] = token
        import json
        client.sendall((json.dumps(req_payload) + "\n").encode("utf-8"))
        return json.loads(client.recv(4096).decode("utf-8"))
    except Exception as e:
        logger.warning(f"HostAgent socket invocation ({payload.get('action')}) failed: {e}")
        return None
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass


def detect_installed_core_version(bin_dir: str) -> Tuple[bool, str]:
    """Detects installed sentinel-core CLI or HostAgent runtime version on disk."""
    exe_name = "sentinel-core.exe" if platform.system() == "Windows" else "sentinel-core"
    exe_path = os.path.join(bin_dir, exe_name)
    if os.path.isfile(exe_path):
        for arg in ("version", "--version", "-v"):
            try:
                out = subprocess.check_output([exe_path, arg], stderr=subprocess.STDOUT, timeout=3).decode().strip()
                m = re.search(r"v\d+\.\d+(?:\.\d+)?(?:-[a-zA-Z0-9.]+)?", out)
                if m:
                    return True, m.group(0)
                if out:
                    return True, out
            except Exception:
                continue

    resp = query_host_agent({"action": "get_core_version"}, timeout=2.0)
    if isinstance(resp, dict) and resp.get("success"):
        return bool(resp.get("is_installed", False)), str(resp.get("version", ""))

    ext = ".dll" if platform.system() == "Windows" else ".so"
    for name in (f"libsentinel-core{ext}", f"sentinel-core{ext}"):
        if os.path.isfile(os.path.join(bin_dir, name)):
            loaded = get_loaded_core_version_safe()
            return True, loaded or "installed"
    return False, "not_installed"


def check_core_release(force: bool = False, channel: Optional[str] = None) -> Dict[str, Any]:
    active_channel = normalize_update_channel(channel) if channel is not None else get_update_channel()
    bin_dir = get_bin_dir()
    is_installed, current_ver = detect_installed_core_version(bin_dir)
    loaded_ver = get_loaded_core_version_safe()
    res = check_release_update(
        "sentinel-core",
        channel=active_channel,
        current_version=current_ver,
        loaded_version=loaded_ver or "",
        is_installed=is_installed,
        force=force,
    )
    if not res.get("success") and not res.get("latest_version"):
        return {
            "success": False,
            "channel": active_channel,
            "is_installed": is_installed,
            "current_version": current_ver,
            "loaded_version": loaded_ver,
            "latest_version": current_ver,
            "has_update": False,
            "restart_required": is_restart_required(is_installed, current_ver, loaded_ver),
            "releases": [],
            "error": res.get("error", "Release lookup failed"),
        }
    return res


def check_panel_release(force: bool = False, channel: Optional[str] = None) -> Dict[str, Any]:
    active_channel = normalize_update_channel(channel) if channel is not None else get_update_channel()
    return check_release_update(
        "sentinel-panel",
        channel=active_channel,
        current_version=PANEL_VERSION,
        is_installed=True,
        force=force,
    )


def apply_core_download(bin_dir: str, target_tag: str = "", force: bool = False, channel: str = "stable") -> Dict[str, Any]:
    return download_core_artifact(
        "sentinel-core",
        bin_dir,
        version=target_tag,
        channel=channel,
        force=force,
        task_key="sentinel-core",
    )


def get_core_progress_snapshot() -> Dict[str, Any]:
    return get_download_progress("sentinel-core")
