import json
import time
import logging

from backend.database import db_session, sync_postgres_sequences
from backend.models import User, Inbound, ClientStats, SystemSetting, Outbound, RoutingRule

def create_backup_dump() -> str:
    """Exports the entire database into a portable JSON string (with optional encryption)."""
    try:
        with db_session() as session:
            users = session.query(User).all()
            inbounds = session.query(Inbound).all()
            clients = session.query(ClientStats).all()
            settings = session.query(SystemSetting).all()
            outbounds = session.query(Outbound).all()
            routing_rules = session.query(RoutingRule).all()
            
            dump = {
                "version": "1.1",
                "timestamp": int(time.time()),
                "users": [
                    {
                        "username": u.username, 
                        "password": u.password,
                        "totp_secret": u.totp_secret,
                        "totp_enabled": u.totp_enabled
                    } for u in users
                ],
                "system_settings": [
                    {"key": s.key, "value": s.value} for s in settings
                ],
                "inbounds": [
                    {
                        "id": ib.id,
                        "remark": ib.remark,
                        "port": ib.port,
                        "protocol": ib.protocol,
                        "core": ib.core or ("hysteria" if ib.protocol == "hysteria2" else "xray"),
                        "settings": ib.settings,
                        "stream_settings": ib.stream_settings,
                        "sniffing": ib.sniffing,
                        "enable": ib.enable,
                        "up": ib.up,
                        "down": ib.down,
                        "total": ib.total,
                        "expiry_time": ib.expiry_time
                    } for ib in inbounds
                ],
                "client_stats": [
                    {
                        "inbound_id": c.inbound_id,
                        "email": c.email,
                        "client_uuid_or_pwd": c.client_uuid_or_pwd,
                        "up": c.up,
                        "down": c.down,
                        "total": c.total,
                        "expiry_time": c.expiry_time,
                        "enable": c.enable,
                        "limit_ip": c.limit_ip,
                        "allowed_ips": c.allowed_ips or "",
                        "block_reason": c.block_reason or "",
                        "last_seen_up": c.last_seen_up,
                        "last_seen_down": c.last_seen_down
                    } for c in clients
                ],
                "outbounds": [
                    {
                        "id": ob.id,
                        "remark": ob.remark,
                        "protocol": ob.protocol,
                        "tag": ob.tag,
                        "settings": ob.settings,
                        "stream_settings": ob.stream_settings,
                        "enable": ob.enable,
                        "is_system": ob.is_system,
                        "up": ob.up,
                        "down": ob.down
                    } for ob in outbounds
                ],
                "routing_rules": [
                    {
                        "id": rr.id,
                        "remark": rr.remark,
                        "outbound_tag": rr.outbound_tag,
                        "inbound_tags": rr.inbound_tags,
                        "users": rr.users,
                        "domains": rr.domains,
                        "ips": rr.ips,
                        "ports": rr.ports,
                        "protocols": rr.protocols,
                        "enable": rr.enable,
                        "sort_order": rr.sort_order
                    } for rr in routing_rules
                ]
            }
            
            json_str = json.dumps(dump, ensure_ascii=False, indent=2)
            
            # Check if encryption is enabled in system settings
            from backend.database import get_setting
            encrypt_enabled = get_setting("backup_encrypt", "false") == "true"
            backup_password = get_setting("backup_password", "")
            
            if encrypt_enabled and backup_password:
                try:
                    from .crypter import encrypt_data
                    return encrypt_data(json_str, backup_password)
                except Exception as e:
                    logging.error(f"[Backup] Failed to encrypt backup: {e}")
                    raise RuntimeError(f"Backup encryption failed: {e}") from e
                    
            return json_str
    except Exception as e:
        logging.error(f"[Backup] Failed to create database dump: {e}")
        raise e

def restore_backup_dump(dump_str: str, lang: str = None, *, preset_provider=None, on_restored=None) -> tuple[bool, str]:
    """Restores the entire database from a JSON string (clear-slate import)."""
    from backend.database import get_setting
    from backend.infra.i18n import t
    
    if not lang:
        lang = get_setting("language", "ru")
        
    try:
        data = json.loads(dump_str)
        version = data.get("version", "1.0")
        if version not in ("1.0", "1.1"):
            return False, t("backup_unsupported_version", lang)
            
        with db_session() as session:
            # 1. Clear old tables in order of foreign key constraints dependencies (cascade deletion)
            session.query(ClientStats).delete()
            session.query(Inbound).delete()
            session.query(User).delete()
            session.query(SystemSetting).delete()
            session.query(RoutingRule).delete()
            session.query(Outbound).delete()
            
            # 2. Restore users
            for u in data.get("users", []):
                session.add(User(
                    username=u["username"], 
                    password=u["password"],
                    totp_secret=u.get("totp_secret"),
                    totp_enabled=u.get("totp_enabled", 0)
                ))
                
            # 3. Restore system settings
            for s in data.get("system_settings", []):
                session.add(SystemSetting(key=s["key"], value=s["value"]))
                
            # 4. Restore inbounds
            for ib in data.get("inbounds", []):
                ib_proto = ib.get("protocol", "")
                ib_core = ib.get("core") or ("hysteria" if ib_proto == "hysteria2" else "xray")
                session.add(Inbound(
                    id=ib["id"],
                    remark=ib["remark"],
                    port=ib["port"],
                    protocol=ib_proto,
                    core=ib_core,
                    settings=ib["settings"],
                    stream_settings=ib["stream_settings"],
                    sniffing=ib["sniffing"],
                    enable=ib["enable"],
                    up=ib.get("up", 0),
                    down=ib.get("down", 0),
                    total=ib.get("total", 0),
                    expiry_time=ib.get("expiry_time", 0)
                ))
            
            # 5. Restore outbounds
            outbounds_list = data.get("outbounds")
            if outbounds_list is not None:
                for ob in outbounds_list:
                    session.add(Outbound(
                        id=ob["id"],
                        remark=ob["remark"],
                        protocol=ob["protocol"],
                        tag=ob["tag"],
                        settings=ob.get("settings"),
                        stream_settings=ob.get("stream_settings"),
                        enable=ob.get("enable", 1),
                        is_system=ob.get("is_system", 0),
                        up=ob.get("up", 0),
                        down=ob.get("down", 0)
                    ))
            else:
                # Default seeds for older backups without outbounds
                session.add(Outbound(remark="Direct Connection", protocol="freedom", tag="direct", settings="{}", enable=1, is_system=1))
                session.add(Outbound(remark="Block Connection", protocol="blackhole", tag="blocked", settings="{}", enable=1, is_system=1))
            
            # Flush to make IDs available for foreign keys and rules
            session.flush()
            
            # 6. Restore routing rules
            rules_list = data.get("routing_rules")
            if rules_list is not None:
                for rr in rules_list:
                    session.add(RoutingRule(
                        id=rr["id"],
                        remark=rr.get("remark"),
                        outbound_tag=rr["outbound_tag"],
                        inbound_tags=rr.get("inbound_tags"),
                        users=rr.get("users"),
                        domains=rr.get("domains"),
                        ips=rr.get("ips"),
                        ports=rr.get("ports", "[]"),
                        protocols=rr.get("protocols"),
                        enable=rr.get("enable", 1),
                        sort_order=rr.get("sort_order", 0)
                    ))
            else:
                # Default seeds for older backups without injected preset metadata
                bt = (preset_provider("bittorrent") if preset_provider else None) or {}
                ads = (preset_provider("ads") if preset_provider else None) or {}
                session.add(RoutingRule(remark="API Traffic", outbound_tag="api", inbound_tags='["api"]', enable=1, sort_order=1))
                session.add(RoutingRule(
                    remark=bt.get("name", "Block BitTorrent"),
                    outbound_tag="blocked",
                    protocols=json.dumps(bt.get("protocols", ["bittorrent"])),
                    domains=json.dumps(bt.get("domains", [])),
                    ips=json.dumps(bt.get("ips", [])),
                    inbound_tags="[]",
                    users="[]",
                    enable=0,
                    sort_order=2
                ))
                session.add(RoutingRule(
                    remark=ads.get("name", "Block Ads"),
                    outbound_tag="blocked",
                    protocols=json.dumps(ads.get("protocols", [])),
                    domains=json.dumps(ads.get("domains", ["geosite:category-ads-all"])),
                    ips=json.dumps(ads.get("ips", [])),
                    inbound_tags="[]",
                    users="[]",
                    enable=0,
                    sort_order=3
                ))
            
            # 7. Restore client stats
            for c in data.get("client_stats", []):
                session.add(ClientStats(
                    inbound_id=c["inbound_id"],
                    email=c["email"],
                    client_uuid_or_pwd=c["client_uuid_or_pwd"],
                    up=c.get("up", 0),
                    down=c.get("down", 0),
                    total=c.get("total", 0),
                    expiry_time=c.get("expiry_time", 0),
                    enable=c.get("enable", 1),
                    limit_ip=c.get("limit_ip", 0),
                    allowed_ips=c.get("allowed_ips", ""),
                    block_reason=c.get("block_reason", ""),
                    last_seen_up=c.get("last_seen_up", 0),
                    last_seen_down=c.get("last_seen_down", 0)
                ))

            session.flush()
            sync_postgres_sequences(session, only_advance=False)
                
        if on_restored is not None:
            on_restored()

        logging.info("[Backup] Database successfully restored from dump.")
        return True, t("backup_restore_success", lang)
    except Exception as e:
        logging.error(f"[Backup] Failed to restore database dump: {e}")
        return False, t("backup_restore_error", lang, error=str(e))
