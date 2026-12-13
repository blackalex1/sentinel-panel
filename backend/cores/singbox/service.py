import logging
import time
from typing import Any, Dict, Optional

from backend.config import SINGBOX_BIN_PATH, SINGBOX_CONFIG_PATH
from backend.cores.singbox.config import write_singbox_config

LAST_SINGBOX_ERROR = ""


def get_last_singbox_error() -> str:
    global LAST_SINGBOX_ERROR
    return LAST_SINGBOX_ERROR


def is_singbox_running() -> bool:
    """Checks sing-box status via sentinel-core supervisor."""
    try:
        from backend.sentinel_core_bridge import get_cores_status
        status = get_cores_status()
        if isinstance(status, dict):
            if "cores" in status and isinstance(status["cores"], list):
                for c in status["cores"]:
                    if c.get("name") in ("singbox", "sing-box") and c.get("running"):
                        return True
            elif status.get("sing-box", {}).get("running") or status.get("singbox", {}).get("running"):
                return True
    except Exception:
        pass
    return False


def _read_clash_api_settings() -> tuple[str, str]:
    from backend.cores.singbox.config import read_singbox_config
    from backend.sentinel_core_bridge import extract_singbox_failover_groups

    try:
        cfg = read_singbox_config()
        res = extract_singbox_failover_groups([], cfg if isinstance(cfg, dict) else None)
        return str(res.get("clashAddr") or "127.0.0.1:9090"), str(res.get("clashSecret") or "")
    except Exception:
        return "127.0.0.1:9090", ""


def collect_priority_failover_groups() -> tuple[str, list[dict]]:
    from backend.cores.singbox.config import get_all_outbounds, read_singbox_config
    from backend.sentinel_core_bridge import extract_singbox_failover_groups

    try:
        cfg = read_singbox_config()
    except Exception:
        cfg = None
    res = extract_singbox_failover_groups(get_all_outbounds() or [], cfg if isinstance(cfg, dict) else None)
    return str(res.get("clashAddr") or "127.0.0.1:9090"), list(res.get("groups") or [])


def sync_singbox_failover_config(ensure_watcher: bool = False, plan: Optional[Dict[str, Any]] = None) -> None:
    """Synchronizes strict-priority failover metadata and Clash API credentials with sentinel-core supervisor."""
    try:
        from backend.sentinel_core_bridge import (
            configure_singbox_failover,
            configure_supervisor,
            ensure_singbox_failover,
        )
        if isinstance(plan, dict) and plan.get("clash_addr"):
            clash_addr = str(plan.get("clash_addr") or "127.0.0.1:9090")
            clash_secret = str(plan.get("clash_secret") or "")
            groups = list(plan.get("failover_groups") or [])
        else:
            clash_addr, clash_secret = _read_clash_api_settings()
            _, groups = collect_priority_failover_groups()
        configure_supervisor(clash_addr=clash_addr, clash_secret=clash_secret)
        configure_singbox_failover(clash_addr, groups)
        if ensure_watcher:
            ensure_singbox_failover(clash_addr)
    except Exception as e:
        logging.debug(f"Failed to sync sing-box failover config: {e}")


def start_singbox(force_generate: bool = False, plan: Optional[Dict[str, Any]] = None) -> bool:
    """Starts sing-box if required by Go PlanPanelReconcile."""
    global LAST_SINGBOX_ERROR
    LAST_SINGBOX_ERROR = ""
    from backend.sentinel_core_bridge import plan_panel_reconcile, start_core, validate_core_config

    reconcile = plan if isinstance(plan, dict) else plan_panel_reconcile()
    has_active_sb = bool((reconcile.get("active_cores") or {}).get("singbox"))

    if is_singbox_running():
        if has_active_sb:
            logging.info("Sing-box is already running.")
            sync_singbox_failover_config(ensure_watcher=True, plan=reconcile)
            return True
        stop_singbox()
        return True

    if not has_active_sb:
        logging.info("No active Sing-box inbounds found. Sing-box core will not be started.")
        stop_singbox()
        return True

    from backend.cores.singbox.core import ensure_singbox_installed
    if not ensure_singbox_installed():
        LAST_SINGBOX_ERROR = "Failed to install or find sing-box binary"
        return False

    if not SINGBOX_CONFIG_PATH.exists() or force_generate:
        write_singbox_config(force=True)

    try:
        valid, out = validate_core_config("sing-box", str(SINGBOX_BIN_PATH), str(SINGBOX_CONFIG_PATH))
        if not valid:
            logging.error(f"Sing-box config verification failed: {out}")
            LAST_SINGBOX_ERROR = out
            return False
    except Exception as e:
        logging.error(f"Failed to run Sing-box config test: {e}")

    logging.info("Starting sing-box process via sentinel-core...")
    try:
        if start_core("sing-box", str(SINGBOX_BIN_PATH), str(SINGBOX_CONFIG_PATH)):
            sync_singbox_failover_config(ensure_watcher=True, plan=reconcile)
            logging.info("Sing-box started successfully via sentinel-core.")
            return True
        logging.error("sentinel-core failed to start sing-box.")
        return False
    except Exception as e:
        logging.error(f"Failed to start sing-box via sentinel-core: {e}")
        return False


def kick_all_singbox_connections():
    try:
        from backend.sentinel_core_bridge import kick_client
        kick_client("")
    except Exception:
        pass


def kick_singbox_user(username: str):
    if not username:
        return
    try:
        from backend.sentinel_core_bridge import kick_client
        kick_client(str(username).strip())
    except Exception:
        pass


def stop_singbox():
    try:
        from backend.sentinel_core_bridge import stop_core
        stop_core("sing-box")
        logging.info("Sing-box stopped via sentinel-core.")
    except Exception as e:
        logging.error(f"Error stopping sing-box via sentinel-core: {e}")


def restart_singbox(force_generate: bool = True, plan: Optional[Dict[str, Any]] = None) -> bool:
    stop_singbox()
    time.sleep(0.3)
    write_singbox_config(force=force_generate)
    return start_singbox(force_generate=force_generate, plan=plan)


def get_singbox_logs(lines_count: int = 100) -> list[str]:
    try:
        from backend.sentinel_core_bridge import get_in_memory_core_logs
        mem_lines = get_in_memory_core_logs("sing-box", lines_count)
        if mem_lines:
            return [line.strip() for line in mem_lines]
    except Exception as e:
        logging.debug(f"Failed to read in-memory sing-box logs: {e}")
    return []


def get_singbox_client_traffic_stats() -> dict:
    try:
        from backend.sentinel_core_bridge import get_unified_traffic
        traffic = get_unified_traffic()
        user_stats = {}
        if traffic and isinstance(traffic, dict):
            for email, stats in traffic.items():
                if isinstance(stats, dict):
                    user_stats[email] = {
                        "up": stats.get("upBytes", 0) or stats.get("up", 0) or stats.get("rx", 0),
                        "down": stats.get("downBytes", 0) or stats.get("down", 0) or stats.get("tx", 0),
                    }
        return user_stats
    except Exception as e:
        logging.debug(f"Failed to query Sing-box traffic stats: {e}")
        return {}


def query_singbox_traffic():
    try:
        from backend.sentinel_core_bridge import query_all_cores_traffic
        query_all_cores_traffic()
    except Exception as e:
        logging.debug("Failed to query Sing-box traffic via sentinel-core: %s", e)
