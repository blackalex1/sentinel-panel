"""Deterministic Docker healthcheck probe matching active panel port and TLS state."""

from __future__ import annotations

import json
import os
import ssl
import sys
import urllib.request
from pathlib import Path

DEFAULT_PANEL_PORT = 2053


def _read_env_panel_port(env_path: Path) -> int | None:
    if not env_path.is_file():
        return None
    try:
        for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            if key.strip() == "PANEL_PORT":
                cleaned = val.strip().strip('"').strip("'")
                if cleaned.isdigit():
                    port = int(cleaned)
                    if 1 <= port <= 65535:
                        return port
    except OSError:
        return None
    return None


def resolve_healthcheck_target(base_dir: Path | None = None) -> tuple[str, int]:
    """Resolve active scheme (http/https) and port from panel configuration."""
    root = base_dir or Path(__file__).resolve().parent.parent.parent
    config_dir = root / "config"

    env_port = os.environ.get("PANEL_PORT", "").strip()
    if env_port.isdigit() and 1 <= int(env_port) <= 65535:
        port = int(env_port)
    else:
        file_port = _read_env_panel_port(config_dir / ".env")
        port = file_port if file_port is not None else DEFAULT_PANEL_PORT

    use_tls = (config_dir / "cert.pem").is_file() and (config_dir / "key.pem").is_file()
    scheme = "https" if use_tls else "http"
    return scheme, port


def run_healthcheck(base_dir: Path | None = None, timeout: float = 4.0) -> int:
    """Execute healthcheck probe against local /healthz and return process exit code."""
    scheme, port = resolve_healthcheck_target(base_dir)
    url = f"{scheme}://127.0.0.1:{port}/healthz"
    ctx = None
    if scheme == "https":
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            if resp.status != 200:
                return 1
            payload = json.loads(resp.read().decode("utf-8"))
            return 0 if isinstance(payload, dict) and payload.get("status") == "ok" else 1
    except Exception:
        return 1


if __name__ == "__main__":
    sys.exit(run_healthcheck())
