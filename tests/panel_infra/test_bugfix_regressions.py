"""Regression tests for BUG-03 (session disconnect sync), BUG-07 (healthcheck), and BUG-08.1 (2fa.log)."""

from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from backend.database import db_session, get_setting, set_setting
from backend.infra.healthcheck import DEFAULT_PANEL_PORT, resolve_healthcheck_target, run_healthcheck
from backend.main import _ensure_2fa_log_file, _is_direct_loopback_request, app, sync_session_events_loop
from backend.models import AuditLog


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def live_loopback_server():
    port = _free_port()
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="error",
        ws="none",
        server_header=False,
        proxy_headers=False,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                break
        except OSError:
            time.sleep(0.05)
    else:
        server.should_exit = True
        raise RuntimeError(f"Live Uvicorn server failed to bind on 127.0.0.1:{port}")

    try:
        yield base_url, port
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


@pytest.mark.asyncio
async def test_sync_session_events_disconnect_without_nameerror():
    """BUG-03: sync_session_events_loop must record disconnect events cleanly without referencing undefined `t`."""
    now_ts = int(time.time())
    disconnect_event = {
        "action": "disconnect",
        "core": "sing-box",
        "email": "user_alpha",
        "ip": "198.51.100.77",
        "timestamp": now_ts,
        "duration": "36 мин 2 сек",
    }

    sleep_calls = 0

    async def fake_sleep(_sec):
        nonlocal sleep_calls
        sleep_calls += 1
        if sleep_calls > 1:
            raise asyncio.CancelledError

    with (
        patch("backend.main.asyncio.sleep", side_effect=fake_sleep),
        patch("backend.sentinel_core_bridge.get_recent_session_events", return_value=[disconnect_event]),
        patch("backend.sentinel_core_bridge.get_active_sessions", return_value=[]),
        patch("backend.alerts.client_alerts.get_user_traffic_from_db", return_value=(1024, 2048)),
    ):
        await sync_session_events_loop()

    with db_session() as sess:
        row = sess.query(AuditLog).filter(AuditLog.action == "singbox_disconnect", AuditLog.target == "198.51.100.77").first()
        assert row is not None
        details = json.loads(row.details)
        assert details["username"] == "user_alpha"
        assert details["duration"] == "36 мин 2 сек"


def test_is_direct_loopback_request_rejects_non_loopback_and_forwarded_headers():
    assert _is_direct_loopback_request(SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), headers={})) is True
    assert _is_direct_loopback_request(SimpleNamespace(client=SimpleNamespace(host="::1"), headers={})) is True
    assert _is_direct_loopback_request(SimpleNamespace(client=SimpleNamespace(host="testclient"), headers={})) is False
    assert _is_direct_loopback_request(SimpleNamespace(client=SimpleNamespace(host="203.0.113.5"), headers={})) is False
    assert (
        _is_direct_loopback_request(
            SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), headers={"x-forwarded-for": "203.0.113.5"})
        )
        is False
    )


def test_healthz_endpoint_and_python_healthcheck(live_loopback_server, monkeypatch, tmp_path):
    """BUG-07: /healthz serves 200 for direct container loopback probes, stays stealthed remotely, and works on custom PANEL_PORT."""
    base_url, port = live_loopback_server
    orig_type = get_setting("decoy_type", "none")

    try:
        for mode in ("none", "drop"):
            set_setting("decoy_type", mode)
            with httpx.Client(base_url=base_url, timeout=5.0, follow_redirects=False) as http:
                ok_res = http.get("/healthz")
                assert ok_res.status_code == 200
                assert ok_res.json() == {"status": "ok"}

                if mode == "none":
                    proxied_res = http.get("/healthz", headers={"X-Forwarded-For": "203.0.113.25"})
                    assert proxied_res.status_code == 404

        with TestClient(app) as tc:
            set_setting("decoy_type", "none")
            tc_res = tc.get("/healthz")
            assert tc_res.status_code == 404

        config_dir = tmp_path / "config"
        config_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("PANEL_PORT", str(port))
        assert resolve_healthcheck_target(base_dir=tmp_path) == ("http", port)
        assert run_healthcheck(base_dir=tmp_path) == 0
    finally:
        set_setting("decoy_type", orig_type)


def test_resolve_healthcheck_target_reads_env_file_and_tls(monkeypatch, tmp_path):
    monkeypatch.delenv("PANEL_PORT", raising=False)
    config_dir = tmp_path / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    env_file = config_dir / ".env"
    env_file.write_text("# panel port\nPANEL_PORT=39212\n", encoding="utf-8")
    cert_file = config_dir / "cert.pem"
    key_file = config_dir / "key.pem"
    cert_file.write_text("dummy cert", encoding="utf-8")
    key_file.write_text("dummy key", encoding="utf-8")

    assert resolve_healthcheck_target(base_dir=tmp_path) == ("https", 39212)

    env_file.unlink()
    cert_file.unlink()
    assert resolve_healthcheck_target(base_dir=tmp_path) == ("http", DEFAULT_PANEL_PORT)


def test_ensure_2fa_log_file_creates_missing_log(tmp_path):
    """BUG-08.1: 2fa.log is initialized cleanly inside config directory before tailers connect."""
    created = _ensure_2fa_log_file(tmp_path)
    assert created == tmp_path / "2fa.log"
    assert created.is_file()
