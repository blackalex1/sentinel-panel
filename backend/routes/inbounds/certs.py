from fastapi import APIRouter, Request

from backend.auth import check_auth, decoy_response
from backend.infra.i18n import get_lang
from backend.ssl.inbound_certs import discard_inbound_draft_certs, generate_inbound_draft_cert

router = APIRouter()


@router.post("/api/inbounds/certs/generate-self-signed")
async def generate_inbound_self_signed_cert_api(request: Request):
    """Generates a staged self-signed TLS certificate for an inbound modal form."""
    if not check_auth(request):
        return decoy_response()

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    sni = str(body.get("sni") or "").strip()
    protocol = str(body.get("protocol") or "vmess").strip()
    try:
        port = int(body.get("port") or 0)
    except (TypeError, ValueError):
        port = 0

    lang = get_lang(request)
    return generate_inbound_draft_cert(sni=sni, protocol=protocol, port=port, lang=lang)


@router.post("/api/inbounds/certs/discard-drafts")
async def discard_inbound_cert_drafts_api(request: Request):
    """Deletes staged draft TLS certificate files when the inbound modal is dismissed."""
    if not check_auth(request):
        return decoy_response()

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    raw_paths = body.get("paths") or []
    paths = [str(p) for p in raw_paths if isinstance(p, str)] if isinstance(raw_paths, list) else []
    deleted = discard_inbound_draft_certs(paths)
    return {"success": True, "deleted": deleted}
