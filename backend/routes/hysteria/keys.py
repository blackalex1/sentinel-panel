import re
from fastapi import APIRouter, Request

import backend.routes.hysteria as hysteria_facade
from backend.cores.hysteria.paths import HYSTERIA_ECH_DIR
from backend.sentinel_core_bridge import generate_ech_keypair
from backend.infra.i18n import t, get_lang

router = APIRouter()

_SNI_HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,252}$")


@router.get("/api/hysteria/ech-keypair")
async def generate_hysteria_ech_keys(request: Request):
    """Generates Hysteria 2 ECH server private PEM and client base64 ECHConfigList via sentinel-core."""
    if not hysteria_facade.check_auth(request):
        return hysteria_facade.decoy_response()

    lang = get_lang(request)
    public_name = (
        request.query_params.get("publicName")
        or request.query_params.get("serverName")
        or request.query_params.get("sni")
        or ""
    ).strip()

    if not public_name:
        msg = (
            t("ech_sni_required", lang=get_lang(request), category="backend")
            if lang == "ru"
            else "Specify ECH Public Name or SNI to generate ECH keys"
        )
        return {"success": False, "msg": msg}

    if not _SNI_HOST_RE.fullmatch(public_name):
        msg = (
            t("ech_sni_invalid", lang=get_lang(request), category="backend")
            if lang == "ru"
            else "Invalid domain name for ECH Public Name"
        )
        return {"success": False, "msg": msg}

    try:
        safe_slug = re.sub(r"[^A-Za-z0-9._-]", "_", public_name)
        ech_key_path = HYSTERIA_ECH_DIR / f"ech_{safe_slug}.pem"
        kp = generate_ech_keypair(public_name, fmt="hysteria", output_path=str(ech_key_path))
        ech_config_list = kp.get("echConfigList", "")
        if kp.get("success") and ech_key_path.is_file() and ech_config_list:
            return {
                "success": True,
                "echKeyPath": str(ech_key_path),
                "echConfigList": ech_config_list,
                "publicName": public_name,
            }
        return {
            "success": False,
            "msg": kp.get("error") or t("generic_error", lang=lang, category="backend", error="ECH generation failed"),
        }
    except Exception as e:
        return {"success": False, "msg": str(e)}
