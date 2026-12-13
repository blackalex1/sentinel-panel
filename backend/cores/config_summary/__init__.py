"""Unified core config summary dispatcher backed by Go sentinel-core engine."""
from typing import Any, Dict, List, Optional

from backend.sentinel_core_bridge import summarize_core_config


def summarize_xray_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """Produce unified summary payload for Xray server config."""
    return summarize_core_config("xray", config)


def summarize_singbox_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """Produce unified summary payload for Sing-box server config."""
    return summarize_core_config("singbox", config)


def summarize_hysteria_config(
    config: Dict[str, Any],
    clients: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Produce unified summary payload for a single Hysteria 2 inbound config."""
    return summarize_core_config("hysteria", config, clients=clients)


__all__ = [
    "summarize_core_config",
    "summarize_xray_config",
    "summarize_singbox_config",
    "summarize_hysteria_config",
]
