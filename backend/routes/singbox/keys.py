from fastapi import APIRouter, Request, Query

from backend.auth import check_auth, decoy_response
from backend.sentinel_core_bridge import generate_ech_keypair

router = APIRouter()


@router.get("/api/singbox/ech-keypair")
async def generate_singbox_ech_keypair(
    request: Request,
    serverName: str = Query("", description="Explicit public ECH outer server name (SNI)"),
):
    if not check_auth(request):
        return decoy_response()

    outer_sni = (serverName or "").strip()
    if not outer_sni:
        err = "serverName (SNI) is required to generate an ECH keypair"
        return {"success": False, "error": err, "msg": err}

    try:
        kp = generate_ech_keypair(outer_sni, fmt="singbox")
    except Exception as exc:
        err = f"Failed to generate ECH keypair via sentinel-core: {exc}"
        return {"success": False, "error": err, "msg": err}

    if not kp.get("success"):
        err = kp.get("error") or "ECH keypair generation failed"
        return {"success": False, "error": err, "msg": err}

    ech_config_list = kp.get("echConfigList", "")
    ech_server_keys = kp.get("echServerKeys", "")
    if not ech_config_list or not ech_server_keys:
        err = "sentinel-core returned empty ECH config or key block"
        return {"success": False, "error": err, "msg": err}

    return {
        "success": True,
        "serverName": outer_sni,
        "echConfigList": ech_config_list,
        "echServerKeys": ech_server_keys,
        "obj": {
            "serverName": outer_sni,
            "echConfigList": ech_config_list,
            "echServerKeys": ech_server_keys,
        },
    }
