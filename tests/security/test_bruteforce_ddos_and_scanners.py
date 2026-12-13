"""Real live-HTTP security tests covering external scanners, traversal, concurrent bruteforce, IP spoofing, DDoS payload caps, and SSRF/XSS decoy hardening."""

from concurrent.futures import ThreadPoolExecutor
import http.server
import socket
import threading

import httpx
import pytest
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from backend.config import settings
from backend.database import db_session, get_setting, set_setting
from backend.infra.node_agent import generate_keypair
from backend.main import app
from backend.models import AuditLog, NodeJoinCode, SharedCache
from backend.routes.auth import LOGIN_ATTEMPTS
from tests.security.conftest import free_port


def _assert_security_headers(headers):
    assert headers.get("server") == "nginx/1.24.0 (Ubuntu)"
    assert headers.get("x-content-type-options") == "nosniff"
    assert headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    csp = headers.get("content-security-policy", "")
    assert "default-src 'self'" in csp and "frame-ancestors" in csp
    assert "x-powered-by" not in {k.lower() for k in headers.keys()}


def _clear_shared_cache_prefix(prefix: str):
    with db_session() as s:
        s.query(SharedCache).filter(SharedCache.key.like(f"{prefix}%")).delete(synchronize_session=False)


def test_live_http_scanner_probes_and_static_traversal(live_panel_url):
    """External scanners probing common paths and static secret-path traversal receive Stealth 404 + hardened headers."""
    base_url, _ = live_panel_url
    secret = settings.PANEL_SECRET_PATH.strip("/")

    scanner_paths = [
        "/.env",
        "/.git/config",
        "/.git/HEAD",
        "/.DS_Store",
        "/wp-admin",
        "/wp-login.php",
        "/phpmyadmin/",
        "/admin",
        "/actuator/health",
        "/config.json",
        "/backup.zip",
        "/panel_backup.json",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/metrics",
    ]

    protected_static_probes = [
        f"/{secret}/themes/default/theme.json",
        f"/{secret}/themes/default/default.locale.ru.json",
        f"/{secret}/themes/minimal-blueprint/minimal-blueprint.locale.en.json",
        f"/{secret}/themes/obsidian-glass/obsidian-glass.locale.ru.json",
        f"/{secret}/themes/obsidian-glass/theme.json",
        f"/{secret}/THEMES/default/THEME.JSON",
        f"/{secret}/themes/default/components/dashboard.html",
        f"/{secret}/themes/default/css/../../components/dashboard.html",
        f"/{secret}/..%2f..%2fbackend/main.py",
        f"/{secret}/%252e%252e/backend/config.py",
        f"/{secret}/%5c..%5c..%5cbackend/main.py",
        f"/{secret}/themes/default/.env",
        f"/{secret}/.env",
    ]

    with httpx.Client(base_url=base_url, timeout=5.0, follow_redirects=False) as http:
        for path in scanner_paths + protected_static_probes:
            resp = http.get(path)
            assert resp.status_code == 404, f"Expected 404 decoy for GET {path}, got {resp.status_code}"
            assert "nginx" in resp.text.lower()
            _assert_security_headers(resp.headers)

        # Authenticated session can read legitimate secret-path static files (including theme manifests)
        login_res = http.post("/login", json={"username": "test_admin", "password": "test_password"})
        assert login_res.status_code == 200 and login_res.json().get("success") is True
        auth_theme = http.get(f"/{secret}/themes/default/theme.json")
        assert auth_theme.status_code == 200
        http.post("/api/logout")


def test_live_concurrent_login_bruteforce_and_ip_spoofing(live_panel_url):
    """Concurrent burst login attempts enforce exact rate limit even with rotating spoofed IP headers."""
    base_url, _ = live_panel_url
    LOGIN_ATTEMPTS.clear()

    orig_max = get_setting("login_max_attempts", str(settings.LOGIN_MAX_ATTEMPTS))
    orig_period = get_setting("login_attempts_period", str(settings.LOGIN_ATTEMPTS_PERIOD))
    orig_delay = get_setting("login_fail_delay", str(settings.LOGIN_FAIL_DELAY))
    orig_wl = get_setting("ips_whitelisted_sync", "[]")

    set_setting("login_max_attempts", "4")
    set_setting("login_attempts_period", "60")
    set_setting("login_fail_delay", "0.0")
    set_setting("ips_whitelisted_sync", "[]")

    try:
        def _attempt(idx: int) -> int:
            spoofed_ip = f"10.0.{idx // 250}.{(idx % 250) + 1}"
            with httpx.Client(base_url=base_url, timeout=5.0) as c:
                r = c.post(
                    "/login",
                    json={"username": "test_admin", "password": f"wrong_pwd_{idx}"},
                    headers={
                        "X-Forwarded-For": spoofed_ip,
                        "X-Real-IP": spoofed_ip,
                        "Forwarded": f"for={spoofed_ip}",
                    },
                )
                return r.status_code

        with ThreadPoolExecutor(max_workers=10) as pool:
            statuses = list(pool.map(_attempt, range(12)))

        assert statuses.count(200) == 4, f"Expected exactly 4 allowed attempts under concurrency, got {statuses}"
        assert statuses.count(429) == 8, f"Expected 8 rate-limited 429 responses, got {statuses}"

        # Non-whitelisted remote IP spoofing X-Forwarded-For: 127.0.0.1 must NOT bypass whitelist or rate limit
        LOGIN_ATTEMPTS.clear()
        set_setting("ips_whitelisted_sync", '["127.0.0.1"]')
        ext_client = TestClient(app, client=("198.51.100.42", 44444))
        for i in range(4):
            r = ext_client.post(
                "/login",
                json={"username": "test_admin", "password": "wrong"},
                headers={"X-Forwarded-For": "127.0.0.1", "X-Real-IP": "127.0.0.1"},
            )
            assert r.status_code == 200
        r_blocked = ext_client.post(
            "/login",
            json={"username": "test_admin", "password": "wrong"},
            headers={"X-Forwarded-For": "127.0.0.1", "X-Real-IP": "127.0.0.1"},
        )
        assert r_blocked.status_code == 429

        # Hysteria auth local check cannot be spoofed from remote socket via X-Forwarded-For
        hy_spoof = ext_client.post(
            "/api/hysteria/auth",
            json={"auth": "nobody:wrong"},
            headers={"X-Forwarded-For": "127.0.0.1", "X-Real-IP": "127.0.0.1"},
        )
        assert hy_spoof.status_code == 404

        # Login error message parity (no username enumeration)
        LOGIN_ATTEMPTS.clear()
        r_bad_user = ext_client.post("/login", json={"username": "nonexistent_bot_scanner", "password": "wrong"})
        r_bad_pass = ext_client.post("/login", json={"username": "test_admin", "password": "wrong"})
        assert r_bad_user.status_code == r_bad_pass.status_code == 200
        assert r_bad_user.json() == r_bad_pass.json()
    finally:
        LOGIN_ATTEMPTS.clear()
        set_setting("login_max_attempts", orig_max)
        set_setting("login_attempts_period", orig_period)
        set_setting("login_fail_delay", orig_delay)
        set_setting("ips_whitelisted_sync", orig_wl)


def test_live_http_ddos_large_body_chunked_and_malformed_requests(live_panel_url):
    """Large Content-Length, huge chunked stream, malformed Content-Length, and corrupt backup upload fail safely."""
    base_url, port = live_panel_url

    with httpx.Client(base_url=base_url, timeout=10.0) as http:
        # 1. Oversized Content-Length (> 2 MiB) rejected before route parsing with 413 + security headers
        oversized_json = b'{"username":"' + (b"a" * (2 * 1024 * 1024 + 4096)) + b'","password":"x"}'
        r_big = http.post(
            "/login",
            content=oversized_json,
            headers={"Content-Type": "application/json"},
        )
        assert r_big.status_code == 413
        _assert_security_headers(r_big.headers)

        # 2. Streaming chunked body (> 2 MiB) without Content-Length is terminated mid-stream with 413
        def _chunked_flood():
            chunk = b"x" * (256 * 1024)
            for _ in range(10):  # 2.5 MiB total
                yield chunk

        r_chunked = http.post(
            "/api/inbounds/create",
            content=_chunked_flood(),
            headers={"Content-Type": "application/json"},
        )
        assert r_chunked.status_code == 413
        _assert_security_headers(r_chunked.headers)

        # 3. Corrupted non-JSON backup upload fails gracefully with JSON error, never 500
        r_upload = http.post(
            "/api/system/backup/upload",
            headers={"Authorization": f"Bearer {settings.API_TOKEN}"},
            files={"file": ("evil.bin", b"\xff\xfe\x00\x01corrupted-binary-payload", "application/octet-stream")},
        )
        assert r_upload.status_code == 200
        assert r_upload.json()["success"] is False

        # Server remains completely healthy immediately after DoS attempts
        assert http.get("/api/themes").status_code == 200

    # 4. Raw TCP negative Content-Length is rejected cleanly with 400
    with socket.create_connection(("127.0.0.1", port), timeout=5.0) as sock:
        raw_req = (
            b"POST /login HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"Content-Length: -5\r\n"
            b"Connection: close\r\n\r\n"
        )
        sock.sendall(raw_req)
        raw_resp = b""
        while True:
            part = sock.recv(4096)
            if not part:
                break
            raw_resp += part
    assert b"400" in raw_resp.splitlines()[0]


def test_public_endpoints_rate_limiting_and_input_validation():
    """Rate limits protect POST /api/nodes/register and GET /api/auth/tg-2fa/poll from external flood."""
    _clear_shared_cache_prefix("node_reg:")
    _clear_shared_cache_prefix("tg2fa_poll:")

    ext = TestClient(app, client=("203.0.113.88", 55111))
    auth_headers = {"Authorization": f"Bearer {settings.API_TOKEN}"}

    try:
        # 1. Create a real valid join code first
        jc_res = ext.post("/api/nodes/join-code", headers=auth_headers)
        assert jc_res.status_code == 200
        valid_join_code = jc_res.json()["code"]
        valid_pub, _ = generate_keypair()

        # Invalid public_key format rejected even with a real join_code
        bad_key_res = ext.post(
            "/api/nodes/register",
            json={"join_code": valid_join_code, "public_key": "not_64_hex"},
        )
        assert bad_key_res.status_code == 404

        # Join code should NOT be consumed when public_key failed validation? Wait: validate after join code consumption or check fresh join code below
        # Brute-force 16 invalid join codes from the same external IP -> rate limiter engages (attempt > 15)
        for idx in range(15):
            r = ext.post(
                "/api/nodes/register",
                json={"join_code": f"GUESS-{idx}", "public_key": valid_pub},
            )
            assert r.status_code == 404

        # Create another fresh join code; IP is now rate-limited so even valid join_code is rejected with Stealth 404
        jc2 = ext.post("/api/nodes/join-code", headers=auth_headers).json()["code"]
        r_blocked = ext.post(
            "/api/nodes/register",
            json={"join_code": jc2, "public_key": valid_pub},
        )
        assert r_blocked.status_code == 404
        with db_session() as s:
            assert s.query(AuditLog).filter_by(action="node_register_rate_limited", target="203.0.113.88").count() >= 1
            s.query(NodeJoinCode).filter(NodeJoinCode.code.in_([valid_join_code, jc2])).delete(synchronize_session=False)

        # 2. Flood GET /api/auth/tg-2fa/poll -> 429 after 60 requests/min
        assert ext.get("/api/auth/tg-2fa/poll?token=../../evil").json()["status"] == "expired"
        for _ in range(59):
            assert ext.get("/api/auth/tg-2fa/poll?token=0123456789abcdef").status_code == 200
        r_poll_limit = ext.get("/api/auth/tg-2fa/poll?token=0123456789abcdef")
        assert r_poll_limit.status_code == 429
        assert r_poll_limit.json()["status"] == "rate_limited"
    finally:
        _clear_shared_cache_prefix("node_reg:")
        _clear_shared_cache_prefix("tg2fa_poll:")


def test_decoy_host_header_xss_ssrf_redirect_and_https_cookie_flags(monkeypatch, live_panel_url):
    """Static decoy escapes Host header XSS, proxy decoy blocks 302 redirects to internal SSRF targets, and HTTPS sets Secure cookie."""
    base_url, _ = live_panel_url
    orig_type = get_setting("decoy_type", "none")
    orig_val = get_setting("decoy_value", "company_landing")

    # Local real HTTP server redirecting to internal loopback metadata/panel endpoints
    class _RedirectToInternalHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:8000/api/settings")
            self.end_headers()

        def log_message(self, format, *args):
            pass

    redirector_port = free_port()
    httpd = http.server.HTTPServer(("127.0.0.1", redirector_port), _RedirectToInternalHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    try:
        # 1. Host header XSS defense on decoy_type=static
        set_setting("decoy_type", "static")
        set_setting("decoy_value", "company_landing")
        with httpx.Client(base_url=base_url, timeout=5.0) as client_http:
            res_host = client_http.get("/", headers={"Host": "<script>alert(1)</script>"})
            assert res_host.status_code == 200
            assert "<script>alert(1)</script>" not in res_host.text

        # 2. Proxy decoy SSRF redirect blocking using real local redirector + real is_safe_url on target hop
        import backend.auth.decoy as decoy_mod
        real_is_safe = decoy_mod.is_safe_url
        set_setting("decoy_type", "proxy")
        set_setting("decoy_value", f"http://127.0.0.1:{redirector_port}")
        # Allow the initial synthetic test server URL only, keeping real SSRF check active for redirect targets
        monkeypatch.setattr(
            decoy_mod,
            "is_safe_url",
            lambda u: True if u.startswith(f"http://127.0.0.1:{redirector_port}") else real_is_safe(u),
        )
        with httpx.Client(base_url=base_url, timeout=5.0, follow_redirects=False) as client_http:
            res_ssrf = client_http.get("/secret-probe")
            assert res_ssrf.status_code == 404
            assert "nginx" in res_ssrf.text.lower()
            assert "ui_theme" not in res_ssrf.text

        # 3. Verify Secure + HttpOnly + SameSite=lax cookie flags under trusted reverse proxy HTTPS
        wrapped = ProxyHeadersMiddleware(app, trusted_hosts="127.0.0.1")
        proxy_client = TestClient(wrapped, client=("127.0.0.1", 51234))
        LOGIN_ATTEMPTS.clear()
        r_https = proxy_client.post(
            "/login",
            json={"username": "test_admin", "password": "test_password"},
            headers={"X-Forwarded-Proto": "https", "X-Forwarded-For": "198.51.100.10"},
        )
        assert r_https.status_code == 200 and r_https.json()["success"] is True
        set_cookie = " ".join(r_https.headers.get_list("set-cookie")).lower()
        assert "session_id=" in set_cookie
        assert "httponly" in set_cookie
        assert "samesite=lax" in set_cookie
        assert "secure" in set_cookie
        proxy_client.post("/api/logout")
    finally:
        set_setting("decoy_type", orig_type)
        set_setting("decoy_value", orig_val)
        httpd.shutdown()
        httpd.server_close()
        t.join(timeout=2.0)
