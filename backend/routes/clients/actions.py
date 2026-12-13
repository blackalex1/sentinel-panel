import asyncio
import json
import time
import subprocess
import logging
from fastapi import APIRouter, Request
from backend.config import XRAY_BIN_PATH
from backend.infra.i18n import t, get_lang
import backend.routes.clients

router = APIRouter()

# Временный кэш трафика для вычисления онлайна
_last_traffic_check_time = 0.0
_last_full_traffic_check_time = 0.0
_online_emails = []
_traffic_online_emails = set()


def _collect_fast_session_emails(now_ts: float) -> list:
    emails = []
    cutoff_ts = now_ts - 180  # 3 minutes window
    try:
        from backend.sentinel_core_bridge import get_online_emails_core, get_active_sessions
        core_emails = get_online_emails_core()
        if core_emails:
            emails.extend(core_emails)

        core_sessions = get_active_sessions()
        if core_sessions and isinstance(core_sessions, list):
            from backend.scheduler_jobs.limits import ACTIVE_IP_CACHE
            for s in core_sessions:
                s_email = s.get("email")
                s_ip = s.get("ip")
                if s_email:
                    emails.append(s_email)
                    if s_ip:
                        ACTIVE_IP_CACHE.setdefault(s_email, {})[s_ip] = s.get("last_seen_at", now_ts)
    except Exception as e:
        logging.debug(f"Querying native sessions from sentinel-core: {e}")

    try:
        from backend.scheduler_jobs.limits import ACTIVE_IP_CACHE
        if ACTIVE_IP_CACHE:
            for email, ip_map in list(ACTIVE_IP_CACHE.items()):
                if isinstance(ip_map, dict):
                    if any(ts >= cutoff_ts for ts in ip_map.values()):
                        emails.append(email)
                elif ip_map:
                    emails.append(email)
    except Exception:
        pass
    return emails


def update_online_emails(include_unified_traffic: bool = True):
    """Updates cached online client emails from sentinel-core session tracker and optional traffic snapshot."""
    global _last_traffic_check_time, _last_full_traffic_check_time, _online_emails, _traffic_online_emails

    now_ts = time.time()
    emails = _collect_fast_session_emails(now_ts)

    if include_unified_traffic:
        fresh_traffic_emails = set()
        try:
            from backend.sentinel_core_bridge import get_unified_traffic
            traffic_data = get_unified_traffic()
            if traffic_data and isinstance(traffic_data, dict):
                for email, stats in traffic_data.items():
                    if isinstance(stats, dict) and (stats.get("online") or stats.get("connections", 0) > 0):
                        fresh_traffic_emails.add(email)
                        emails.append(email)
        except Exception as e:
            logging.debug(f"Querying unified traffic from sentinel-core: {e}")
        _traffic_online_emails = fresh_traffic_emails
        _last_full_traffic_check_time = now_ts
    elif _traffic_online_emails and (now_ts - _last_full_traffic_check_time < 15):
        # Preserve recently seen traffic-based active clients during non-blocking fast checks
        emails.extend(_traffic_online_emails)

    # Map collected tokens/UUIDs/emails to actual enabled ClientStats.email
    try:
        from backend.database import db_session
        from backend.models import ClientStats
        with db_session() as session:
            clients_all = session.query(ClientStats.email, ClientStats.client_uuid_or_pwd).filter_by(enable=1).all()
            enabled_emails = {c[0] for c in clients_all if c[0]}
            uuid_to_email = {c[1]: c[0] for c in clients_all if c[1] and c[0]}
            clients_pairs = [(c[0], c[1] or "") for c in clients_all if c[0]]

        matched_emails = set()
        for em in emails:
            clean_em = str(em).strip("[]():,\"'")
            if clean_em in enabled_emails:
                matched_emails.add(clean_em)
            elif clean_em in uuid_to_email:
                matched_emails.add(uuid_to_email[clean_em])
            else:
                clean_lower = clean_em.lower()
                for c_email, c_uuid in clients_pairs:
                    c_email_lower = c_email.lower()
                    c_uuid_lower = c_uuid.lower()
                    if c_email_lower == clean_lower or (c_uuid_lower and c_uuid_lower == clean_lower):
                        matched_emails.add(c_email)
                        break
                    elif c_email_lower.startswith(f"{clean_lower}@") or clean_lower.startswith(f"{c_email_lower}@"):
                        matched_emails.add(c_email)
                        break
        _online_emails = list(matched_emails)
    except Exception as e:
        logging.error(f"Error filtering online emails by enabled status: {e}")
        _online_emails = list(set(emails))
    _last_traffic_check_time = time.time()
    return _online_emails


@router.post("/panel/api/clients/onlines")
async def online_clients_api(request: Request):
    if not backend.routes.clients.check_auth(request):
        return backend.routes.clients.decoy_response()

    # Fast non-blocking refresh (~10ms); unified traffic snapshot is refreshed every 5s by poll_xray_stats_loop
    if time.time() - _last_traffic_check_time > 2:
        await asyncio.to_thread(update_online_emails, False)

    return {"success": True, "obj": _online_emails, "onlines": _online_emails}

@router.get("/api/clients/{email}/traffic")
async def get_client_daily_traffic_api(request: Request, email: str):
    if not backend.routes.clients.check_auth(request):
        return backend.routes.clients.decoy_response()
    
    from backend.database import db_session
    from backend.models import ClientTrafficDaily
    import datetime
    
    with db_session() as session:
        # Get traffic records from the last 30 days, sorted by date ascending
        thirty_days_ago = (datetime.date.today() - datetime.timedelta(days=30)).strftime("%Y-%m-%d")
        records = session.query(ClientTrafficDaily).filter(
            ClientTrafficDaily.email == email,
            ClientTrafficDaily.date >= thirty_days_ago
        ).order_by(ClientTrafficDaily.date.asc()).all()
        
        result = [{
            "date": rec.date,
            "up": rec.up,
            "down": rec.down
        } for rec in records]
        
        return {"success": True, "obj": result}

@router.post("/api/clients/{email}/resetTraffic")
@router.post("/panel/api/clients/{email}/resetTraffic")
async def reset_client_traffic_global_api(request: Request, email: str):
    if not backend.routes.clients.check_auth(request):
        return backend.routes.clients.decoy_response()
    
    lang = get_lang(request)
    from backend.database import reset_client_traffic_globally_db
    from backend.sentinel_core_bridge import sync_client_traffic_baseline
    if reset_client_traffic_globally_db(email):
        sync_client_traffic_baseline(email)
        from backend.alerts.audit import log_action, get_actor_username
        actor = get_actor_username(request)
        log_action(actor, "reset_client_traffic", target=email, details="global_email_reset")
        return {"success": True, "msg": t("client_traffic_reset_success", lang=lang, category="backend")}
    return {"success": False, "msg": t("client_not_found", lang=lang, category="backend")}

@router.post("/api/clients/sanitizeTraffic")
@router.post("/panel/api/clients/sanitizeTraffic")
async def sanitize_client_traffic_api(request: Request):
    if not backend.routes.clients.check_auth(request):
        return backend.routes.clients.decoy_response()

    from backend.database import sanitize_anomalous_traffic_db
    from backend.sentinel_core_bridge import sync_unified_traffic_baseline
    repaired = sanitize_anomalous_traffic_db(on_repaired=sync_unified_traffic_baseline)
    from backend.alerts.audit import log_action, get_actor_username
    actor = get_actor_username(request)
    log_action(actor, "sanitize_traffic", details=f"repaired_{repaired}_clients")
    return {
        "success": True,
        "repaired": repaired,
        "msg": t("client_traffic_repaired_count", lang=get_lang(request), category="backend", count=repaired),
    }


