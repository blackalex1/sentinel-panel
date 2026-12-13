import json
import logging
from typing import Any, Dict, List, Optional

from backend.sentinel_core_bridge.ffi import (
    _ffi_call_str,
    _ffi_call_json,
    run_core_command,
)

logger = logging.getLogger(__name__)


def get_unified_traffic() -> Dict[str, Any]:
    """Returns aggregated cumulative traffic and active clients across all cores via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelGetUnifiedTraffic")
        if isinstance(res, dict) and "error" not in res:
            return res
    except Exception as e:
        logger.debug("FFI get_unified_traffic error: %s", e)

    res = run_core_command(["supervisor", "traffic"])
    if isinstance(res, dict) and "error" not in res:
        return res
    return {}


def get_unified_traffic_deltas() -> Dict[str, Any]:
    """Returns wrap-safe traffic deltas and canonical session IPs computed natively in Go."""
    try:
        res = _ffi_call_json("SentinelGetUnifiedTrafficDeltas")
        if isinstance(res, dict) and res.get("success") is True:
            return res
    except Exception as e:
        logger.debug("FFI get_unified_traffic_deltas error: %s", e)
    return {"success": False, "deltas": [], "sessionIps": {}}


def compute_traffic_deltas(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """Computes wrap-safe incremental deltas in Go for an explicit cumulative traffic snapshot."""
    try:
        res = _ffi_call_json("SentinelComputeTrafficDeltas", json.dumps(snapshot or {}))
        if isinstance(res, dict) and res.get("success") is True:
            return res
    except Exception as e:
        logger.debug("FFI compute_traffic_deltas error: %s", e)
    return {"success": False, "deltas": [], "sessionIps": {}}


def get_active_sessions() -> List[Dict[str, Any]]:
    """Returns active client sessions tracked natively in Go sentinel-core."""
    try:
        res = _ffi_call_json("SentinelGetActiveSessions")
        if isinstance(res, list):
            return res
    except Exception:
        pass
    return []


def get_online_emails_core() -> List[str]:
    """Returns active online client emails tracked natively in Go sentinel-core."""
    try:
        res = _ffi_call_json("SentinelGetOnlineEmails")
        if isinstance(res, list):
            return [str(x) for x in res if x]
    except Exception:
        pass
    return []


def get_recent_session_events(since_ts: int = 0, limit: int = 100) -> List[Dict[str, Any]]:
    """Returns recent connect/disconnect events tracked natively in Go sentinel-core."""
    try:
        res = _ffi_call_json("SentinelGetRecentSessionEvents", since_ts, limit)
        if isinstance(res, list):
            return res
    except Exception:
        pass
    return []


def register_external_connect(core: str, email: str, ip: str) -> None:
    """Registers an external connection (e.g. Hysteria HTTP Auth) in Go core session tracker."""
    try:
        _ffi_call_str("SentinelRegisterExternalConnect", core, email, ip)
    except Exception:
        pass


def register_hysteria_port(port: int) -> bool:
    """Registers a Hysteria 2 admin port with sentinel-core supervisor for telemetry monitoring."""
    if port <= 0:
        return False
    try:
        res = _ffi_call_json("SentinelRegisterHysteriaPort", int(port))
        if isinstance(res, dict) and res.get("success") is True:
            return True
    except Exception as e:
        logger.debug("FFI register_hysteria_port error: %s", e)
    return True


def kick_client(email: str) -> bool:
    """Disconnects/kicks a client session across all cores via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelKickClient", email)
        if isinstance(res, dict) and res.get("success") is True:
            return True
    except Exception as e:
        logger.debug("FFI kick_client error: %s", e)

    res = run_core_command(["supervisor", "kick", "--client", email])
    if isinstance(res, dict) and res.get("success") is True:
        return True
    return False


def reset_unified_traffic_stats(_client_key: str = None):
    """Resets Go-side cumulative traffic delta baselines cleanly."""
    try:
        _ffi_call_json("SentinelResetTrafficBaseline")
    except Exception as e:
        logger.debug("FFI reset_traffic_baseline error: %s", e)


def sync_unified_traffic_baseline():
    """Seeds Go traffic baseline once so subsequent polls report pure deltas."""
    get_unified_traffic_deltas()


def sync_client_traffic_baseline(email: str):
    """Synchronizes a single client's Go baseline without disturbing pending deltas of other clients."""
    key = str(email or "").strip()
    if not key:
        return
    try:
        _ffi_call_json("SentinelSyncClientTrafficBaseline", key)
    except Exception as e:
        logger.debug("FFI sync_client_traffic_baseline error: %s", e)


def _inbound_canonical_core(inbound: Any) -> str:
    raw_core = (getattr(inbound, "core", "") or "").lower()
    raw_proto = (getattr(inbound, "protocol", "") or "").lower()
    if raw_core:
        if "sing" in raw_core:
            return "singbox"
        if "hysteria" in raw_core or raw_core == "hy2":
            return "hysteria"
        return "xray"
    if raw_proto == "hysteria2":
        return "hysteria"
    if raw_proto in ("tuic", "shadowtls", "naive"):
        return "singbox"
    return "xray"


def query_all_cores_traffic(traffic_data_override: Optional[Dict[str, Any]] = None):
    """Applies Go-computed wrap-safe traffic deltas across all cores to ClientStats, Inbound, and Outbound DB rows."""
    from backend.database import db_session, update_outbound_traffic
    from backend.models import ClientStats, Inbound

    try:
        res = (
            compute_traffic_deltas(traffic_data_override)
            if traffic_data_override is not None
            else get_unified_traffic_deltas()
        )
        if not isinstance(res, dict) or not res.get("success"):
            return

        session_ips = res.get("sessionIps") or {}
        if isinstance(session_ips, dict) and session_ips:
            try:
                from backend.infra.runtime import ACTIVE_IP_CACHE
                for em, ip_map in session_ips.items():
                    if em and isinstance(ip_map, dict):
                        ACTIVE_IP_CACHE.setdefault(em, {}).update(ip_map)
            except Exception:
                pass

        deltas = res.get("deltas") or []
        if not deltas:
            return

        with db_session() as session:
            all_inbounds = {ib.id: ib for ib in session.query(Inbound).all()}
            all_clients = session.query(ClientStats).all()

            clients_by_key: Dict[str, List[ClientStats]] = {}
            for c in all_clients:
                keys_to_index = []
                if c.email:
                    keys_to_index.extend([c.email, c.email.lower()])
                    if "@" in c.email or ":" in c.email:
                        prefix = c.email.split(":")[0].split("@")[0].strip()
                        if prefix:
                            keys_to_index.extend([prefix, prefix.lower()])
                if c.client_uuid_or_pwd:
                    keys_to_index.extend([c.client_uuid_or_pwd, c.client_uuid_or_pwd.lower()])

                for k in keys_to_index:
                    if c not in clients_by_key.setdefault(k, []):
                        clients_by_key[k].append(c)

            for item in deltas:
                if not isinstance(item, dict):
                    continue
                up_delta = max(0, int(item.get("upDelta", 0) or 0))
                down_delta = max(0, int(item.get("downDelta", 0) or 0))
                if up_delta <= 0 and down_delta <= 0:
                    continue

                if item.get("kind") == "outbound":
                    ob_tag = str(item.get("outboundTag") or "").strip()
                    if ob_tag:
                        update_outbound_traffic(ob_tag, up_delta, down_delta)
                    continue

                key = str(item.get("key") or item.get("email") or "").strip()
                if not key:
                    continue

                candidates = clients_by_key.get(key) or clients_by_key.get(key.lower()) or []
                if not candidates and ("@" in key or ":" in key):
                    clean_key = key.split(":")[0].split("@")[0].strip()
                    candidates = clients_by_key.get(clean_key) or clients_by_key.get(clean_key.lower()) or []
                if not candidates:
                    continue

                active_core = str(item.get("activeCore") or "").strip().lower()
                target_client = None
                if active_core and len(candidates) > 1:
                    for cand in candidates:
                        cand_ib = all_inbounds.get(cand.inbound_id)
                        if cand_ib and _inbound_canonical_core(cand_ib) == active_core:
                            target_client = cand
                            break
                if not target_client:
                    target_client = candidates[0]

                target_client.up += up_delta
                target_client.down += down_delta
                target_ib = all_inbounds.get(target_client.inbound_id)
                if target_ib:
                    target_ib.up += up_delta
                    target_ib.down += down_delta

    except Exception as e:
        logger.debug("Error in query_all_cores_traffic: %s", e)
