import re
from fastapi import APIRouter, Request
from backend.sentinel_core_bridge import (
    generate_x25519_keypair,
    generate_wg_keypair,
    generate_vlessenc_keypair,
    generate_mldsa65_keypair,
    generate_ech_keypair,
)
from backend.infra.i18n import t, get_lang

router = APIRouter()

_SNI_HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,252}$")


@router.get("/api/xray/x25519")
async def generate_x25519_keys(request: Request):
    import backend.routes.xray as xray_facade
    if not xray_facade.check_auth(request):
        return xray_facade.decoy_response()
    lang = get_lang(request)
    try:
        kp = generate_x25519_keypair()
        if kp.get("privateKey") and kp.get("publicKey"):
            return {"success": True, "privateKey": kp["privateKey"], "publicKey": kp["publicKey"]}
        return {"success": False, "msg": t("xray_keys_generate_failed", lang=lang, category="backend")}
    except Exception as e:
        return {"success": False, "msg": t("xray_keys_error", lang=lang, category="backend", error=str(e))}


@router.get("/api/xray/wg-keypair")
async def generate_wg_keys(request: Request):
    import backend.routes.xray as xray_facade
    if not xray_facade.check_auth(request):
        return xray_facade.decoy_response()
    lang = get_lang(request)
    try:
        kp = generate_wg_keypair()
        if kp.get("privateKey") and kp.get("publicKey"):
            return {
                "success": True,
                "privateKey": kp["privateKey"],
                "publicKey": kp["publicKey"],
                "preSharedKey": kp.get("preSharedKey", ""),
            }
        return {"success": False, "msg": t("xray_keys_generate_failed", lang=lang, category="backend")}
    except Exception as e:
        return {"success": False, "msg": t("xray_keys_error", lang=lang, category="backend", error=str(e))}


@router.get("/api/xray/mldsa65-keypair")
async def generate_mldsa65_keys(request: Request):
    import backend.routes.xray as xray_facade
    if not xray_facade.check_auth(request):
        return xray_facade.decoy_response()
    lang = get_lang(request)
    try:
        kp = generate_mldsa65_keypair()
        if kp.get("success") and kp.get("seed") and kp.get("verify"):
            return {"success": True, "seed": kp["seed"], "verify": kp["verify"]}
        return {"success": False, "msg": kp.get("error") or t("xray_keys_generate_failed", lang=lang, category="backend")}
    except Exception as e:
        return {"success": False, "msg": t("xray_keys_error", lang=lang, category="backend", error=str(e))}


@router.get("/api/xray/ech-keypair")
async def generate_ech_keys(request: Request):
    import backend.routes.xray as xray_facade
    if not xray_facade.check_auth(request):
        return xray_facade.decoy_response()
    lang = get_lang(request)
    server_name = (request.query_params.get("serverName") or request.query_params.get("sni") or "").strip()
    if not server_name:
        msg = t("xray_ech_sni_required", lang=lang, category="backend")
        return {"success": False, "msg": msg}
    if not _SNI_HOST_RE.fullmatch(server_name):
        msg = t("xray_ech_sni_invalid", lang=lang, category="backend")
        return {"success": False, "msg": msg}
    try:
        kp = generate_ech_keypair(server_name, fmt="xray")
        if kp.get("success") and kp.get("echConfigList") and kp.get("echServerKeys"):
            return {"success": True, "echConfigList": kp["echConfigList"], "echServerKeys": kp["echServerKeys"]}
        return {"success": False, "msg": kp.get("error") or t("xray_keys_generate_failed", lang=lang, category="backend")}
    except Exception as e:
        return {"success": False, "msg": t("xray_keys_error", lang=lang, category="backend", error=str(e))}


@router.get("/api/xray/vlessenc")
async def generate_vlessenc_keys(request: Request):
    import backend.routes.xray as xray_facade
    if not xray_facade.check_auth(request):
        return xray_facade.decoy_response()
    lang = get_lang(request)
    try:
        res = generate_vlessenc_keypair()
        if res.get("success") is True:
            return res
        return {"success": False, "msg": t("xray_keys_vlessenc_generate_failed", lang=lang, category="backend")}
    except Exception as e:
        return {"success": False, "msg": t("xray_keys_error", lang=lang, category="backend", error=str(e))}
