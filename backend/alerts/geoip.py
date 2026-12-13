import asyncio
import logging

_server_public_ip = None


async def get_geoip_info(ip: str) -> str:
    """Gets country, city, and ISP geolocation info for an IP address via sentinel-core."""
    try:
        from backend.sentinel_core_bridge import lookup_geoip

        info = await asyncio.to_thread(lookup_geoip, ip or "", 3000)
        if isinstance(info, dict) and info.get("summary"):
            return str(info["summary"])
    except Exception as e:
        from backend.infra.i18n import t, get_lang
        logging.warning(t("geoip_fetch_warning", lang=get_lang(), category="backend"), ip, e)
    from backend.infra.i18n import t, get_lang
    return t("status_unknown", lang=get_lang(), category="backend")


async def get_server_ip():
    """Gets the public IP of the host server via sentinel-core."""
    global _server_public_ip
    if _server_public_ip:
        return _server_public_ip
    try:
        from backend.sentinel_core_bridge import get_public_ip

        info = await asyncio.to_thread(get_public_ip, 0, "", "", 2500)
        if isinstance(info, dict):
            ip = str(info.get("ip") or "").strip()
            if ip:
                _server_public_ip = ip
                return _server_public_ip
    except Exception as e:
        logging.debug("get_server_ip via sentinel-core failed: %s", e)
    return "127.0.0.1"
