from typing import Optional
from fastapi import APIRouter, Request

from backend.database import get_all_inbounds
from backend.auth import check_auth, decoy_response
from backend.config import settings, SINGBOX_BIN_PATH
from backend.cores.hysteria.paths import HYSTERIA_CERT_PATH, HYSTERIA_KEY_PATH
from backend.infra.i18n import t, get_lang
from backend.sentinel_core_bridge import (
    parse_hop_ports_via_core,
    pick_free_port,
    validate_inbound_spec,
    validate_outbound_spec,
)

router = APIRouter()


def parse_hop_ports(hop_str: str) -> set:
    return parse_hop_ports_via_core(hop_str)


def validate_inbound_port_collision(
    port: int,
    protocol: str,
    stream_settings: dict,
    exclude_inbound_id: int = None,
    lang: str = "ru",
) -> Optional[str]:
    res = validate_inbound_spec({
        "port": int(port or 0),
        "protocol": protocol or "",
        "streamSettings": stream_settings or {},
        "excludeInboundId": int(exclude_inbound_id or 0),
        "existingInbounds": list(get_all_inbounds() or []),
        "panelPort": int(getattr(settings, "PANEL_PORT", 2053) or 2053),
        "checkOsBind": True,
        "skipSemantics": True,
        "lang": lang or "ru",
    })
    return None if res.get("valid") else str(res.get("error") or "Invalid port")


def validate_vless_encryption_settings(settings_dict: dict, lang: str = "ru") -> Optional[str]:
    res = validate_inbound_spec({
        "port": 1,
        "protocol": "vless",
        "core": "xray",
        "settings": settings_dict or {},
        "skipPortCheck": True,
        "lang": lang or "ru",
    })
    return None if res.get("valid") else str(res.get("error") or "Invalid VLESS encryption settings")


def validate_xray_inbound_semantics(
    protocol: str,
    core: str,
    settings_dict: dict,
    stream_settings: dict,
    lang: str = "ru",
) -> Optional[str]:
    core_norm = str(core or "xray").strip().lower()
    if core_norm not in ("xray", "xray-core"):
        return None
    res = validate_inbound_spec({
        "port": 1,
        "protocol": protocol or "",
        "core": core_norm,
        "settings": settings_dict or {},
        "streamSettings": stream_settings or {},
        "skipPortCheck": True,
        "lang": lang or "ru",
    })
    return None if res.get("valid") else str(res.get("error") or "Invalid Xray inbound settings")


def validate_hysteria_inbound_semantics(
    protocol: str,
    core: str,
    settings_dict: dict,
    stream_settings: dict,
    lang: str = "ru",
) -> Optional[str]:
    if str(protocol or "").strip().lower() != "hysteria2":
        return None
    res = validate_inbound_spec({
        "port": 1,
        "protocol": "hysteria2",
        "core": str(core or "hysteria").strip().lower(),
        "settings": settings_dict or {},
        "streamSettings": stream_settings or {},
        "skipPortCheck": True,
        "lang": lang or "ru",
    })
    return None if res.get("valid") else str(res.get("error") or "Invalid Hysteria 2 inbound settings")


def validate_singbox_inbound_semantics(
    protocol: str,
    core: str,
    settings_dict: dict,
    stream_settings: dict,
    port: int = 0,
    lang: str = "ru",
) -> Optional[str]:
    core_norm = str(core or "").strip().lower()
    if core_norm not in ("singbox", "sing-box"):
        return None
    res = validate_inbound_spec({
        "port": int(port or 0),
        "protocol": protocol or "",
        "core": core_norm,
        "settings": settings_dict or {},
        "streamSettings": stream_settings or {},
        "skipPortCheck": True,
        "lang": lang or "ru",
    })
    return None if res.get("valid") else str(res.get("error") or "Invalid Sing-box inbound settings")


def validate_xray_outbound_semantics(
    protocol: str,
    settings_dict: dict,
    stream_settings: dict,
    lang: str = "ru",
) -> Optional[str]:
    res = validate_outbound_spec({
        "protocol": protocol or "",
        "settings": settings_dict or {},
        "streamSettings": stream_settings or {},
        "lang": lang or "ru",
    })
    return None if res.get("valid") else str(res.get("error") or "Invalid outbound settings")


@router.get("/api/system/free-port")
async def get_free_port(request: Request):
    if not check_auth(request):
        return decoy_response()
    lang = get_lang(request)
    res = pick_free_port(
        list(get_all_inbounds() or []),
        panel_port=int(getattr(settings, "PANEL_PORT", 2053) or 2053),
    )
    if res.get("success") and res.get("port"):
        return {"success": True, "port": int(res["port"])}
    return {"success": False, "msg": t("failed_to_find_free_port", lang=lang, category="backend")}


def _parse_inbound_port(raw_port) -> int:
    if isinstance(raw_port, bool) or raw_port is None:
        return -1
    if isinstance(raw_port, int):
        return raw_port
    port_s = str(raw_port).strip()
    if port_s and (port_s.isdigit() or (port_s.startswith("-") and port_s[1:].isdigit())):
        return int(port_s)
    return -1


@router.post("/api/inbounds/validate")
async def validate_inbound_api(request: Request, payload: dict):
    """Validates inbound form payload (ports, semantics, optional strict dry-run) via sentinel-core."""
    if not check_auth(request):
        return decoy_response()
    lang = get_lang(request)
    res = validate_inbound_spec({
        "remark": str(payload.get("remark") or ""),
        "port": _parse_inbound_port(payload.get("port")),
        "protocol": str(payload.get("protocol") or ""),
        "core": str(payload.get("core") or ""),
        "settings": payload.get("settings") or {},
        "streamSettings": payload.get("streamSettings") or {},
        "sniffing": payload.get("sniffing") or {},
        "excludeInboundId": int(payload.get("excludeInboundId") or 0),
        "existingInbounds": list(get_all_inbounds() or []),
        "panelPort": int(getattr(settings, "PANEL_PORT", 2053) or 2053),
        "checkOsBind": False,
        "strictForm": True,
        "singboxBinPath": str(SINGBOX_BIN_PATH),
        "hysteriaCertPath": str(HYSTERIA_CERT_PATH),
        "hysteriaKeyPath": str(HYSTERIA_KEY_PATH),
        "lang": lang,
    })
    return {
        "valid": bool(res.get("valid")),
        "error": res.get("error", ""),
        "field": res.get("field", ""),
        "tab": res.get("tab", "basic"),
    }


@router.post("/api/routing/outbounds/validate")
async def validate_outbound_api(request: Request, payload: dict):
    """Validates outbound form payload (both canonical settings or flat AST values) via sentinel-core."""
    if not check_auth(request):
        return decoy_response()
    lang = get_lang(request)
    res = validate_outbound_spec({
        "remark": str(payload.get("remark") or ""),
        "tag": str(payload.get("tag") or ""),
        "protocol": str(payload.get("protocol") or ""),
        "engine": str(payload.get("engine") or ""),
        "settings": payload.get("settings") or {},
        "streamSettings": payload.get("streamSettings") or {},
        "flatValues": payload.get("flatValues") or {},
        "strictForm": bool(payload.get("strictForm", True)),
        "lang": lang,
    })
    return {
        "valid": bool(res.get("valid")),
        "error": res.get("error", ""),
        "field": res.get("field", ""),
        "tab": res.get("tab", ""),
    }
