import logging

import backend.sentinel_core_bridge as bridge
from backend.config import BIN_DIR, SINGBOX_BIN_PATH
from backend.cores.common import (
    get_installed_core_version,
    install_core_artifact,
    list_core_releases,
)


def get_installed_singbox_version() -> str:
    """Returns locally installed sing-box version via Go sentinel-core."""
    return get_installed_core_version("sing-box", SINGBOX_BIN_PATH, "sing-box")


def get_singbox_releases(include_prerelease: bool = False, limit: int = 20) -> list[dict]:
    """Lists available sing-box releases via Go sentinel-core."""
    return list_core_releases("sing-box", include_prerelease=include_prerelease, limit=limit)


def get_latest_singbox_version_info(include_prerelease: bool = False) -> dict | None:
    """Returns {'version', 'download_url', 'is_prerelease'} dict for sing-box via Go sentinel-core."""
    return bridge.get_latest_release_info("sing-box", include_prerelease=include_prerelease)


def download_singbox_core(download_url: str = None, version: str = None) -> str:
    """Downloads, extracts, self-tests, and installs sing-box via Go sentinel-core."""
    return install_core_artifact(
        "sing-box",
        BIN_DIR,
        SINGBOX_BIN_PATH,
        download_url=download_url,
        version=version,
        fallback_version_fn=get_installed_singbox_version,
        cap_name="sing-box",
        error_label="sing-box",
    )


def ensure_singbox_installed() -> bool:
    """Ensures sing-box binary is present on disk."""
    if SINGBOX_BIN_PATH.exists():
        return True
    try:
        logging.info("Sing-box binary not found. Installing latest release via sentinel-core...")
        download_singbox_core()
        return True
    except Exception as e:
        logging.error(f"Failed to ensure sing-box installation: {e}")
        return False
