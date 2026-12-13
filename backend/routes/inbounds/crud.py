import json
from typing import Optional
from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from backend.database import (
    get_all_inbounds, get_inbound_by_id, get_clients_for_inbound, get_all_clients_grouped_by_inbound, add_inbound, update_inbound, update_inbound_stream_settings, delete_inbound, add_client_db, get_setting
)
from backend.ssl.inbound_certs import commit_inbound_managed_certs, delete_managed_certs_for_inbound
from backend.cores.xray import restart_xray
from backend.cores.hysteria import restart_hysteria
from backend.cores.singbox import restart_singbox
from backend.auth import check_auth, decoy_response
from backend.routes.inbounds.validation import (
    validate_inbound_port_collision,
    validate_vless_encryption_settings,
    validate_xray_inbound_semantics,
    validate_hysteria_inbound_semantics,
    validate_singbox_inbound_semantics,
)
from backend.infra.service_restart import restart_services_background
from backend.infra.i18n import t, get_lang

from backend.sentinel_core_bridge import detect_inbound_core, validate_inbound_spec

router = APIRouter()


def default_core_for_protocol(protocol: str) -> str:
    return detect_inbound_core(protocol or "", "")


class InboundCreate(BaseModel):
    remark: str
    port: int
    protocol: str
    core: Optional[str] = None
    settings: Optional[dict] = Field(default_factory=dict)
    streamSettings: Optional[dict] = Field(default_factory=dict)
    sniffing: Optional[dict] = Field(default_factory=dict)
    total: Optional[int] = 0
    expiryTime: Optional[int] = 0

class InboundUpdate(BaseModel):
    remark: str
    port: int
    protocol: str
    core: Optional[str] = None
    settings: Optional[dict] = Field(default_factory=dict)
    streamSettings: Optional[dict] = Field(default_factory=dict)
    sniffing: Optional[dict] = Field(default_factory=dict)
    enable: Optional[int] = 1
    total: Optional[int] = 0
    expiryTime: Optional[int] = 0

@router.get("/panel/api/inbounds/list")
async def list_inbounds_api(request: Request):
    if not check_auth(request):
        return decoy_response()
        
    inbounds = get_all_inbounds()
    clients_by_ib = get_all_clients_grouped_by_inbound()
    obj_list = []
    
    for ib in inbounds:
        ib_id = ib["id"]
        clients = clients_by_ib.get(ib_id, [])
        
        # Формируем settings.clients для совместимости
        db_settings_dict = json.loads(ib["settings"] or "{}")
        db_clients_list = db_settings_dict.get("clients", [])
        
        settings_dict = db_settings_dict.copy()
        settings_dict["clients"] = []
        for c in clients:
            flow = ""
            alter_id = None
            vmess_security = ""
            dc_match = None
            for dc in db_clients_list:
                if dc.get("email") == c["email"] or (
                    dc.get("id") and dc.get("id") == c["client_uuid_or_pwd"]
                ):
                    dc_match = dc
                    flow = dc.get("flow", "")
                    alter_id = dc.get("alterId")
                    vmess_security = dc.get("security", "")
                    break
            client_item = {
                "id": c["client_uuid_or_pwd"],
                "email": c["email"],
                "enable": bool(c["enable"]),
                "limitIp": c["limit_ip"],
                "allowedIps": c.get("allowed_ips", ""),
                "totalGB": int(c["total"] / (1024**3)) if c["total"] > 0 else 0,
                "expiryTime": c["expiry_time"]
            }
            if ib["protocol"] == "vless":
                client_item["flow"] = flow
            elif ib["protocol"] == "vmess":
                if alter_id is not None:
                    client_item["alterId"] = alter_id
                if vmess_security:
                    client_item["security"] = vmess_security
            elif ib["protocol"] in ("tuic", "anytls", "naive", "shadowtls") and dc_match:
                if dc_match.get("password"):
                    client_item["password"] = dc_match["password"]
                if dc_match.get("username"):
                    client_item["username"] = dc_match["username"]
            settings_dict["clients"].append(client_item)

        # clientStats содержит статистику трафика по клиентам
        client_stats_list = [
            {
                "id": c["id"],
                "inboundId": ib_id,
                "email": c["email"],
                "up": c["up"],
                "down": c["down"],
                "total": c["total"],
                "expiryTime": c["expiry_time"],
                "enable": bool(c["enable"]),
                "allowedIps": c.get("allowed_ips", ""),
                "limitIp": c.get("limit_ip", 0)
            } for c in clients
        ]
        
        obj_list.append({
            "id": ib_id,
            "up": ib["up"],
            "down": ib["down"],
            "total": ib["total"],
            "remark": ib["remark"],
            "enable": bool(ib["enable"]),
            "port": ib["port"],
            "protocol": ib["protocol"],
            "core": ib.get("core") or default_core_for_protocol(ib.get("protocol")),
            "settings": json.dumps(settings_dict),
            "streamSettings": ib["stream_settings"],
            "sniffing": ib["sniffing"],
            "expiryTime": ib["expiry_time"],
            "clientStats": client_stats_list
        })
        
    return {"success": True, "obj": obj_list}

def _sanitize_hysteria_payload(payload):
    if payload.protocol == "hysteria2":
        if payload.core not in ("singbox", "sing-box"):
            payload.core = "hysteria"
        if payload.streamSettings is None:
            payload.streamSettings = {}
        hysteria_opts = dict(payload.streamSettings.get("hysteria") or {})
        hysteria_opts.pop("mode", None)
        obfs_type = str(hysteria_opts.get("obfsType") or "").strip().lower()
        if obfs_type == "none":
            hysteria_opts["obfsPassword"] = ""
        elif not obfs_type and hysteria_opts.get("obfsPassword"):
            hysteria_opts["obfsType"] = "salamander"
        if hysteria_opts.get("routingViaXray"):
            import secrets
            if not hysteria_opts.get("socksUsername"):
                hysteria_opts["socksUsername"] = secrets.token_hex(12)
            if not hysteria_opts.get("socksPassword"):
                hysteria_opts["socksPassword"] = secrets.token_hex(16)
        payload.streamSettings["hysteria"] = hysteria_opts


def _has_routing_via_xray(protocol: str, stream_settings: dict | str | None) -> bool:
    if (protocol or "").lower() != "hysteria2":
        return False
    if isinstance(stream_settings, str):
        try:
            ss = json.loads(stream_settings or "{}")
        except Exception:
            ss = {}
    elif isinstance(stream_settings, dict):
        ss = stream_settings
    else:
        ss = {}
    hys = ss.get("hysteria", {}) if isinstance(ss, dict) else {}
    return bool(hys.get("routingViaXray") or ss.get("routing_via_xray"))


def _resolve_restart_cores(protocol: str, core: Optional[str], stream_settings: dict, prev_ib: Optional[dict] = None) -> list[str]:
    target_core = core or default_core_for_protocol(protocol)
    cores = [target_core]
    via_xray_now = _has_routing_via_xray(protocol, stream_settings)
    via_xray_prev = False
    if prev_ib:
        prev_core = prev_ib.get("core") or default_core_for_protocol(prev_ib.get("protocol", ""))
        if prev_core and prev_core not in cores:
            cores.append(prev_core)
        via_xray_prev = _has_routing_via_xray(prev_ib.get("protocol", ""), prev_ib.get("stream_settings"))
    if (via_xray_now or via_xray_prev) and "xray" not in cores:
        cores.append("xray")
    return cores


def _generate_shadowsocks_password(settings_dict: dict) -> str:
    method = str((settings_dict or {}).get("method", ""))
    pwd = (settings_dict or {}).get("password")
    if pwd:
        return pwd
    from backend.sentinel_core_bridge import generate_shadowsocks_key

    return generate_shadowsocks_key(method)


def _sanitize_inbound_payload(payload):
    _sanitize_hysteria_payload(payload)
    if (payload.protocol or "").lower() != "hysteria2" and isinstance(payload.streamSettings, dict):
        for sec_key in ("tlsSettings", "realitySettings"):
            sec_obj = payload.streamSettings.get(sec_key)
            if isinstance(sec_obj, dict):
                sec_obj.pop("allowInsecure", None)

def _validate_xray_inbound_or_error(
    protocol: str,
    target_core: str,
    port: int,
    remark: str,
    settings_dict: dict,
    stream_settings: dict,
    sniffing: dict,
    lang: str,
) -> Optional[str]:
    from backend.config import SINGBOX_BIN_PATH
    from backend.cores.hysteria.paths import HYSTERIA_CERT_PATH, HYSTERIA_KEY_PATH

    res = validate_inbound_spec({
        "remark": remark or "",
        "port": int(port or 0),
        "protocol": protocol or "",
        "core": target_core or "",
        "settings": settings_dict or {},
        "streamSettings": stream_settings or {},
        "sniffing": sniffing or {},
        "skipPortCheck": True,
        "runCoreDryRun": True,
        "singboxBinPath": str(SINGBOX_BIN_PATH),
        "hysteriaCertPath": str(HYSTERIA_CERT_PATH),
        "hysteriaKeyPath": str(HYSTERIA_KEY_PATH),
        "lang": lang or "ru",
    })
    return None if res.get("valid") else str(res.get("error") or "Inbound validation failed")


@router.post("/api/inbounds/create")
async def create_inbound_ui(request: Request, payload: InboundCreate):
    if not check_auth(request):
        return decoy_response()
        
    _sanitize_inbound_payload(payload)
    stream_settings = payload.streamSettings or {}
    lang = get_lang(request)
    
    # Run collision check
    err = validate_inbound_port_collision(payload.port, payload.protocol, stream_settings, lang=lang)
    if err:
        return {"success": False, "msg": err}

    if payload.protocol == "vless":
        enc_err = validate_vless_encryption_settings(payload.settings, lang=lang)
        if enc_err:
            return {"success": False, "msg": enc_err}
            
    raw_settings_none = payload.settings is None
    settings_dict = dict(payload.settings or {})
    clients = settings_dict.get("clients", [])
    proto = payload.protocol.lower()
    ss_autogenerated_pwd = None
    if not clients and proto == "shadowsocks":
        ss_autogenerated_pwd = _generate_shadowsocks_password(settings_dict)
        settings_dict["password"] = ss_autogenerated_pwd

    target_core = payload.core or default_core_for_protocol(proto)
    sem_err = _validate_xray_inbound_or_error(
        payload.protocol, target_core, payload.port, payload.remark,
        settings_dict, stream_settings, payload.sniffing or {}, lang,
    )
    if sem_err:
        return {"success": False, "msg": sem_err}
    inbound_id = add_inbound(
        remark=payload.remark,
        port=payload.port,
        protocol=payload.protocol,
        core=target_core,
        settings_dict=settings_dict,
        stream_settings_dict=stream_settings,
        sniffing_dict=payload.sniffing,
        total=payload.total,
        expiry_time=payload.expiryTime
    )
    if inbound_id:
        committed_ss = commit_inbound_managed_certs(inbound_id, payload.protocol, payload.port, stream_settings)
        if committed_ss != stream_settings:
            stream_settings = committed_ss
            update_inbound_stream_settings(inbound_id, stream_settings)

        import secrets
        import uuid
        if clients:
            for c in clients:
                email = c.get("email") or "default"
                uid = c.get("id") or c.get("uuid") or c.get("password") or ""
                limit_ip = c.get("limitIp") or c.get("limit_ip") or 0
                allowed_ips = c.get("allowedIps") or c.get("allowed_ips") or ""
                total_gb = c.get("totalGB") or c.get("total_gb") or 0
                expiry_time = c.get("expiryTime") or c.get("expiry_time") or 0
                enable = 1 if c.get("enable", True) else 0
                add_client_db(inbound_id, email, uid, total_gb, expiry_time, limit_ip, enable, allowed_ips=allowed_ips)
        elif proto == "shadowsocks":
            add_client_db(inbound_id, "default", ss_autogenerated_pwd)
        elif raw_settings_none:
            if proto in ("vless", "vmess"):
                uid = str(uuid.uuid4())
                add_client_db(inbound_id, "default", uid)
            else:
                pwd = secrets.token_urlsafe(16)
                add_client_db(inbound_id, "default", pwd)

        from backend.alerts.audit import log_action, get_actor_username
        actor = get_actor_username(request)
        log_action(actor, "create_inbound", target=f"port:{payload.port}", details=f"remark:{payload.remark}, protocol:{payload.protocol}, core:{target_core}")
        restart_cores = _resolve_restart_cores(payload.protocol, target_core, stream_settings)
        restart_services_background(delay=0.3, core=restart_cores)
        custom_xray_warning = _has_routing_via_xray(payload.protocol, stream_settings) and get_setting("use_custom_xray_config") == "true"
        return {"success": True, "id": inbound_id, "custom_xray_warning": custom_xray_warning, "streamSettings": stream_settings}
    return {"success": False, "msg": t("inbound_port_busy", lang=lang, category="backend")}

@router.post("/panel/api/inbounds/update/{inbound_id}")
async def update_inbound_ui(request: Request, inbound_id: int, payload: InboundUpdate):
    if not check_auth(request):
        return decoy_response()
        
    prev_ib = get_inbound_by_id(inbound_id)
    _sanitize_inbound_payload(payload)
    stream_settings = payload.streamSettings or {}
    
    # Run collision check
    err = validate_inbound_port_collision(payload.port, payload.protocol, stream_settings, exclude_inbound_id=inbound_id)
    if err:
        return {"success": False, "msg": err}

    lang = get_lang(request)

    if payload.protocol == "vless":
        enc_err = validate_vless_encryption_settings(payload.settings, lang=lang)
        if enc_err:
            return {"success": False, "msg": enc_err}
            
    target_core = payload.core or default_core_for_protocol(payload.protocol)
    sem_err = _validate_xray_inbound_or_error(
        payload.protocol, target_core, payload.port, payload.remark,
        payload.settings or {}, stream_settings, payload.sniffing or {}, lang,
    )
    if sem_err:
        return {"success": False, "msg": sem_err}
    success = update_inbound(
        inbound_id=inbound_id,
        remark=payload.remark,
        port=payload.port,
        protocol=payload.protocol,
        core=target_core,
        settings_dict=payload.settings or {},
        stream_settings_dict=stream_settings,
        sniffing_dict=payload.sniffing,
        enable=payload.enable,
        total=payload.total,
        expiry_time=payload.expiryTime
    )
    if success:
        committed_ss = commit_inbound_managed_certs(inbound_id, payload.protocol, payload.port, stream_settings)
        if committed_ss != stream_settings:
            stream_settings = committed_ss
            update_inbound_stream_settings(inbound_id, stream_settings)

        from backend.alerts.audit import log_action, get_actor_username
        actor = get_actor_username(request)
        log_action(actor, "update_inbound", target=f"id:{inbound_id}", details=f"remark:{payload.remark}, port:{payload.port}, protocol:{payload.protocol}, core:{target_core}, enable:{payload.enable}")
        restart_cores = _resolve_restart_cores(payload.protocol, target_core, stream_settings, prev_ib=prev_ib)
        restart_services_background(delay=0.3, core=restart_cores)
        custom_xray_warning = _has_routing_via_xray(payload.protocol, stream_settings) and get_setting("use_custom_xray_config") == "true"
        return {"success": True, "custom_xray_warning": custom_xray_warning, "streamSettings": stream_settings}
    return {"success": False, "msg": t("inbound_not_found_or_port_busy", lang=lang, category="backend")}

@router.post("/api/inbounds/delete/{inbound_id}")
async def delete_inbound_ui(request: Request, inbound_id: int):
    if not check_auth(request):
        return decoy_response()
    lang = get_lang(request)
    if delete_inbound(inbound_id):
        delete_managed_certs_for_inbound(inbound_id)
        from backend.alerts.audit import log_action, get_actor_username
        actor = get_actor_username(request)
        log_action(actor, "delete_inbound", target=f"id:{inbound_id}")
        restart_services_background()
        return {"success": True}
    return {"success": False, "msg": t("inbound_not_found", lang=lang, category="backend")}

@router.post("/panel/api/inbounds/resetClientTraffic/{inbound_id}/{email}")
@router.post("/api/inbounds/resetClientTraffic/{inbound_id}/{email}")
async def reset_client_traffic_api(request: Request, inbound_id: int, email: str):
    if not check_auth(request):
        return decoy_response()
    lang = get_lang(request)
    from backend.database import reset_client_traffic_db
    from backend.sentinel_core_bridge import sync_client_traffic_baseline
    if reset_client_traffic_db(inbound_id, email):
        sync_client_traffic_baseline(email)
        from backend.alerts.audit import log_action, get_actor_username
        actor = get_actor_username(request)
        log_action(actor, "reset_client_traffic", target=email, details=f"inbound_id:{inbound_id}")
        return {"success": True, "msg": t("traffic_reset_success", lang=lang, category="backend", default="Traffic reset successfully")}
    return {"success": False, "msg": t("client_not_found", lang=lang, category="backend")}

@router.post("/panel/api/inbounds/resetAllClientTraffics/{inbound_id}")
@router.post("/api/inbounds/resetAllClientTraffics/{inbound_id}")
async def reset_all_client_traffics_api(request: Request, inbound_id: int):
    if not check_auth(request):
        return decoy_response()
    lang = get_lang(request)
    from backend.database import reset_all_client_traffics_for_inbound_db
    from backend.sentinel_core_bridge import sync_unified_traffic_baseline
    if reset_all_client_traffics_for_inbound_db(inbound_id):
        sync_unified_traffic_baseline()
        from backend.alerts.audit import log_action, get_actor_username
        actor = get_actor_username(request)
        log_action(actor, "reset_all_client_traffics", target=f"inbound_id:{inbound_id}")
        return {"success": True, "msg": t("traffic_reset_success", lang=lang, category="backend", default="Traffic reset successfully")}
    return {"success": False, "msg": t("inbound_not_found", lang=lang, category="backend")}

@router.post("/panel/api/inbounds/resetAllTraffics")
@router.post("/api/inbounds/resetAllTraffics")
async def reset_all_traffics_api(request: Request):
    if not check_auth(request):
        return decoy_response()
    lang = get_lang(request)
    from backend.database import reset_all_traffics_db
    from backend.sentinel_core_bridge import sync_unified_traffic_baseline
    if reset_all_traffics_db():
        sync_unified_traffic_baseline()
        from backend.alerts.audit import log_action, get_actor_username
        actor = get_actor_username(request)
        log_action(actor, "reset_all_traffics", target="global")
        return {"success": True, "msg": t("all_traffics_reset_success", lang=lang, category="backend", default="All traffics reset successfully")}
    return {"success": False, "msg": t("generic_error", lang=lang, category="backend")}

