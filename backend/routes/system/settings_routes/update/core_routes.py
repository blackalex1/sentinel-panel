"""Sentinel-Core release checking, progress polling, and update application routes."""

import asyncio
import logging
from typing import Optional

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from backend.auth import check_auth, decoy_response
from backend.infra.i18n import get_lang, t
from backend.routes.system.settings_routes.update.helpers import (
    apply_core_download,
    check_core_release,
    detect_installed_core_version,
    get_bin_dir,
    get_core_progress_snapshot,
    get_loaded_core_version_safe,
    get_update_channel,
    invalidate_update_caches,
    is_restart_required,
    is_valid_core_tag,
    normalize_update_channel,
    normalize_version_str,
    pkg_fn,
    query_host_agent,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/system/settings/update/core/check")
async def check_core_update(request: Request, force: bool = Query(False), channel: Optional[str] = Query(None)):
    """Check for latest Sentinel-Core release on GitHub via Go engine."""
    if not pkg_fn("check_auth", check_auth)(request):
        return pkg_fn("decoy_response", decoy_response)()
    fn = pkg_fn("_check_core_release", check_core_release)
    result = await asyncio.to_thread(fn, force=force, channel=channel)
    return JSONResponse(content=result)


@router.get("/api/system/settings/update/core/progress")
async def get_core_update_progress(request: Request):
    """Returns real-time Sentinel-Core download and installation progress."""
    if not pkg_fn("check_auth", check_auth)(request):
        return pkg_fn("decoy_response", decoy_response)()

    data = get_core_progress_snapshot()
    if not data.get("active"):
        resp = await asyncio.to_thread(pkg_fn("_query_host_agent", query_host_agent), {"action": "get_core_progress"}, 1.5)
        if isinstance(resp, dict) and resp.get("success") and resp.get("progress"):
            return JSONResponse(content=resp["progress"])
    return JSONResponse(content=data)


@router.post("/api/system/settings/update/core/apply")
async def apply_core_update(request: Request):
    """Update or reinstall Sentinel Core engine via HostAgent or Go artifact downloader."""
    if not pkg_fn("check_auth", check_auth)(request):
        return pkg_fn("decoy_response", decoy_response)()

    try:
        payload = await request.json()
    except Exception:
        payload = {}

    target_tag = str(payload.get("version", "") or "").strip()
    lang = get_lang(request)
    if target_tag and not is_valid_core_tag(target_tag):
        return JSONResponse(status_code=400, content={"success": False, "msg": t("update_invalid_core_tag_fmt", lang=lang, category="backend")})

    force = bool(payload.get("force", False))
    active_channel = normalize_update_channel(payload.get("channel")) if payload.get("channel") else get_update_channel()
    bin_dir = get_bin_dir()

    applied = False
    details = ""
    installed_ver = ""

    resp = await asyncio.to_thread(
        pkg_fn("_query_host_agent", query_host_agent),
        {"action": "trigger_core_update", "version": target_tag, "force": force, "channel": active_channel},
        60.0,
    )
    if isinstance(resp, dict) and resp.get("success"):
        _, disk_ver = pkg_fn("_detect_installed_core_version", detect_installed_core_version)(bin_dir)
        expected_norm = normalize_version_str(target_tag)
        disk_norm = normalize_version_str(disk_ver)
        if not expected_norm or not disk_norm or disk_norm == expected_norm:
            applied = True
            installed_ver = disk_ver or resp.get("version", target_tag)
            details = resp.get("msg", t("update_host_agent_core_installed", lang=lang, category="backend"))

    if not applied:
        dl_fn = pkg_fn("_standalone_download_core_sync", apply_core_download)
        dl_res = await asyncio.to_thread(dl_fn, bin_dir, target_tag, force, active_channel)
        if isinstance(dl_res, tuple):
            ok_t, ver_t, msg_t = dl_res
            dl_res = {"success": bool(ok_t), "version": ver_t, "msg": msg_t, "error": "" if ok_t else msg_t}
        applied = bool(dl_res.get("success"))
        installed_ver = str(dl_res.get("version") or target_tag or "")
        if applied:
            details = (
                t("update_core_reinstalled_success", lang=lang, category="backend", version=installed_ver or target_tag)
                if force
                else t("update_core_updated_success", lang=lang, category="backend", version=installed_ver or target_tag)
            )
        else:
            details = t("update_core_install_error_detail", lang=lang, category="backend", detail=dl_res.get("error") or dl_res.get("msg") or "")

    invalidate_update_caches()
    restarting = False
    if applied:
        try:
            from backend.infra.runtime import schedule_panel_restart
            restarting = schedule_panel_restart(
                delay_seconds=1.2,
                reason=f"sentinel-core updated to {installed_ver or target_tag}",
            )
        except Exception as e:
            logger.warning(f"Failed to schedule panel restart after core update: {e}")

    loaded_ver = get_loaded_core_version_safe()
    final_ver = installed_ver or target_tag
    restart_required = is_restart_required(applied, final_ver, loaded_ver)

    return JSONResponse(
        content={
            "success": applied,
            "version": final_ver,
            "channel": active_channel,
            "loaded_version": loaded_ver,
            "restart_required": restart_required or restarting,
            "restarting": restarting,
            "msg": details,
        }
    )
