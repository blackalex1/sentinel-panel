import json
import logging
from typing import Any, Dict, List, Optional

from backend.sentinel_core_bridge.ffi import (
    _ffi_call_json,
    _resolve_panel_locale,
    run_core_command,
)

logger = logging.getLogger(__name__)


def get_capabilities_schema(lang: Optional[str] = None) -> Dict[str, Any]:
    """Returns dynamic capabilities matrix schema for UI forms."""
    eff_lang = str(lang or _resolve_panel_locale() or "ru").strip().lower() or "ru"
    try:
        res = _ffi_call_json("SentinelGetConfigurationSchema", eff_lang)
        if isinstance(res, dict) and ("engines" in res or "protocols" in res):
            return res
    except Exception as e:
        logger.debug("FFI get_capabilities_schema error: %s", e)

    res = run_core_command(["schema", "--lang", eff_lang], lang=eff_lang)
    if isinstance(res, dict) and "error" in res:
        logger.warning("Error fetching schema from sentinel-core: %s", res["error"])
    return res if isinstance(res, dict) else {}


def get_routing_presets() -> List[Dict[str, Any]]:
    """Returns available routing presets list directly from sentinel-core."""
    try:
        res = _ffi_call_json("SentinelListPresets")
        if isinstance(res, list) and any(p.get("id") == "ipv6" for p in res):
            return res
    except Exception as e:
        logger.debug("FFI get_routing_presets error: %s", e)

    res = run_core_command(["preset", "list", "--json"])
    if isinstance(res, list):
        return res
    schema = get_capabilities_schema()
    return schema.get("presets", [])


def get_preset_details(preset_id: str) -> Dict[str, Any]:
    """Returns rules and metadata for a specific preset ID."""
    try:
        res = _ffi_call_json("SentinelGetPreset", preset_id)
        if isinstance(res, dict) and (res.get("id") == preset_id or "rules" in res or "ips" in res):
            return res
    except Exception as e:
        logger.debug("FFI get_preset_details error: %s", e)

    res = run_core_command(["preset", "show", preset_id])
    return res if isinstance(res, dict) else {}


def parse_proxy_uri(raw_uri: str) -> Dict[str, Any]:
    """Parses any proxy URI (vless, hy2, trojan, ss, etc.) via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelParseURI", raw_uri)
        if isinstance(res, dict) and ("protocol" in res or "error" in res or "name" in res):
            return res
        if isinstance(res, str):
            try:
                parsed = json.loads(res)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
    except Exception as e:
        logger.debug("FFI parse_proxy_uri error: %s", e)

    res = run_core_command(["parse", "--uri", raw_uri])
    if isinstance(res, str):
        try:
            return json.loads(res)
        except Exception:
            return {}
    return res if isinstance(res, dict) else {}


def generate_proxy_uri(profile: Dict[str, Any]) -> str:
    """Generates standard proxy URI link (vless://, hysteria2://, trojan://, ss://, etc.) via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelGenerateURI", json.dumps(profile))
        if isinstance(res, dict) and "uri" in res:
            return str(res["uri"]).strip()
    except Exception as e:
        logger.debug("FFI generate_proxy_uri error: %s", e)

    input_json = json.dumps(profile)
    res = run_core_command(["generate"], input_data=input_json)
    if isinstance(res, dict) and "raw" in res:
        return res["raw"].strip()
    if isinstance(res, str):
        return res.strip()
    return ""


def parse_subscription(content_or_url: str) -> Optional[List[Dict[str, Any]]]:
    """Parses a Base64 subscription or multi-URI list via Go sentinel-core engine."""
    if not content_or_url:
        return None

    try:
        res = _ffi_call_json("SentinelParseSubscription", content_or_url)
        if isinstance(res, list) and len(res) > 0:
            return res
    except Exception as e:
        logger.debug("FFI SentinelParseSubscription error: %s", e)

    for cmd in (["parse-subscription"], ["parse"]):
        try:
            res = run_core_command(cmd, input_data=content_or_url)
            if isinstance(res, list) and len(res) > 0:
                return res
            if isinstance(res, dict) and isinstance(res.get("profiles"), list) and len(res["profiles"]) > 0:
                return res["profiles"]
        except Exception as e:
            logger.debug("CLI %s error: %s", cmd[0], e)

    return None


def set_core_language(lang: str) -> bool:
    """Sets language locale in Go sentinel-core ('ru' or 'en')."""
    clean_lang = str(lang or "ru").strip().lower() or "ru"
    try:
        res = _ffi_call_json("SentinelSetLanguage", clean_lang)
        return isinstance(res, dict) and res.get("success") is True
    except Exception:
        return False


def get_core_language() -> str:
    """Returns the active language locale configured inside Go sentinel-core."""
    try:
        res = _ffi_call_json("SentinelGetLanguage")
        if isinstance(res, dict) and isinstance(res.get("language"), str):
            clean = res["language"].strip().lower()
            if clean:
                return clean
    except Exception:
        pass
    return "ru"


def optimize_rules(rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Normalizes, deduplicates CIDRs/domains, and strips disabled routing rule rows via sentinel-core."""
    if not rules:
        return []
    res = _ffi_call_json("SentinelOptimizeRules", json.dumps(rules))
    if isinstance(res, list):
        return res
    raise RuntimeError(f"sentinel-core SentinelOptimizeRules failed: {res}")


def build_client_share(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Builds canonical share URI(s), Mihomo proxy dict, and Clash YAML via sentinel-core."""
    raw_json = json.dumps(payload or {})
    try:
        res = _ffi_call_json("SentinelBuildClientShare", raw_json)
        if isinstance(res, dict) and ("links" in res or "mihomoProxy" in res or "error" in res):
            return res
    except Exception as e:
        logger.debug("FFI SentinelBuildClientShare error: %s", e)
    res = run_core_command(["build-share"], input_data=raw_json)
    return res if isinstance(res, dict) else {"success": False, "links": [], "mihomoProxy": {}, "mihomoYaml": ""}
