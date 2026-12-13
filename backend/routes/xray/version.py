import asyncio
from fastapi import APIRouter, Request

from backend.cores.xray import (
    get_latest_xray_version_info, get_xray_releases, get_installed_xray_version,
    stop_xray, download_xray_core, start_xray
)

router = APIRouter()


def _fetch_xray_version_payload(include_prerelease: bool) -> dict:
    info = get_latest_xray_version_info(include_prerelease=include_prerelease)
    releases = get_xray_releases(include_prerelease=include_prerelease)
    current_installed = get_installed_xray_version()

    latest_ver = "Unknown"
    download_url = None
    is_pre = False

    if info and info.get("version"):
        latest_ver = info["version"]
        download_url = info.get("download_url")
        is_pre = info.get("is_prerelease", False)
    elif releases and len(releases) > 0:
        latest_ver = releases[0].get("version", "Unknown")
        download_url = releases[0].get("download_url")
        is_pre = releases[0].get("is_prerelease", False)
    elif current_installed and current_installed not in ("Not installed", "Unknown"):
        latest_ver = current_installed

    return {
        "success": True,
        "current": current_installed,
        "latest": latest_ver,
        "download_url": download_url,
        "is_prerelease": is_pre,
        "versions": releases,
    }


@router.get("/api/xray/version")
async def xray_version(request: Request, include_prerelease: bool = False):
    import backend.routes.xray as xray_facade
    if not xray_facade.check_auth(request):
        return xray_facade.decoy_response()
    return await asyncio.to_thread(_fetch_xray_version_payload, include_prerelease)


def _apply_xray_update(download_url: str) -> str:
    stop_xray()
    version = download_xray_core(download_url=download_url)
    start_xray()
    return version


@router.post("/api/xray/update")
async def xray_update(request: Request, payload: dict):
    import backend.routes.xray as xray_facade
    if not xray_facade.check_auth(request):
        return xray_facade.decoy_response()

    download_url = payload.get("download_url")
    try:
        version = await asyncio.to_thread(_apply_xray_update, download_url)
        return {"success": True, "version": version}
    except Exception as e:
        await asyncio.to_thread(start_xray)
        return {"success": False, "msg": str(e)}
