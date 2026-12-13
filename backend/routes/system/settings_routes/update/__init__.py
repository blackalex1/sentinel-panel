"""Modular update routes package (panel + sentinel-core updates)."""

import os
import platform
import shutil
from fastapi import APIRouter

from backend.auth import check_auth, decoy_response  # re-exported for test hooks
from backend.routes.system.settings_routes.update.core_routes import router as core_router
from backend.routes.system.settings_routes.update.helpers import (
    apply_core_download as _standalone_download_core_sync,
    check_core_release as _check_core_release,
    check_panel_release as _check_github_release,
    detect_installed_core_version as _detect_installed_core_version,
    get_bin_dir as _get_bin_dir,
    invalidate_update_caches as _invalidate_update_caches,
    is_newer_version as _is_newer_version,
    is_prerelease_tag_helper as _is_prerelease_tag,
    is_restart_required as _is_restart_required,
    query_host_agent as _query_host_agent,
)
from backend.routes.system.settings_routes.update.panel_routes import router as panel_router

router = APIRouter()
router.include_router(panel_router)
router.include_router(core_router)

__all__ = [
    "os",
    "platform",
    "shutil",
    "router",
    "check_auth",
    "decoy_response",
    "_invalidate_update_caches",
    "_get_bin_dir",
    "_detect_installed_core_version",
    "_check_github_release",
    "_check_core_release",
    "_is_prerelease_tag",
    "_is_newer_version",
    "_is_restart_required",
    "_query_host_agent",
    "_standalone_download_core_sync",
]
