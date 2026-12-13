"""Thin client share-link and Mihomo (Clash Meta) exporter backed by Go sentinel-core."""

import ipaddress
import re
import socket
from urllib.parse import urlparse

from backend.config import CONFIG_DIR
import backend.cores.hysteria
from backend.sentinel_core_bridge import build_client_share
from backend.ssl.utils import SSL_CERT_PATH


def get_lan_ip() -> str:
    """Определяет локальный IP-адрес сетевой карты в локальной сети."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def get_base_host(host_url: str) -> str:
    """Извлекает IP или домен из URL. Если это localhost или 127.0.0.1, заменяет на реальный локальный IP."""
    if not host_url:
        return get_lan_ip()
    raw = str(host_url).strip()
    if "://" not in raw:
        candidate = raw.strip("[]")
        try:
            ip_obj = ipaddress.ip_address(candidate)
            if ip_obj.is_loopback or ip_obj.is_unspecified:
                return get_lan_ip()
            return candidate
        except ValueError:
            pass
        raw = "http://" + raw
    parsed = urlparse(raw)
    try:
        h = parsed.hostname or ""
    except ValueError:
        h = ""
    if not h or h in ("127.0.0.1", "localhost", "0.0.0.0", "::1", "::") or not re.match(r"^[a-zA-Z0-9.\-_\[\]:]+$", h):
        return get_lan_ip()
    return h


def build_client_share_data(inbound: dict, client: dict, host_url: str) -> dict:
    """Builds share URI(s), Mihomo proxy map, and Mihomo YAML via sentinel-core."""
    host = get_base_host(host_url) or host_url
    req = {
        "inbound": inbound or {},
        "client": client or {},
        "host": host,
        "defaultCertPath": str(CONFIG_DIR / "cert.pem"),
        "hysteriaCertPath": str(backend.cores.hysteria.HYSTERIA_CERT_PATH),
        "hysteriaKeyPath": str(backend.cores.hysteria.HYSTERIA_KEY_PATH),
        "sslCertPath": str(SSL_CERT_PATH),
    }
    return build_client_share(req)


def get_client_links(inbound: dict, client: dict, host_url: str) -> list:
    """Генерирует ссылки для подключения через единый Go-движок sentinel-core."""
    res = build_client_share_data(inbound, client, host_url)
    links = res.get("links") if isinstance(res, dict) else []
    return list(links) if isinstance(links, list) else []


def get_client_mihomo_proxy(inbound: dict, client: dict, host_url: str) -> dict:
    """Генерирует словарь конфигурации узла для Mihomo (Clash Meta) через sentinel-core."""
    res = build_client_share_data(inbound, client, host_url)
    proxy = res.get("mihomoProxy") if isinstance(res, dict) else {}
    return dict(proxy) if isinstance(proxy, dict) else {}


def get_client_mihomo_yaml(inbound: dict, client: dict, host_url: str) -> str:
    """Возвращает сгенерированный прокси-узел в формате YAML блоком proxies: через sentinel-core."""
    res = build_client_share_data(inbound, client, host_url)
    yaml_str = res.get("mihomoYaml") if isinstance(res, dict) else ""
    return str(yaml_str or "")
