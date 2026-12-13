import asyncio
import logging
import httpx
from backend.database import get_setting
from backend.alerts.geoip import get_geoip_info
from backend.infra.i18n import t, get_lang

async def async_send_telegram_alert(username: str, action: str, target: str, details: str):
    """Formats and sends a Telegram alert to admins."""
    if get_setting("telegram_bot_enabled", "true") != "true":
        return
    bot_token = get_setting("telegram_bot_token", "")
    admin_ids_str = get_setting("telegram_admin_ids", "")
    if not bot_token or not admin_ids_str:
        return
        
    admin_ids = [x.strip() for x in admin_ids_str.split(",") if x.strip()]
    if not admin_ids:
        return

    lang = get_lang()
    text = ""
    reply_markup = None
    if action in ("login_success", "login_telegram_success"):
        geoip = await get_geoip_info(target)
        emoji = "🟢" if action == "login_success" else "🔵"
        auth_type = (
            t("tg_auth_method_password", lang=lang, category="backend")
            if action == "login_success"
            else t("tg_auth_method_webapp", lang=lang, category="backend")
        )
        text = (
            f"{t('tg_login_success_title', lang=lang, category='backend', emoji=emoji)}\n\n"
            f"{t('tg_label_user', lang=lang, category='backend', username=username)}\n"
            f"{t('tg_label_ip', lang=lang, category='backend', target=target)}\n"
            f"{t('tg_label_geo', lang=lang, category='backend', geoip=geoip)}\n"
            f"{t('tg_label_method', lang=lang, category='backend', auth_type=auth_type)}"
        )
        reply_markup = {
            "inline_keyboard": [
                [
                    {"text": t("tg_btn_terminate_session", lang=lang, category="backend"), "callback_data": f"panel_term_sess:{username}:{target}"},
                    {"text": t("tg_btn_reset_password", lang=lang, category="backend"), "callback_data": f"panel_reset_pwd:{username}"}
                ]
            ]
        }
    elif action == "login_rate_limited":
        text = (
            f"{t('tg_bruteforce_title', lang=lang, category='backend')}\n\n"
            f"{t('tg_bruteforce_body', lang=lang, category='backend', target=target)}\n"
            f"{t('tg_label_details', lang=lang, category='backend', details=details)}"
        )
        
    if not text:
        return
        
    async with httpx.AsyncClient(timeout=5.0) as client:
        for admin_id in admin_ids:
            try:
                url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
                payload = {
                    "chat_id": admin_id,
                    "text": text,
                    "parse_mode": "HTML"
                }
                if reply_markup:
                    payload["reply_markup"] = reply_markup
                await client.post(url, json=payload)
            except Exception as e:
                logging.error(t("tg_alert_send_error", lang=lang, category="backend", admin_id=admin_id, error=e))

def trigger_telegram_alert(username: str, action: str, target: str = None, details: str = None):
    """Starts the Telegram alert sending process in a background task."""
    client_actions = (
        "xray_connect", "xray_disconnect",
        "hysteria_connect", "hysteria_disconnect",
        "hysteria2_connect", "hysteria2_disconnect",
        "singbox_connect", "singbox_disconnect"
    )
    if action not in ("login_success", "login_telegram_success", "login_rate_limited") and action not in client_actions:
        return
    try:
        loop = asyncio.get_running_loop()
        if action in client_actions:
            from backend.alerts.client_connections import handle_client_event
            loop.create_task(handle_client_event(action, target, details))
        else:
            loop.create_task(async_send_telegram_alert(username, action, target, details))
    except RuntimeError:
        pass

async def _send_alert_to_all_admins(text: str):
    """Sends a generic HTML message to all administrators."""
    if get_setting("telegram_bot_enabled", "true") != "true":
        return
    bot_token = get_setting("telegram_bot_token", "")
    admin_ids_str = get_setting("telegram_admin_ids", "")
    if not bot_token or not admin_ids_str:
        return
        
    admin_ids = [x.strip() for x in admin_ids_str.split(",") if x.strip()]
    if not admin_ids:
        return

    async with httpx.AsyncClient(timeout=5.0) as client:
        for admin_id in admin_ids:
            try:
                url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
                payload = {
                    "chat_id": admin_id,
                    "text": text,
                    "parse_mode": "HTML"
                }
                await client.post(url, json=payload)
            except Exception as e:
                logging.error(t("tg_alert_send_error", lang=get_lang(), category="backend", admin_id=admin_id, error=e))

def trigger_investigation_result_alert(culprit: str, tunnel: str, node_id: str, details: str):
    """Telegram alert: edge node completed investigation."""
    lang = get_lang()
    text = (
        f"{t('tg_ips_resolved_title', lang=lang, category='backend')}\n\n"
        f"{t('tg_ips_node', lang=lang, category='backend', node_id=node_id)}\n"
        f"{t('tg_ips_culprit_blocked', lang=lang, category='backend', culprit=culprit)}\n"
        f"{t('tg_ips_tunnel_unblocked', lang=lang, category='backend', tunnel=tunnel)}\n"
        f"{t('tg_ips_details', lang=lang, category='backend', details=details)}"
    )
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_send_alert_to_all_admins(text))
    except RuntimeError:
        pass

def trigger_investigation_failed_alert(tunnel: str, node_id: str, details: str):
    """Telegram alert: edge node investigation failed."""
    lang = get_lang()
    text = (
        f"{t('tg_ips_failed_title', lang=lang, category='backend')}\n\n"
        f"{t('tg_ips_node', lang=lang, category='backend', node_id=node_id)}\n"
        f"{t('tg_ips_tunnel_banned', lang=lang, category='backend', tunnel=tunnel)}\n"
        f"{t('tg_ips_details', lang=lang, category='backend', details=details)}\n\n"
        f"{t('tg_ips_manual_unban_hint', lang=lang, category='backend')}"
    )
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_send_alert_to_all_admins(text))
    except RuntimeError:
        pass

REJECTED_ALERT_CACHE = {}

async def async_send_ip_rejected_alert(email: str, client_ip: str, allowed_ips: str):
    """Sends a Telegram alert with 'Approve IP' button when an unallowed IP tries to connect."""
    if get_setting("telegram_bot_enabled", "true") != "true":
        return
    bot_token = get_setting("telegram_bot_token", "")
    admin_ids_str = get_setting("telegram_admin_ids", "")
    if not bot_token or not admin_ids_str:
        return

    admin_ids = [x.strip() for x in admin_ids_str.split(",") if x.strip()]
    if not admin_ids:
        return

    import time
    cache_key = f"{email}:{client_ip}"
    now_ts = time.time()
    if cache_key in REJECTED_ALERT_CACHE and (now_ts - REJECTED_ALERT_CACHE[cache_key]) < 60:
        return
    REJECTED_ALERT_CACHE[cache_key] = now_ts

    lang = get_lang()
    geoip = await get_geoip_info(client_ip)
    whitelist_val = allowed_ips or t("tg_whitelist_not_set", lang=lang, category="backend")
    text = (
        f"{t('tg_hysteria_ip_rejected_title', lang=lang, category='backend')}\n\n"
        f"{t('tg_hysteria_client_label', lang=lang, category='backend', email=email)}\n"
        f"{t('tg_hysteria_rejected_ip', lang=lang, category='backend', client_ip=client_ip)}\n"
        f"{t('tg_label_geo', lang=lang, category='backend', geoip=geoip)}\n"
        f"{t('tg_hysteria_whitelist', lang=lang, category='backend', whitelist=whitelist_val)}\n\n"
        f"{t('tg_approve_ip_prompt', lang=lang, category='backend', email=email)}"
    )
    reply_markup = {
        "inline_keyboard": [
            [
                {"text": t("tg_btn_allow_ip", lang=lang, category="backend", client_ip=client_ip), "callback_data": f"tg_allow_ip:{email}:{client_ip}"}
            ]
        ]
    }

    async with httpx.AsyncClient(timeout=5.0) as client:
        for admin_id in admin_ids:
            try:
                url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
                payload = {
                    "chat_id": admin_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "reply_markup": reply_markup
                }
                await client.post(url, json=payload)
            except Exception as e:
                logging.error(f"[Telegram Alert] Failed to send IP rejected alert for {email}: {e}")

def trigger_ip_rejected_alert(email: str, client_ip: str, allowed_ips: str):
    """Starts the IP rejected Telegram alert task in background."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(async_send_ip_rejected_alert(email, client_ip, allowed_ips))
    except RuntimeError:
        pass

