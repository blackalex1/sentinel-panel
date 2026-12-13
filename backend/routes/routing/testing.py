import asyncio
import json
from fastapi import APIRouter, Request

from backend.auth import check_auth, decoy_response
from backend.config import XRAY_BIN_PATH, SINGBOX_BIN_PATH, HYSTERIA_BIN_PATH as CONFIG_HYSTERIA_BIN_PATH
from backend.cores.hysteria.paths import HYSTERIA_BIN_PATH as CORE_HYSTERIA_BIN_PATH
from backend.database import get_outbound_by_id
from backend.infra.i18n import t, get_lang

router = APIRouter()


def extract_address_port(protocol: str, settings: dict, stream_settings: dict = None) -> tuple:
    from backend.sentinel_core_bridge import outbound_spec_to_server_profile
    profile = outbound_spec_to_server_profile(protocol, settings, stream_settings)
    return profile.get("address"), profile.get("port")


def system_ping(host: str, timeout: float = 3.0, lang: str = "ru") -> dict:
    """Runs safe OS ICMP ping via sentinel-core and maps structured errors to UI messages."""
    from backend.sentinel_core_bridge import ping_icmp

    res = ping_icmp(host or "", int(max(1, timeout * 1000)))
    if res.get("success"):
        return {"success": True, "ping": res.get("ping", 0.0)}

    kind = res.get("failureKind") or ""
    err_msg = res.get("error") or ""
    if kind == "address_not_specified":
        return {"success": False, "msg": t("testing_address_not_specified", lang=lang, category="backend")}
    if kind == "cannot_determine_address":
        return {"success": False, "msg": t("testing_cannot_determine_address", lang=lang, category="backend")}
    if kind == "ping_not_installed":
        return {"success": False, "msg": t("testing_ping_not_installed", lang=lang, category="backend", error=err_msg)}
    if kind == "timeout":
        return {"success": False, "msg": t("testing_timeout", lang=lang, category="backend")}
    if kind == "host_unreachable":
        return {"success": False, "msg": t("testing_host_unreachable", lang=lang, category="backend")}
    return {"success": False, "msg": t("testing_ping_error", lang=lang, category="backend", error=err_msg)}


def tcp_ping(host: str, port: int, timeout: float = 4.0, lang: str = "ru") -> dict:
    if not host or port is None:
        return {"success": False, "msg": t("testing_address_or_port_not_specified", lang=lang, category="backend")}

    try:
        from backend.sentinel_core_bridge import ping_host
        res = ping_host(host, int(port), int(timeout * 1000))
        if res.get("success"):
            return {"success": True, "ping": round(float(res.get("latencyMs", 0.0)), 2)}
        err = res.get("error") or t("testing_timeout", lang=lang, category="backend")
        return {"success": False, "msg": t("testing_connection_error", lang=lang, category="backend", error=err)}
    except Exception as e:
        return {"success": False, "msg": t("testing_connection_error", lang=lang, category="backend", error=str(e))}


def _resolve_hysteria_bin_path() -> str:
    """Returns a runnable Hysteria 2 binary path (>1 KiB stub threshold), preferring the arch-specific binary."""
    for candidate in (CORE_HYSTERIA_BIN_PATH, CONFIG_HYSTERIA_BIN_PATH):
        try:
            if candidate and candidate.is_file() and candidate.stat().st_size > 1024:
                return str(candidate)
        except OSError:
            continue
    return ""


def test_outbound_transit(
    protocol: str,
    settings: dict,
    stream_settings: dict = None,
    core: str = "auto",
    lang: str = "ru",
    **kwargs,
) -> dict:
    """Runs ephemeral client transit health check via sentinel-core and maps result to UI response."""
    from backend.sentinel_core_bridge import detect_best_engine, test_outbound_transit_via_core

    core_norm = str(core or "auto").strip().lower()
    target_engine = detect_best_engine(protocol, core)
    if target_engine == "sing-box" and core_norm not in ("hysteria", "hysteria2", "hy2"):
        from backend.cores.singbox import ensure_singbox_installed
        try:
            ensure_singbox_installed()
        except Exception:
            pass

    hysteria_bin = _resolve_hysteria_bin_path()
    wait_ms = 6000 if (protocol or "").strip().lower() in ("hysteria2", "hy2") or core_norm in ("hysteria", "hysteria2", "hy2") else 4000

    res = test_outbound_transit_via_core({
        "protocol": protocol,
        "settings": settings or {},
        "streamSettings": stream_settings or {},
        "core": core or "auto",
        "xrayBinPath": str(XRAY_BIN_PATH),
        "singboxBinPath": str(SINGBOX_BIN_PATH),
        "hysteriaBinPath": hysteria_bin,
        "timeoutMs": 5000,
        "waitMs": wait_ms,
    })

    core_name = res.get("core") or ("Sing-box" if target_engine == "sing-box" else "Xray")
    if res.get("success"):
        ping_val = float(res.get("ping", 0.0))
        return {
            "success": True,
            "ping": round(ping_val, 2),
            "msg": t("testing_transit_working", lang=lang, category="backend", core=core_name, latency=round(ping_val, 1)),
            "core": core_name,
        }

    detail = str(res.get("detail") or "").strip()
    detail_msg = f": {detail}" if detail else ""
    kind = res.get("failureKind") or "connect_error"
    err = str(res.get("error") or "Connection timeout")

    if kind == "config_error":
        return {"success": False, "msg": t("testing_create_test_file_error", lang=lang, category="backend", error=err)}
    if kind == "launch_failed":
        return {"success": False, "msg": f"{t('testing_launch_core_failed', lang=lang, category='backend', core=core_name)}{detail_msg}"}
    if kind == "http_502":
        return {"success": False, "msg": f"{t('testing_gateway_error_502', lang=lang, category='backend', core=core_name)}{detail_msg}"}
    if kind == "http_504":
        return {"success": False, "msg": f"{t('testing_gateway_timeout_504', lang=lang, category='backend', core=core_name)}{detail_msg}"}
    if kind == "unexpected_status":
        status = res.get("statusCode") or 0
        return {"success": False, "msg": f"{t('testing_unexpected_status', lang=lang, category='backend', status=status, core=core_name)}{detail_msg}"}
    return {"success": False, "msg": f"{t('testing_transit_check_error', lang=lang, category='backend', error=err, core=core_name)}{detail_msg}"}


async def _probe_direct_http_urls(urls: tuple[str, ...], timeout: float, lang: str) -> dict:
    """Probes direct HTTPS reachability with strict TLS certificate verification."""
    import time
    import httpx

    start_time = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout, verify=True) as client:
            resp = None
            for direct_url in urls:
                try:
                    resp = await client.get(direct_url)
                    if resp.status_code in (200, 204):
                        break
                except Exception:
                    continue
        latency = (time.perf_counter() - start_time) * 1000
        if resp and resp.status_code in (200, 204):
            return {"success": True, "ping": round(latency, 2), "msg": t("testing_direct_working", lang=lang, category="backend")}
        status_code = resp.status_code if resp else 0
        return {"success": False, "msg": t("testing_unexpected_status_simple", lang=lang, category="backend", status=status_code)}
    except Exception as e:
        return {"success": False, "msg": t("testing_connection_exception", lang=lang, category="backend", error=str(e))}


async def _execute_outbound_test(
    *,
    protocol: str,
    settings: dict,
    stream_settings: dict,
    test_type: str,
    core: str,
    lang: str,
    direct_urls: tuple[str, ...],
    direct_timeout: float,
    addr_error_key: str,
    addr_port_error_key: str,
) -> dict:
    if protocol == "blackhole":
        return {"success": True, "ping": 0, "msg": t("testing_blackhole_active", lang=lang, category="backend")}

    if test_type == "http":
        if protocol == "freedom":
            return await _probe_direct_http_urls(direct_urls, timeout=direct_timeout, lang=lang)
        if core and core != "auto":
            return await asyncio.to_thread(test_outbound_transit, protocol, settings, stream_settings, core=core)
        return await asyncio.to_thread(test_outbound_transit, protocol, settings, stream_settings)

    if protocol == "freedom":
        res = await asyncio.to_thread(tcp_ping, "8.8.8.8", 53, 3.0)
        if res["success"]:
            return {"success": True, "ping": res["ping"], "msg": t("testing_direct_available", lang=lang, category="backend")}
        return {"success": False, "msg": t("testing_direct_unavailable", lang=lang, category="backend", error=res["msg"])}

    host, port = extract_address_port(protocol, settings, stream_settings)
    if protocol.lower() in ("hysteria", "hysteria2", "hy2", "tuic", "wireguard"):
        if not host:
            return {"success": False, "msg": t(addr_error_key, lang=lang, category="backend")}
        return await asyncio.to_thread(system_ping, host)

    if not host or not port:
        return {"success": False, "msg": t(addr_port_error_key, lang=lang, category="backend")}
    return await asyncio.to_thread(tcp_ping, host, port)


@router.post("/api/routing/outbounds/test")
async def test_outbound_api(request: Request, payload: dict):
    """Tests an outbound connectivity without saving it (TCP ping or HTTP transit proxy check)."""
    if not check_auth(request):
        return decoy_response()

    lang = get_lang(request)
    protocol = payload.get("protocol", "").strip()
    settings = payload.get("settings", {})
    stream_settings = payload.get("streamSettings", {})
    flat_values = payload.get("flatValues")
    if isinstance(flat_values, dict) and flat_values and not settings and not stream_settings:
        from backend.sentinel_core_bridge import normalize_outbound_payload
        norm = normalize_outbound_payload(protocol, flat_values=flat_values)
        if isinstance(norm, dict) and norm.get("success"):
            settings = norm.get("settings") or {}
            stream_settings = norm.get("streamSettings") or {}
    test_type = payload.get("test_type", "tcp").strip().lower()
    core = payload.get("core") or payload.get("engine") or "auto"

    return await _execute_outbound_test(
        protocol=protocol,
        settings=settings,
        stream_settings=stream_settings,
        test_type=test_type,
        core=core,
        lang=lang,
        direct_urls=("https://cp.cloudflare.com/generate_204", "https://www.gstatic.com/generate_204"),
        direct_timeout=4.0,
        addr_error_key="testing_cannot_determine_address_proto",
        addr_port_error_key="testing_cannot_determine_address_port_proto",
    )


@router.post("/api/routing/outbounds/test/{id}")
async def test_outbound_by_id_api(request: Request, id: int, test_type: str = "tcp", core: str = "auto"):
    """Tests a saved outbound connectivity by database configuration ID."""
    if not check_auth(request):
        return decoy_response()

    lang = get_lang(request)
    ob = get_outbound_by_id(id)
    if not ob:
        return {"success": False, "msg": t("testing_outbound_not_found", lang=lang, category="backend")}

    protocol = ob.get("protocol", "")
    ob_core = ob.get("core") or ob.get("engine")
    if core == "auto" and ob_core:
        core = ob_core

    try:
        settings = json.loads(ob.get("settings") or "{}")
    except Exception:
        settings = {}
    try:
        stream_settings = json.loads(ob.get("stream_settings") or "{}")
    except Exception:
        stream_settings = {}

    return await _execute_outbound_test(
        protocol=protocol,
        settings=settings,
        stream_settings=stream_settings,
        test_type=test_type.strip().lower(),
        core=core,
        lang=lang,
        direct_urls=("https://www.gstatic.com/generate_204",),
        direct_timeout=3.0,
        addr_error_key="testing_cannot_determine_address",
        addr_port_error_key="testing_cannot_determine_address_port",
    )


@router.post("/api/routing/outbounds/generate-warp")
async def generate_warp_api(request: Request):
    """Registers and generates a Cloudflare WARP account profile config."""
    if not check_auth(request):
        return decoy_response()

    lang = get_lang(request)
    from backend.sentinel_core_bridge import register_warp_via_core
    res = await asyncio.to_thread(register_warp_via_core)
    if not res:
        return {"success": False, "msg": t("testing_warp_register_failed", lang=lang, category="backend")}
    return {"success": True, "obj": res}
