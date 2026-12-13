"""Shared Go artifact bridge helpers for core installers and release queries."""

import logging
from pathlib import Path
from typing import Callable, Optional

import backend.sentinel_core_bridge as bridge
from backend.config import IS_WINDOWS


def list_core_releases(target: str, include_prerelease: bool = False, limit: int = 20) -> list[dict]:
    """Lists available releases for a core target via Go sentinel-core."""
    items = bridge.list_releases(target, include_prerelease=include_prerelease, limit=limit)
    return [
        {
            "version": r.get("tag", ""),
            "download_url": r.get("download_url", ""),
            "is_prerelease": bool(r.get("is_prerelease") or r.get("prerelease")),
        }
        for r in items
        if r.get("tag")
    ]


def get_installed_core_version(target: str, bin_path: Path, label: str) -> str:
    """Returns installed core version string via Go sentinel-core."""
    try:
        return bridge.get_core_version(target, str(bin_path))
    except Exception as e:
        logging.error("Error getting installed %s version via sentinel-core: %s", label, e)
        return "Unknown"


def install_core_artifact(
    target: str,
    bin_dir: Path,
    bin_path: Path,
    *,
    download_url: Optional[str] = None,
    version: Optional[str] = None,
    fallback_version_fn: Optional[Callable[[], str]] = None,
    cap_name: Optional[str] = None,
    error_label: Optional[str] = None,
) -> str:
    """Downloads, verifies, and installs a core binary via Go sentinel-core."""
    res = bridge.download_core_artifact(
        target,
        str(bin_dir),
        version=version or "",
        download_url=download_url or "",
        force=bool(version),
    )
    if not res.get("success"):
        err_msg = str(res.get("error") or res.get("msg") or f"Failed to download {error_label or target}")
        low = err_msg.lower()
        if "invalid download url" in low or "invalid version tag" in low:
            raise ValueError(err_msg)
        raise RuntimeError(err_msg)
    if cap_name and not IS_WINDOWS:
        from backend.infra.capabilities import apply_core_capabilities
        apply_core_capabilities(bin_path, cap_name)
    installed = str(res.get("version") or "").strip()
    if installed:
        return installed
    return fallback_version_fn() if fallback_version_fn else "Unknown"
