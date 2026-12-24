import json
import logging
from typing import Any, Dict, Optional

from backend.sentinel_core_bridge.ffi import (
    _ffi_call_json,
    get_sentinel_lib,
    run_core_command,
)

logger = logging.getLogger(__name__)


def generate_x25519_keypair() -> Dict[str, str]:
    """Generates standard X25519 keypair for VLESS Reality via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelGenerateX25519Keys")
        if isinstance(res, dict) and "privateKey" in res and "publicKey" in res:
            return res
    except Exception as e:
        logger.debug("FFI generate_x25519_keypair error: %s", e)

    res = run_core_command(["keypair"])
    if isinstance(res, dict) and "privateKey" in res and "publicKey" in res:
        return res
    return {"privateKey": "", "publicKey": ""}


def generate_wg_keypair() -> Dict[str, Any]:
    """Generates standard base64 WireGuard Curve25519 keypair + PSK via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelGenerateWireGuardKeys")
        if isinstance(res, dict) and res.get("privateKey") and res.get("publicKey"):
            return res
    except Exception as e:
        logger.debug("FFI generate_wg_keypair error: %s", e)

    res = run_core_command(["wg-keypair"])
    if isinstance(res, dict) and res.get("privateKey") and res.get("publicKey"):
        return res
    return {"success": False, "privateKey": "", "publicKey": "", "preSharedKey": ""}


def generate_vlessenc_keypair() -> Dict[str, Any]:
    """Generates X25519 and ML-KEM-768 key pairs for VLESS Encryption via sentinel-core."""
    lib = get_sentinel_lib()
    if lib is not None:
        try:
            res = _ffi_call_json("SentinelGenerateVlessEncKeys")
            if isinstance(res, dict) and res.get("success") is True:
                mlkem = res.get("mlkem768", {})
                dec_val = mlkem.get("decryption", "")
                dec_payload = dec_val.split(".")[-1] if "." in dec_val else dec_val
                if len(dec_payload) <= 86:
                    return res
        except Exception as e:
            logger.debug("FFI generate_vlessenc_keypair error: %s", e)

    res = run_core_command(["vlessenc"])
    if isinstance(res, dict) and res.get("success") is True:
        return res

    return {
        "success": False,
        "x25519": {"decryption": "", "encryption": ""},
        "mlkem768": {"decryption": "", "encryption": ""}
    }


def generate_shadowsocks_key(method: str = "") -> str:
    """Generates a Shadowsocks cipher key or URL-safe password via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelGenerateShadowsocksKey", method or "")
        if isinstance(res, dict) and res.get("success") and res.get("password"):
            return str(res["password"])
    except Exception as e:
        logger.debug("FFI generate_shadowsocks_key error: %s", e)

    args = ["ss-key"]
    if method:
        args.extend(["--method", str(method)])
    res = run_core_command(args)
    if isinstance(res, dict) and res.get("success") and res.get("password"):
        return str(res["password"])
    return ""


def generate_mldsa65_keypair() -> Dict[str, Any]:
    """Generates ML-DSA-65 seed/verify keypair for REALITY via sentinel-core (cloudflare/circl)."""
    try:
        res = _ffi_call_json("SentinelGenerateMLDSA65Keys")
        if isinstance(res, dict) and res.get("success") and res.get("seed") and res.get("verify"):
            return res
        if isinstance(res, dict) and res.get("error"):
            return {"success": False, "error": str(res["error"])}
    except Exception as e:
        logger.debug("FFI generate_mldsa65_keypair error: %s", e)

    res = run_core_command(["mldsa65"])
    if isinstance(res, dict) and res.get("success") and res.get("seed") and res.get("verify"):
        return res
    return {"success": False, "error": (res.get("error") if isinstance(res, dict) else None) or "ML-DSA-65 generation failed"}


def generate_ech_keypair(server_name: str, fmt: str = "xray", output_path: str = "") -> Dict[str, Any]:
    """Generates RFC 9460 ECH keypair (xray, singbox, hysteria) via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelGenerateECHKeys", server_name or "", fmt or "xray", output_path or "")
        if isinstance(res, dict) and "success" in res:
            return res
    except Exception as e:
        logger.debug("FFI generate_ech_keypair error: %s", e)

    args = ["ech-keypair", "--server-name", server_name or "", "--format", fmt or "xray"]
    if output_path:
        args.extend(["--out", output_path])
    res = run_core_command(args)
    if isinstance(res, dict):
        return res
    return {"success": False, "error": "ECH keypair generation failed"}


def ensure_self_signed_cert(req: Dict[str, Any]) -> Dict[str, Any]:
    """Ensures or generates a self-signed TLS certificate via sentinel-core."""
    payload = json.dumps(req)
    try:
        res = _ffi_call_json("SentinelEnsureSelfSignedCert", payload)
        if isinstance(res, dict) and "success" in res:
            return res
    except Exception as e:
        logger.debug("FFI ensure_self_signed_cert error: %s", e)

    res = run_core_command(["cert-ensure"], input_data=payload)
    if isinstance(res, dict):
        return res
    return {"success": False, "error": "Certificate generation failed"}


def inspect_cert_status(req: Dict[str, Any]) -> Dict[str, Any]:
    """Inspects X.509 certificate status, fingerprint, SAN coverage, and expiry via sentinel-core."""
    payload = json.dumps(req)
    try:
        res = _ffi_call_json("SentinelInspectCertStatus", payload)
        if isinstance(res, dict) and "exists" in res:
            return res
    except Exception as e:
        logger.debug("FFI inspect_cert_status error: %s", e)

    res = run_core_command(["cert-status"], input_data=payload)
    if isinstance(res, dict):
        return res
    return {
        "exists": False,
        "valid": False,
        "fingerprint_sha256": "",
        "common_name": "",
        "sans": [],
        "key_matches": False,
        "expires_at": "",
        "days_left": 0,
        "is_expired": False,
        "needs_reissue": True,
        "reissue_reasons": ["Failed to inspect certificate via sentinel-core."],
    }


def encrypt_payload(data: str, secret: str) -> str:
    """Encrypts a payload with authenticated AEAD via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelEncrypt", data, secret)
        if isinstance(res, dict) and "payload" in res:
            return str(res["payload"])
    except Exception as e:
        logger.debug("FFI encrypt_payload error: %s", e)

    res = run_core_command(["encrypt", "--secret", secret, "--data", data])
    if isinstance(res, dict) and "payload" in res:
        return res["payload"]
    return ""


def decrypt_payload(encrypted_payload: str, secret: str) -> str:
    """Decrypts an authenticated AEAD payload via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelDecrypt", encrypted_payload, secret)
        if isinstance(res, dict) and "plaintext" in res:
            return str(res["plaintext"])
    except Exception as e:
        logger.debug("FFI decrypt_payload error: %s", e)

    res = run_core_command(["decrypt", "--secret", secret, "--payload", encrypted_payload])
    if isinstance(res, dict) and "plaintext" in res:
        return res["plaintext"]
    return ""


def register_warp_via_core() -> Optional[Dict[str, Any]]:
    """Registers a new Cloudflare WARP WireGuard profile via Go sentinel-core."""
    try:
        res = _ffi_call_json("SentinelRegisterWARP")
        if isinstance(res, dict) and res.get("success") is True:
            return {
                "private_key": res.get("private_key", ""),
                "public_key": res.get("public_key", ""),
                "address_v4": res.get("address_v4", ""),
                "address_v6": res.get("address_v6", ""),
                "peer_public_key": res.get("peer_public_key", ""),
                "endpoint": res.get("endpoint", ""),
                "reserved": list(res.get("reserved") or [0, 0, 0]),
            }
    except Exception as e:
        logger.debug("FFI register_warp_via_core error: %s", e)

    res = run_core_command(["warp-register"])
    if isinstance(res, dict) and res.get("success") is True:
        return {
            "private_key": res.get("private_key", ""),
            "public_key": res.get("public_key", ""),
            "address_v4": res.get("address_v4", ""),
            "address_v6": res.get("address_v6", ""),
            "peer_public_key": res.get("peer_public_key", ""),
            "endpoint": res.get("endpoint", ""),
            "reserved": list(res.get("reserved") or [0, 0, 0]),
        }
    return None


def cert_matches_domain_via_core(cert_path: str, domain: str) -> bool:
    """Checks PEM certificate CN / SAN (DNS & IP) coverage for domain via Go sentinel-core."""
    try:
        res = _ffi_call_json("SentinelCertMatchesDomain", str(cert_path or ""), str(domain or ""))
        if isinstance(res, dict) and "matches" in res:
            return bool(res["matches"])
    except Exception as e:
        logger.debug("FFI cert_matches_domain_via_core error: %s", e)

    res = run_core_command(["cert-matches", "--cert", str(cert_path or ""), "--domain", str(domain or "")])
    if isinstance(res, dict):
        return bool(res.get("matches", False))
    return False
