"""Unified Sentinel-Core Bridge for Sentinel Updater.

Reuses backend.sentinel_core_bridge directly so FFI and CLI handling live in one canonical place.
"""

from __future__ import annotations

import os
import sys
from typing import Any, Dict, List, Optional

_core_dir = os.path.dirname(os.path.abspath(__file__))
_updater_dir = os.path.dirname(_core_dir)
_project_root = os.path.dirname(_updater_dir)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from backend.sentinel_core_bridge import (  # noqa: E402
    build_failover_client_config as _backend_build_failover,
    check_proxies as _backend_check_proxies,
    get_sentinel_lib,
    parse_proxy_uri as _backend_parse_proxy_uri,
    parse_subscription as _backend_parse_subscription,
)


def parse_proxy_uri(raw_uri: str) -> Optional[Dict[str, Any]]:
    res = _backend_parse_proxy_uri(raw_uri)
    return res if isinstance(res, dict) and "error" not in res else None


def parse_subscription(content: str) -> List[Dict[str, Any]]:
    if not content or not content.strip():
        return []
    return _backend_parse_subscription(content) or []


def batch_check_proxies(
    proxies: List[str],
    target_host: str = "objects.githubusercontent.com",
    target_port: int = 443,
    use_tls: bool = True,
    timeout_ms: int = 2500,
    concurrency: int = 32,
) -> List[Dict[str, Any]]:
    if not proxies:
        return []
    return _backend_check_proxies(
        proxies,
        target_host=target_host,
        target_port=target_port,
        use_tls=use_tls,
        timeout_ms=timeout_ms,
        concurrency=concurrency,
    )


def build_failover_client_config(
    profiles: List[Dict[str, Any]],
    target_core: str = "singbox",
    socks_port: int = 10818,
    http_port: int = 10819,
    health_url: str = "https://objects.githubusercontent.com",
) -> Optional[Dict[str, Any]]:
    if not profiles:
        return None
    cfg_str = _backend_build_failover(
        profiles,
        socks_port=socks_port,
        http_port=http_port,
        health_url=health_url,
        target_core=target_core,
    )
    return {"configJson": cfg_str} if cfg_str else None


__all__ = [
    "get_sentinel_lib",
    "parse_proxy_uri",
    "parse_subscription",
    "batch_check_proxies",
    "build_failover_client_config",
]
