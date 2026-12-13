import json
from typing import Any, Dict, List, Optional

from backend.sentinel_core_bridge.config_builder import parse_json_or_dict
from backend.sentinel_core_bridge.ffi import _ffi_call_json


def outbound_spec_to_server_profile(
    protocol: str,
    settings: Any,
    stream_settings: Any = None,
    name: str = "proxy",
) -> Dict[str, Any]:
    """Converts panel outbound JSON dictionaries into canonical ast.ServerProfile via sentinel-core."""
    req = {
        "protocol": protocol or "",
        "settings": parse_json_or_dict(settings),
        "streamSettings": parse_json_or_dict(stream_settings),
        "name": name or "proxy",
    }
    res = _ffi_call_json("SentinelIngestPanelOutbound", json.dumps(req))
    return res if isinstance(res, dict) else {}


def extract_common_outbound_params(settings: Any, stream_settings: Any = None) -> Dict[str, Any]:
    """Extracts normalized common outbound fields via sentinel-core."""
    req = {
        "settings": parse_json_or_dict(settings),
        "streamSettings": parse_json_or_dict(stream_settings),
        "commonParams": True,
    }
    res = _ffi_call_json("SentinelIngestPanelOutbound", json.dumps(req))
    return res if isinstance(res, dict) else {}


def normalize_outbound_payload(
    protocol: str,
    flat_values: Optional[Dict[str, Any]] = None,
    settings: Any = None,
    stream_settings: Any = None,
) -> Dict[str, Any]:
    """Normalizes flat UI AST values into canonical DB (settings, streamSettings, profile) via sentinel-core."""
    req = {
        "protocol": protocol or "",
        "flatValues": flat_values or {},
        "settings": parse_json_or_dict(settings),
        "streamSettings": parse_json_or_dict(stream_settings),
    }
    res = _ffi_call_json("SentinelIngestPanelOutbound", json.dumps(req))
    return res if isinstance(res, dict) else {}


def compile_outbound_via_core(
    engine: str,
    protocol: str,
    settings: Any,
    stream_settings: Any = None,
    tag: str = "test-out",
) -> Dict[str, Any]:
    """Compiles a single outbound JSON dictionary for the specified engine via sentinel-core."""
    req = {
        "engine": engine or "auto",
        "protocol": protocol or "",
        "settings": parse_json_or_dict(settings),
        "streamSettings": parse_json_or_dict(stream_settings),
        "tag": tag or "test-out",
    }
    res = _ffi_call_json("SentinelCompilePanelOutbound", json.dumps(req))
    if isinstance(res, dict) and res.get("success") and isinstance(res.get("outbound"), dict):
        return res["outbound"]
    err = res.get("error") if isinstance(res, dict) else "empty result"
    raise RuntimeError(f"sentinel-core CompilePanelOutbound failed: {err}")


def extract_singbox_failover_groups(
    outbounds: List[Dict[str, Any]],
    compiled_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Extracts Clash API credentials and priority failover groups via sentinel-core."""
    req = {
        "outbounds": list(outbounds or []),
        "compiledConfigJson": json.dumps(compiled_config) if isinstance(compiled_config, dict) else "",
    }
    res = _ffi_call_json("SentinelExtractSingBoxFailoverGroups", json.dumps(req))
    return res if isinstance(res, dict) else {"clashAddr": "127.0.0.1:9090", "clashSecret": "", "groups": []}


def sync_custom_xray_hysteria_bridges(raw_json: str, inbounds: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Synchronizes panel-managed Hysteria SOCKS bridges in custom xray.json via sentinel-core."""
    req = {"rawJson": raw_json, "inbounds": list(inbounds or [])}
    res = _ffi_call_json("SentinelSyncCustomXrayConfig", json.dumps(req))
    return res if isinstance(res, dict) else {"success": False}
