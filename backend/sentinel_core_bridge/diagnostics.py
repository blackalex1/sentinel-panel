import json
import logging
import os
import tempfile
from typing import Any, Dict, List, Optional

from backend.sentinel_core_bridge.ffi import (
    _ffi_call_json,
    run_core_command,
)

logger = logging.getLogger(__name__)


def check_proxies(
    proxies: List[str],
    target_host: str = "objects.githubusercontent.com",
    target_port: int = 443,
    use_tls: bool = True,
    timeout_ms: int = 3000,
    concurrency: int = 64,
) -> List[Dict[str, Any]]:
    """Checks a batch of proxies or share URIs concurrently via sentinel-core."""
    if not proxies:
        return []

    proxies_json = json.dumps(proxies)
    try:
        res = _ffi_call_json(
            "SentinelBatchCheckProxies",
            proxies_json,
            target_host,
            int(target_port),
            1 if use_tls else 0,
            int(timeout_ms),
            int(concurrency),
        )
        if isinstance(res, list):
            return res
    except Exception as e:
        logger.debug("FFI SentinelBatchCheckProxies error: %s", e)

    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write("\n".join(proxies))
        tmp_name = f.name

    try:
        args = [
            "check-proxies",
            "--file", tmp_name,
            "--target", target_host,
            "--port", str(target_port),
            "--timeout-ms", str(timeout_ms),
            "--concurrency", str(concurrency),
        ]
        if not use_tls:
            args.append("--tls=false")
        res = run_core_command(args)
        if isinstance(res, list):
            return res
    except Exception as e:
        logger.debug("CLI check-proxies error: %s", e)
    finally:
        try:
            os.remove(tmp_name)
        except Exception:
            pass

    return []


def ping_host(host: str, port: int = 443, timeout_ms: int = 3000) -> Dict[str, Any]:
    """Performs TCP handshake latency probe via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelPing", host, int(port), int(timeout_ms))
        if isinstance(res, dict) and "success" in res:
            return res
    except Exception as e:
        logger.debug("FFI ping_host error: %s", e)

    res = run_core_command(["ping", host, "--port", str(port), "--timeout-ms", str(timeout_ms)])
    if isinstance(res, dict):
        return res
    return {"success": False, "error": "failed to execute ping"}


def cert_pin_from_pem(cert_pem: str) -> Dict[str, Any]:
    """Extracts lowercase 64-char SHA-256 leaf certificate pin from PEM text via sentinel-core."""
    if not cert_pem or not str(cert_pem).strip():
        return {"success": False, "error": "certificate PEM cannot be empty"}
    try:
        res = _ffi_call_json("SentinelCertPinFromPEM", str(cert_pem))
        if isinstance(res, dict) and "success" in res:
            return res
    except Exception as e:
        logger.debug("FFI cert_pin_from_pem error: %s", e)

    tmp_name = ""
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".pem", delete=False, encoding="utf-8") as f:
            f.write(str(cert_pem))
            tmp_name = f.name
        res = run_core_command(["cert-pin", "--cert-file", tmp_name])
        if isinstance(res, dict) and "success" in res:
            return res
    except Exception as e:
        logger.debug("CLI cert_pin_from_pem error: %s", e)
    finally:
        if tmp_name:
            try:
                os.remove(tmp_name)
            except Exception:
                pass
    return {"success": False, "error": "failed to compute certificate pin"}


def fetch_cert_pin_sha256(
    address: str,
    port: int = 443,
    sni: str = "",
    timeout_ms: int = 5000,
) -> Dict[str, Any]:
    """Dials a TLS endpoint via sentinel-core and returns its leaf certificate SHA-256 pin."""
    addr = str(address or "").strip()
    if not addr:
        return {"success": False, "error": "address cannot be empty"}
    target_port = int(port or 443)
    target_sni = str(sni or "").strip()
    target_timeout = int(timeout_ms or 5000)

    try:
        res = _ffi_call_json("SentinelFetchCertPinSHA256", addr, target_port, target_sni, target_timeout)
        if isinstance(res, dict) and "success" in res:
            return res
    except Exception as e:
        logger.debug("FFI fetch_cert_pin_sha256 error: %s", e)

    args = ["cert-pin", "--addr", addr, "--port", str(target_port), "--timeout-ms", str(target_timeout)]
    if target_sni:
        args.extend(["--sni", target_sni])
    res = run_core_command(args)
    if isinstance(res, dict) and "success" in res:
        return res
    return {"success": False, "error": res.get("error", "failed to fetch TLS certificate pin") if isinstance(res, dict) else "failed to fetch TLS certificate pin"}


def batch_ping(targets: List[Dict[str, Any]], timeout_ms: int = 2500) -> List[Dict[str, Any]]:
    """Performs concurrent TCP handshake pings for multiple targets via sentinel-core."""
    if not targets:
        return []
    try:
        res = _ffi_call_json("SentinelBatchPing", json.dumps(targets), int(timeout_ms))
        if isinstance(res, list):
            return res
    except Exception as e:
        logger.debug("FFI batch_ping error: %s", e)
    return []


def proxy_ping(
    socks_port: int,
    auth_user: str = "",
    auth_pass: str = "",
    target_url: str = "",
    timeout_ms: int = 3000,
) -> Dict[str, Any]:
    """Performs HTTP connectivity and latency probe through a local SOCKS5 proxy via sentinel-core."""
    try:
        res = _ffi_call_json(
            "SentinelProxyPing",
            int(socks_port),
            str(auth_user or ""),
            str(auth_pass or ""),
            str(target_url or ""),
            int(timeout_ms),
        )
        if isinstance(res, dict) and "success" in res:
            return res
    except Exception as e:
        logger.debug("FFI proxy_ping error: %s", e)
    return {"success": False, "error": "proxy ping failed"}


def find_fastest_proxy(
    proxies: List[str],
    target_host: str = "objects.githubusercontent.com",
    target_port: int = 443,
    use_tls: bool = True,
    timeout_ms: int = 3000,
    concurrency: int = 32,
) -> Optional[Dict[str, Any]]:
    """Finds the fastest reachable proxy or share URI concurrently via sentinel-core."""
    if not proxies:
        return None
    try:
        res = _ffi_call_json(
            "SentinelFindFastestProxy",
            json.dumps(proxies),
            str(target_host),
            int(target_port),
            1 if use_tls else 0,
            int(timeout_ms),
            int(concurrency),
        )
        if isinstance(res, dict) and res.get("success") and res.get("proxyUrl"):
            return res
    except Exception as e:
        logger.debug("FFI find_fastest_proxy error: %s", e)

    checked = check_proxies(
        proxies,
        target_host=target_host,
        target_port=target_port,
        use_tls=use_tls,
        timeout_ms=timeout_ms,
        concurrency=concurrency,
    )
    alive = [r for r in checked if isinstance(r, dict) and r.get("success")]
    if not alive:
        return None
    alive.sort(key=lambda r: float(r.get("latencyMs", 999999.0)))
    return alive[0]


def get_public_ip(
    socks_port: int = 0,
    auth_user: str = "",
    auth_pass: str = "",
    timeout_ms: int = 3500,
) -> Dict[str, Any]:
    """Resolves public IP and GeoIP metadata (direct when socks_port<=0 or via SOCKS5) via sentinel-core."""
    try:
        res = _ffi_call_json(
            "SentinelGetPublicIP",
            int(socks_port),
            str(auth_user or ""),
            str(auth_pass or ""),
            int(timeout_ms),
        )
        if isinstance(res, dict):
            return res
    except Exception as e:
        logger.debug("FFI get_public_ip error: %s", e)
    return {"error": "failed to resolve public IP"}


def lookup_geoip(ip: str, timeout_ms: int = 3000) -> Dict[str, Any]:
    """Resolves country, city, and ISP metadata for an IP via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelLookupGeoIP", str(ip or ""), int(timeout_ms))
        if isinstance(res, dict) and "summary" in res:
            return res
    except Exception as e:
        logger.debug("FFI SentinelLookupGeoIP error: %s", e)
    res = run_core_command(["geoip", "--ip", str(ip or ""), "--timeout-ms", str(int(timeout_ms))])
    from backend.infra.i18n import t, get_lang
    return res if isinstance(res, dict) else {"success": False, "summary": t("status_unknown", lang=get_lang(), category="backend")}


def ping_icmp(host: str, timeout_ms: int = 3000) -> Dict[str, Any]:
    """Performs safe command-injection-free ICMP ping via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelPingICMP", str(host or ""), int(timeout_ms))
        if isinstance(res, dict) and "success" in res:
            return res
    except Exception as e:
        logger.debug("FFI SentinelPingICMP error: %s", e)
    res = run_core_command(["ping-icmp", "--host", str(host or ""), "--timeout-ms", str(int(timeout_ms))])
    return res if isinstance(res, dict) else {"success": False, "failureKind": "ping_error", "error": "Ping failed"}


def inspect_geo_files(geosite_path: str = "", geoip_path: str = "") -> Dict[str, Any]:
    """Parses geosite.dat and geoip.dat protobufs via sentinel-core."""
    try:
        res = _ffi_call_json("SentinelInspectGeoFiles", str(geosite_path or ""), str(geoip_path or ""))
        if isinstance(res, dict) and ("geositeCategories" in res or "geoipCountries" in res):
            return res
    except Exception as e:
        logger.debug("FFI SentinelInspectGeoFiles error: %s", e)
    res = run_core_command(["inspect-geo", "--geosite", str(geosite_path or ""), "--geoip", str(geoip_path or "")])
    return res if isinstance(res, dict) else {"success": False}


def test_outbound_transit_via_core(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Tests outbound connectivity end-to-end through an ephemeral Xray/Sing-box HTTP proxy via sentinel-core."""
    raw_json = json.dumps(payload or {})
    try:
        res = _ffi_call_json("SentinelTestOutboundTransit", raw_json)
        if isinstance(res, dict) and "success" in res:
            return res
    except Exception as e:
        logger.debug("FFI SentinelTestOutboundTransit error: %s", e)
    res = run_core_command(["transit-test"], input_data=raw_json)
    return res if isinstance(res, dict) else {"success": False, "failureKind": "connect_error", "error": "Transit test failed"}
