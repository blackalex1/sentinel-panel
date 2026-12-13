"""Security remediation regression tests (auth, WebSocket CSWSH, replay protection, XSS escaping, proxy-headers)."""

import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.config import settings
from backend.database import (
    add_client_db,
    add_inbound,
    db_session,
    delete_inbound,
    get_setting,
    set_setting,
)
from backend.database.crud.shared_cache import get_shared_cache
from backend.models import Inbound, SharedCache


def test_hysteria_config_uses_internal_secret_only_and_rejects_bot_token(client):
    """Ensure Hysteria auth URL never exposes bot token/API_TOKEN and auth rejects email-only logins."""
    orig_bot = get_setting("telegram_bot_token", "")
    set_setting("telegram_bot_token", "super_secret_tg_bot_token_123")
    set_setting("hysteria_internal_secret", "hy_internal_secret_987")

    ib_id = add_inbound(
        "Audit Hy2",
        41201,
        "hysteria2",
        {},
        {"hysteria": {"certMode": "self"}},
        core="hysteria",
    )
    add_client_db(ib_id, "hyuser@example.com", "strong_hy_pwd_123")

    try:
        from backend.cores.hysteria.config import generate_hysteria_config

        cfg1 = generate_hysteria_config(ib_id, 443, [], {})
        cfg2 = generate_hysteria_config(ib_id + 1, 1443, [], {})
        auth_url = cfg1["auth"]["http"]["url"]
        assert "hy_internal_secret_987" in auth_url
        assert "super_secret_tg_bot_token_123" not in auth_url
        assert settings.API_TOKEN not in auth_url
        assert cfg1["trafficStats"]["listen"] != cfg2["trafficStats"]["listen"]

        # Bot token must NOT authorize /api/hysteria/auth
        res_bot = client.post("/api/hysteria/auth?secret=super_secret_tg_bot_token_123", json={"auth": "hyuser@example.com:strong_hy_pwd_123"})
        assert res_bot.status_code == 404

        # Email alone without password must NOT succeed
        res_email_only = client.post("/api/hysteria/auth?secret=hy_internal_secret_987", json={"auth": "hyuser@example.com"})
        assert res_email_only.status_code == 200
        assert res_email_only.json()["ok"] is False

        # Wrong password with matching email prefix must NOT succeed
        res_bad_pwd = client.post("/api/hysteria/auth?secret=hy_internal_secret_987", json={"auth": "strong_hy_pwd_123:wrong"})
        assert res_bad_pwd.status_code == 200
        assert res_bad_pwd.json()["ok"] is False

        # Exact email:password must succeed and sync active IP via SharedCache
        from backend.scheduler_jobs.limits import ACTIVE_IP_CACHE, sync_active_ips_from_core
        ACTIVE_IP_CACHE.clear()
        res_ok = client.post(
            "/api/hysteria/auth?secret=hy_internal_secret_987",
            json={"auth": "hyuser@example.com:strong_hy_pwd_123", "addr": "198.51.100.77:54321"},
        )
        assert res_ok.status_code == 200
        assert res_ok.json()["ok"] is True
        cached_ips = json.loads(get_shared_cache("active_ips:hyuser@example.com") or "{}")
        assert "198.51.100.77" in cached_ips

        # Simulate another Uvicorn worker with empty in-memory ACTIVE_IP_CACHE hydrating from SharedCache
        ACTIVE_IP_CACHE.clear()
        sync_active_ips_from_core()
        assert "198.51.100.77" in ACTIVE_IP_CACHE.get("hyuser@example.com", {})
    finally:
        set_setting("telegram_bot_token", orig_bot)
        delete_inbound(ib_id)


def test_host_agent_socket_token_enforcement(tmp_path, monkeypatch):
    """HostAgent handle_client rejects unauthenticated/invalid tokens and accepts valid shared token."""
    panel_dir = str(Path(__file__).resolve().parents[2])
    if panel_dir not in sys.path:
        sys.path.insert(0, panel_dir)
    import host.host_agent as ha

    tok_file = tmp_path / ".agent_token"
    monkeypatch.setattr(ha, "SOCKET_DIR", tmp_path)
    monkeypatch.setattr(ha, "SOCKET_PATH", tmp_path / "agent.sock")
    monkeypatch.setattr(ha, "TOKEN_PATH", tok_file)
    monkeypatch.delenv("SENTINEL_AGENT_TOKEN", raising=False)
    monkeypatch.setattr(ha, "dispatch_agent_action", lambda action, req: {"success": True, "action": action})

    token = ha.ensure_agent_token()
    assert len(token) == 64
    assert tok_file.exists()

    class FakeConn:
        def __init__(self, payloads):
            self._chunks = [p.encode("utf-8") for p in payloads] + [b""]
            self.sent = []

        def recv(self, _n):
            return self._chunks.pop(0) if self._chunks else b""

        def sendall(self, data):
            self.sent.append(json.loads(data.decode("utf-8").strip()))

        def close(self):
            pass

    # Unauthorized request without token
    c_bad = FakeConn(['{"action":"get_bbr_status"}\n'])
    ha.handle_client(c_bad)
    assert c_bad.sent[0]["success"] is False
    assert "Unauthorized" in c_bad.sent[0]["msg"]

    # Authorized request with valid token
    c_ok = FakeConn([json.dumps({"action": "get_bbr_status", "auth_token": token}) + "\n"])
    ha.handle_client(c_ok)
    assert c_ok.sent[0] == {"success": True, "action": "get_bbr_status"}


def test_backup_encryption_error_raises_instead_of_plaintext(monkeypatch):
    """create_backup_dump fails closed instead of falling back to plaintext JSON on encryption error."""
    from backend.backups import archiver, crypter

    orig_enc = get_setting("backup_encrypt", "false")
    orig_pwd = get_setting("backup_password", "")
    set_setting("backup_encrypt", "true")
    set_setting("backup_password", "strong-backup-pass")

    def boom(*_args, **_kwargs):
        raise ValueError("simulated cipher failure")

    monkeypatch.setattr(crypter, "encrypt_data", boom)
    try:
        with pytest.raises(RuntimeError, match="Backup encryption failed"):
            archiver.create_backup_dump()
    finally:
        set_setting("backup_encrypt", orig_enc)
        set_setting("backup_password", orig_pwd)


def test_config_no_default_api_token_and_env_persists_jwt(tmp_path):
    """Settings generates random API_TOKEN when unset and init_env_file persists JWT_SECRET_KEY."""
    import backend.config as cfg_mod

    s1 = cfg_mod.Settings(_env_file=None)
    assert s1.API_TOKEN != "default_api_token"
    assert len(s1.API_TOKEN) >= 32

    env_path = tmp_path / ".env"
    orig_env = cfg_mod.ENV_FILE
    try:
        cfg_mod.ENV_FILE = env_path
        cfg_mod.init_env_file()
        content = env_path.read_text(encoding="utf-8")
        assert "JWT_SECRET_KEY=" in content
        assert "API_TOKEN=" in content
        assert "default_api_token" not in content
    finally:
        cfg_mod.ENV_FILE = orig_env


def test_ws_auth_rejects_expired_csrf_and_cross_origin():
    """check_ws_auth validates CSRF expiry in SharedCache and rejects cross-origin/null Origins."""
    from backend.auth.verification import check_ws_auth

    expired_token = "expired_ws_csrf_token_xyz"
    with db_session() as s:
        s.query(SharedCache).filter_by(key="csrf:expired_ws").delete()
        s.add(SharedCache(key="csrf:expired_ws", value=expired_token, expires_at=int(time.time()) - 60))

    ws_expired = SimpleNamespace(
        query_params={"csrf_token": expired_token},
        headers={"host": "panel.example.com"},
        cookies={},
    )
    assert check_ws_auth(ws_expired) is False

    # Valid Bearer token but cross-site Origin
    ws_evil_origin = SimpleNamespace(
        query_params={},
        headers={
            "Authorization": f"Bearer {settings.API_TOKEN}",
            "host": "panel.example.com",
            "origin": "https://evil.example.net",
        },
        cookies={},
    )
    assert check_ws_auth(ws_evil_origin) is False

    # Valid Bearer token and Origin: null
    ws_null_origin = SimpleNamespace(
        query_params={},
        headers={
            "Authorization": f"Bearer {settings.API_TOKEN}",
            "host": "panel.example.com",
            "origin": "null",
        },
        cookies={},
    )
    assert check_ws_auth(ws_null_origin) is False

    # Valid same-origin
    ws_same_origin = SimpleNamespace(
        query_params={},
        headers={
            "Authorization": f"Bearer {settings.API_TOKEN}",
            "host": "panel.example.com",
            "origin": "https://panel.example.com",
        },
        cookies={},
    )
    assert check_ws_auth(ws_same_origin) is True


def test_node_report_requires_timestamp_and_rejects_nonce_replay(client):
    """Node reports without timestamp or replayed incident_id nonce are rejected."""
    from backend.infra.node_agent import generate_keypair, sign_payload

    node_pub, node_priv = generate_keypair()
    auth_headers = {"Authorization": f"Bearer {settings.API_TOKEN}"}
    jc_res = client.post("/api/nodes/join-code", headers=auth_headers)
    join_code = jc_res.json()["code"]

    reg_res = client.post("/api/nodes/register", json={"join_code": join_code, "public_key": node_pub})
    reg_data = reg_res.json()
    node_headers = {
        "X-Node-ID": reg_data["node_id"],
        "Authorization": f"Bearer {reg_data['node_api_token']}",
    }

    # Missing timestamp must be rejected
    no_ts_payload = {"incident_id": "inc-missing-ts", "action": "client_banned", "client_email": "x@y.z"}
    no_ts_payload["signature"] = sign_payload(no_ts_payload, node_priv)
    assert client.post("/api/nodes/report", json=no_ts_payload, headers=node_headers).status_code == 404

    # Fresh report succeeds once, replay fails
    ib_id = add_inbound("Replay IB", 41205, "vless", {})
    add_client_db(ib_id, "replay_target@example.com", "11111111-1111-4111-8111-111111111111")
    try:
        good_payload = {
            "incident_id": "inc-once-only-1",
            "action": "client_banned",
            "client_email": "replay_target@example.com",
            "details": "test",
            "timestamp": int(time.time()),
        }
        good_payload["signature"] = sign_payload(good_payload, node_priv)
        r1 = client.post("/api/nodes/report", json=good_payload, headers=node_headers)
        assert r1.status_code == 200
        r2 = client.post("/api/nodes/report", json=good_payload, headers=node_headers)
        assert r2.status_code == 404
    finally:
        delete_inbound(ib_id)


def test_frontend_xss_escaping():
    """Verify UI tables escape malicious HTML payloads instead of raw interpolation."""
    import shutil
    import subprocess

    panel_dir = Path(__file__).resolve().parents[2]
    ui_js = (panel_dir / "frontend" / "js" / "ui.js").read_text(encoding="utf-8")
    clients_core = (panel_dir / "frontend" / "js" / "modules" / "clients" / "core.js").read_text(encoding="utf-8")
    clients_table = (panel_dir / "frontend" / "js" / "modules" / "dashboard" / "clients_table.js").read_text(encoding="utf-8")

    assert "export function escapeHtml" in ui_js
    assert "escapeHtml(" in clients_core
    assert "escapeHtml(" in clients_table

    node_bin = shutil.which("node")
    if node_bin:
        ui_url = (panel_dir / "frontend" / "js" / "ui.js").resolve().as_uri()
        js_code = (
            f'globalThis.window = {{ addEventListener: () => {{}} }}; '
            f'globalThis.document = {{ addEventListener: () => {{}} }}; '
            f'globalThis.localStorage = {{ getItem: () => "ru", setItem: () => {{}} }}; '
            f'import("{ui_url}").then(m => {{ '
            f'const out = m.escapeHtml("<img src=x onerror=alert(1)>\\"\\\'&"); '
            f'if (out.includes("<") || out.includes(">") || out.includes("\\"") || out.includes("\'")) process.exit(2); '
            f'console.log(out); '
            f'}});'
        )
        res = subprocess.run([node_bin, "--input-type=module", "-e", js_code], capture_output=True, text=True, timeout=10)
        assert res.returncode == 0, res.stderr
        assert "&lt;img" in res.stdout


def test_update_client_api_matches_by_password_and_2fa_log_safe(client, tmp_path, monkeypatch):
    """Verify updateClient matches Trojan/SS clients by password and 2fa.log never logs plaintext tokens."""
    import backend.config as cfg_mod
    from backend.routes.auth.login import LOGIN_ATTEMPTS
    from backend.database.crud.auth import update_admin_password

    # 1. updateClient password match (Trojan)
    ib_id = add_inbound(
        "Trojan Update",
        41220,
        "trojan",
        {"clients": [{"email": "tj_user@example.com", "password": "trojan_secret_pwd", "enable": True}]},
    )
    add_client_db(ib_id, "tj_user@example.com", "trojan_secret_pwd")
    auth_headers = {"Authorization": f"Bearer {settings.API_TOKEN}"}
    try:
        res_upd = client.post(
            "/panel/api/inbounds/updateClient/trojan_secret_pwd",
            data={
                "id": str(ib_id),
                "settings": json.dumps({
                    "clients": [{
                        "email": "tj_user@example.com",
                        "password": "trojan_secret_pwd_new",
                        "enable": True,
                        "limitIp": 2,
                        "totalGB": 10,
                        "expiryTime": 0,
                    }]
                }),
            },
            headers=auth_headers,
        )
        assert res_upd.status_code == 200
        assert res_upd.json()["success"] is True
        with db_session() as s:
            ib = s.query(Inbound).filter_by(id=ib_id).first()
            clients_list = json.loads(ib.settings)["clients"]
            assert clients_list[0]["password"] == "trojan_secret_pwd_new"
    finally:
        delete_inbound(ib_id)

    # 2. 2fa.log omits plaintext tg_token when Telegram 2FA is active
    from backend.models import User
    orig_tg_2fa = get_setting("telegram_2fa_enabled", "false")
    orig_cfg_dir = cfg_mod.CONFIG_DIR
    LOGIN_ATTEMPTS.clear()
    with db_session() as s:
        u = s.query(User).first()
        admin_uname = u.username
        orig_pwd_hash = u.password
    assert update_admin_password(admin_uname, "admin_pass_2fa_test") is True
    set_setting("telegram_2fa_enabled", "true")
    monkeypatch.setattr(cfg_mod, "CONFIG_DIR", tmp_path)
    try:
        res_login = client.post("/login", json={"username": admin_uname, "password": "admin_pass_2fa_test"})
        assert res_login.status_code == 200
        assert res_login.json().get("requires_2fa") is True
        assert res_login.json().get("type") == "tg_2fa"
        log_file = tmp_path / "2fa.log"
        assert log_file.exists()
        log_entry = json.loads(log_file.read_text(encoding="utf-8").strip().splitlines()[-1])
        assert "token" not in log_entry
        assert log_entry["status"] == "PENDING"
    finally:
        set_setting("telegram_2fa_enabled", orig_tg_2fa)
        cfg_mod.CONFIG_DIR = orig_cfg_dir
        with db_session() as s:
            u = s.query(User).filter_by(username=admin_uname).first()
            if u:
                u.password = orig_pwd_hash


def test_hysteria_auth_rejects_api_token_and_proxy_headers_hardened(client, monkeypatch):
    """Verify Hysteria auth rejects settings.API_TOKEN and Uvicorn proxy headers cannot spoof 127.0.0.1."""
    import ast
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
    from starlette.responses import JSONResponse
    from starlette.testclient import TestClient

    monkeypatch.setattr(
        "backend.database.get_setting",
        lambda key, default=None: "hy_only_secret_123" if key == "hysteria_internal_secret" else default,
    )
    res_api = client.post(
        f"/api/hysteria/auth?secret={settings.API_TOKEN}",
        json={"auth": "user@example.com:pwd"},
    )
    assert res_api.status_code == 404

    # Check every uvicorn.run call in backend/main.py pins forwarded_allow_ips='127.0.0.1'
    panel_dir = Path(__file__).resolve().parents[2]
    main_src = (panel_dir / "backend" / "main.py").read_text(encoding="utf-8")
    tree = ast.parse(main_src)
    uvicorn_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "run"
        and getattr(node.func.value, "id", None) == "uvicorn"
    ]
    assert len(uvicorn_calls) == 2
    for call_node in uvicorn_calls:
        kw_map = {kw.arg: kw.value for kw in call_node.keywords if kw.arg}
        assert "forwarded_allow_ips" in kw_map
        assert isinstance(kw_map["forwarded_allow_ips"], ast.Constant)
        assert kw_map["forwarded_allow_ips"].value == "127.0.0.1"

    # Launch scripts must clear/never open FORWARDED_ALLOW_IPS=*
    entrypoint = (panel_dir / "docker-entrypoint.sh").read_text(encoding="utf-8")
    assert "unset FORWARDED_ALLOW_IPS" in entrypoint
    for rel in ("Dockerfile", "docker-compose.yml", "docker-entrypoint.sh", "installation/install_on_bare.sh", "installation/install_with_docker.sh"):
        txt = (panel_dir / rel).read_text(encoding="utf-8")
        assert "FORWARDED_ALLOW_IPS=*" not in txt
        assert "--forwarded-allow-ips=*" not in txt

    # Verify Uvicorn ProxyHeadersMiddleware ignores spoofed Forwarded / X-Forwarded-* from public client
    async def inspect_app(scope, receive, send):
        if scope["type"] != "http":
            return
        resp = JSONResponse({"scheme": scope["scheme"], "client_host": scope["client"][0]})
        await resp(scope, receive, send)

    wrapped = ProxyHeadersMiddleware(inspect_app, trusted_hosts="127.0.0.1")
    r_spoof = TestClient(wrapped, client=("203.0.113.55", 50000)).get(
        "/",
        headers={
            "Forwarded": "for=127.0.0.1;proto=https",
            "X-Forwarded-For": "127.0.0.1",
            "X-Forwarded-Proto": "https",
        },
    )
    assert r_spoof.json() == {"scheme": "http", "client_host": "203.0.113.55"}

    r_chain = TestClient(wrapped, client=("127.0.0.1", 50000)).get(
        "/",
        headers={"X-Forwarded-For": "127.0.0.1, 203.0.113.55"},
    )
    assert r_chain.json()["client_host"] == "203.0.113.55"
