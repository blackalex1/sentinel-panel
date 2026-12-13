"""Real live-HTTP verification of non-default decoy modes (static, redirect, proxy) without HTTP client mocks."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import threading

import httpx
import pytest

from backend.config import settings
from backend.database import get_setting, set_setting
from tests.security.conftest import free_port


@pytest.fixture(autouse=True)
def _restore_decoy_settings():
    orig_type = get_setting("decoy_type", "none")
    orig_val = get_setting("decoy_value", "company_landing")
    yield
    set_setting("decoy_type", orig_type)
    set_setting("decoy_value", orig_val)


def test_live_decoy_static_template_consistency(live_panel_url):
    """Under decoy_type=static, root renders landing template, unknown & unauth paths return identical 404, secret entrypoint works."""
    base_url, _ = live_panel_url
    secret = settings.PANEL_SECRET_PATH.strip("/")
    set_setting("decoy_type", "static")
    set_setting("decoy_value", "company_landing")

    with httpx.Client(base_url=base_url, timeout=5.0, follow_redirects=False) as http:
        res_root = http.get("/", headers={"Host": "boreal.example.com"})
        assert res_root.status_code == 200
        assert "Boreal Edge Systems" in res_root.text
        assert "info@boreal.example.com" in res_root.text
        assert "Host:" not in res_root.text
        assert "telegram.org" not in res_root.headers.get("content-security-policy", "")
        assert res_root.headers.get("server") == "nginx/1.24.0 (Ubuntu)"

        # IPv4/IPv6 Host headers must never leak server IP in footer or contact_email
        for ip_host in ("198.51.100.42:2053", "[2001:db8::1]:2053"):
            res_ip = http.get("/", headers={"Host": ip_host})
            assert res_ip.status_code == 200
            assert "198.51.100.42" not in res_ip.text
            assert "2001:db8::1" not in res_ip.text
            assert "info@borealedge.io" in res_ip.text

        res_template = http.get("/company_landing")
        assert res_template.status_code == 200
        assert "Boreal Edge Systems" in res_template.text

        unauth_probes = [
            ("GET", "/secret/123", None),
            ("GET", "/panel/api/inbounds/list", None),
            ("POST", "/api/inbounds/create", {"remark": "bot"}),
            ("GET", "/docs", None),
            ("GET", f"/{secret}/123", None),
            ("GET", f"/{secret}/themes/default/theme.json", None),
        ]
        baseline_404_body = None
        for method, path, payload in unauth_probes:
            r = http.request(method, path, json=payload)
            assert r.status_code == 404, f"Expected 404 for {method} {path}, got {r.status_code}"
            assert "404" in r.text and "Boreal" in r.text
            assert "telegram.org" not in r.headers.get("content-security-policy", "")
            assert path not in r.text
            if baseline_404_body is None:
                baseline_404_body = r.text
            else:
                assert r.text == baseline_404_body
            assert r.headers.get("server") == "nginx/1.24.0 (Ubuntu)"

        # Styled error pages (400..503) render with matching HTTP status codes, and internal _-templates are blocked
        for code in (400, 401, 403, 404, 405, 429, 500, 502, 503):
            r_err = http.get(f"/{code}", headers={"Host": "198.51.100.42:2053"})
            assert r_err.status_code == code, f"Expected {code} for /{code}, got {r_err.status_code}"
            assert str(code) in r_err.text
            assert "Boreal" in r_err.text
            assert "198.51.100.42" not in r_err.text

        assert http.get("/_error_layout").status_code == 404
        assert http.get("/_error_layout.html").status_code == 404

        # Secret UI entrypoint and authorized API must remain fully functional
        assert http.get(f"/{secret}/").status_code == 200
        res_auth = http.get("/panel/api/inbounds/list", headers={"Authorization": f"Bearer {settings.API_TOKEN}"})
        assert res_auth.status_code == 200 and res_auth.json()["success"] is True


def test_decoy_error_pages_and_html_exception_handler():
    """render_decoy_error and StarletteHTTPException HTML negotiation serve styled error pages while preserving API JSON."""
    from fastapi import Request
    from starlette.exceptions import HTTPException as StarletteHTTPException
    import anyio
    from backend.auth.decoy import render_decoy_error
    from backend.main import custom_http_exception_handler

    def _make_req(path: str, accept: str, host: str = "198.51.100.99:2053") -> Request:
        headers = [(b"host", host.encode()), (b"accept", accept.encode())]
        scope = {"type": "http", "method": "GET", "path": path, "headers": headers, "query_string": b""}
        return Request(scope)

    set_setting("decoy_type", "static")
    set_setting("decoy_value", "company_landing")

    # Browser navigation receiving 403 / 502 gets styled HTML without IP leak
    res_403 = anyio.run(custom_http_exception_handler, _make_req("/restricted", "text/html,application/xhtml+xml"), StarletteHTTPException(status_code=403, detail="Forbidden"))
    assert res_403.status_code == 403
    assert b"Access Restricted by Policy" in res_403.body
    assert b"198.51.100.99" not in res_403.body

    res_502 = render_decoy_error(_make_req("/upstream", "text/html", host="edge.boreal.example"), 502)
    assert res_502.status_code == 502
    assert b"Upstream Gateway Unreachable" in res_502.body
    assert b"info@edge.boreal.example" in res_502.body

    # API route / JSON Accept keeps JSON response
    res_api = anyio.run(custom_http_exception_handler, _make_req("/api/some-endpoint", "application/json"), StarletteHTTPException(status_code=403, detail="Forbidden"))
    assert res_api.status_code == 403
    assert res_api.body == b'{"detail":"Forbidden"}'


def test_live_decoy_redirect_mode_consistency(live_panel_url):
    """Under decoy_type=redirect, unknown & unauth routes all emit 302 Location, while secret UI & auth API stay accessible."""
    base_url, _ = live_panel_url
    secret = settings.PANEL_SECRET_PATH.strip("/")
    target = "https://example.org/landing"
    set_setting("decoy_type", "redirect")
    set_setting("decoy_value", target)

    with httpx.Client(base_url=base_url, timeout=5.0, follow_redirects=False) as http:
        probes = [
            ("GET", "/", None),
            ("GET", "/secret/123", None),
            ("GET", "/panel/api/inbounds/list", None),
            ("POST", "/api/inbounds/create", {"remark": "bot"}),
            ("GET", "/docs", None),
            ("GET", f"/{secret}/123", None),
            ("GET", f"/{secret}/themes/default/theme.json", None),
        ]
        for method, path, payload in probes:
            r = http.request(method, path, json=payload)
            assert r.status_code == 302, f"Expected 302 for {method} {path}, got {r.status_code}"
            assert r.headers.get("location") == target
            assert r.headers.get("server") == "nginx/1.24.0 (Ubuntu)"

        assert http.get(f"/{secret}/").status_code == 200
        res_auth = http.get("/panel/api/inbounds/list", headers={"Authorization": f"Bearer {settings.API_TOKEN}"})
        assert res_auth.status_code == 200 and res_auth.json()["success"] is True


def test_live_decoy_proxy_mode_real_upstream(live_panel_url, monkeypatch):
    """Under decoy_type=proxy, all unknown and unauth paths forward over real TCP HTTP to upstream, masking upstream Server header."""
    import backend.auth.decoy as decoy_mod

    recorded = []

    class _RealUpstreamHandler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes):
            self.send_response(code)
            self.send_header("Server", "Apache/2.4.58 (Upstream)")
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _handle(self, method: str):
            length = int(self.headers.get("Content-Length", 0) or 0)
            body = self.rfile.read(length).decode("utf-8", errors="ignore") if length else ""
            recorded.append((method, self.path, body))
            if self.path in ("/", "/final") or self.path.startswith("/ok"):
                self._send(200, f"UPSTREAM_OK {method} {self.path} {body}".encode("utf-8"))
            elif self.path == "/redir":
                self.send_response(302)
                self.send_header("Location", "/final")
                self.end_headers()
            else:
                self._send(404, f"UPSTREAM_404 {method} {self.path}".encode("utf-8"))

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

        def log_message(self, format, *args):
            pass

    up_port = free_port()
    upstream = HTTPServer(("127.0.0.1", up_port), _RealUpstreamHandler)
    up_thread = threading.Thread(target=upstream.serve_forever, daemon=True)
    up_thread.start()

    real_is_safe = decoy_mod.is_safe_url
    monkeypatch.setattr(
        decoy_mod,
        "is_safe_url",
        lambda u: True if u.startswith(f"http://127.0.0.1:{up_port}") else real_is_safe(u),
    )

    base_url, _ = live_panel_url
    secret = settings.PANEL_SECRET_PATH.strip("/")
    set_setting("decoy_type", "proxy")
    set_setting("decoy_value", f"http://127.0.0.1:{up_port}")

    try:
        with httpx.Client(base_url=base_url, timeout=5.0, follow_redirects=False) as http:
            # 1. Root & custom paths & query string forwarding
            r_root = http.get("/")
            assert r_root.status_code == 200
            assert "UPSTREAM_OK GET /" in r_root.text
            assert r_root.headers.get("server") == "nginx/1.24.0 (Ubuntu)"

            r_q = http.get("/ok?alpha=1&beta=two")
            assert r_q.status_code == 200
            assert "UPSTREAM_OK GET /ok?alpha=1&beta=two" in r_q.text

            # 2. POST body forwarding on unknown path
            r_post_ok = http.post("/ok", json={"probe": "yes"})
            assert r_post_ok.status_code == 200
            assert '"probe": "yes"' in r_post_ok.text or '"probe":"yes"' in r_post_ok.text

            # 3. Relative redirect chain inside safe upstream is followed cleanly
            r_redir = http.get("/redir")
            assert r_redir.status_code == 200
            assert "UPSTREAM_OK GET /final" in r_redir.text

            # 4. Indistinguishable upstream 404 for unknown path vs unauthenticated endpoints vs blocked static files
            for method, path, payload in [
                ("GET", "/secret/123", None),
                ("GET", "/panel/api/inbounds/list", None),
                ("POST", "/api/inbounds/create", {"remark": "bot"}),
                ("GET", "/docs", None),
                ("GET", f"/{secret}/123", None),
                ("GET", f"/{secret}/themes/default/theme.json", None),
            ]:
                r = http.request(method, path, json=payload)
                assert r.status_code == 404, f"Expected upstream 404 for {method} {path}, got {r.status_code}"
                assert f"UPSTREAM_404 {method} {path}" in r.text
                assert r.headers.get("server") == "nginx/1.24.0 (Ubuntu)"

            # 5. Panel entrypoint and authorized API do NOT proxy to upstream
            assert http.get(f"/{secret}/").status_code == 200
            res_auth = http.get("/panel/api/inbounds/list", headers={"Authorization": f"Bearer {settings.API_TOKEN}"})
            assert res_auth.status_code == 200 and res_auth.json()["success"] is True

            assert any(m == "GET" and p == "/secret/123" for m, p, _ in recorded)
            assert any(m == "GET" and p == "/panel/api/inbounds/list" for m, p, _ in recorded)
            assert any(m == "POST" and p == "/api/inbounds/create" for m, p, _ in recorded)
    finally:
        upstream.shutdown()
        upstream.server_close()
        up_thread.join(timeout=2.0)

    # 6. Upstream unreachable -> graceful fallback without HTTP 500
    with httpx.Client(base_url=base_url, timeout=5.0) as http:
        r_down = http.get("/secret/123")
        assert r_down.status_code == 404
        assert "nginx" in r_down.text.lower()


def test_uvicorn_nginx_stealth_wire_format_and_tls_alpn(tmp_path):
    """Nginx stealth Uvicorn protocol emits Title-Case headers, Nginx 400 HTML on bad HTTP, and ALPN http/1.1."""
    import datetime
    import socket
    import ssl
    import time
    import uvicorn
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    from backend.infra.nginx_stealth import (
        NginxH11Protocol,
        create_nginx_ssl_context,
        get_nginx_http_protocol_class,
    )
    from backend.main import app

    set_setting("decoy_type", "none")

    def _start_uvicorn(cfg):
        srv = uvicorn.Server(cfg)
        t = threading.Thread(target=srv.run, daemon=True)
        t.start()
        deadline = time.time() + 10.0
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", cfg.port), timeout=0.25):
                    return srv, t
            except OSError:
                time.sleep(0.05)
        srv.should_exit = True
        raise RuntimeError(f"Uvicorn failed to bind 127.0.0.1:{cfg.port}")

    # 1. Primary protocol (httptools) HTTP wire format, keep-alive, and malformed HTTP 400
    http_port = free_port()
    srv_http, th_http = _start_uvicorn(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=http_port,
            log_level="error",
            ws="none",
            http=get_nginx_http_protocol_class(),
            server_header=False,
            proxy_headers=False,
        )
    )
    try:
        with socket.create_connection(("127.0.0.1", http_port), timeout=5.0) as sock:
            sock.sendall(b"BADREQUEST\r\n\r\n")
            raw_400 = b""
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                raw_400 += chunk
        head_400, _, body_400 = raw_400.partition(b"\r\n\r\n")
        head_lines_400 = head_400.decode("ascii").split("\r\n")
        assert head_lines_400[0] == "HTTP/1.1 400 Bad Request"
        assert head_lines_400[1] == "Server: nginx/1.24.0 (Ubuntu)"
        assert any(line.startswith("Date: ") for line in head_lines_400)
        assert "Content-Type: text/html" in head_lines_400
        assert "Connection: close" in head_lines_400
        assert b"<title>400 Bad Request</title>" in body_400
        assert b"<hr><center>nginx</center>" in body_400
        assert b"Invalid HTTP request received" not in raw_400

        # Keep-alive: 2 requests over single TCP socket, Title-Case headers & Server-before-Date ordering
        with socket.create_connection(("127.0.0.1", http_port), timeout=5.0) as sock:
            sock.sendall(b"GET /probe-one HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
            buf = b""
            while b"</html>" not in buf:
                buf += sock.recv(4096)
            sock.sendall(b"GET /probe-two HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
            buf2 = b""
            while True:
                part = sock.recv(4096)
                if not part:
                    break
                buf2 += part
        for resp_bytes in (buf, buf2):
            head_part = resp_bytes.split(b"\r\n\r\n", 1)[0].decode("ascii").split("\r\n")
            assert head_part[0] == "HTTP/1.1 404 Not Found"
            assert head_part[1] == "Server: nginx/1.24.0 (Ubuntu)"
            assert head_part[2].startswith("Date: ")
            assert any(line.startswith("Content-Type: ") for line in head_part)
            assert any(line.startswith("Content-Length: ") for line in head_part)
            assert any(line.startswith("X-Content-Type-Options: nosniff") for line in head_part)
            assert any(line.startswith("Content-Security-Policy: ") for line in head_part)
    finally:
        srv_http.should_exit = True
        th_http.join(timeout=5.0)

    # 2. Fallback H11 protocol malformed HTTP 400 and Title-Case headers
    h11_port = free_port()
    srv_h11, th_h11 = _start_uvicorn(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=h11_port,
            log_level="error",
            ws="none",
            http=NginxH11Protocol,
            server_header=False,
            proxy_headers=False,
        )
    )
    try:
        with socket.create_connection(("127.0.0.1", h11_port), timeout=5.0) as sock:
            sock.sendall(b"BADREQUEST\r\n\r\n")
            raw_h11_400 = sock.recv(4096)
        assert b"Server: nginx/1.24.0 (Ubuntu)" in raw_h11_400
        assert b"<title>400 Bad Request</title>" in raw_h11_400

        with socket.create_connection(("127.0.0.1", h11_port), timeout=5.0) as sock:
            sock.sendall(b"GET /h11-probe HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
            raw_h11_404 = sock.recv(4096)
        assert b"Server: nginx/1.24.0 (Ubuntu)\r\nDate: " in raw_h11_404
    finally:
        srv_h11.should_exit = True
        th_h11.join(timeout=5.0)

    # 3. HTTPS TLS ALPN http/1.1 via create_nginx_ssl_context
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    key_file = tmp_path / "key.pem"
    cert_file = tmp_path / "cert.pem"
    key_file.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))

    tls_port = free_port()
    srv_tls, th_tls = _start_uvicorn(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=tls_port,
            log_level="error",
            ws="none",
            ssl_keyfile=str(key_file),
            ssl_certfile=str(cert_file),
            ssl_context_factory=create_nginx_ssl_context,
            http=get_nginx_http_protocol_class(),
            server_header=False,
            proxy_headers=False,
        )
    )
    try:
        client_ctx = ssl.create_default_context()
        client_ctx.check_hostname = False
        client_ctx.verify_mode = ssl.CERT_NONE
        client_ctx.set_alpn_protocols(["h2", "http/1.1"])
        with socket.create_connection(("127.0.0.1", tls_port), timeout=5.0) as sock:
            with client_ctx.wrap_socket(sock, server_hostname="localhost") as ssock:
                assert ssock.selected_alpn_protocol() == "http/1.1"
                assert ssock.version() in ("TLSv1.2", "TLSv1.3")
                ssock.sendall(b"GET /tls-probe HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
                tls_resp = ssock.recv(4096)
        assert b"Server: nginx/1.24.0 (Ubuntu)\r\nDate: " in tls_resp
    finally:
        srv_tls.should_exit = True
        th_tls.join(timeout=5.0)
