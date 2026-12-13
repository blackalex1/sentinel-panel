import time
import datetime
import logging
import json
import httpx
from backend.database import get_setting
from backend.alerts.geoip import get_server_ip
from backend.infra.i18n import t, get_lang

active_activity_cards = {}

_last_new_ip_alerts = {}


def _format_duration(seconds: int, lang: str) -> str:
    """Formats session duration concisely in the active locale."""
    secs = max(0, int(seconds))
    if secs < 60:
        return t("duration_sec", lang=lang, category="backend", s=secs)
    if secs < 3600:
        return t("duration_min_sec", lang=lang, category="backend", m=secs // 60, s=secs % 60)
    return t("duration_hr_min", lang=lang, category="backend", h=secs // 3600, m=(secs % 3600) // 60)

def is_new_ip_in_cooldown(username: str, client_ip: str, now: float = None) -> bool:
    if now is None:
        now = time.time()
    cooldown = 3600
    try:
        cooldown = int(get_setting("vpn_new_ip_cooldown_sec", "3600"))
    except Exception:
        pass
    key = (username.lower(), client_ip)
    last_time = _last_new_ip_alerts.get(key, 0)
    return (now - last_time) < cooldown

def mark_new_ip_alert_sent(username: str, client_ip: str, now: float = None):
    if now is None:
        now = time.time()
    _last_new_ip_alerts[(username.lower(), client_ip)] = now

def format_card_msg(host_ip, username, protocol, lines, tx, rx):
    lang = get_lang()
    displayed_lines = lines[-15:]
    timeline = "\n".join(displayed_lines)
    if len(lines) > 15:
        timeline = t("cc_timeline_more", lang=lang, category="backend") + timeline
        
    def format_bytes(b):
        if b < 1024:
            return f"{b} B"
        elif b < 1024 * 1024:
            return f"{b / 1024:.2f} KB"
        elif b < 1024 * 1024 * 1024:
            return f"{b / (1024 * 1024):.2f} MB"
        else:
            return f"{b / (1024 * 1024 * 1024):.2f} GB"
            
    download = format_bytes(tx)
    upload = format_bytes(rx)
    traffic_str = t("cc_traffic_stats", lang=lang, category="backend", download=download, upload=upload)
    
    text = (
        f"{t('cc_card_title', lang=lang, category='backend', protocol=protocol, host_ip=host_ip)}"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{t('cc_user_label', lang=lang, category='backend', username=username)}"
        f"{traffic_str}"
        f"{t('cc_timeline_header', lang=lang, category='backend')}"
        f"{timeline}"
    )
    return text

def is_card_active(card, now_time):
    if not card:
        return False
    has_active = False
    for ip, conns in card.get('connections', {}).items():
        if conns:
            has_active = True
            break
    if has_active:
        return True
    last_act = card.get('last_activity_at', card.get('started_at', now_time))
    return now_time - last_act < 900.0

def check_new_ip_and_get_history(username, current_ip, current_timestamp, logs, allowed_ips=None):
    if allowed_ips:
        if isinstance(allowed_ips, str):
            allowed_list = [x.strip() for x in allowed_ips.split(",") if x.strip()]
        else:
            allowed_list = [str(x).strip() for x in allowed_ips if str(x).strip()]
        if current_ip in allowed_list:
            return False, []
            
    user_logs = []
    for log in logs:
        details_dict = {}
        try:
            if isinstance(log.get("details"), str):
                details_dict = json.loads(log["details"])
            elif isinstance(log.get("details"), dict):
                details_dict = log["details"]
        except Exception:
            pass
            
        log_user = details_dict.get("username") or log.get("username")
        if log_user == username:
            user_logs.append(log)
            
    user_logs.sort(key=lambda x: x["timestamp"], reverse=True)
    
    conns = []
    for log in user_logs:
        if log["timestamp"] >= current_timestamp:
            continue
            
        action = log["action"]
        if action in ("xray_connect", "hysteria_connect", "hysteria2_connect", "singbox_connect"):
            ip = log["target"]
            conn_time = log["timestamp"]
            
            disconnect_time = None
            duration_str = None
            
            for d_log in user_logs:
                d_action = d_log["action"]
                if d_action in ("xray_disconnect", "hysteria_disconnect", "hysteria2_disconnect", "singbox_disconnect") and d_log["target"] == ip:
                    if d_log["timestamp"] >= conn_time:
                        if disconnect_time is None or d_log["timestamp"] < disconnect_time:
                            disconnect_time = d_log["timestamp"]
                            try:
                                d_details = json.loads(d_log["details"]) if isinstance(d_log["details"], str) else d_log["details"]
                                duration_str = d_details.get("duration")
                            except Exception:
                                pass
                                
            if disconnect_time and not duration_str:
                duration_str = _format_duration(int(disconnect_time - conn_time), get_lang())
            elif not duration_str:
                duration_str = t("duration_unknown", lang=get_lang(), category="backend")
                
            conns.append({
                "ip": ip,
                "timestamp": conn_time,
                "duration": duration_str
            })
            if len(conns) >= 5:
                break
                
    if not conns:
        # No prior connection history — this IP is definitely new.
        return True, []
        
    prev_ips = {c["ip"] for c in conns}
    is_new_ip = current_ip not in prev_ips
    return is_new_ip, conns

async def handle_client_event(action: str, client_ip: str, details_str: str):
    if get_setting("telegram_bot_enabled", "true") != "true" or get_setting("telegram_client_events_enabled", "true") != "true":
        return
        
    bot_token = get_setting("telegram_bot_token", "")
    admin_ids_str = get_setting("telegram_admin_ids", "")
    if not bot_token or not admin_ids_str:
        return
    admin_ids = [x.strip() for x in admin_ids_str.split(",") if x.strip()]
    if not admin_ids:
        return

    try:
        details = json.loads(details_str)
    except Exception:
        return

    lang = get_lang()
    username = details.get("username", "Unknown")
    tx = details.get("tx", 0)
    rx = details.get("rx", 0)
    duration_str = details.get("duration", t("duration_unknown", lang=lang, category="backend"))

    now_time = time.time()
    timestamp = datetime.datetime.now().strftime("%H:%M:%S")
    host_ip = await get_server_ip()
    
    protocol = "Xray" if "xray" in action else ("Sing-box" if "sing" in action else "Hysteria")
    key = (username, protocol)
    card = active_activity_cards.get(key)
    
    async def send_to_all(text, reply_markup=None):
        msgs = []
        async with httpx.AsyncClient(timeout=5.0) as client:
            for admin_id in admin_ids:
                try:
                    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
                    payload = {"chat_id": admin_id, "text": text, "parse_mode": "HTML"}
                    if reply_markup:
                        payload["reply_markup"] = reply_markup
                    r = await client.post(url, json=payload)
                    if r.status_code == 200:
                        msg_id = r.json().get("result", {}).get("message_id")
                        if msg_id:
                            msgs.append({"chat_id": admin_id, "message_id": msg_id})
                except Exception as e:
                    logging.error(f"[Telegram Client Alerts] Send error: {e}")
        return msgs

    async def edit_all(msgs, text):
        async with httpx.AsyncClient(timeout=5.0) as client:
            for m in msgs:
                try:
                    url = f"https://api.telegram.org/bot{bot_token}/editMessageText"
                    payload = {"chat_id": m["chat_id"], "message_id": m["message_id"], "text": text, "parse_mode": "HTML"}
                    await client.post(url, json=payload)
                except Exception:
                    pass

    if action in ("xray_connect", "hysteria_connect", "hysteria2_connect", "singbox_connect", "sing-box_connect"):
        # Check for new IP connection
        try:
            from backend.models import AuditLog, ClientStats
            from backend.database import db_session
            with db_session() as session:
                client = session.query(ClientStats).filter_by(email=username).first()
                allowed_ips_str = client.allowed_ips if client else ""
                
                db_logs = session.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(100).all()
                logs_list = [{
                    "timestamp": l.timestamp,
                    "username": l.username,
                    "action": l.action,
                    "target": l.target,
                    "details": l.details
                } for l in db_logs]
            
            is_new_ip, history = check_new_ip_and_get_history(username, client_ip, now_time, logs_list, allowed_ips=allowed_ips_str)
            if is_new_ip and not is_new_ip_in_cooldown(username, client_ip, now_time):
                mark_new_ip_alert_sent(username, client_ip, now_time)
                history_lines = []
                for h in history:
                    time_formatted = datetime.datetime.fromtimestamp(h["timestamp"]).strftime("%d.%m %H:%M")
                    history_lines.append(f"• <code>{h['ip']}</code> ({time_formatted}) — {h['duration']}")
                
                history_text = "\n".join(history_lines) if history_lines else t("cc_no_prior_connections", lang=lang, category="backend")
                
                alert_text = (
                    f"{t('cc_new_ip_title', lang=lang, category='backend', protocol=protocol, host_ip=host_ip)}"
                    f"{t('cc_user_label', lang=lang, category='backend', username=username)}"
                    f"{t('cc_new_ip_address', lang=lang, category='backend', client_ip=client_ip)}"
                    f"{t('cc_time_bold', lang=lang, category='backend', timestamp=timestamp)}"
                    f"{t('cc_prev_connections_header', lang=lang, category='backend')}"
                    f"{history_text}"
                )
                inline_buttons = {
                    "inline_keyboard": [
                        [
                            {"text": t("cc_btn_approve_ip", lang=lang, category="backend", client_ip=client_ip), "callback_data": f"tg_allow_ip:{username}:{client_ip}"},
                            {"text": t("cc_btn_block", lang=lang, category="backend"), "callback_data": f"tg_block_client:{username}"}
                        ]
                    ]
                }
                await send_to_all(alert_text, reply_markup=inline_buttons)
            elif is_new_ip:
                logging.info(f"[Telegram Client Alerts] Suppressed repeated New IP alert for {username} ({client_ip}) - in cooldown")
        except Exception as e:
            logging.error(f"[Telegram Client Alerts] Error checking new IP: {e}")

        event_line = t("cc_event_connect", lang=lang, category="backend", timestamp=timestamp, client_ip=client_ip)
        if card and is_card_active(card, now_time):
            card['lines'].append(event_line)
            card['last_activity_at'] = now_time
            if client_ip not in card['connections']:
                card['connections'][client_ip] = []
            card['connections'][client_ip].append(datetime.datetime.now())
            
            msg_text = format_card_msg(host_ip, username, protocol, card['lines'], tx, rx)
            card['last_edited_traffic'] = tx + rx
            card['last_edited_time'] = now_time
            await edit_all(card['admin_messages'], msg_text)
        else:
            lines = [event_line]
            connections = {client_ip: [datetime.datetime.now()]}
            msg_text = format_card_msg(host_ip, username, protocol, lines, tx, rx)
            
            msgs = await send_to_all(msg_text)
            active_activity_cards[key] = {
                'started_at': now_time,
                'last_activity_at': now_time,
                'last_edited_traffic': tx + rx,
                'last_edited_time': now_time,
                'lines': lines,
                'connections': connections,
                'admin_messages': msgs
            }

    elif action in ("xray_disconnect", "hysteria_disconnect", "hysteria2_disconnect", "singbox_disconnect"):
        if card and is_card_active(card, now_time):
            card['last_activity_at'] = now_time
            
            if "hysteria" in action:
                conn_list = card['connections'].get(client_ip, [])
                if conn_list:
                    conn_time = conn_list.pop(0)
                    duration_str = _format_duration(int((datetime.datetime.now() - conn_time).total_seconds()), lang)
            else:
                conn_list = card['connections'].get(client_ip, [])
                if conn_list:
                    conn_list.pop(0)
                    
            event_line = t("cc_event_disconnect", lang=lang, category="backend", timestamp=timestamp, client_ip=client_ip, duration=duration_str)
            card['lines'].append(event_line)
            
            msg_text = format_card_msg(host_ip, username, protocol, card['lines'], tx, rx)
            card['last_edited_traffic'] = tx + rx
            card['last_edited_time'] = now_time
            await edit_all(card['admin_messages'], msg_text)
        else:
            msg_text = (
                f"{t('cc_client_disconnected_title', lang=lang, category='backend', protocol=protocol, host_ip=host_ip)}"
                f"{t('cc_user_plain', lang=lang, category='backend', username=username)}"
                f"{t('cc_ip_plain', lang=lang, category='backend', client_ip=client_ip)}"
                f"{t('cc_time_plain', lang=lang, category='backend', timestamp=timestamp)}"
            )
            await send_to_all(msg_text)

async def update_panel_active_cards_traffic():
    if get_setting("telegram_bot_enabled", "true") != "true" or get_setting("telegram_client_events_enabled", "true") != "true":
        return
        
    bot_token = get_setting("telegram_bot_token", "")
    if not bot_token:
        return
        
    now_time = time.time()
    
    # Prune old _last_new_ip_alerts entries older than 24h
    for k, last_t in list(_last_new_ip_alerts.items()):
        if now_time - last_t > 86400:
            _last_new_ip_alerts.pop(k, None)

    host_ip = await get_server_ip()
    
    async with httpx.AsyncClient(timeout=5.0) as client:
        for (username, protocol), card in list(active_activity_cards.items()):
            if not is_card_active(card, now_time):
                # Prune inactive cards that have had no activity for over 15 minutes
                if now_time - card.get('last_activity_at', card.get('started_at', 0)) > 900:
                    active_activity_cards.pop((username, protocol), None)
                continue
                
            if not card.get('admin_messages'):
                continue
                
            from backend.alerts.client_alerts import get_user_traffic_from_db
            tx, rx = get_user_traffic_from_db(username)
            total_traffic = tx + rx
            
            last_traffic = card.get('last_edited_traffic', 0)
            last_edit_time = card.get('last_edited_time', 0)
            traffic_diff = total_traffic - last_traffic
            time_diff = now_time - last_edit_time
            
            # Rate limit Telegram edits: edit only if traffic changed by >= 1MB, or if >= 45s passed with any traffic change
            if last_edit_time > 0:
                if traffic_diff < 1024 * 1024 and (time_diff < 45 or traffic_diff <= 0):
                    continue
                
            msg_text = format_card_msg(host_ip, username, protocol, card['lines'], tx, rx)
            
            edited_any = False
            for m in card['admin_messages']:
                try:
                    url = f"https://api.telegram.org/bot{bot_token}/editMessageText"
                    payload = {"chat_id": m["chat_id"], "message_id": m["message_id"], "text": msg_text, "parse_mode": "HTML"}
                    resp = await client.post(url, json=payload)
                    if resp.status_code == 200:
                        edited_any = True
                except Exception:
                    pass
                    
            if edited_any or last_edit_time == 0:
                card['last_edited_traffic'] = total_traffic
                card['last_edited_time'] = now_time
