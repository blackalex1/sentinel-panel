import logging
import time
from typing import Any, Dict, Optional

from backend.config import XRAY_BIN_PATH, XRAY_CONFIG_PATH
from backend.cores.xray.config import write_xray_config
from backend.cores.xray.core import ensure_xray_installed

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

LAST_XRAY_ERROR = ""


def get_last_xray_error() -> str:
    global LAST_XRAY_ERROR
    return LAST_XRAY_ERROR


def set_last_xray_error(err: str) -> None:
    global LAST_XRAY_ERROR
    LAST_XRAY_ERROR = str(err or "")


def start_xray(plan: Optional[Dict[str, Any]] = None) -> bool:
    """Starts Xray process if required by Go PlanPanelReconcile."""
    global LAST_XRAY_ERROR
    LAST_XRAY_ERROR = ""

    from backend.sentinel_core_bridge import (
        configure_supervisor,
        plan_panel_reconcile,
        start_core,
        validate_core_config,
    )

    reconcile = plan if isinstance(plan, dict) else plan_panel_reconcile()
    has_active_xray = bool((reconcile.get("active_cores") or {}).get("xray"))

    if not has_active_xray:
        logging.info("No active Xray inbounds or Hysteria routing via Xray found. Xray core will not be started.")
        stop_xray()
        return True

    stop_xray()
    ensure_xray_installed()
    if not write_xray_config():
        if not LAST_XRAY_ERROR:
            LAST_XRAY_ERROR = "Failed to generate or write Xray configuration"
        return False

    logging.info("Verifying Xray configuration...")
    try:
        valid, out = validate_core_config("xray", str(XRAY_BIN_PATH), str(XRAY_CONFIG_PATH))
        if not valid:
            logging.error(f"Xray config verification failed: {out}")
            LAST_XRAY_ERROR = out
            return False
    except Exception as e:
        logging.error(f"Failed to run Xray config test: {e}")

    logging.info(f"Starting Xray process via sentinel-core: {XRAY_BIN_PATH}")
    try:
        api_addr = str(reconcile.get("xray_api_addr") or "127.0.0.1:10085")
        configure_supervisor(xray_api_addr=api_addr)
        if start_core("xray", str(XRAY_BIN_PATH), str(XRAY_CONFIG_PATH)):
            logging.info("Xray process started successfully via sentinel-core.")
            time.sleep(0.25)
            return True
        logging.error("sentinel-core failed to start Xray process.")
        return False
    except Exception as e:
        logging.error(f"Failed to start Xray process: {e}")
        return False


def stop_xray():
    """Stops Xray process via sentinel-core supervisor."""
    try:
        from backend.sentinel_core_bridge import stop_core
        stop_core("xray")
        logging.info("Xray process stopped via sentinel-core.")
    except Exception as e:
        logging.error(f"Failed to stop Xray process via sentinel-core: {e}")
    time.sleep(0.1)


def restart_xray(plan: Optional[Dict[str, Any]] = None) -> bool:
    """Restarts Xray process using reconciled configuration."""
    stop_xray()
    return start_xray(plan=plan)


def is_xray_running() -> bool:
    """Checks Xray status via sentinel-core supervisor."""
    try:
        from backend.sentinel_core_bridge import get_cores_status
        status = get_cores_status()
        if isinstance(status, dict):
            if "cores" in status and isinstance(status["cores"], list):
                for c in status["cores"]:
                    if c.get("name") == "xray" and c.get("running"):
                        return True
            elif status.get("xray", {}).get("running"):
                return True
    except Exception:
        pass
    return False


def query_traffic_stats():
    """Polls unified traffic deltas via sentinel-core and persists to DB."""
    try:
        from backend.sentinel_core_bridge import query_all_cores_traffic
        query_all_cores_traffic()
    except Exception as e:
        logging.debug(f"Error querying Xray stats via sentinel-core: {e}")


def remove_client_api(inbound_id: int, email: str) -> bool:
    """Drops active client sessions across cores via sentinel-core."""
    try:
        from backend.sentinel_core_bridge import kick_client
        if kick_client(email):
            return True
    except Exception:
        pass
    return True


def get_xray_logs(lines_count: int = 150) -> list:
    """Returns Xray logs from Go sentinel-core in-memory ring buffer."""
    try:
        from backend.sentinel_core_bridge import get_in_memory_core_logs
        mem_lines = get_in_memory_core_logs("xray", lines_count)
        if mem_lines:
            return [line.strip() for line in mem_lines]
    except Exception:
        pass
    from backend.infra.i18n import t, get_lang
    return [t("log_buffer_empty", lang=get_lang(), category="backend")]


def log_xray_errors():
    """Logs last 20 lines of Xray in-memory logs."""
    try:
        logs = get_xray_logs(20)
        logging.error("--- Last 20 lines of Xray log ---")
        for line in logs:
            logging.error(line)
        logging.error("---------------------------------")
    except Exception as e:
        logging.error(f"Failed to output Xray logs: {e}")
