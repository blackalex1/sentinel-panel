import asyncio
from fastapi import APIRouter, Request
from backend.database import get_all_outbounds, get_outbound_by_id, add_outbound, update_outbound, delete_outbound
from backend.auth import check_auth, decoy_response
from backend.cores.xray import write_xray_config, restart_xray
from backend.alerts.audit import log_action, get_actor_username
from backend.infra.i18n import t, get_lang

router = APIRouter()

def _apply_outbound_reconcile() -> tuple[bool, bool]:
    """Reconciles active cores once via Go PlanPanelReconcile and restarts core services."""
    from backend.cores.hysteria import restart_hysteria
    from backend.cores.singbox import restart_singbox, write_singbox_config
    from backend.cores.xray import restart_xray, write_xray_config
    from backend.sentinel_core_bridge import plan_panel_reconcile

    plan = plan_panel_reconcile()
    write_singbox_config(force=True)
    write_xray_config()
    sb_ok = restart_singbox(plan=plan)
    xr_ok = restart_xray(plan=plan)
    restart_hysteria(plan=plan)
    return sb_ok, xr_ok


@router.get("/api/routing/outbounds")
async def list_outbounds_api(request: Request):
    """Lists all configured outbounds."""
    if not check_auth(request):
        return decoy_response()
    return {"success": True, "obj": get_all_outbounds()}

@router.post("/api/routing/outbounds/create")
async def create_outbound_api(request: Request, payload: dict):
    """Creates a new outbound configuration."""
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    remark = payload.get("remark", "").strip()
    protocol = payload.get("protocol", "").strip()
    tag = payload.get("tag", "").strip()
    settings = payload.get("settings", {})
    stream_settings = payload.get("streamSettings", {})
    flat_values = payload.get("flatValues")
    if isinstance(flat_values, dict) and flat_values and not settings and not stream_settings:
        from backend.sentinel_core_bridge import normalize_outbound_payload
        norm = normalize_outbound_payload(protocol, flat_values=flat_values)
        if isinstance(norm, dict) and norm.get("success"):
            settings = norm.get("settings") or {}
            stream_settings = norm.get("streamSettings") or {}
    enable = int(payload.get("enable", 1))
    
    if not remark or not protocol or not tag:
        return {"success": False, "msg": t("outbound_name_proto_tag_required", lang=lang, category="backend")}

    from backend.routes.inbounds.validation import validate_xray_outbound_semantics
    sem_err = validate_xray_outbound_semantics(protocol, settings, stream_settings, lang=lang)
    if sem_err:
        return {"success": False, "msg": sem_err}

    ob_id = add_outbound(remark, protocol, tag, settings, stream_settings, enable)
    if ob_id is None:
        return {"success": False, "msg": t("outbound_tag_must_be_unique", lang=lang, category="backend")}
        
    singbox_ok, xray_ok = await asyncio.to_thread(_apply_outbound_reconcile)

    if singbox_ok is False:
        from backend.cores.singbox.service import get_last_singbox_error
        last_err = get_last_singbox_error() or "Failed to start or validate Sing-box process"
        return {"success": False, "msg": t("singbox_config_error", lang=lang, category="backend", error=last_err)}

    if xray_ok is False:
        from backend.cores.xray.service import get_last_xray_error
        last_err = get_last_xray_error() or "Failed to start or validate Xray process"
        return {"success": False, "msg": t("xray_config_error", lang=lang, category="backend", error=last_err)}
    
    actor = get_actor_username(request)
    log_action(actor, "create_outbound", target=tag, details=f"protocol:{protocol}, remark:{remark}")
    
    return {"success": True, "id": ob_id}

@router.post("/api/routing/outbounds/update/{id}")
async def update_outbound_api(request: Request, id: int, payload: dict):
    """Updates an existing outbound configuration by ID."""
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    remark = payload.get("remark", "").strip()
    protocol = payload.get("protocol", "").strip()
    tag = payload.get("tag", "").strip()
    settings = payload.get("settings", {})
    stream_settings = payload.get("streamSettings", {})
    flat_values = payload.get("flatValues")
    if isinstance(flat_values, dict) and flat_values and not settings and not stream_settings:
        from backend.sentinel_core_bridge import normalize_outbound_payload
        norm = normalize_outbound_payload(protocol, flat_values=flat_values)
        if isinstance(norm, dict) and norm.get("success"):
            settings = norm.get("settings") or {}
            stream_settings = norm.get("streamSettings") or {}
    enable = int(payload.get("enable", 1))
    
    if not remark or not protocol or not tag:
        return {"success": False, "msg": t("outbound_name_proto_tag_required", lang=lang, category="backend")}

    from backend.routes.inbounds.validation import validate_xray_outbound_semantics
    sem_err = validate_xray_outbound_semantics(protocol, settings, stream_settings, lang=lang)
    if sem_err:
        return {"success": False, "msg": sem_err}

    success = update_outbound(id, remark, protocol, tag, settings, stream_settings, enable)
    if not success:
        return {"success": False, "msg": t("outbound_update_tag_conflict", lang=lang, category="backend")}
        
    singbox_ok, xray_ok = await asyncio.to_thread(_apply_outbound_reconcile)

    if singbox_ok is False:
        from backend.cores.singbox.service import get_last_singbox_error
        last_err = get_last_singbox_error() or "Failed to start or validate Sing-box process"
        return {"success": False, "msg": t("singbox_config_error", lang=lang, category="backend", error=last_err)}

    if xray_ok is False:
        from backend.cores.xray.service import get_last_xray_error
        last_err = get_last_xray_error() or "Failed to start or validate Xray process"
        return {"success": False, "msg": t("xray_config_error", lang=lang, category="backend", error=last_err)}
    
    actor = get_actor_username(request)
    log_action(actor, "update_outbound", target=tag, details=f"protocol:{protocol}, remark:{remark}, enable:{enable}")
    
    return {"success": True}

@router.post("/api/routing/outbounds/delete/{id}")
async def delete_outbound_api(request: Request, id: int):
    """Deletes an outbound configuration by ID."""
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    ob = get_outbound_by_id(id)
    if not ob:
        return {"success": False, "msg": t("outbound_not_found", lang=lang, category="backend")}
        
    if ob.get("is_system") == 1:
        return {"success": False, "msg": t("outbound_system_cannot_delete", lang=lang, category="backend")}
        
    success = delete_outbound(id)
    if not success:
        return {"success": False, "msg": t("outbound_delete_failed", lang=lang, category="backend")}
        
    from backend.infra.service_restart import restart_services_background
    restart_services_background(delay=0.5)
    
    actor = get_actor_username(request)
    log_action(actor, "delete_outbound", target=ob.get("tag"))
    
    return {"success": True}

@router.post("/api/routing/outbounds/parse-link")
async def parse_link_api(request: Request, payload: dict):
    """Parses any proxy URI using sentinel-core parser."""
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    link = payload.get("link", "").strip()
    if not link:
        return {"success": False, "msg": t("link_is_empty", lang=lang, category="backend")}
        
    from backend.sentinel_core_bridge import parse_proxy_uri
    parsed = parse_proxy_uri(link)
    if not parsed or "error" in parsed:
        return {"success": False, "msg": parsed.get("error") if parsed else t("link_parse_failed", lang=lang, category="backend")}
        
    return {"success": True, "obj": parsed}


@router.post("/api/routing/outbounds/fetch-cert-pin")
async def fetch_outbound_cert_pin_api(request: Request, payload: dict):
    """Dials a TLS endpoint via sentinel-core and returns its leaf certificate SHA-256 pin."""
    if not check_auth(request):
        return decoy_response()

    lang = get_lang(request)
    address = str(payload.get("address") or payload.get("host") or "").strip()
    if not address:
        return {"success": False, "msg": t("outbound_address_required", lang=lang, category="backend")}

    raw_port = str(payload.get("port") if payload.get("port") is not None else "443").strip()
    if "-" in raw_port:
        raw_port = raw_port.split("-", 1)[0].strip()
    if "," in raw_port:
        raw_port = raw_port.split(",", 1)[0].strip()
    try:
        port = int(raw_port or 443)
    except (TypeError, ValueError):
        return {"success": False, "msg": t("outbound_invalid_port", lang=lang, category="backend")}
    if not (1 <= port <= 65535):
        return {"success": False, "msg": t("outbound_port_range_error", lang=lang, category="backend")}

    sni = str(payload.get("sni") or payload.get("serverName") or "").strip()
    try:
        timeout_ms = min(max(int(payload.get("timeout_ms", 5000) or 5000), 500), 15000)
    except (TypeError, ValueError):
        timeout_ms = 5000

    from backend.sentinel_core_bridge import fetch_cert_pin_sha256
    res = await asyncio.to_thread(fetch_cert_pin_sha256, address=address, port=port, sni=sni, timeout_ms=timeout_ms)
    if not isinstance(res, dict) or not res.get("success"):
        err_msg = res.get("error") if isinstance(res, dict) else None
        return {"success": False, "msg": err_msg or t("outbound_cert_pin_fetch_failed", lang=lang, category="backend")}

    pin = str(res.get("pinSha256") or res.get("pin_sha256") or "").strip()
    if not pin:
        return {"success": False, "msg": t("outbound_cert_pin_empty", lang=lang, category="backend")}

    return {
        "success": True,
        "pinSha256": pin,
        "spkiSha256": str(res.get("spkiSha256") or "").strip(),
        "subject": res.get("subject", ""),
        "issuer": res.get("issuer", ""),
    }


