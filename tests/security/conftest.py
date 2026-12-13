"""Shared fixtures for live HTTP security tests under tests/security."""

import socket
import threading
import time

import pytest
import uvicorn

from backend.main import app


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def live_panel_url():
    """Spin up a real Uvicorn HTTP server bound to 127.0.0.1 on an ephemeral port."""
    port = free_port()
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
