import logging
import os
from pathlib import Path

from backend.config import CONFIG_DIR
from backend.sentinel_core_bridge import (
    cert_matches_domain_via_core,
    ensure_self_signed_cert,
)

SSL_CERT_PATH = CONFIG_DIR / "cert.pem"
SSL_KEY_PATH = CONFIG_DIR / "key.pem"


def generate_default_self_signed_cert():
    """Generates default self-signed TLS certificate (localhost + 127.0.0.1 SAN) via Go sentinel-core."""
    if SSL_CERT_PATH.exists() and SSL_KEY_PATH.exists():
        return

    logging.info("Ensuring default self-signed SSL certificate via sentinel-core...")
    res = ensure_self_signed_cert({
        "certPath": str(SSL_CERT_PATH),
        "keyPath": str(SSL_KEY_PATH),
        "serverDomain": "localhost",
        "serverIp": "127.0.0.1",
        "snis": ["localhost"],
        "expectedSnis": ["localhost"],
        "validDays": 365,
        "keyType": "rsa2048",
        "force": False,
    })
    if not res.get("success") and not res.get("valid"):
        logging.warning("Failed to ensure default self-signed certificate: %s", res.get("error"))


def request_ssl_cert(domain: str, email: str) -> tuple[bool, str]:
    """Issues a Let's Encrypt certificate using built-in ACME HTTP-01 client."""
    logging.info(f"[SSL] Issuing Let's Encrypt certificate for domain {domain} via built-in ACME client...")
    from backend.ssl import run_acme_flow
    from backend.infra.i18n import t, get_lang

    try:
        success, msg, cert_pem, key_pem = run_acme_flow(domain, email, use_staging=False)
        if not success:
            return False, t("ssl_error", lang=get_lang(), category="backend", error=msg)

        with open(SSL_CERT_PATH, "w", encoding="utf-8") as f:
            f.write(cert_pem)
        with open(SSL_KEY_PATH, "w", encoding="utf-8") as f:
            f.write(key_pem)

        try:
            os.chmod(SSL_CERT_PATH, 0o644)
            os.chmod(SSL_KEY_PATH, 0o600)
        except Exception as e:
            logging.error(f"Failed to set SSL certificate permissions: {e}")

        logging.info(f"[SSL] Certificate for {domain} successfully saved to {SSL_CERT_PATH}")
        return True, t("ssl_success", lang=get_lang(), category="backend")
    except Exception as e:
        return False, t("ssl_exception_error", lang=get_lang(), category="backend", error=e)


def cert_matches_domain(cert_path: Path, domain: str) -> bool:
    """Checks whether PEM certificate covers domain via CN/SAN (Go sentinel-core)."""
    if not cert_path or not domain:
        return False
    return cert_matches_domain_via_core(str(cert_path), str(domain))


def generate_custom_self_signed_cert(cert_path: Path, key_path: Path, cn: str) -> bool:
    """Generates or reuses self-signed TLS cert with SAN matching CN via Go sentinel-core."""
    try:
        if cert_path.exists() and key_path.exists() and cert_matches_domain(cert_path, cn):
            return True

        res = ensure_self_signed_cert({
            "certPath": str(cert_path),
            "keyPath": str(key_path),
            "serverDomain": cn,
            "snis": [cn],
            "expectedSnis": [cn],
            "validDays": 365,
            "keyType": "rsa2048",
            "force": True,
        })
        ok = bool(res.get("success") or res.get("valid"))
        if ok:
            try:
                cert_path.with_suffix(".sni").write_text(cn, encoding="utf-8")
            except Exception:
                pass
        return ok
    except Exception as e:
        logging.warning(f"Could not generate custom self-signed certificate for CN={cn}: {e}")
        return False
