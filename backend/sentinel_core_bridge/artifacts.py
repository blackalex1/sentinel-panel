import json
import logging
from typing import Any, Dict, List, Optional

from backend.sentinel_core_bridge.ffi import _ffi_call_json, run_core_command

logger = logging.getLogger(__name__)


def _call_artifacts_ffi_or_cli(ffi_name: str, cli_args: List[str], payload_obj: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    payload = json.dumps(payload_obj or {})
    try:
        res = _ffi_call_json(ffi_name, payload)
        if isinstance(res, dict) and "raw" not in res:
            return res
    except Exception as e:
        logger.debug("FFI %s error: %s", ffi_name, e)
    res = run_core_command(cli_args)
    return res if isinstance(res, dict) else {"success": False, "error": f"{ffi_name} failed"}


def get_latest_release_info(target: str, *, include_prerelease: bool = False) -> Optional[Dict[str, Any]]:
    """Returns {'version', 'download_url', 'is_prerelease'} dict for the latest matching release via Go."""
    channel = "beta" if include_prerelease else "stable"
    res = check_release_update(target, channel=channel)
    ver = res.get("latest_version") or (res.get("latest_any_version") if include_prerelease else "") or ""
    dl_url = res.get("download_url") or ""
    is_pre = bool(res.get("latest_is_prerelease") or res.get("is_prerelease"))
    if not ver:
        releases = res.get("releases") or []
        if releases:
            ver = releases[0].get("tag") or ""
            dl_url = dl_url or releases[0].get("download_url") or ""
            is_pre = bool(releases[0].get("is_prerelease") or releases[0].get("prerelease"))
    if not ver:
        return None
    return {
        "version": ver,
        "download_url": dl_url,
        "is_prerelease": is_pre,
    }


def list_releases(
    target: str,
    *,
    channel: str = "stable",
    include_prerelease: bool = False,
    limit: int = 15,
    force: bool = False,
    proxy_url: str = "",
) -> List[Dict[str, Any]]:
    """Lists GitHub releases for target component via Go sentinel-core."""
    req = {
        "target": target,
        "channel": channel,
        "includePrerelease": bool(include_prerelease),
        "limit": int(limit),
        "force": bool(force),
        "proxyUrl": proxy_url or "",
    }
    cli_args = [
        "artifacts-list",
        "--target", target,
        "--channel", channel,
        "--limit", str(int(limit)),
    ]
    if include_prerelease:
        cli_args.append("--prerelease")
    if force:
        cli_args.append("--force")
    if proxy_url:
        cli_args.extend(["--proxy", proxy_url])
    res = _call_artifacts_ffi_or_cli("SentinelListReleases", cli_args, req)
    if res.get("success") and isinstance(res.get("releases"), list):
        return res["releases"]
    return []


def check_release_update(
    target: str,
    *,
    channel: str = "stable",
    current_version: str = "",
    loaded_version: str = "",
    is_installed: bool = True,
    force: bool = False,
    proxy_url: str = "",
) -> Dict[str, Any]:
    """Checks current vs available GitHub release state via Go sentinel-core."""
    req = {
        "target": target,
        "channel": channel,
        "currentVersion": current_version or "",
        "loadedVersion": loaded_version or "",
        "isInstalled": bool(is_installed),
        "force": bool(force),
        "proxyUrl": proxy_url or "",
    }
    cli_args = [
        "artifacts-check",
        "--target", target,
        "--channel", channel,
        "--current", current_version or "",
        "--loaded", loaded_version or "",
        "--installed" if is_installed else "--installed=false",
    ]
    if force:
        cli_args.append("--force")
    if proxy_url:
        cli_args.extend(["--proxy", proxy_url])
    return _call_artifacts_ffi_or_cli("SentinelCheckReleaseUpdate", cli_args, req)


def download_core_artifact(
    target: str,
    bin_dir: str,
    *,
    version: str = "",
    download_url: str = "",
    channel: str = "stable",
    proxy_url: str = "",
    force: bool = False,
    task_key: str = "",
) -> Dict[str, Any]:
    """Downloads, verifies SHA-256, extracts, self-tests, and installs a binary/library via Go."""
    req = {
        "target": target,
        "binDir": bin_dir,
        "version": version or "",
        "downloadUrl": download_url or "",
        "channel": channel or "stable",
        "proxyUrl": proxy_url or "",
        "force": bool(force),
        "taskKey": task_key or target,
    }
    payload = json.dumps(req)
    try:
        res = _ffi_call_json("SentinelDownloadCoreArtifact", payload)
        if isinstance(res, dict) and ("success" in res or "error" in res):
            return res
    except Exception as e:
        logger.debug("FFI SentinelDownloadCoreArtifact error: %s", e)

    res = run_core_command(["artifacts-download", "--json", payload])
    return res if isinstance(res, dict) else {"success": False, "error": "artifact download failed"}


def get_download_progress(task_key: str = "sentinel-core") -> Dict[str, Any]:
    """Reads live Go-side download/install progress snapshot."""
    try:
        res = _ffi_call_json("SentinelGetDownloadProgress", task_key or "sentinel-core")
        if isinstance(res, dict):
            return res
    except Exception:
        pass
    return {"active": False, "percent": 0, "downloaded_bytes": 0, "total_bytes": 0, "speed": "0.0 KB/s", "eta": "--", "stage": "", "filename": "", "finished": False, "success": False, "error": ""}


def invalidate_release_cache() -> bool:
    """Clears Go release cache across all artifact targets."""
    try:
        res = _ffi_call_json("SentinelInvalidateReleaseCache")
        return bool(isinstance(res, dict) and res.get("success"))
    except Exception:
        return False


def download_geo_files(bin_dir: str, *, geoip_url: str = "", geosite_url: str = "", proxy_url: str = "") -> Dict[str, Any]:
    """Downloads and atomically swaps geoip.dat and geosite.dat via Go sentinel-core."""
    req = {
        "binDir": bin_dir,
        "geoipUrl": geoip_url or "",
        "geositeUrl": geosite_url or "",
        "proxyUrl": proxy_url or "",
    }
    cli_args = ["geo-download", "--bin-dir", bin_dir]
    if geoip_url:
        cli_args.extend(["--geoip-url", geoip_url])
    if geosite_url:
        cli_args.extend(["--geosite-url", geosite_url])
    if proxy_url:
        cli_args.extend(["--proxy", proxy_url])
    return _call_artifacts_ffi_or_cli("SentinelDownloadGeoFiles", cli_args, req)


def get_geo_files_status(bin_dir: str, *, geoip_url: str = "", geosite_url: str = "") -> Dict[str, Any]:
    """Returns geoip.dat and geosite.dat disk metadata via Go sentinel-core."""
    req = {"binDir": bin_dir, "geoipUrl": geoip_url or "", "geositeUrl": geosite_url or ""}
    cli_args = ["geo-status", "--bin-dir", bin_dir]
    if geoip_url:
        cli_args.extend(["--geoip-url", geoip_url])
    if geosite_url:
        cli_args.extend(["--geosite-url", geosite_url])
    return _call_artifacts_ffi_or_cli("SentinelGetGeoFilesStatus", cli_args, req)


def compare_versions(version_a: str, version_b: str) -> Dict[str, Any]:
    """Compares two semantic version tags canonically via Go sentinel-core."""
    try:
        res = _ffi_call_json("SentinelCompareVersions", version_a or "", version_b or "")
        if isinstance(res, dict):
            return res
    except Exception:
        pass
    return {"cmp": 0, "is_newer": False, "valid_a": False, "valid_b": False}


def is_prerelease_tag(tag: str, explicit_flag: bool = False) -> bool:
    """Determines whether a tag is a prerelease via Go sentinel-core."""
    try:
        res = _ffi_call_json("SentinelIsPrereleaseTag", tag or "", 1 if explicit_flag else 0)
        if isinstance(res, dict):
            return bool(res.get("prerelease", False))
    except Exception:
        pass
    return bool(explicit_flag)
