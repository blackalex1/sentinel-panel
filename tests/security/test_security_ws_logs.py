import pytest
from starlette.websockets import WebSocketDisconnect
from backend.auth.sessions import ACTIVE_SESSIONS
from backend.database import add_session_db
from backend.infra.log_streamer import push_log_line


def test_ws_logs_unauthorized_rejected(client):
    """
    Проверка, что неавторизованные WebSocket-подключения к логам немедленно отклоняются.
    """
    for core in ("xray", "singbox", "hysteria"):
        with pytest.raises(WebSocketDisconnect) as excinfo:
            with client.websocket_connect(f"/api/{core}/logs/ws"):
                pass
        # Connection closed due to unauthorized policy violation
        assert excinfo.value.code in (1008, 4401, 1000)


def test_ws_logs_authorized_streaming(client):
    """
    Проверка, что авторизованный пользователь получает стрим логов через WebSocket.
    """
    from backend.infra.log_streamer import _subscribers

    sess_id = "test_ws_stream_session_12345"
    add_session_db(sess_id, "admin", 7)
    ACTIVE_SESSIONS.add(sess_id)
    client.cookies.set("session_id", sess_id)

    for core in ("xray", "hysteria", "singbox"):
        before_count = len(_subscribers[core])
        with client.websocket_connect(f"/api/{core}/logs/ws") as ws:
            assert len(_subscribers[core]) == before_count + 1
            # Push live test line
            push_log_line(core, f"TEST_LIVE_STREAM_LINE_{core}")
            msg = ws.receive_json()
            assert "event" in msg
        assert len(_subscribers[core]) == before_count


def test_version_endpoints_do_not_block_event_loop(monkeypatch):
    """Verify /api/*/version offloads slow sync HTTP work off the asyncio event loop."""
    import asyncio
    import time
    from fastapi import Request
    import backend.routes.hysteria as hysteria_pkg
    import backend.routes.hysteria.version as hy_ver
    import backend.routes.xray as xray_pkg
    import backend.routes.xray.version as xr_ver
    import backend.routes.singbox as singbox_pkg
    import backend.routes.singbox.version as sb_ver

    def slow_sync(*_args, **_kwargs):
        time.sleep(0.2)
        return {"version": "v1.0.0", "download_url": "https://example.com/core", "is_prerelease": False}

    monkeypatch.setattr(hysteria_pkg, "check_auth", lambda r: True)
    monkeypatch.setattr(xray_pkg, "check_auth", lambda r: True)
    monkeypatch.setattr(singbox_pkg, "check_auth", lambda r: True)
    monkeypatch.setattr(hy_ver, "get_latest_hysteria_version_info", slow_sync)
    monkeypatch.setattr(hy_ver, "get_hysteria_releases", lambda **kw: [])
    monkeypatch.setattr(hy_ver, "get_installed_hysteria_version", lambda: "v1.0.0")
    monkeypatch.setattr(xr_ver, "get_latest_xray_version_info", slow_sync)
    monkeypatch.setattr(xr_ver, "get_xray_releases", lambda **kw: [])
    monkeypatch.setattr(xr_ver, "get_installed_xray_version", lambda: "v1.0.0")
    monkeypatch.setattr(sb_ver, "get_latest_singbox_version_info", slow_sync)
    monkeypatch.setattr(sb_ver, "get_singbox_releases", lambda **kw: [])
    monkeypatch.setattr(sb_ver, "get_installed_singbox_version", lambda: "v1.0.0")

    req = Request({"type": "http", "headers": [], "method": "GET", "path": "/api/xray/version"})

    async def run_check():
        ticks = 0
        stop = asyncio.Event()

        async def ticker():
            nonlocal ticks
            while not stop.is_set():
                await asyncio.sleep(0.02)
                ticks += 1

        t_task = asyncio.create_task(ticker())
        res = await asyncio.gather(
            hy_ver.hysteria_version(req),
            xr_ver.xray_version(req),
            sb_ver.singbox_version(req),
        )
        stop.set()
        await t_task
        return res, ticks

    results, ticks = asyncio.run(run_check())
    assert all(r["success"] is True and r["latest"] == "v1.0.0" for r in results)
    assert ticks >= 3

