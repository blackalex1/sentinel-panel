"""Panel release checking, update trigger, channel preference, and process restart routes."""

import asyncio
import logging
import os
import shutil
import subprocess
from typing import Optional

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from backend.auth import check_auth, decoy_response
from backend.infra.i18n import get_lang, t
from backend.routes.system.settings_routes.update.helpers import (
    check_panel_release,
    get_update_channel,
    invalidate_update_caches,
    pkg_fn,
    query_host_agent,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/system/settings/update/channel")
async def get_update_channel_api(request: Request):
    """Return active update channel ('stable' or 'beta')."""
    if not pkg_fn("check_auth", check_auth)(request):
        return pkg_fn("decoy_response", decoy_response)()
    return JSONResponse(content={"success": True, "channel": get_update_channel()})


@router.post("/api/system/settings/update/channel")
async def set_update_channel_api(request: Request):
    """Persist release update channel and clear release caches."""
    if not pkg_fn("check_auth", check_auth)(request):
        return pkg_fn("decoy_response", decoy_response)()

    try:
        payload = await request.json()
    except Exception:
        payload = {}

    raw = str(payload.get("channel", "")).strip().lower()
    if raw in ("stable", "release"):
        new_channel = "stable"
    elif raw in ("beta", "prerelease", "pre-release", "pre"):
        new_channel = "beta"
    else:
        return JSONResponse(
            status_code=400,
            content={"success": False, "msg": t("update_invalid_channel", lang=get_lang(request), category="backend")},
        )

    try:
        from backend.database.crud.settings import set_setting
        set_setting("update_channel", new_channel)
    except Exception as e:
        logger.error(f"Failed to persist update_channel setting: {e}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "msg": t("update_save_channel_error", lang=get_lang(request), category="backend", error=e)},
        )

    invalidate = pkg_fn("_invalidate_update_caches", invalidate_update_caches)
    invalidate()
    return JSONResponse(
        content={
            "success": True,
            "channel": new_channel,
            "msg": (
                t("update_channel_beta_enabled", lang=get_lang(request), category="backend")
                if new_channel == "beta"
                else t("update_channel_stable_enabled", lang=get_lang(request), category="backend")
            ),
        }
    )


@router.post("/api/system/settings/panel/restart")
async def restart_panel_api(request: Request):
    """Schedule graceful panel process restart to reload updated core library from disk."""
    if not pkg_fn("check_auth", check_auth)(request):
        return pkg_fn("decoy_response", decoy_response)()

    invalidate = pkg_fn("_invalidate_update_caches", invalidate_update_caches)
    invalidate()
    try:
        from backend.infra.runtime import schedule_panel_restart
        restarting = schedule_panel_restart(delay_seconds=1.0, reason="manual restart after core update")
    except Exception as e:
        logger.error(f"Failed to schedule panel restart: {e}")
        return JSONResponse(status_code=500, content={"success": False, "restarting": False, "msg": str(e)})

    return JSONResponse(
        content={
            "success": True,
            "restarting": restarting,
            "msg": (
                t("update_panel_restarting", lang=get_lang(request), category="backend")
                if restarting
                else t("update_panel_restart_test_skipped", lang=get_lang(request), category="backend")
            ),
        }
    )


def _check_panel_update_in_progress() -> bool:
    """Query HostAgent / local update lock to determine whether an upgrade is currently active."""
    agent_fn = pkg_fn("_query_host_agent", query_host_agent)
    resp = agent_fn({"action": "get_panel_update_status"}, 1.0)
    if isinstance(resp, dict) and resp.get("success"):
        return bool(resp.get("active", False))
    try:
        from updater.panel.lock import is_panel_update_active

        return is_panel_update_active()
    except Exception:
        return False


@router.get("/api/system/settings/update/check")
async def check_update(request: Request, force: bool = Query(False), channel: Optional[str] = Query(None)):
    """Check for latest Sentinel Panel release via Go sentinel-core."""
    if not pkg_fn("check_auth", check_auth)(request):
        return pkg_fn("decoy_response", decoy_response)()
    res_fn = pkg_fn("_check_github_release", check_panel_release)
    result = await asyncio.to_thread(res_fn, force=force, channel=channel)
    in_progress = await asyncio.to_thread(_check_panel_update_in_progress)
    payload = dict(result) if isinstance(result, dict) else {"result": result}
    payload["update_in_progress"] = bool(in_progress)
    return JSONResponse(content=payload)


@router.get("/api/system/settings/update/status")
async def get_panel_update_status(request: Request):
    """Return whether a background Sentinel Panel update is currently running."""
    if not pkg_fn("check_auth", check_auth)(request):
        return pkg_fn("decoy_response", decoy_response)()
    active = await asyncio.to_thread(_check_panel_update_in_progress)
    return JSONResponse(content={"success": True, "active": bool(active)})


@router.post("/api/system/settings/update/apply")
async def apply_update(request: Request):
    """Trigger background update of Sentinel Panel via HostAgent, update.sh, or Docker Compose."""
    if not pkg_fn("check_auth", check_auth)(request):
        return pkg_fn("decoy_response", decoy_response)()

    logger.info("Initiating Sentinel Panel update...")
    lang = get_lang(request)
    applied = False
    already_running = False
    details = ""

    resp = await asyncio.to_thread(pkg_fn("_query_host_agent", query_host_agent), {"action": "trigger_panel_update"}, 3.0)
    if isinstance(resp, dict) and resp.get("success"):
        applied = True
        already_running = bool(resp.get("already_running", False))
        details = (
            t("update_panel_already_running", lang=lang, category="backend")
            if already_running
            else resp.get("msg", t("update_host_agent_accepted", lang=lang, category="backend"))
        )

    if not applied:
        try:
            from updater.panel.lock import is_panel_update_active

            if is_panel_update_active():
                applied = True
                already_running = True
                details = t("update_panel_already_running", lang=lang, category="backend")
        except Exception:
            pass

    panel_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))))
    if not applied:
        for p in ("/opt/sentinel-panel/update.sh", os.path.join(panel_root, "update.sh"), "update.sh"):
            if os.path.isfile(p) and os.access(p, os.X_OK):
                try:
                    subprocess.Popen(["bash", p, "--auto"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                    applied = True
                    details = t("update_script_started", lang=lang, category="backend", script=p)
                    break
                except Exception as e:
                    logger.warning(f"Failed to spawn {p}: {e}")

    if not applied:
        docker_bin = shutil.which("docker")
        compose_path = os.path.join(panel_root, "docker-compose.yml")
        if docker_bin and os.path.isfile(compose_path) and os.path.exists("/var/run/docker.sock"):
            try:
                subprocess.Popen(
                    [docker_bin, "compose", "-f", compose_path, "up", "-d", "--pull", "always"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                applied = True
                details = t("update_docker_pull_started", lang=lang, category="backend")
            except Exception as e:
                details = t("update_docker_start_error", lang=lang, category="backend", error=e)
        elif not details:
            details = t("update_container_manual_hint", lang=lang, category="backend")

    invalidate = pkg_fn("_invalidate_update_caches", invalidate_update_caches)
    invalidate()
    return JSONResponse(
        content={
            "success": applied,
            "already_running": already_running,
            "msg": details or t("update_panel_reloading", lang=lang, category="backend"),
        }
    )
