from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from backend.auth import check_auth, decoy_response
from backend.infra.themes import (
    get_bundled_components,
    get_theme_manifest,
    list_themes,
    resolve_theme_id,
)

router = APIRouter()


@router.get("/api/themes")
async def list_ui_themes(request: Request):
    """Returns discovered UI theme packs and active theme metadata (safe public UI catalog)."""
    requested = request.query_params.get("theme") or request.cookies.get("sentinel_ui_theme")
    active_theme_id = resolve_theme_id(requested)
    return JSONResponse(
        content={
            "success": True,
            "active_theme": active_theme_id,
            "theme": get_theme_manifest(active_theme_id),
            "themes": list_themes(),
        },
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@router.get("/api/components/bundle")
async def get_components_bundle(request: Request):
    """Returns bundled HTML components with active theme overlays in a single payload."""
    if not check_auth(request):
        return decoy_response()

    requested = request.query_params.get("theme") or request.cookies.get("sentinel_ui_theme")
    nocache = bool(request.query_params.get("nocache"))
    active_theme, components = get_bundled_components(requested, nocache=nocache)

    return JSONResponse(
        content={
            "success": True,
            "theme": active_theme,
            "components": components,
        },
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )
