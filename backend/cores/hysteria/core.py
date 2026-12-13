import json
import logging

import backend.sentinel_core_bridge as bridge
from backend.cores.common import (
    get_installed_core_version,
    install_core_artifact,
    list_core_releases,
)
from backend.cores.hysteria.paths import (
    BIN_DIR,
    HYSTERIA_BIN_PATH,
    HYSTERIA_CERT_PATH,
    HYSTERIA_KEY_PATH,
)


def get_hysteria_releases(include_prerelease: bool = False, limit: int = 20) -> list[dict]:
    """Lists available Hysteria 2 releases via Go sentinel-core."""
    return list_core_releases("hysteria2", include_prerelease=include_prerelease, limit=limit)


def get_latest_hysteria_version_info(include_prerelease: bool = False) -> dict | None:
    """Returns {'version', 'download_url', 'is_prerelease'} dict for Hysteria 2 via Go sentinel-core."""
    return bridge.get_latest_release_info("hysteria2", include_prerelease=include_prerelease)


def download_hysteria_core(download_url: str = None, version: str = None) -> str:
    """Downloads, verifies, and installs Hysteria 2 binary via Go sentinel-core."""
    return install_core_artifact(
        "hysteria2",
        BIN_DIR,
        HYSTERIA_BIN_PATH,
        download_url=download_url,
        version=version,
        fallback_version_fn=get_installed_hysteria_version,
        error_label="Hysteria 2",
    )


def ensure_hysteria_installed():
    """Ensures Hysteria 2 binary exists on disk."""
    if not HYSTERIA_BIN_PATH.exists():
        logging.info("Hysteria 2 binary not found. Installing via sentinel-core...")
        try:
            download_hysteria_core()
        except Exception as e:
            logging.error(f"Error during Hysteria 2 installation: {e}")


def get_installed_hysteria_version() -> str:
    """Returns installed Hysteria 2 version via Go sentinel-core."""
    return get_installed_core_version("hysteria2", HYSTERIA_BIN_PATH, "Hysteria")


def _collect_hysteria_cert_snis(only_enabled: bool = True) -> list[str]:
    snis: set[str] = set()
    try:
        from backend.database import get_all_inbounds

        for ib in get_all_inbounds():
            if ib.get("protocol") != "hysteria2":
                continue
            if only_enabled and not bool(ib.get("enable", 1)):
                continue
            raw_st = ib.get("stream_settings")
            if isinstance(raw_st, dict):
                st = raw_st
            elif isinstance(raw_st, str) and raw_st.strip():
                try:
                    st = json.loads(raw_st)
                except Exception:
                    st = {}
            else:
                st = {}
            h_opt = st.get("hysteria", {}) if isinstance(st, dict) else {}
            sni = h_opt.get("sni") or (st.get("sni") if isinstance(st, dict) else "") or ib.get("sni") or ""
            if str(sni).strip():
                snis.add(str(sni).strip())
    except Exception as e:
        logging.error(f"Error gathering SNIs for Hysteria cert: {e}")
    return sorted(snis)


def generate_self_signed_cert(force: bool = False):
    """Ensures self-signed SSL certificate for Hysteria 2 via Go sentinel-core."""
    from backend.database import get_setting

    server_ip = (get_setting("server_ip") or "").strip()
    server_domain = (get_setting("server_domain") or "").strip()
    all_snis = _collect_hysteria_cert_snis(only_enabled=False)
    active_snis = _collect_hysteria_cert_snis(only_enabled=True)

    logging.info("Ensuring self-signed SSL certificate for Hysteria 2 via sentinel-core...")
    res = bridge.ensure_self_signed_cert({
        "certPath": str(HYSTERIA_CERT_PATH),
        "keyPath": str(HYSTERIA_KEY_PATH),
        "serverIp": server_ip,
        "serverDomain": server_domain,
        "snis": all_snis,
        "expectedSnis": active_snis,
        "validDays": 3650,
        "force": bool(force),
        "lang": "ru",
    })
    return bool(res.get("valid") or (res.get("success") and res.get("exists") and not res.get("needs_reissue")))


def get_hysteria_cert_status() -> dict:
    """Inspects Hysteria 2 SSL certificate status via Go sentinel-core."""
    active_snis = _collect_hysteria_cert_snis(only_enabled=True)
    res = bridge.inspect_cert_status({
        "certPath": str(HYSTERIA_CERT_PATH),
        "keyPath": str(HYSTERIA_KEY_PATH),
        "expectedSnis": active_snis,
        "lang": "ru",
    })
    return {
        "exists": bool(res.get("exists", False)),
        "valid": bool(res.get("valid", False)),
        "fingerprint_sha256": str(res.get("fingerprint_sha256", "")),
        "common_name": str(res.get("common_name", "")),
        "sans": list(res.get("sans") or []),
        "key_matches": bool(res.get("key_matches", False)),
        "expires_at": str(res.get("expires_at", "")),
        "days_left": int(res.get("days_left", 0) or 0),
        "is_expired": bool(res.get("is_expired", False)),
        "needs_reissue": bool(res.get("needs_reissue", True)),
        "reissue_reasons": list(res.get("reissue_reasons") or []),
    }


def reissue_hysteria_cert(on_reissued=None) -> tuple[bool, str]:
    """Force-reissues Hysteria 2 self-signed SSL certificate and invokes optional callback."""
    success = generate_self_signed_cert(force=True)
    if not success:
        from backend.infra.i18n import t, get_lang
        return False, t("hysteria_cert_gen_failed", lang=get_lang(), category="backend")
    if on_reissued is not None:
        try:
            on_reissued()
        except Exception as e:
            logging.error(f"Error in post-reissue callback: {e}")
    from backend.infra.i18n import t, get_lang
    return True, t("hysteria_cert_reissued", lang=get_lang(), category="backend")
