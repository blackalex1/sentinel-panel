"""Debounced background service restart orchestration driven by Go PlanPanelReconcile."""

import logging
import threading
from typing import Iterable

DEBOUNCE_SECONDS = 0.3

_lock = threading.Lock()
_restart_exec_lock = threading.Lock()
_pending_timer: threading.Timer | None = None
_pending_cores: set[str] = set()


def _do_restart(cores: set[str] | None = None) -> None:
    """Executes in daemon thread. Reconciles active cores once via Go and restarts target services."""
    with _restart_exec_lock:
        restart_all = not cores or "all" in cores

    try:
        from backend.sentinel_core_bridge import plan_panel_reconcile
        plan = plan_panel_reconcile()
    except Exception:
        plan = None

    if restart_all or "xray" in cores:
        try:
            from backend.cores.xray import restart_xray, write_xray_config
            write_xray_config()
            restart_xray(plan=plan)
        except Exception:
            from backend.infra.i18n import get_lang, t
            logging.exception(t("service_restart_error", lang=get_lang(), category="backend", core="Xray"))

    if restart_all or "singbox" in cores or "sing-box" in cores:
        try:
            from backend.cores.singbox import restart_singbox, write_singbox_config
            write_singbox_config(force=True)
            restart_singbox(plan=plan)
        except Exception:
            from backend.infra.i18n import get_lang, t
            logging.exception(t("service_restart_error", lang=get_lang(), category="backend", core="Sing-box"))

    if restart_all or "hysteria" in cores or "hysteria2" in cores:
        try:
            from backend.cores.hysteria import restart_hysteria
            restart_hysteria(plan=plan)
        except Exception:
            from backend.infra.i18n import get_lang, t
            logging.exception(t("service_restart_error", lang=get_lang(), category="backend", core="Hysteria"))


def restart_services_background(delay: float = DEBOUNCE_SECONDS, core: str | Iterable[str] | None = None) -> None:
    """Schedules debounced background core restarts, coalescing rapid updates into one reconcile pass."""
    global _pending_timer, _pending_cores

    if delay is None or delay < 0:
        delay = DEBOUNCE_SECONDS

    with _lock:
        if core is None:
            _pending_cores.add("all")
        elif isinstance(core, str):
            _pending_cores.add(core.lower())
        else:
            added = False
            for c in core:
                if c:
                    _pending_cores.add(str(c).lower())
                    added = True
            if not added:
                _pending_cores.add("all")

        if _pending_timer is not None:
            _pending_timer.cancel()

        def _runner():
            with _lock:
                cores_to_run = set(_pending_cores)
                _pending_cores.clear()
            _do_restart(cores_to_run)

        _pending_timer = threading.Timer(delay, _runner)
        _pending_timer.daemon = True
        _pending_timer.start()
