import logging

import backend.sentinel_core_bridge as bridge
from backend.config import BIN_DIR, XRAY_BIN_PATH
from backend.cores.common import (
    get_installed_core_version,
    install_core_artifact,
    list_core_releases,
)

DEFAULT_GEOIP_URL = "https://github.com/Loyalsoldier/v2ray-rules-dat/releases/latest/download/geoip.dat"
DEFAULT_GEOSITE_URL = "https://github.com/Loyalsoldier/v2ray-rules-dat/releases/latest/download/geosite.dat"


def get_xray_releases(include_prerelease: bool = False, limit: int = 20) -> list[dict]:
    """Lists available Xray-core releases via Go sentinel-core."""
    return list_core_releases("xray", include_prerelease=include_prerelease, limit=limit)


def get_latest_xray_version_info(include_prerelease: bool = False) -> dict | None:
    """Returns {'version', 'download_url', 'is_prerelease'} dict for Xray via Go sentinel-core."""
    return bridge.get_latest_release_info("xray", include_prerelease=include_prerelease)


def download_xray_core(download_url: str = None, version: str = None) -> str:
    """Downloads, verifies, and installs Xray-core via Go sentinel-core."""
    return install_core_artifact(
        "xray",
        BIN_DIR,
        XRAY_BIN_PATH,
        download_url=download_url,
        version=version,
        fallback_version_fn=get_installed_xray_version,
        cap_name="xray",
        error_label="Xray-core",
    )


def download_geo_files(geoip_url: str = None, geosite_url: str = None) -> dict:
    """Downloads geoip.dat and geosite.dat cleanly via Go sentinel-core."""
    from backend.database import get_setting

    ip_url = geoip_url or get_setting("geo_geoip_url", "") or DEFAULT_GEOIP_URL
    site_url = geosite_url or get_setting("geo_geosite_url", "") or DEFAULT_GEOSITE_URL
    return bridge.download_geo_files(str(BIN_DIR), geoip_url=ip_url, geosite_url=site_url)


def get_geo_files_info() -> dict:
    """Returns disk status for geoip.dat and geosite.dat via Go sentinel-core."""
    from backend.database import get_setting

    ip_url = get_setting("geo_geoip_url", "") or DEFAULT_GEOIP_URL
    site_url = get_setting("geo_geosite_url", "") or DEFAULT_GEOSITE_URL
    return bridge.get_geo_files_status(str(BIN_DIR), geoip_url=ip_url, geosite_url=site_url)


def ensure_xray_installed():
    """Ensures Xray binary is present and runnable."""
    if get_installed_xray_version() in ("Not Installed", "Unknown"):
        logging.info("Xray core not found. Installing via sentinel-core...")
        try:
            download_xray_core()
        except Exception as e:
            logging.error(f"Error during Xray core installation: {e}")


def get_installed_xray_version() -> str:
    """Returns installed Xray version via sentinel-core."""
    return get_installed_core_version("xray", XRAY_BIN_PATH, "Xray")
