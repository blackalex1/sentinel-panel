import os
import json
import logging
import subprocess
from typing import List, Optional
from pydantic import BaseModel
from fastapi import APIRouter, Request, Form

from backend.auth import check_auth, decoy_response
from backend.infra.i18n import t, get_lang

router = APIRouter()

class WhitelistSyncBody(BaseModel):
    ips: List[str]

class UnbanClientBody(BaseModel):
    email: str
    inbound_id: Optional[int] = None

@router.post("/api/security/whitelist/sync")
async def sync_whitelist(payload: WhitelistSyncBody, request: Request):
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    from backend.database import set_setting
    
    try:
        set_setting("ips_whitelisted_sync", json.dumps(payload.ips))
        return {"success": True, "msg": t("security_whitelist_synced", lang=lang, category="backend")}
    except Exception as e:
        return {"success": False, "msg": t("security_whitelist_sync_failed", lang=lang, category="backend", error=e)}


@router.post("/api/security/unban-ip")
async def unban_ip(request: Request, ip: str = Form(None)):
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    target_ip = ip
    if not target_ip:
        try:
            payload = await request.json()
            target_ip = payload.get("ip")
        except Exception:
            pass
    if not target_ip:
        return {"success": False, "msg": t("security_ip_required", lang=lang, category="backend")}

    from backend.database import get_setting, set_setting
    
    banned_ips = get_setting("banned_login_ips", "")
    banned_list = [i.strip() for i in banned_ips.split(",") if i.strip()]
    if target_ip in banned_list:
        banned_list.remove(target_ip)
        set_setting("banned_login_ips", ",".join(banned_list))
        
        # Также пробуем удалить из iptables
        if os.name != "nt":
            try:
                import ipaddress
                ip_obj = ipaddress.ip_network(target_ip, strict=False)
                fw_tool = "ip6tables" if ip_obj.version == 6 else "iptables"
                subprocess.run([fw_tool, "-D", "INPUT", "-s", str(ip_obj), "-j", "DROP"], capture_output=True)
            except Exception as ex:
                logging.warning(f"Failed to remove IP from firewall: {ex}")
            
        return {"success": True, "msg": t("security_ip_unbanned", lang=lang, category="backend", ip=target_ip)}
    return {"success": False, "msg": t("security_ip_not_in_banned_list", lang=lang, category="backend", ip=target_ip)}


@router.get("/api/security/audit-logs")
async def get_audit_logs(request: Request, limit: int = 10, search: str = ""):
    if not check_auth(request):
        return decoy_response()
        
    try:
        from backend.models import AuditLog
        from backend.database import db_session
        
        with db_session() as session:
            query = session.query(AuditLog)
            if search:
                query = query.filter(
                    (AuditLog.username.ilike(f"%{search}%")) |
                    (AuditLog.action.ilike(f"%{search}%")) |
                    (AuditLog.target.ilike(f"%{search}%")) |
                    (AuditLog.details.ilike(f"%{search}%"))
                )
            logs = query.order_by(AuditLog.id.desc(), AuditLog.timestamp.desc()).limit(limit).all()
            
            result = []
            for log in logs:
                result.append({
                    "id": log.id,
                    "timestamp": log.timestamp,
                    "username": log.username,
                    "action": log.action,
                    "target": log.target,
                    "details": log.details
                })
                
            return {"success": True, "logs": result}
    except Exception as e:
        return {"success": False, "msg": t("security_audit_logs_failed", lang=get_lang(request), category="backend", error=e)}


@router.post("/api/security/audit-logs/clear-connections")
async def clear_connection_logs(request: Request):
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    try:
        from backend.models import AuditLog
        from backend.database import db_session
        
        with db_session() as session:
            session.query(AuditLog).filter(
                AuditLog.action.in_([
                    "xray_connect", "xray_disconnect", 
                    "hysteria_connect", "hysteria_disconnect",
                    "hysteria2_connect", "hysteria2_disconnect",
                    "singbox_connect", "singbox_disconnect",
                    "sing-box_connect", "sing-box_disconnect"
                ])
            ).delete(synchronize_session=False)
            session.commit()
            
        from backend.alerts.audit import log_action
        from backend.alerts.audit import get_actor_username
        log_action(get_actor_username(request), "clear_connection_logs", details="Connection logs cleared via Web UI")
        
        return {"success": True, "msg": t("security_connection_logs_cleared", lang=lang, category="backend")}
    except Exception as e:
        return {"success": False, "msg": t("security_clear_connection_logs_failed", lang=lang, category="backend", error=e)}


class ReportToMasterRequest(BaseModel):
    action: str                         # "investigation_result" | "investigation_failed"
    client_email: str = ""
    tunnel_email: str = ""
    details: str = ""

@router.post("/api/security/report-to-master")
async def report_to_master(request: Request, body: ReportToMasterRequest):
    """
    Контроллер-бот дёргает этот эндпоинт на своей панели после расследования.
    Если панель зарегистрирована как edge-нода (есть node_config.json),
    она подпишет отчёт Ed25519 и перешлёт мастер-панели через POST /api/nodes/report.
    """
    if not check_auth(request):
        return decoy_response()
    
    from backend.infra.node_agent import load_node_config, send_report_to_master
    config = load_node_config()
    if not config:
        return {"success": True, "reported": False, "reason": "Not a slave node"}
    
    success = await send_report_to_master(
        action=body.action,
        client_email=body.client_email,
        tunnel_email=body.tunnel_email,
        details=body.details
    )
    return {"success": True, "reported": success}


@router.get("/api/security/banned-ips")
async def get_banned_ips(request: Request):
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    from backend.database import get_setting, db_session
    from backend.models import AuditLog
    
    banned_ips = get_setting("banned_login_ips", "")
    banned_list = [i.strip() for i in banned_ips.split(",") if i.strip()]
    
    result = []
    with db_session() as session:
        for ip in banned_list:
            log_entry = session.query(AuditLog).filter(
                (AuditLog.target == ip) | (AuditLog.details.like(f"%{ip}%"))
            ).order_by(AuditLog.timestamp.desc()).first()
            
            reason = t("security_reason_2fa_or_settings", lang=lang, category="backend")
            if log_entry:
                if log_entry.action == "login_rate_limited":
                    reason = t("security_reason_bruteforce", lang=lang, category="backend")
                elif "block" in log_entry.action or "ban" in log_entry.action:
                    reason = t("security_reason_block_action", lang=lang, category="backend", action=log_entry.action)
                else:
                    reason = t("security_reason_activity", lang=lang, category="backend", details=log_entry.details[:40])
            
            result.append({
                "ip": ip,
                "reason": reason
            })
            
    return {"success": True, "banned_ips": result}


@router.get("/api/security/banned-clients")
async def get_banned_clients(request: Request):
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    from backend.database import db_session
    from backend.models import ClientStats, Inbound
    
    result = []
    with db_session() as session:
        clients = session.query(ClientStats, Inbound).join(
            Inbound, ClientStats.inbound_id == Inbound.id
        ).filter(
            (ClientStats.enable == 0) | (ClientStats.block_reason != "")
        ).all()
        
        for cs, ib in clients:
            reason = cs.block_reason or t("security_reason_client_disabled", lang=lang, category="backend")
            result.append({
                "email": cs.email,
                "inbound_id": cs.inbound_id,
                "inbound_remark": ib.remark,
                "protocol": ib.protocol,
                "reason": reason,
                "enable": cs.enable
            })
            
    return {"success": True, "banned_clients": result}


@router.post("/api/security/unban-client")
async def unban_client(body: UnbanClientBody, request: Request):
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    from backend.database import db_session
    from backend.models import ClientStats, Inbound
    from backend.alerts.audit import log_action, get_actor_username
    from backend.infra.service_restart import restart_services_background
    
    with db_session() as session:
        query = session.query(ClientStats).filter(ClientStats.email == body.email)
        if body.inbound_id:
            query = query.filter(ClientStats.inbound_id == body.inbound_id)
        clients = query.all()
        
        if not clients:
            return {"success": False, "msg": t("security_client_not_found", lang=lang, category="backend", email=body.email)}
            
        for cs in clients:
            cs.enable = 1
            cs.block_reason = ""
            inbound = session.query(Inbound).filter_by(id=cs.inbound_id).first()
            if inbound:
                try:
                    ib_settings = json.loads(inbound.settings or "{}")
                    ib_clients = ib_settings.get("clients", [])
                    for sc in ib_clients:
                        if sc.get("email") == body.email or sc.get("id") == body.email or sc.get("password") == body.email or sc.get("name") == body.email:
                            sc["enable"] = True
                            break
                    inbound.settings = json.dumps(ib_settings)
                except Exception as e:
                    logging.error(f"Error updating inbound settings JSON: {e}")
        session.commit()
        
    log_action(get_actor_username(request), "unban_client", target=body.email, details=f"Unbanned via API (inbound_id={body.inbound_id})")
    
    # Reset active IP cache in scheduler so the client isn't immediately re-blocked by IP limit
    try:
        from backend.scheduler_jobs.limits import ACTIVE_IP_CACHE
        if body.email in ACTIVE_IP_CACHE:
            ACTIVE_IP_CACHE[body.email] = {}
        for cs in clients:
            if cs.email in ACTIVE_IP_CACHE:
                ACTIVE_IP_CACHE[cs.email] = {}
            if cs.client_uuid_or_pwd in ACTIVE_IP_CACHE:
                ACTIVE_IP_CACHE[cs.client_uuid_or_pwd] = {}
    except Exception as e:
        logging.error(f"Failed to reset active IP cache during unban: {e}")

    restart_services_background(delay=0.5)
        
    return {"success": True, "msg": t("security_client_unbanned_success", lang=lang, category="backend", email=body.email)}

