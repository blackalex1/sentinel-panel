import json
import logging
import os
import time
from typing import Any, Dict, Optional

from backend.config import CONFIG_DIR
from backend.cores.hysteria.core import ensure_hysteria_installed, generate_self_signed_cert
from backend.cores.hysteria.paths import BIN_DIR, HYSTERIA_BIN_PATH

LAST_HYSTERIA_ERROR = ""


def get_last_hysteria_error() -> str:
    global LAST_HYSTERIA_ERROR
    return LAST_HYSTERIA_ERROR


def set_last_hysteria_error(err: str) -> None:
    global LAST_HYSTERIA_ERROR
    LAST_HYSTERIA_ERROR = str(err or "")


def get_hysteria_logs(lines_count: int = 150) -> list:
    try:
        from backend.sentinel_core_bridge import get_in_memory_core_logs
        mem_lines = get_in_memory_core_logs("hysteria", lines_count)
        if mem_lines:
            return [line.strip() for line in mem_lines]
    except Exception:
        pass
    from backend.infra.i18n import t, get_lang
    return [t("log_buffer_empty", lang=get_lang(), category="backend")]


def is_hysteria_running() -> bool:
    try:
        from backend.sentinel_core_bridge import get_cores_status
        status = get_cores_status()
        if isinstance(status, dict):
            if "cores" in status and isinstance(status["cores"], list):
                for c in status["cores"]:
                    if c.get("name") in ("hysteria", "hysteria2") and c.get("running"):
                        return True
            elif status.get("hysteria2", {}).get("running") or status.get("hysteria", {}).get("running"):
                return True
    except Exception:
        pass
    return False


def _cleanup_stale_hysteria_files(known_ids: set[int]) -> None:
    if CONFIG_DIR.exists():
        for filename in os.listdir(CONFIG_DIR):
            if filename.startswith("hysteria_"):
                try:
                    ib_id = int(filename.split("_", 1)[1].split(".", 1)[0])
                    if ib_id not in known_ids:
                        os.remove(CONFIG_DIR / filename)
                except Exception:
                    pass
    if BIN_DIR.exists():
        for filename in os.listdir(BIN_DIR):
            if filename.startswith("hysteria_") and filename.endswith(".json"):
                try:
                    ib_id = int(filename.split("_", 1)[1].split(".", 1)[0])
                    if ib_id not in known_ids:
                        os.remove(BIN_DIR / filename)
                except Exception:
                    pass


def start_hysteria(plan: Optional[Dict[str, Any]] = None) -> bool:
    """Starts Hysteria 2 processes according to Go PlanPanelReconcile."""
    global LAST_HYSTERIA_ERROR
    LAST_HYSTERIA_ERROR = ""

    from backend.database import get_setting
    from backend.sentinel_core_bridge import plan_panel_reconcile, register_hysteria_port, start_core

    reconcile = plan if isinstance(plan, dict) else plan_panel_reconcile()
    known_ids = {int(i) for i in (reconcile.get("known_hysteria_ids") or [])}
    _cleanup_stale_hysteria_files(known_ids)

    hy_plans = list(reconcile.get("hysteria_inbounds") or [])
    if not hy_plans:
        logging.info("No active Hysteria 2 inbounds found. Hysteria core will not be started.")
        return True

    ensure_hysteria_installed()
    if any(p.get("needs_self_signed") for p in hy_plans):
        generate_self_signed_cert()

    success = True
    for ib_plan in hy_plans:
        ib_id = int(ib_plan.get("inbound_id", 0))
        active_clients = int(ib_plan.get("active_clients_count", 0))
        if active_clients <= 0:
            logging.info(f"Hysteria 2 inbound {ib_id} has no active clients. Skipping startup.")
            continue

        config_path = BIN_DIR / f"hysteria_{ib_id}.json"
        admin_port = int(ib_plan.get("admin_port") or 0)
        if get_setting(f"use_custom_hysteria_config_{ib_id}") == "true" and config_path.exists():
            try:
                custom_cfg = json.loads(config_path.read_text(encoding="utf-8"))
                ts_listen = str((custom_cfg.get("trafficStats") or {}).get("listen") or "")
                if ":" in ts_listen:
                    admin_port = int(ts_listen.rsplit(":", 1)[-1])
            except Exception as e:
                logging.warning(f"Failed to read custom Hysteria config {config_path}: {e}")
        else:
            cfg_json = str(ib_plan.get("config_json") or "").strip()
            if not cfg_json:
                LAST_HYSTERIA_ERROR = f"Failed to compile Hysteria 2 config for inbound {ib_id}"
                logging.error(LAST_HYSTERIA_ERROR)
                success = False
                continue
            config_path.write_text(cfg_json, encoding="utf-8")

        if admin_port > 0:
            try:
                register_hysteria_port(admin_port)
            except Exception:
                pass

        try:
            if start_core("hysteria2", str(HYSTERIA_BIN_PATH), str(config_path)):
                logging.info(f"Hysteria 2 started successfully via sentinel-core for inbound {ib_id}.")
                time.sleep(0.2)
                if not is_hysteria_running():
                    mem_lines = get_hysteria_logs(25)
                    err_lines = [ln for ln in mem_lines if "FATAL" in ln or "ERROR" in ln or "failed" in ln.lower()]
                    LAST_HYSTERIA_ERROR = err_lines[-1] if err_lines else "Hysteria 2 exited immediately after startup"
                    logging.error(f"Hysteria 2 stopped immediately after start: {LAST_HYSTERIA_ERROR}")
                    success = False
            else:
                mem_lines = get_hysteria_logs(25)
                LAST_HYSTERIA_ERROR = mem_lines[-1] if mem_lines else f"sentinel-core failed to start Hysteria 2 for inbound {ib_id}"
                logging.error(LAST_HYSTERIA_ERROR)
                success = False
        except Exception as e:
            LAST_HYSTERIA_ERROR = str(e)
            logging.error(f"Failed to start Hysteria 2 via sentinel-core: {e}")
            success = False

    return success


def stop_hysteria():
    try:
        from backend.sentinel_core_bridge import stop_core
        stop_core("hysteria2")
        logging.info("Hysteria 2 stopped via sentinel-core.")
    except Exception as e:
        logging.error(f"Error stopping Hysteria 2 via sentinel-core: {e}")
    time.sleep(0.05)


def restart_hysteria(plan: Optional[Dict[str, Any]] = None) -> bool:
    stop_hysteria()
    return start_hysteria(plan=plan)


def query_hysteria_traffic():
    try:
        from backend.sentinel_core_bridge import query_all_cores_traffic
        query_all_cores_traffic()
    except Exception as e:
        logging.debug(f"Hysteria traffic stats poll error: {e}")


def kick_client_hysteria_api(inbound_id: int, email: str) -> bool:
    try:
        from backend.sentinel_core_bridge import kick_client
        if kick_client(email):
            return True
    except Exception:
        pass
    return True
