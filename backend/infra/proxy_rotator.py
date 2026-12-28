import asyncio
import logging
import os
import sys
import tempfile
from typing import Optional, Tuple

_current_dir = os.path.dirname(os.path.abspath(__file__))
_panel_root = os.path.dirname(os.path.dirname(_current_dir))
if _panel_root not in sys.path:
    sys.path.insert(0, _panel_root)

from backend import sentinel_core_bridge

logger = logging.getLogger(__name__)


class SocksProxyRotator:
    """Thin backend facade delegating failover proxy discovery and tunnel lifecycle to Go sentinel-core."""

    def __init__(self):
        self._bin_dir = os.path.join(_panel_root, "bin")
        self._work_dir = os.path.join(tempfile.gettempdir(), "sentinel-panel-rotator")
        self._cache_file = os.path.join(_panel_root, "config", "cached_vpn_nodes.json")

    def _ensure_work_dir(self) -> str:
        os.makedirs(self._work_dir, exist_ok=True)
        return self._work_dir

    def _get_exclude_proxy_uri(self) -> str:
        for env_key in ("GITHUB_PROXY", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
            val = os.environ.get(env_key, "").strip()
            if val:
                return val
        return ""

    def stop_tunnel(self):
        sentinel_core_bridge.rotator_stop()

    async def refresh_cache_background(self):
        """Passively updates cached proxy URIs via Go sentinel-core without port scanning."""
        loop = asyncio.get_running_loop()
        excl = self._get_exclude_proxy_uri()
        saved = await loop.run_in_executor(
            None,
            lambda: sentinel_core_bridge.rotator_refresh_cache(self._cache_file, excl),
        )
        return saved

    async def get_working_proxy(self, target_host: str = "objects.githubusercontent.com") -> Optional[str]:
        loop = asyncio.get_running_loop()
        excl = self._get_exclude_proxy_uri()
        work_dir = self._ensure_work_dir()
        res = await loop.run_in_executor(
            None,
            lambda: sentinel_core_bridge.rotator_start(
                self._bin_dir,
                cache_file=self._cache_file,
                work_dir=work_dir,
                target_host=target_host,
                exclude_proxy_uri=excl,
            ),
        )
        if isinstance(res, dict) and res.get("success") and res.get("running"):
            return res.get("proxyUrl")
        return None

    async def start_tunnel_for_node(
        self,
        node_uri: str,
        port: int = 10818,
        target_host: str = "objects.githubusercontent.com",
    ) -> bool:
        loop = asyncio.get_running_loop()
        excl = self._get_exclude_proxy_uri()
        work_dir = self._ensure_work_dir()
        res = await loop.run_in_executor(
            None,
            lambda: sentinel_core_bridge.rotator_start_node(
                node_uri,
                self._bin_dir,
                cache_file=self._cache_file,
                work_dir=work_dir,
                port=port,
                target_host=target_host,
                exclude_proxy_uri=excl,
            ),
        )
        return bool(isinstance(res, dict) and res.get("success") and res.get("running"))

    async def test_proxy_alive(
        self,
        proxy_url: str,
        target_host: str = "objects.githubusercontent.com",
        target_port: int = 443,
        timeout: float = 4.0,
    ) -> Tuple[bool, float]:
        loop = asyncio.get_running_loop()
        timeout_ms = max(500, int(timeout * 1000))
        res = await loop.run_in_executor(
            None,
            lambda: sentinel_core_bridge.rotator_probe_proxy(
                proxy_url,
                target_host=target_host,
                target_port=int(target_port),
                timeout_ms=timeout_ms,
            ),
        )
        if isinstance(res, dict) and res.get("success"):
            return True, float(res.get("latencyMs", 0.0))
        return False, 999999.0


proxy_rotator = SocksProxyRotator()
