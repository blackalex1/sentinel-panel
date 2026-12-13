"""Full-coverage real authentication, authorization, CSRF, and WebSocket matrix tests across every FastAPI route."""

import re
import secrets
import time
from typing import Iterable, Tuple

import pytest
from fastapi.routing import APIRoute, APIWebSocketRoute
from fastapi.testclient import TestClient

from backend.config import settings
from backend.database import add_session_db, delete_session_db
from backend.infra.i18n import load_translations
from backend.main import app


PUBLIC_HTTP_ROUTES = {
    "/",
    "/{path_name:path}",
    "/.well-known/acme-challenge/{token}",
    "/csrf-token",
    "/login",
    "/api/auth/telegram",
    "/api/logout",
    "/api/auth/tg-2fa/poll",
    "/api/nodes/register",
    "/api/nodes/report",
    "/api/hysteria/auth",
    "/api/themes",
    "/api/locales",
    "/api/locales/{lang}",
}

PARAM_DEFAULTS = {
    "inbound_id": "999999",
    "id": "999999",
    "node_id": "node-nonexistent",
    "client_id": "nonexistent-client",
    "email": "nobody@example.com",
    "preset_id": "nonexistent-preset",
    "lang": "ru",
    "token": "nonexistent-token",
}


def _iter_routes(routes: Iterable) -> Iterable[Tuple[str, object]]:
    for r in routes:
        if isinstance(r, (APIRoute, APIWebSocketRoute)):
            yield ("ws" if isinstance(r, APIWebSocketRoute) else "http"), r
        elif hasattr(r, "original_router"):
            yield from _iter_routes(r.original_router.routes)
        elif hasattr(r, "routes"):
            yield from _iter_routes(r.routes)


def _materialize_path(path_template: str) -> str:
    def _replace(match: re.Match) -> str:
        key = match.group(1).split(":", 1)[0]
        return PARAM_DEFAULTS.get(key, "test-value")

    return re.sub(r"\{([^}]+)\}", _replace, path_template)


def _collect_protected_routes():
    http_targets = []
    ws_targets = []
    seen_http = set()
    seen_ws = set()

    for kind, route in _iter_routes(app.routes):
        if kind == "ws":
            if route.path not in seen_ws:
                seen_ws.add(route.path)
                ws_targets.append(route.path)
            continue

        if route.path in PUBLIC_HTTP_ROUTES:
            continue

        methods = sorted(m for m in (route.methods or set()) if m not in ("HEAD", "OPTIONS"))
        for method in methods:
            key = (method, route.path)
            if key not in seen_http:
                seen_http.add(key)
                http_targets.append((method, route.path, _materialize_path(route.path)))

    return http_targets, ws_targets


def _assert_stealth_decoy(response, context: str):
    assert response.status_code == 404, (
        f"[{context}] Expected Stealth 404 decoy, got {response.status_code}: {response.text[:200]!r}"
    )
    body_lower = response.text.lower()
    assert "404 not found" in body_lower and "nginx" in body_lower, (
        f"[{context}] Response did not return nginx 404 decoy body: {response.text[:200]!r}"
    )
    assert response.headers.get("server") == "nginx/1.24.0 (Ubuntu)"
    assert response.headers.get("x-content-type-options") == "nosniff"


def test_every_protected_http_route_requires_auth_and_hides_422(client):
    """Test every non-public FastAPI route unauthenticated, with forged creds, and malformed JSON."""
    http_targets, _ = _collect_protected_routes()
    assert len(http_targets) >= 120, f"Expected full API coverage, discovered only {len(http_targets)} routes"

    unauth = TestClient(app)
    for method, route_tpl, concrete_path in http_targets:
        # 1. Completely unauthenticated
        res_anon = unauth.request(method, concrete_path)
        _assert_stealth_decoy(res_anon, f"anon {method} {route_tpl}")

        # 2. Forged Bearer token and forged session cookie
        res_forged = unauth.request(
            method,
            concrete_path,
            headers={
                "Authorization": f"Bearer forged_{secrets.token_hex(12)}",
                "Cookie": "session_id=forged_session_id_000",
            },
        )
        _assert_stealth_decoy(res_forged, f"forged {method} {route_tpl}")

        # 3. Malformed JSON / wrong types must still return Stealth 404 (no Pydantic 422 schema leak)
        if method in ("POST", "PUT", "PATCH", "DELETE"):
            res_bad_json = unauth.request(
                method,
                concrete_path,
                content=b"{malformed-json",
                headers={"Content-Type": "application/json"},
            )
            _assert_stealth_decoy(res_bad_json, f"malformed-json {method} {route_tpl}")

            res_empty_obj = unauth.request(method, concrete_path, json={})
            _assert_stealth_decoy(res_empty_obj, f"empty-json {method} {route_tpl}")


def test_every_state_changing_route_enforces_csrf_token(client):
    """Every authenticated write endpoint must reject missing, invalid, or foreign-session CSRF tokens."""
    from backend.auth.sessions import CSRF_TOKENS

    http_targets, _ = _collect_protected_routes()
    write_targets = [t for t in http_targets if t[0] in ("POST", "PUT", "PATCH", "DELETE")]
    assert len(write_targets) >= 80

    # Real session login via /login
    sess_client = TestClient(app)
    login_res = sess_client.post("/login", json={"username": "test_admin", "password": "test_password"})
    assert login_res.status_code == 200 and login_res.json().get("success") is True
    sid = sess_client.cookies.get("session_id")
    assert sid

    csrf_res = sess_client.get("/csrf-token")
    assert csrf_res.status_code == 200 and csrf_res.json().get("success") is True
    real_csrf = csrf_res.json()["obj"]

    # Create a second independent session + CSRF token to ensure tokens are bound per session
    other_sid = secrets.token_hex(16)
    other_csrf = secrets.token_hex(16)
    add_session_db(other_sid, "test_admin", 1, ip_address="127.0.0.1", user_agent="pytest-other")
    CSRF_TOKENS[other_sid] = other_csrf

    try:
        for method, route_tpl, concrete_path in write_targets:
            # Missing X-CSRF-Token header
            r_no_csrf = sess_client.request(method, concrete_path, json={})
            _assert_stealth_decoy(r_no_csrf, f"missing-csrf {method} {route_tpl}")

            # Wrong X-CSRF-Token
            r_bad_csrf = sess_client.request(
                method,
                concrete_path,
                json={},
                headers={"X-CSRF-Token": "wrong_" + real_csrf},
            )
            _assert_stealth_decoy(r_bad_csrf, f"wrong-csrf {method} {route_tpl}")

            # Foreign session's valid CSRF token
            r_foreign_csrf = sess_client.request(
                method,
                concrete_path,
                json={},
                headers={"X-CSRF-Token": other_csrf},
            )
            _assert_stealth_decoy(r_foreign_csrf, f"foreign-csrf {method} {route_tpl}")
    finally:
        sess_client.post("/api/logout")
        delete_session_db(other_sid)
        CSRF_TOKENS.pop(other_sid, None)


def test_revoked_and_expired_sessions_rejected_across_endpoints(client):
    """Sessions revoked by /api/logout or expired in DB cannot access any protected GET/POST endpoint."""
    from backend.auth.sessions import CSRF_TOKENS

    http_targets, _ = _collect_protected_routes()

    # 1. Revoked via /api/logout
    s_client = TestClient(app)
    r_login = s_client.post("/login", json={"username": "test_admin", "password": "test_password"})
    assert r_login.status_code == 200
    revoked_sid = s_client.cookies.get("session_id")
    revoked_csrf = s_client.get("/csrf-token").json()["obj"]
    assert s_client.get("/api/settings").status_code == 200

    assert s_client.post("/api/logout").status_code == 200

    # Replay the old cookie + old CSRF token directly after logout
    replay_client = TestClient(app)
    replay_client.cookies.set("session_id", revoked_sid)
    sample_gets = [p for m, _, p in http_targets if m == "GET"][:15]
    sample_posts = [p for m, _, p in http_targets if m == "POST"][:15]
    for path in sample_gets:
        res = replay_client.get(path)
        _assert_stealth_decoy(res, f"logged-out GET {path}")
    for path in sample_posts:
        res = replay_client.post(
            path,
            json={},
            headers={"X-CSRF-Token": revoked_csrf},
        )
        _assert_stealth_decoy(res, f"logged-out POST {path}")

    # 2. Expired session in database
    expired_sid = secrets.token_hex(16)
    expired_csrf = secrets.token_hex(16)
    add_session_db(expired_sid, "test_admin", -1, ip_address="127.0.0.1", user_agent="pytest-expired")
    CSRF_TOKENS[expired_sid] = expired_csrf
    try:
        replay_client.cookies.set("session_id", expired_sid)
        res_exp_get = replay_client.get("/api/settings")
        _assert_stealth_decoy(res_exp_get, "expired GET /api/settings")
        res_exp_post = replay_client.post(
            "/api/settings/update",
            json={"ui_theme": "default"},
            headers={"X-CSRF-Token": expired_csrf},
        )
        _assert_stealth_decoy(res_exp_post, "expired POST /api/settings/update")
    finally:
        delete_session_db(expired_sid)
        CSRF_TOKENS.pop(expired_sid, None)


def test_every_websocket_route_rejects_unauth_and_cross_origin(client):
    """All discovered WebSocket endpoints reject missing auth and cross-site Origin headers."""
    _, ws_targets = _collect_protected_routes()
    assert len(ws_targets) >= 3

    for ws_path in ws_targets:
        with pytest.raises(Exception):
            with client.websocket_connect(ws_path):
                pass

        with pytest.raises(Exception):
            with client.websocket_connect(
                f"{ws_path}?token={settings.API_TOKEN}",
                headers={"Origin": "https://evil-scanner.example"},
            ):
                pass

        with pytest.raises(Exception):
            with client.websocket_connect(
                f"{ws_path}?token={settings.API_TOKEN}",
                headers={"Origin": "null"},
            ):
                pass
