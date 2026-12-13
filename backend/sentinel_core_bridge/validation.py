import json
import logging
from typing import Any, Dict, List, Optional

from backend.sentinel_core_bridge.ffi import (
    _ffi_call_json,
    run_core_command,
)

logger = logging.getLogger(__name__)


def validate_inbound_spec(req: Dict[str, Any]) -> Dict[str, Any]:
    """Validates inbound port collisions, OS bind availability, and protocol semantics via sentinel-core."""
    payload = json.dumps(req)
    try:
        res = _ffi_call_json("SentinelValidateInbound", payload)
        if isinstance(res, dict) and "valid" in res:
            return res
    except Exception as e:
        logger.debug("FFI validate_inbound_spec error: %s", e)
    res = run_core_command(["panel-validate-inbound"], input_data=payload)
    return res if isinstance(res, dict) else {"valid": False, "error": "Validation failed"}


def validate_outbound_spec(req: Dict[str, Any]) -> Dict[str, Any]:
    """Validates outbound configuration semantics via sentinel-core."""
    payload = json.dumps(req)
    try:
        res = _ffi_call_json("SentinelValidateOutbound", payload)
        if isinstance(res, dict) and "valid" in res:
            return res
    except Exception as e:
        logger.debug("FFI validate_outbound_spec error: %s", e)
    res = run_core_command(["panel-validate-outbound"], input_data=payload)
    return res if isinstance(res, dict) else {"valid": False, "error": "Validation failed"}


def pick_free_port(existing_inbounds: List[Dict[str, Any]], panel_port: int = 0) -> Dict[str, Any]:
    """Finds an available TCP/UDP port avoiding existing DB ports and panel port via sentinel-core."""
    payload = json.dumps({"existingInbounds": list(existing_inbounds or []), "panelPort": int(panel_port or 0)})
    try:
        res = _ffi_call_json("SentinelPickFreePort", payload)
        if isinstance(res, dict) and "port" in res:
            return res
    except Exception as e:
        logger.debug("FFI pick_free_port error: %s", e)
    res = run_core_command(["panel-pick-port"], input_data=payload)
    return res if isinstance(res, dict) else {"success": False}


def parse_hop_ports_via_core(hop_str: str) -> set:
    """Expands a Hysteria port-hopping specification via sentinel-core."""
    res = _ffi_call_json("SentinelParseHopPorts", hop_str or "")
    if isinstance(res, dict) and isinstance(res.get("ports"), list):
        return {int(p) for p in res["ports"]}
    return set()


def summarize_core_config(
    core: str,
    config: Dict[str, Any],
    *,
    clients: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Produces unified UI CoreConfigSummary payload via sentinel-core Go engine."""
    core_str = str(core or "").strip()
    cfg_json = json.dumps(config if isinstance(config, dict) else {})
    clients_json = json.dumps(list(clients or [])) if clients is not None else "null"
    try:
        res = _ffi_call_json("SentinelSummarizeCoreConfig", core_str, cfg_json, clients_json)
        if isinstance(res, dict):
            if res.get("error") and "logging" not in res:
                raise ValueError(str(res["error"]))
            if "logging" in res:
                return res
    except ValueError:
        raise
    except Exception as e:
        logger.debug("FFI SentinelSummarizeCoreConfig error: %s", e)

    req_payload = json.dumps({
        "core": core_str,
        "config": config if isinstance(config, dict) else {},
        "clients": list(clients) if clients is not None else [],
    })
    res = run_core_command(["summarize", "--core", core_str], input_data=req_payload)
    if isinstance(res, dict):
        if res.get("error") and "logging" not in res:
            raise ValueError(str(res["error"]))
        if "logging" in res:
            return res
    raise ValueError(f"Unsupported or failed config summary for core: {core}")


def validate_routing_rule_via_core(req: Dict[str, Any]) -> Dict[str, Any]:
    """Validates routing rule requirements and normalizes matchers via Go sentinel-core."""
    payload = json.dumps(req or {})
    try:
        res = _ffi_call_json("SentinelValidateRoutingRule", payload)
        if isinstance(res, dict) and "valid" in res:
            return res
    except Exception as e:
        logger.debug("FFI validate_routing_rule_via_core error: %s", e)
    res = run_core_command(["panel-validate-routing"], input_data=payload)
    return res if isinstance(res, dict) else {"valid": False, "error": "Routing rule validation failed"}
