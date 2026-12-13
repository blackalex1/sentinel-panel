import os
import sys
import json
import socket
import logging
import threading
import time
from pathlib import Path

try:
    import psutil
except ImportError:
    psutil = None

_cached_stats = {
    "cpu": 0.0,
    "mem": {"current": 0, "total": 0},
    "swap": {"current": 0, "total": 0, "percent": 0.0},
    "uptime": 0,
    "netIO": {"up": 0, "down": 0},
    "disk": {"current": 0, "total": 0, "percent": 0.0}
}
_boot_time = 0.0

def _stats_worker():
    global _cached_stats, _boot_time
    if psutil is None:
        return
    try:
        _boot_time = psutil.boot_time()
        psutil.cpu_percent(interval=None)
    except Exception:
        pass
    while True:
        try:
            cpu = psutil.cpu_percent(interval=None)
            mem = psutil.virtual_memory()
            try:
                swap = psutil.swap_memory()
                swap_dict = {"current": swap.used, "total": swap.total, "percent": swap.percent}
            except Exception:
                swap_dict = {"current": 0, "total": 0, "percent": 0.0}
            try:
                disk = psutil.disk_usage('/')
                disk_dict = {"current": disk.used, "total": disk.total, "percent": disk.percent}
            except Exception:
                disk_dict = {"current": 0, "total": 0, "percent": 0.0}
            net_io = psutil.net_io_counters()
            
            _cached_stats["cpu"] = cpu
            _cached_stats["mem"] = {"current": mem.used, "total": mem.total}
            _cached_stats["swap"] = swap_dict
            _cached_stats["disk"] = disk_dict
            _cached_stats["netIO"] = {"up": net_io.bytes_sent, "down": net_io.bytes_recv}
        except Exception as e:
            logging.error(f"Error in stats worker thread: {e}")
        time.sleep(2.0)

if psutil is not None:
    threading.Thread(target=_stats_worker, daemon=True).start()

logging.basicConfig(level=logging.INFO, format="%(asctime)s - [HostClient] - %(levelname)s - %(message)s")

SOCKET_PATH = "/var/run/sentinel/agent.sock"

class HostClient:
    def __init__(self, socket_path: str = SOCKET_PATH):
        self.socket_path = socket_path
        self.is_linux = sys.platform == "linux"
        self._mock_logged = False
        self._conn_failed_logged = False

    @property
    def allow_mock(self) -> bool:
        """Allows mock HostClient responses only in tests, non-Linux dev, or explicit opt-in."""
        if "pytest" in sys.modules:
            return True
        if not self.is_linux:
            return True
        return os.environ.get("SENTINEL_MOCK_HOST_AGENT", "").strip().lower() in ("1", "true", "yes")

    @property
    def is_mock(self) -> bool:
        if not self.is_linux:
            return True
        socket_exists = os.path.exists(self.socket_path)
        if not socket_exists:
            if not self._mock_logged:
                logging.info("HostClient is running in MOCK mode (socket file not found).")
                self._mock_logged = True
            return True
        else:
            if self._mock_logged:
                logging.info("HostClient socket detected, exiting MOCK mode.")
                self._mock_logged = False
            return False

    def _load_agent_token(self) -> str:
        env_tok = os.environ.get("SENTINEL_AGENT_TOKEN", "").strip()
        if env_tok:
            return env_tok
        token_path = Path(self.socket_path).parent / ".agent_token"
        if token_path.exists():
            try:
                return token_path.read_text(encoding="utf-8").strip()
            except Exception:
                pass
        return ""

    def _unavailable_response(self, *, mock_mode: bool) -> dict:
        """Returns an honest warning response when the host system service (sentinel-agent) is absent."""
        from backend.infra.i18n import t, get_lang
        lang = get_lang()
        msg = (
            t("host_agent_mock_unavailable", lang=lang, category="backend")
            if mock_mode
            else t("host_agent_unavailable", lang=lang, category="backend", socket=self.socket_path)
        )
        return {
            "success": False,
            "warning": True,
            "mock_mode": mock_mode,
            "agent_unavailable": True,
            "msg": msg,
        }

    def send_command(self, action: str, params: dict = None, timeout: float = 3.0) -> dict:
        if self.is_mock:
            return self._mock_response(action, params)

        try:
            client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            client.settimeout(timeout)
            client.connect(self.socket_path)
            
            # Reset connection failed log flag on success
            self._conn_failed_logged = False
            
            payload = {"action": action}
            token = self._load_agent_token()
            if token:
                payload["auth_token"] = token
            if params:
                payload.update(params)
                
            client.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            
            # Read response
            buffer = ""
            while True:
                data = client.recv(4096)
                if not data:
                    break
                buffer += data.decode("utf-8")
                if "\n" in buffer:
                    break
            
            client.close()
            
            if "\n" in buffer:
                line = buffer.split("\n", 1)[0]
                return json.loads(line)
            else:
                return {"success": False, "msg": "No valid response from agent"}
        except Exception as e:
            if not self._conn_failed_logged:
                logging.error(f"Failed to communicate with host agent over socket: {e}")
                self._conn_failed_logged = True
            if action == "reboot_system" and self.is_linux:
                def _do_reboot():
                    time.sleep(1)
                    os.system("sudo reboot || reboot")
                threading.Thread(target=_do_reboot, daemon=True).start()
                from backend.infra.i18n import t, get_lang
                return {"success": True, "msg": t("host_reboot_initiated", lang=get_lang(), category="backend")}
            from backend.infra.i18n import t, get_lang
            return {"success": False, "msg": t("host_agent_comm_error", lang=get_lang(), category="backend", error=str(e))}

    def _mock_response(self, action: str, params: dict = None) -> dict:
        mock_mode = self.allow_mock
        if action == "get_bbr_status":
            return {"success": True, "bbr_enabled": False, "mock_mode": mock_mode, "agent_unavailable": True}
        if action == "get_optimization_status":
            return {"success": True, "optimized": False, "mock_mode": mock_mode, "agent_unavailable": True}
        if action == "get_ipv6_status":
            return {"success": True, "ipv6_disabled": False, "supported": False, "mock_mode": mock_mode, "agent_unavailable": True}
        if action == "get_system_stats":
            # Try to get local stats using psutil if available
            stats = {
                "success": True,
                "cpu": 0.0,
                "mem": {"current": 0, "total": 0},
                "uptime": 0,
                "netIO": {"up": 0, "down": 0},
            }
            try:
                stats["cpu"] = _cached_stats["cpu"]
                if psutil is not None:
                    stats["mem"] = _cached_stats["mem"].copy()
                    stats["uptime"] = int(time.time() - _boot_time) if _boot_time else 0
                    stats["netIO"] = _cached_stats["netIO"].copy()
                else:
                    raise Exception("psutil not available")
            except Exception:
                stats["cpu"] = 15.4
                stats["mem"] = {"current": 1024 * 1024 * 512, "total": 1024 * 1024 * 2048}
                stats["uptime"] = 3600
                stats["netIO"] = {"up": 1234567, "down": 7654321}
            return stats
        if action == "get_warp_status":
            unavail = self._unavailable_response(mock_mode=mock_mode)
            return {
                "installed": False,
                "connected": False,
                "registration": None,
                "type": "free",
                "license": "",
                "socks_port": 40000,
                "quota": 0,
                "usage": 0,
                **unavail,
            }
        # Any host-mutating or control action without sentinel-agent must warn honestly and never fake success/enabled.
        return self._unavailable_response(mock_mode=mock_mode)

# Global client instance
host_client = HostClient()
