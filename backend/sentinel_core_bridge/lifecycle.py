import json
import logging
import os
from typing import Dict, Any, List, Optional, Tuple

from backend.sentinel_core_bridge.ffi import (
    _ffi_call_str,
    _ffi_call_json,
    run_core_command,
)

logger = logging.getLogger(__name__)

_CORE_VERSION_CACHE: Dict[Tuple[str, str, float], str] = {}


def start_core(core_name: str, bin_path: str, config_path: str = "") -> bool:
    """Starts a proxy core process via sentinel-core supervisor."""
    try:
        res = _ffi_call_json("SentinelStartCore", core_name, str(bin_path), str(config_path or ""))
        if isinstance(res, dict) and res.get("success") is True:
            return True
    except Exception as e:
        logger.debug("FFI start_core error: %s", e)

    args = ["supervisor", "start", "--core", core_name, "--bin", str(bin_path)]
    if config_path:
        args.extend(["--config", str(config_path)])
    res = run_core_command(args)
    return isinstance(res, dict) and res.get("success") is True


def stop_core(core_name: str) -> bool:
    """Stops a proxy core process via sentinel-core supervisor."""
    try:
        res = _ffi_call_json("SentinelStopCore", core_name)
        if isinstance(res, dict) and res.get("success") is True:
            return True
    except Exception as e:
        logger.debug("FFI stop_core error: %s", e)

    res = run_core_command(["supervisor", "stop", "--core", core_name])
    return isinstance(res, dict) and res.get("success") is True


def restart_core(core_name: str, bin_path: str, config_path: str = "") -> bool:
    """Restarts a proxy core process via sentinel-core supervisor."""
    try:
        res = _ffi_call_json("SentinelRestartCore", core_name, str(bin_path), str(config_path or ""))
        if isinstance(res, dict) and res.get("success") is True:
            return True
    except Exception as e:
        logger.debug("FFI restart_core error: %s", e)

    args = ["supervisor", "restart", "--core", core_name, "--bin", str(bin_path)]
    if config_path:
        args.extend(["--config", str(config_path)])
    res = run_core_command(args)
    return isinstance(res, dict) and res.get("success") is True


def validate_core_config(core_name: str, bin_path: str, config_path: str) -> Tuple[bool, str]:
    """Validates configuration syntax for any core via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelValidateCore", core_name, str(bin_path), str(config_path))
        if isinstance(res, dict) and "valid" in res:
            return bool(res.get("valid", False)), str(res.get("output", "") or res.get("error", ""))
    except Exception as e:
        logger.debug("FFI validate_core_config error: %s", e)

    res = run_core_command(["supervisor", "validate", "--core", core_name, "--bin", str(bin_path), "--config", str(config_path)])
    if isinstance(res, dict):
        return bool(res.get("valid", False)), str(res.get("output", "") or res.get("error", ""))
    return False, "Validation failed"


def get_cores_status() -> Dict[str, Any]:
    """Returns runtime status of all cores via sentinel-core supervisor."""
    try:
        res = _ffi_call_json("SentinelGetCoresStatus")
        if isinstance(res, dict) and "error" not in res and len(res) > 0:
            return res
    except Exception as e:
        logger.debug("FFI get_cores_status error: %s", e)

    res = run_core_command(["supervisor", "status"])
    if isinstance(res, dict) and "error" not in res:
        return res
    return {}


def get_core_version(core_name: str, bin_path: str) -> str:
    """Detects version string of any installed proxy core via sentinel-core with mtime caching."""
    # Sentinel-Core Go engine natively resolves aliases (e.g. architecture suffixes) and enforces permissions
    try:
        mtime = os.path.getmtime(bin_path) if os.path.exists(bin_path) else 0.0
    except Exception:
        mtime = 0.0
    cache_key = (core_name, str(bin_path), mtime)
    if cache_key in _CORE_VERSION_CACHE:
        return _CORE_VERSION_CACHE[cache_key]

    try:
        ver = _ffi_call_str("SentinelGetCoreVersion", core_name, str(bin_path))
        if ver and ver != "Unknown":
            _CORE_VERSION_CACHE[cache_key] = ver
            return ver
    except Exception as e:
        logger.debug("FFI get_core_version error: %s", e)

    res = run_core_command(["supervisor", "version", "--core", core_name, "--bin", str(bin_path)])
    if isinstance(res, dict) and "version" in res and res["version"] != "Unknown":
        version = res["version"]
        _CORE_VERSION_CACHE[cache_key] = version
        return version

    return "Unknown"


def configure_singbox_failover(clash_addr: str, groups: List[Dict[str, Any]]) -> bool:
    """Updates strict-priority failover group settings in sentinel-core supervisor."""
    try:
        res = _ffi_call_json("SentinelConfigureSingBoxFailover", str(clash_addr or ""), json.dumps(groups or []))
        if isinstance(res, dict) and res.get("success") is True:
            return True
    except Exception as e:
        logger.debug("FFI configure_singbox_failover error: %s", e)
    return False


def ensure_singbox_failover(clash_addr: str = "127.0.0.1:9090") -> bool:
    """Starts or ensures the background Clash API strict-priority failover watcher is active."""
    try:
        res = _ffi_call_json("SentinelEnsureSingBoxFailover", str(clash_addr or ""))
        if isinstance(res, dict) and res.get("success") is True:
            return True
    except Exception as e:
        logger.debug("FFI ensure_singbox_failover error: %s", e)
    return False


def configure_supervisor(
    clash_addr: str = "",
    xray_api_addr: str = "",
    hysteria_ports: Optional[List[int]] = None,
    log_paths: Optional[Dict[str, str]] = None,
    clash_secret: str = "",
    language: Optional[str] = None,
    locales_dir: Optional[str] = None,
) -> bool:
    """Configures sentinel-core supervisor endpoints, locale settings, and log paths."""
    from backend.sentinel_core_bridge.ffi import _get_panel_locales_dir, _resolve_panel_locale
    payload: Dict[str, Any] = {}
    if clash_addr:
        payload["clashAddr"] = str(clash_addr).strip()
    if clash_secret:
        payload["clashSecret"] = str(clash_secret).strip()
    if xray_api_addr:
        payload["xrayApiAddr"] = str(xray_api_addr).strip()
    if hysteria_ports:
        ports = [int(p) for p in hysteria_ports if int(p) > 0]
        if ports:
            payload["hysteriaPorts"] = ports
    if log_paths:
        payload["logPaths"] = {str(k): str(v) for k, v in log_paths.items() if k and v}
    eff_lang = str(language or _resolve_panel_locale() or "").strip().lower()
    if eff_lang:
        payload["language"] = eff_lang
    eff_locales_dir = str(locales_dir if locales_dir is not None else _get_panel_locales_dir()).strip()
    if eff_locales_dir:
        payload["localesDir"] = eff_locales_dir
    if not payload:
        return True
    try:
        res = _ffi_call_json("SentinelConfigureSupervisor", json.dumps(payload))
        if isinstance(res, dict) and res.get("success") is True:
            return True
    except Exception as e:
        logger.debug("FFI configure_supervisor error: %s", e)
    return False


def step_singbox_failover() -> bool:
    """Runs a single synchronous strict-priority failover check via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelStepSingBoxFailover")
        if isinstance(res, dict) and res.get("success") is True:
            return True
    except Exception as e:
        logger.debug("FFI step_singbox_failover error: %s", e)
    return False
