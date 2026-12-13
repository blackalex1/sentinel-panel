import json
import logging
import os
import secrets
import tempfile
from typing import Any, Dict, List, Optional

from backend.sentinel_core_bridge.ffi import (
    _ffi_call_json,
    run_core_command,
)

logger = logging.getLogger(__name__)


def parse_json_or_dict(val: Any) -> Any:
    """Parses a JSON string into a Python container or returns the original container."""
    if isinstance(val, (dict, list)):
        return val
    if isinstance(val, str) and val.strip():
        try:
            return json.loads(val)
        except Exception:
            return {}
    return {}


def detect_best_engine(protocol: str, explicit_core: str = "auto") -> str:
    """Selects optimal outbound core engine ('sing-box' or 'xray') via sentinel-core."""
    res = _ffi_call_json("SentinelDetectBestEngine", protocol or "", explicit_core or "auto")
    if isinstance(res, dict) and res.get("engine"):
        return str(res["engine"])
    raise RuntimeError(f"sentinel-core SentinelDetectBestEngine failed for protocol={protocol!r}: {res}")


def detect_inbound_core(protocol: str, explicit_core: str = "") -> str:
    """Selects canonical server inbound core ('hysteria', 'singbox', or 'xray') via sentinel-core."""
    res = _ffi_call_json("SentinelDetectInboundCore", protocol or "", explicit_core or "")
    if isinstance(res, dict) and res.get("core"):
        return str(res["core"])
    raise RuntimeError(f"sentinel-core SentinelDetectInboundCore failed for protocol={protocol!r}: {res}")


def collect_panel_settings(include_hysteria_secrets: bool = False) -> Dict[str, Any]:
    """Collects runtime panel settings passed to Go snapshot compilation."""
    from backend.config import settings as app_settings
    from backend.database import get_setting, set_setting

    cfg: Dict[str, Any] = {
        "dnsPreset": get_setting("dns_preset") or "google",
        "dnsRemoteServer": get_setting("dns_remote_server") or "",
        "dnsDirectServer": get_setting("dns_direct_server") or "",
        "dnsStrategy": get_setting("dns_strategy") or "ipv4_only",
        "dnsCustomServers": get_setting("dns_custom_servers") or "",
        "panelPort": int(getattr(app_settings, "PANEL_PORT", 2053) or 2053),
        "decoyType": get_setting("decoy_type") or "",
        "decoyValue": get_setting("decoy_value") or "",
        "xrayLogLevel": get_setting("xray_loglevel") or "info",
        "singboxLogLevel": get_setting("singbox_loglevel") or "info",
        "hysteriaLogLevel": get_setting("hysteria_loglevel") or "debug",
        "xrayAccessLog": get_setting("xray_access_log") or "",
        "xrayErrorLog": get_setting("xray_error_log") or "",
    }
    try:
        from backend.cores.hysteria.paths import HYSTERIA_CERT_PATH, HYSTERIA_KEY_PATH
        cfg["hysteriaCertPath"] = str(HYSTERIA_CERT_PATH)
        cfg["hysteriaKeyPath"] = str(HYSTERIA_KEY_PATH)
    except Exception:
        pass
    try:
        from backend.config import BIN_DIR
        cand = os.path.abspath(str(BIN_DIR))
        if os.path.isabs(cand) and not cand.startswith(("\\\\", "//")):
            cfg["workDir"] = cand
    except Exception:
        pass
    if include_hysteria_secrets:
        try:
            import sys
            hy_cfg_mod = sys.modules.get("backend.cores.hysteria.config")
            if hy_cfg_mod is not None and hasattr(hy_cfg_mod, "SSL_CERT_PATH") and hasattr(hy_cfg_mod, "SSL_KEY_PATH"):
                cert_p, key_p = hy_cfg_mod.SSL_CERT_PATH, hy_cfg_mod.SSL_KEY_PATH
            else:
                from backend.ssl.utils import SSL_CERT_PATH as cert_p, SSL_KEY_PATH as key_p
            cfg["useHttps"] = bool(cert_p.exists() and key_p.exists())
        except Exception:
            cfg["useHttps"] = False
        secret_key = get_setting("hysteria_internal_secret")
        if not secret_key:
            secret_key = secrets.token_hex(24)
            set_setting("hysteria_internal_secret", secret_key)
        cfg["hysteriaInternalSecret"] = secret_key
    return cfg


def resolve_dns_spec(
    default_direct_server: str = "8.8.8.8",
    sanitize_direct_doh: bool = True,
    custom_fallback_remote: str = "https://1.1.1.1/dns-query",
) -> Dict[str, Any]:
    """Resolves unified DNS preset and strategy configuration via sentinel-core."""
    from backend.database import get_setting

    req = {
        "settings": {
            "dnsPreset": get_setting("dns_preset") or "google",
            "dnsRemoteServer": get_setting("dns_remote_server") or "",
            "dnsDirectServer": get_setting("dns_direct_server") or "",
            "dnsStrategy": get_setting("dns_strategy") or "ipv4_only",
            "dnsCustomServers": get_setting("dns_custom_servers") or "",
        },
        "defaultDirectServer": default_direct_server,
        "sanitizeDirectDoh": bool(sanitize_direct_doh),
        "customFallbackRemote": custom_fallback_remote,
    }
    res = _ffi_call_json("SentinelResolveDNSSpec", json.dumps(req))
    return res if isinstance(res, dict) else {}


def build_server_config(
    target_core: str,
    server_inbounds: List[Dict[str, Any]],
    routing: Optional[Dict[str, Any]] = None,
    clash_api: str = "",
    log_path: str = "",
    log_level: str = "",
    access_log: str = "",
    error_log: str = "",
    dns: Optional[Dict[str, Any]] = None,
    work_dir: str = "",
    strict_mode: bool = False,
) -> Dict[str, Any]:
    """Compiles server config directly from an AST ConfigSpec via sentinel-core."""
    spec: Dict[str, Any] = {
        "targetCore": target_core,
        "strictMode": bool(strict_mode),
        "serverInbounds": server_inbounds,
        "routing": routing or {},
        "clashApiAddress": clash_api,
        "logPath": log_path,
        "logLevel": log_level,
        "accessLog": access_log,
        "errorLog": error_log,
    }
    if work_dir:
        spec["workDir"] = str(work_dir)
    if dns:
        spec["dns"] = dns
    input_json = json.dumps(spec)

    try:
        res = _ffi_call_json("SentinelBuildServerConfig", input_json)
        if isinstance(res, dict):
            if "error" in res:
                return {"error": res["error"]}
            if "config" in res:
                cfg_str = res["config"]
                try:
                    return json.loads(cfg_str)
                except (json.JSONDecodeError, TypeError):
                    return {"raw": cfg_str}
    except Exception as e:
        logger.debug("FFI build_server_config error: %s", e)

    return run_core_command(["compile-server"], input_data=input_json)


def compile_panel_snapshot(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """Compiles a complete server configuration from a panel DB snapshot via sentinel-core."""
    input_json = json.dumps(snapshot)
    try:
        res = _ffi_call_json("SentinelCompilePanelServerConfig", input_json)
        if isinstance(res, dict):
            if res.get("error"):
                return {"error": res["error"]}
            if "config" in res:
                cfg_str = res["config"]
                try:
                    return json.loads(cfg_str)
                except (json.JSONDecodeError, TypeError):
                    return {"raw": cfg_str}
    except Exception as e:
        logger.debug("FFI compile_panel_snapshot error: %s", e)

    res = run_core_command(["panel-compile"], input_data=input_json)
    if isinstance(res, dict) and "config" in res and isinstance(res["config"], str):
        try:
            return json.loads(res["config"])
        except Exception:
            pass
    return res if isinstance(res, dict) else {}


def _build_panel_snapshot(
    target_core: str = "",
    db_readers: Optional[Dict[str, Any]] = None,
    *,
    include_hysteria_secrets: bool = False,
) -> Dict[str, Any]:
    from backend.database import get_all_inbounds, get_clients_for_inbound, get_all_outbounds, get_all_routing_rules

    readers = db_readers or {}
    get_inbounds_fn = readers.get("get_all_inbounds") or get_all_inbounds
    get_clients_fn = readers.get("get_clients_for_inbound") or get_clients_for_inbound
    get_outbounds_fn = readers.get("get_all_outbounds") or get_all_outbounds
    get_rules_fn = readers.get("get_all_routing_rules") or get_all_routing_rules

    inbounds_raw = get_inbounds_fn() or []
    outbounds_raw = get_outbounds_fn() or []
    rules_raw = get_rules_fn() or []

    norm_core = str(target_core or "").lower().strip()
    inbounds_snap = []
    for ib in inbounds_raw:
        ib_entry = dict(ib)
        ib_entry["clients"] = get_clients_fn(ib["id"]) if get_clients_fn else []
        if norm_core in ("singbox", "sing-box") and ib.get("protocol") == "hysteria2" and ib.get("enable", 1):
            ss = parse_json_or_dict(ib.get("stream_settings"))
            hy = ss.get("hysteria") or {} if isinstance(ss, dict) else {}
            cm = str(hy.get("certMode") or "self").strip().lower()
            if cm == "self" and not (hy.get("certPath") and hy.get("keyPath")):
                from backend.cores.hysteria.core import generate_self_signed_cert
                generate_self_signed_cert()
        inbounds_snap.append(ib_entry)

    return {
        "targetCore": target_core,
        "inbounds": inbounds_snap,
        "outbounds": list(outbounds_raw),
        "routingRules": list(rules_raw),
        "settings": collect_panel_settings(include_hysteria_secrets=include_hysteria_secrets),
    }


def compile_node_server_config(target_core: str, db_readers: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Reads panel DB state and delegates complete config compilation to sentinel-core."""
    try:
        norm_core = str(target_core or "").lower().strip()
        snapshot = _build_panel_snapshot(
            target_core,
            db_readers=db_readers,
            include_hysteria_secrets=(norm_core in ("hysteria", "hysteria2", "hy2")),
        )
        return compile_panel_snapshot(snapshot)
    except Exception as e:
        logger.exception("Error compiling server config via sentinel-core: %s", e)
        return {}


def plan_panel_reconcile(db_readers: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Computes full core active flags, compiled configs, SHA-256 hashes, and API endpoints via Go sentinel-core."""
    try:
        snapshot = _build_panel_snapshot("", db_readers=db_readers, include_hysteria_secrets=True)
        payload = json.dumps(snapshot)
        res = _ffi_call_json("SentinelPlanPanelReconcile", payload)
        if isinstance(res, dict) and res.get("success"):
            return res
        cli_res = run_core_command(["panel-reconcile"], input_data=payload)
        if isinstance(cli_res, dict) and cli_res.get("success"):
            return cli_res
    except Exception as e:
        logger.exception("Error planning panel reconcile via sentinel-core: %s", e)
    return {"success": False, "active_cores": {"xray": False, "singbox": False, "hysteria": False}}


def build_failover_client_config(
    profiles: List[Dict[str, Any]],
    socks_port: int = 10808,
    http_port: int = 10809,
    health_url: str = "https://api.telegram.org",
    target_core: str = "singbox",
) -> Optional[str]:
    """Generates complete Sing-box or Xray client JSON config with multi-node failover via sentinel-core."""
    if not profiles:
        return None
    core_name = "singbox" if str(target_core or "").lower() in ("", "singbox", "sing-box") else str(target_core).lower()
    profiles_json = json.dumps(profiles)
    try:
        res = _ffi_call_json("SentinelBuildFailoverClientConfig", profiles_json, core_name, int(socks_port), int(http_port), health_url)
        if isinstance(res, dict) and res.get("configJson"):
            return res["configJson"]
    except Exception as e:
        logger.debug("FFI SentinelBuildFailoverClientConfig error: %s", e)

    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8") as f:
        f.write(profiles_json)
        tmp_name = f.name
    try:
        args = ["build-failover", "--file", tmp_name, "--core", core_name, "--socks", str(socks_port), "--http", str(http_port), "--url", health_url]
        res = run_core_command(args, parse_json=False)
        if res and isinstance(res, str) and ("inbounds" in res or "outbounds" in res):
            return res
    finally:
        try:
            os.remove(tmp_name)
        except Exception:
            pass
    return None


def build_client_config(
    target_core: str,
    server_node: Dict[str, Any],
    http_port: int = 0,
    socks_port: int = 0,
    listen_address: str = "127.0.0.1",
    log_level: str = "warning",
    work_dir: str = "",
    routing: Optional[Dict[str, Any]] = None,
    dns: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Compiles a complete client configuration for Xray or Sing-box via sentinel-core AST engine."""
    core_norm = "singbox" if str(target_core or "").lower() in ("", "singbox", "sing-box") else str(target_core).lower()
    spec: Dict[str, Any] = {
        "targetCore": core_norm,
        "logLevel": log_level,
        "serverNode": server_node,
        "routing": routing if routing is not None else {"defaultAction": "proxy", "rules": []},
    }
    if dns:
        spec["dns"] = dns
    if work_dir:
        spec["workDir"] = work_dir
    if http_port or socks_port:
        spec["clientInbound"] = {
            "mode": "system_proxy",
            "listenAddress": listen_address,
            "httpPort": int(http_port or 0),
            "socksPort": int(socks_port or 0),
        }

    res = _ffi_call_json("SentinelBuildConfig", json.dumps(spec))
    if isinstance(res, dict) and res.get("configJson"):
        return json.loads(res["configJson"])
    err = res.get("error") if isinstance(res, dict) else "SentinelBuildConfig returned empty result"
    raise RuntimeError(f"sentinel-core BuildClientConfig failed: {err}")
