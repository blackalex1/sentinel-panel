import json
import logging
from typing import Any, Dict, List, Optional

from backend.sentinel_core_bridge.ffi import _ffi_call_json, run_core_command

logger = logging.getLogger(__name__)


def rotator_start(
    bin_dir: str,
    *,
    cache_file: str = "",
    work_dir: str = "",
    port: int = 10818,
    target_host: str = "objects.githubusercontent.com",
    exclude_proxy_uri: str = "",
    sources: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Executes Go failover rotator search across disk cache and 3 tiers and starts a supervised tunnel."""
    req: Dict[str, Any] = {
        "binDir": bin_dir,
        "cacheFile": cache_file or "",
        "workDir": work_dir or "",
        "port": int(port or 10818),
        "targetHost": target_host or "objects.githubusercontent.com",
        "excludeProxyUri": exclude_proxy_uri or "",
    }
    if sources:
        req["sources"] = list(sources)
    try:
        res = _ffi_call_json("SentinelRotatorStart", json.dumps(req))
        if isinstance(res, dict) and "success" in res:
            return res
    except Exception as e:
        logger.debug("FFI SentinelRotatorStart error: %s", e)
    return {"success": False, "error": "rotator start failed"}


def rotator_start_node(
    node_uri: str,
    bin_dir: str,
    *,
    cache_file: str = "",
    work_dir: str = "",
    port: int = 10818,
    target_host: str = "objects.githubusercontent.com",
    exclude_proxy_uri: str = "",
) -> Dict[str, Any]:
    """Starts an isolated failover tunnel for an explicit proxy URI via Go."""
    req = {
        "nodeUri": node_uri,
        "binDir": bin_dir,
        "cacheFile": cache_file or "",
        "workDir": work_dir or "",
        "port": int(port or 10818),
        "targetHost": target_host or "objects.githubusercontent.com",
        "excludeProxyUri": exclude_proxy_uri or "",
    }
    try:
        res = _ffi_call_json("SentinelRotatorStartNode", json.dumps(req))
        if isinstance(res, dict) and "success" in res:
            return res
    except Exception as e:
        logger.debug("FFI SentinelRotatorStartNode error: %s", e)
    return {"success": False, "error": "rotator start node failed"}


def rotator_stop() -> Dict[str, Any]:
    """Stops the active Go-managed rotator tunnel cleanly."""
    try:
        res = _ffi_call_json("SentinelRotatorStop")
        if isinstance(res, dict):
            return res
    except Exception as e:
        logger.debug("FFI SentinelRotatorStop error: %s", e)
    return {"success": False, "error": "rotator stop failed"}


def rotator_status() -> Dict[str, Any]:
    """Returns current status of the Go-managed rotator tunnel."""
    try:
        res = _ffi_call_json("SentinelRotatorStatus")
        if isinstance(res, dict):
            return res
    except Exception as e:
        logger.debug("FFI SentinelRotatorStatus error: %s", e)
    res = run_core_command(["rotator"])
    return res if isinstance(res, dict) else {"success": False, "running": False}


def rotator_refresh_cache(cache_file: str, exclude_proxy_uri: str = "") -> int:
    """Passively refreshes Tier 1 + Tier 2 proxy URIs on disk via Go without port scanning."""
    payload = json.dumps({"cacheFile": cache_file or "", "excludeProxyUri": exclude_proxy_uri or ""})
    try:
        res = _ffi_call_json("SentinelRotatorRefreshCache", payload)
        if isinstance(res, dict):
            return int(res.get("saved", 0) or 0)
    except Exception as e:
        logger.debug("FFI SentinelRotatorRefreshCache error: %s", e)
    res = run_core_command(["rotator", "--refresh-cache", "--cache-file", cache_file or "", "--exclude-proxy", exclude_proxy_uri or ""])
    return int(res.get("saved", 0) or 0) if isinstance(res, dict) else 0


def rotator_probe_proxy(
    proxy_url: str,
    *,
    target_host: str = "objects.githubusercontent.com",
    target_port: int = 443,
    timeout_ms: int = 4000,
) -> Dict[str, Any]:
    """Probes live reachability through an existing proxy URI via Go."""
    payload = json.dumps({
        "proxyUrl": proxy_url,
        "targetHost": target_host,
        "targetPort": int(target_port or 443),
        "timeoutMs": int(timeout_ms or 4000),
    })
    try:
        res = _ffi_call_json("SentinelRotatorProbeProxy", payload)
        if isinstance(res, dict) and "success" in res:
            return res
    except Exception as e:
        logger.debug("FFI SentinelRotatorProbeProxy error: %s", e)
    res = run_core_command(["rotator", "--probe", proxy_url, "--target-host", target_host, "--target-port", str(int(target_port or 443))])
    return res if isinstance(res, dict) else {"success": False}
