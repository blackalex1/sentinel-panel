"""Hysteria 2 configuration builder - powered by sentinel-core native compiler."""
import logging
import socket
import sys

from backend.sentinel_core_bridge import (
    collect_panel_settings,
    compile_panel_snapshot,
    resolve_dns_spec,
)
from backend.ssl.utils import SSL_CERT_PATH, SSL_KEY_PATH


def _pick_free_local_port(inbound_id: int, listen_port: int) -> int:
    """Allocate a non-colliding loopback TCP port for Hysteria trafficStats admin API."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = int(s.getsockname()[1])
            if port > 0:
                return port
    except Exception:
        pass
    return 10100 + ((int(inbound_id or 0) * 97 + int(listen_port or 0)) % 40000)


def generate_hysteria_config(inbound_id: int, port: int, clients: list, stream_settings: dict = None) -> dict:
    """Generates Hysteria 2 configuration JSON via sentinel-core panel adapter."""
    try:
        if "pytest" in sys.modules:
            try:
                from tests.core_verifier import get_free_port
                admin_port = get_free_port()
            except Exception:
                admin_port = _pick_free_local_port(inbound_id, port)
        else:
            admin_port = _pick_free_local_port(inbound_id, port)

        dns_spec = resolve_dns_spec(
            default_direct_server="https://8.8.8.8/dns-query",
            sanitize_direct_doh=False,
            custom_fallback_remote="https://dns.google/dns-query",
        )
        snapshot = {
            "targetCore": "hysteria2",
            "inbounds": [
                {
                    "id": inbound_id,
                    "port": port,
                    "protocol": "hysteria2",
                    "tag": f"inbound-{inbound_id}",
                    "core": "hysteria",
                    "enable": 1,
                    "adminPort": admin_port,
                    "streamSettings": stream_settings or {},
                    "clients": clients or [],
                }
            ],
            "settings": collect_panel_settings(include_hysteria_secrets=True),
            "overrideDnsSpec": dns_spec,
            "overrideAdminPort": admin_port,
        }
        res = compile_panel_snapshot(snapshot)
        if isinstance(res, dict) and res.get("error"):
            from backend.cores.hysteria.service import set_last_hysteria_error
            set_last_hysteria_error(str(res["error"]))
            logging.error("sentinel-core returned error compiling hysteria2 config: %s", res["error"])
            return {}
        return res if isinstance(res, dict) else {}
    except Exception as e:
        logging.error("Error compiling hysteria2 config via sentinel-core: %s", e)
        return {}


def ensure_hysteria_quic_and_log(config: dict) -> dict:
    """Helper to ensure hysteria config has quic and log structure."""
    if not isinstance(config, dict):
        return {}
    if "quic" not in config:
        config["quic"] = {"initStreamReceiveWindow": 8388608, "maxStreamReceiveWindow": 8388608}
    if "log" not in config:
        config["log"] = {"level": "debug"}
    return config
