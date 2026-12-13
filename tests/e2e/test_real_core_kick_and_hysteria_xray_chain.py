"""
Real-Core E2E Verification Suite (Latest GitHub Binaries: Xray, Hysteria 2, Sing-box).

Tests against real binaries in panel/bin/ launched through panel + sentinel-core bridge:
1. Accurate directional upload/download traffic accounting (no tx/rx inversion, no compounding)
   and active connection/user kicking on Sing-box v1.14+, Xray v26.11+, and Hysteria v2.14+.
2. Live Hysteria 2 -> Xray (routingViaXray: true) chain via real hysteria.exe + xray.exe:
   - Traffic flows end-to-end through Hysteria 2 -> Xray inbound-{id}-socks -> Xray direct
   - ClientStats, Inbound, and ClientTrafficDaily count exact 1x traffic (NEVER 2x even with
     overlapping socksUsername and a secondary Xray inbound for the same client)
   - Xray statsquery emits zero user>>> stats on inbound-{id}-socks (userLevel: 99)
   - enforce_client_limits_and_rules + kick_client terminates the Hysteria->Xray client cleanly
     and FastAPI /api/hysteria/auth blocks subsequent reconnects.
"""
import asyncio
import datetime
import http.server
import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn

pytestmark = pytest.mark.xdist_group("core_ops")

from fastapi import FastAPI
from backend.config import HYSTERIA_BIN_PATH, SINGBOX_BIN_PATH, XRAY_BIN_PATH, settings
from backend.cores.hysteria.config import generate_hysteria_config
from backend.cores.hysteria.paths import HYSTERIA_CERT_PATH, HYSTERIA_KEY_PATH
from backend.database import Base, db_session, engine, get_setting, set_setting
from backend.models import ClientStats, ClientTrafficDaily, Inbound
from backend.routes.hysteria.auth import router as hysteria_auth_router
from backend.scheduler_jobs.limits import enforce_client_limits_and_rules
from backend.sentinel_core_bridge import (
    clear_in_memory_core_logs,
    compile_node_server_config,
    configure_supervisor,
    get_active_sessions,
    get_core_version,
    get_in_memory_core_logs,
    kick_client,
    query_all_cores_traffic,
    reset_unified_traffic_stats,
    start_core,
    stop_core,
)


def _get_free_port(start: int = 0) -> int:
    if start > 0:
        for port in range(start, start + 150):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                try:
                    s.bind(("127.0.0.1", port))
                    return port
                except OSError:
                    continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_tcp_open(host: str, port: int, timeout: float = 8.0, diag_file: Path | None = None) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.4):
                return
        except OSError:
            time.sleep(0.1)
    extra = ""
    if diag_file and diag_file.exists():
        extra = f"\nLogs ({diag_file.name}):\n{diag_file.read_text(encoding='utf-8', errors='replace')}"
    raise TimeoutError(f"TCP {host}:{port} did not open within {timeout}s{extra}")


def _wait_udp_listening_delay(seconds: float = 0.7) -> None:
    time.sleep(seconds)


class _PayloadAndHoldHandler(http.server.BaseHTTPRequestHandler):
    """Test target server supporting exact download, exact upload, and held streams."""

    hold_connected = threading.Event()
    stop_hold = threading.Event()
    hold_interrupted = threading.Event()

    def do_GET(self):
        if self.path.startswith("/download"):
            size = 1024
            if "size=" in self.path:
                try:
                    size = int(self.path.split("size=", 1)[1].split("&", 1)[0])
                except ValueError:
                    size = 1024
            chunk = (b"D" * min(size, 65536))
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(size))
            self.send_header("Connection", "close")
            self.end_headers()
            remaining = size
            while remaining > 0:
                piece = chunk if remaining >= len(chunk) else chunk[:remaining]
                self.wfile.write(piece)
                remaining -= len(piece)
            self.wfile.flush()
            return

        if self.path.startswith("/hold"):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.hold_connected.set()
            try:
                self.wfile.write(b"HOLD_START\n")
                self.wfile.flush()
                deadline = time.time() + 15.0
                while time.time() < deadline and not self.stop_hold.is_set():
                    time.sleep(0.15)
                    self.wfile.write(b"tick\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                self.hold_interrupted.set()
            return

        body = b"OK_TARGET"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path.startswith("/upload"):
            length = int(self.headers.get("Content-Length", "0") or "0")
            received = 0
            while received < length:
                chunk = self.rfile.read(min(65536, length - received))
                if not chunk:
                    break
                received += len(chunk)
            body = f"UPLOADED:{received}".encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_response(404)
        self.end_headers()

    def log_message(self, format, *args):
        pass


def _allow_loopback_in_xray_direct(xray_cfg: dict) -> dict:
    """Allow 127.0.0.1/::1 on freedom outbound in local E2E tests (Xray v26.11+ blocks loopback by default)."""
    for ob in xray_cfg.get("outbounds", []) or []:
        if ob.get("protocol") == "freedom" or ob.get("tag") == "direct":
            settings_dict = ob.setdefault("settings", {})
            settings_dict["finalRules"] = [{"action": "allow", "ip": ["127.0.0.1/32", "::1/128"]}]
    return xray_cfg


def _terminate_proc(proc: subprocess.Popen | None) -> None:
    if not proc:
        return
    try:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=4)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _start_panel_auth_server(port: int):
    auth_app = FastAPI()
    auth_app.include_router(hysteria_auth_router)
    config = uvicorn.Config(auth_app, host="127.0.0.1", port=port, log_level="warning", ws="none")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    _wait_tcp_open("127.0.0.1", port, timeout=8.0)
    return server, thread


def _launch_hysteria_client(cfg_file: Path, log_file: Path, http_port: int) -> subprocess.Popen:
    with log_file.open("w", encoding="utf-8") as fh:
        proc = subprocess.Popen(
            [str(HYSTERIA_BIN_PATH), "client", "--disable-update-check", "-c", str(cfg_file)],
            stdout=fh,
            stderr=subprocess.STDOUT,
        )
    _wait_tcp_open("127.0.0.1", http_port, diag_file=log_file)
    return proc


def _ensure_hysteria_cert(tmp_path: Path) -> tuple[str, str]:
    if HYSTERIA_CERT_PATH.exists() and HYSTERIA_KEY_PATH.exists():
        return str(HYSTERIA_CERT_PATH.resolve()), str(HYSTERIA_KEY_PATH.resolve())
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    import ipaddress

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName("localhost"), x509.IPAddress(ipaddress.IPv4Address("127.0.0.1"))]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    cert_file = tmp_path / "hy_test.crt"
    key_file = tmp_path / "hy_test.key"
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    return str(cert_file.resolve()), str(key_file.resolve())


@pytest.fixture(autouse=True)
def _clean_db_and_core_state():
    _PayloadAndHoldHandler.hold_connected.clear()
    _PayloadAndHoldHandler.stop_hold.clear()
    _PayloadAndHoldHandler.hold_interrupted.clear()

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with db_session() as session:
        session.query(ClientStats).delete()
        session.query(Inbound).delete()
        session.commit()
    reset_unified_traffic_stats()
    clear_in_memory_core_logs("xray")
    clear_in_memory_core_logs("sing-box")
    clear_in_memory_core_logs("hysteria")
    clear_in_memory_core_logs("hysteria2")

    yield

    _PayloadAndHoldHandler.stop_hold.set()
    for core_name in ("xray", "sing-box", "hysteria2", "hysteria"):
        try:
            stop_core(core_name)
        except Exception:
            pass
    reset_unified_traffic_stats()
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def target_http_server():
    port = _get_free_port()
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), _PayloadAndHoldHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield port
    _PayloadAndHoldHandler.stop_hold.set()
    httpd.shutdown()
    httpd.server_close()


@pytest.mark.asyncio
async def test_real_singbox_traffic_and_session_tracker_kick(tmp_path, target_http_server):
    """
    Verifies on real sing-box v1.14+:
    1. Asymmetric download (1.2 MB) + upload (200 KB) map to ClientStats.down and ClientStats.up accurately.
    2. An actively held streaming connection is terminated via kick_client(email) even when Clash /connections
       omits metadata.user (resolved by CloseSingBoxConnectionsWithSecret via SessionTracker sourceIP:sourcePort).
    """
    if not SINGBOX_BIN_PATH.exists():
        pytest.skip(f"sing-box binary missing at {SINGBOX_BIN_PATH}")

    v_sb = get_core_version("sing-box", str(SINGBOX_BIN_PATH))
    assert "1." in str(v_sb), f"Unexpected sing-box version: {v_sb}"

    server_port = _get_free_port()
    clash_port = _get_free_port()
    client_proxy_port = _get_free_port()
    user_email = "alice@sb.test"
    user_uuid = "10000000-0000-4000-8000-000000000201"

    with db_session() as session:
        ib = Inbound(
            remark="SB-Kick-VLESS",
            port=server_port,
            protocol="vless",
            core="sing-box",
            stream_settings=json.dumps({"security": "none", "network": "tcp"}),
            enable=1,
        )
        session.add(ib)
        session.flush()
        ib_id = ib.id
        session.add(
            ClientStats(
                inbound_id=ib_id,
                email=user_email,
                client_uuid_or_pwd=user_uuid,
                enable=1,
            )
        )
        session.commit()

    set_setting("singbox_loglevel", "info")
    sb_cfg = compile_node_server_config("singbox")
    assert sb_cfg and sb_cfg.get("inbounds"), "Failed to compile sing-box server config"
    sb_cfg.setdefault("log", {})["level"] = "info"
    sb_cfg.pop("dns", None)
    sb_cfg["route"] = {"final": "direct"}
    sb_cfg.setdefault("experimental", {}).setdefault("clash_api", {})["external_controller"] = f"127.0.0.1:{clash_port}"
    clash_secret = sb_cfg["experimental"]["clash_api"].get("secret", "")

    server_cfg_file = tmp_path / "sb_server.json"
    server_cfg_file.write_text(json.dumps(sb_cfg, indent=2), encoding="utf-8")

    configure_supervisor(clash_addr=f"127.0.0.1:{clash_port}", clash_secret=clash_secret)
    assert start_core("sing-box", str(SINGBOX_BIN_PATH), str(server_cfg_file)) is True

    client_cfg = {
        "log": {"level": "warn"},
        "inbounds": [{"type": "http", "tag": "http-in", "listen": "127.0.0.1", "listen_port": client_proxy_port}],
        "outbounds": [
            {
                "type": "vless",
                "tag": "vless-out",
                "server": "127.0.0.1",
                "server_port": server_port,
                "uuid": user_uuid,
            }
        ],
    }
    client_cfg_file = tmp_path / "sb_client.json"
    client_cfg_file.write_text(json.dumps(client_cfg, indent=2), encoding="utf-8")

    client_proc = None
    hold_thread = None
    try:
        client_proc = subprocess.Popen(
            [str(SINGBOX_BIN_PATH), "run", "-c", str(client_cfg_file)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        _wait_tcp_open("127.0.0.1", server_port)
        _wait_tcp_open("127.0.0.1", client_proxy_port)
        _wait_tcp_open("127.0.0.1", clash_port)

        proxy_url = f"http://127.0.0.1:{client_proxy_port}"
        dl_size = 1_200_000
        ul_size = 200_000

        with httpx.Client(proxy=proxy_url, timeout=15.0) as hc:
            r_dl = hc.get(f"http://127.0.0.1:{target_http_server}/download?size={dl_size}")
            assert r_dl.status_code == 200 and len(r_dl.content) == dl_size
            r_ul = hc.post(f"http://127.0.0.1:{target_http_server}/upload", content=b"U" * ul_size)
            assert r_ul.status_code == 200 and f"UPLOADED:{ul_size}" in r_ul.text

        # Hold a live streaming connection so /connections has an active connection whose
        # metadata.user is omitted by sing-box v1.14+ and must be resolved via SessionTracker.
        hold_errors: list[str] = []
        hold_done = threading.Event()

        def _run_hold():
            try:
                with httpx.Client(proxy=proxy_url, timeout=20.0) as hc:
                    with hc.stream("GET", f"http://127.0.0.1:{target_http_server}/hold") as resp:
                        for _ in resp.iter_bytes():
                            pass
            except Exception as exc:
                hold_errors.append(repr(exc))
            finally:
                hold_done.set()

        hold_thread = threading.Thread(target=_run_hold, daemon=True)
        hold_thread.start()
        assert _PayloadAndHoldHandler.hold_connected.wait(timeout=8.0), "Hold stream never connected through sing-box"

        # Wait briefly for stdout log ingestion into SessionTracker + Clash connections snapshot
        deadline = time.time() + 5.0
        while time.time() < deadline:
            sessions = get_active_sessions() or []
            if any(s.get("email") == user_email for s in sessions):
                break
            await asyncio.sleep(0.15)

        query_all_cores_traffic()
        await asyncio.sleep(0.15)
        query_all_cores_traffic()  # second poll must not compound

        with db_session() as session:
            cs = session.query(ClientStats).filter_by(email=user_email).first()
            ib_row = session.query(Inbound).filter_by(id=ib_id).first()
            assert cs is not None and ib_row is not None
            assert cs.down >= dl_size, f"Expected down >= {dl_size}, got {cs.down}"
            assert cs.down < dl_size * 1.4, f"Unexpected compounding in down: {cs.down}"
            assert cs.up >= ul_size, f"Expected up >= {ul_size}, got {cs.up}"
            assert cs.up < ul_size * 1.8, f"Unexpected compounding in up: {cs.up}"
            assert cs.down > cs.up * 3, f"Direction check failed: down={cs.down} up={cs.up}"
            assert ib_row.down == cs.down and ib_row.up == cs.up

        headers = {"Authorization": f"Bearer {clash_secret}"} if clash_secret else {}
        conns_before = httpx.get(f"http://127.0.0.1:{clash_port}/connections", headers=headers, timeout=3.0).json()
        active_before = conns_before.get("connections") or []
        assert len(active_before) >= 1, f"Expected active /hold connection in Clash API, got: {conns_before}"

        # Kick via sentinel-core (must resolve user via SessionTracker despite empty metadata.user)
        assert kick_client(user_email) is True

        assert hold_done.wait(timeout=5.0), "Held sing-box client stream did NOT close after kick_client()"
        conns_after = httpx.get(f"http://127.0.0.1:{clash_port}/connections", headers=headers, timeout=3.0).json()
        assert len(conns_after.get("connections") or []) == 0, f"Expected 0 connections after kick, got: {conns_after}"
    finally:
        _terminate_proc(client_proc)
        if hold_thread:
            hold_thread.join(timeout=2.0)


@pytest.mark.asyncio
async def test_real_xray_traffic_and_user_removal_kick(tmp_path, target_http_server):
    """
    Verifies on real Xray v26.11+:
    1. Download (1.2 MB) and Upload (200 KB) are accurately recorded once (no compounding).
    2. kick_client(email) runs `xray api rmu` against the live gRPC API so further requests fail (503/error).
    """
    if not XRAY_BIN_PATH.exists() or not SINGBOX_BIN_PATH.exists():
        pytest.skip("xray or sing-box binary missing")

    v_xr = get_core_version("xray", str(XRAY_BIN_PATH))
    assert "26." in str(v_xr) or "25." in str(v_xr), f"Unexpected Xray version: {v_xr}"

    server_port = _get_free_port()
    api_port = _get_free_port()
    client_proxy_port = _get_free_port()
    user_email = "alice@xr.test"
    user_uuid = "10000000-0000-4000-8000-000000000301"

    with db_session() as session:
        ib = Inbound(
            remark="Xray-Kick-VLESS",
            port=server_port,
            protocol="vless",
            core="xray",
            stream_settings=json.dumps({"security": "none", "network": "tcp"}),
            enable=1,
        )
        session.add(ib)
        session.flush()
        ib_id = ib.id
        session.add(
            ClientStats(
                inbound_id=ib_id,
                email=user_email,
                client_uuid_or_pwd=user_uuid,
                enable=1,
            )
        )
        session.commit()

    set_setting("xray_loglevel", "info")
    xray_cfg = compile_node_server_config("xray")
    assert xray_cfg and xray_cfg.get("inbounds"), "Failed to compile xray server config"
    xray_cfg.setdefault("log", {})["loglevel"] = "info"
    xray_cfg["log"].pop("access", None)
    for ib in xray_cfg["inbounds"]:
        if ib.get("tag") == "api":
            ib["port"] = api_port
            ib["listen"] = "127.0.0.1"
    _allow_loopback_in_xray_direct(xray_cfg)

    server_cfg_file = tmp_path / "xray_server.json"
    server_cfg_file.write_text(json.dumps(xray_cfg, indent=2), encoding="utf-8")

    configure_supervisor(xray_api_addr=f"127.0.0.1:{api_port}")
    assert start_core("xray", str(XRAY_BIN_PATH), str(server_cfg_file)) is True

    client_cfg = {
        "log": {"level": "warn"},
        "inbounds": [{"type": "http", "tag": "http-in", "listen": "127.0.0.1", "listen_port": client_proxy_port}],
        "outbounds": [
            {
                "type": "vless",
                "tag": "vless-out",
                "server": "127.0.0.1",
                "server_port": server_port,
                "uuid": user_uuid,
            }
        ],
    }
    client_cfg_file = tmp_path / "xray_client.json"
    client_cfg_file.write_text(json.dumps(client_cfg, indent=2), encoding="utf-8")

    client_proc = None
    try:
        client_proc = subprocess.Popen(
            [str(SINGBOX_BIN_PATH), "run", "-c", str(client_cfg_file)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        _wait_tcp_open("127.0.0.1", server_port)
        _wait_tcp_open("127.0.0.1", api_port)
        _wait_tcp_open("127.0.0.1", client_proxy_port)

        proxy_url = f"http://127.0.0.1:{client_proxy_port}"
        dl_size = 1_200_000
        ul_size = 200_000

        with httpx.Client(proxy=proxy_url, timeout=15.0) as hc:
            r_dl = hc.get(f"http://127.0.0.1:{target_http_server}/download?size={dl_size}")
            assert r_dl.status_code == 200 and len(r_dl.content) == dl_size
            r_ul = hc.post(f"http://127.0.0.1:{target_http_server}/upload", content=b"X" * ul_size)
            assert r_ul.status_code == 200 and f"UPLOADED:{ul_size}" in r_ul.text

        await asyncio.sleep(0.25)
        query_all_cores_traffic()
        await asyncio.sleep(0.15)
        query_all_cores_traffic()  # no compounding

        with db_session() as session:
            cs = session.query(ClientStats).filter_by(email=user_email).first()
            ib_row = session.query(Inbound).filter_by(id=ib_id).first()
            assert cs is not None and ib_row is not None
            assert cs.down >= dl_size and cs.down < dl_size * 1.4
            assert cs.up >= ul_size and cs.up < ul_size * 1.8
            assert cs.down > cs.up * 3
            assert ib_row.down == cs.down and ib_row.up == cs.up

        assert kick_client(user_email) is True
        await asyncio.sleep(0.25)

        blocked = False
        try:
            r_after = httpx.get(f"http://127.0.0.1:{target_http_server}/", proxy=proxy_url, timeout=4.0)
            blocked = r_after.status_code != 200
        except Exception:
            blocked = True
        assert blocked, "Expected kicked Xray VLESS client to fail on subsequent request"
    finally:
        _terminate_proc(client_proc)


@pytest.mark.asyncio
async def test_real_hysteria_direction_webhook_auth_and_kick(tmp_path, target_http_server, monkeypatch):
    """
    Verifies on real Hysteria v2.14+:
    1. t.Tx maps to UpBytes (client upload) and t.Rx maps to DownBytes (client download) — not swapped!
    2. Real FastAPI /api/hysteria/auth authenticates enabled users via hysteria_internal_secret.
    3. enforce_client_limits_and_rules() disables exceeded user and calls kick_client() (`POST /kick`),
       dropping the active client session and causing webhook reconnect rejection.
    """
    if not HYSTERIA_BIN_PATH.exists():
        pytest.skip(f"Hysteria binary missing at {HYSTERIA_BIN_PATH}")

    v_hy = get_core_version("hysteria2", str(HYSTERIA_BIN_PATH))
    assert "2." in str(v_hy), f"Unexpected Hysteria version: {v_hy}"

    panel_port = _get_free_port()
    hy_port = _get_free_port()
    hy_client_http_port = _get_free_port()
    cert_path, key_path = _ensure_hysteria_cert(tmp_path)

    user_email = "alice@hy.test"
    user_password = "hy_password_2026"
    set_setting("hysteria_internal_secret", "test_hy_secret_token_999")
    monkeypatch.setattr(settings, "PANEL_PORT", panel_port, raising=False)
    monkeypatch.setattr("backend.cores.hysteria.config.SSL_CERT_PATH", tmp_path / "missing_panel.crt")
    monkeypatch.setattr("backend.cores.hysteria.config.SSL_KEY_PATH", tmp_path / "missing_panel.key")
    monkeypatch.setattr("backend.infra.service_restart.restart_services_background", lambda delay=0.5: None)

    panel_server, panel_thread = _start_panel_auth_server(panel_port)
    client_proc = None
    try:
        with db_session() as session:
            ib = Inbound(
                remark="Hy2-Real-Direct",
                port=hy_port,
                protocol="hysteria2",
                core="hysteria",
                enable=1,
            )
            session.add(ib)
            session.flush()
            ib_id = ib.id
            session.add(
                ClientStats(
                    inbound_id=ib_id,
                    email=user_email,
                    client_uuid_or_pwd=user_password,
                    enable=1,
                )
            )
            session.commit()

        hy_cfg = generate_hysteria_config(
            inbound_id=ib_id,
            port=hy_port,
            clients=[{"email": user_email, "client_uuid_or_pwd": user_password, "enable": 1}],
            stream_settings={
                "hysteria": {
                    "certMode": "custom",
                    "certPath": cert_path,
                    "keyPath": key_path,
                    "routingViaXray": False,
                }
            },
        )
        assert hy_cfg and "trafficStats" in hy_cfg
        hy_cfg.setdefault("log", {})["level"] = "info"
        admin_port = int(str(hy_cfg["trafficStats"]["listen"]).rsplit(":", 1)[1])

        hy_cfg_file = tmp_path / "hysteria_server.json"
        hy_cfg_file.write_text(json.dumps(hy_cfg, indent=2), encoding="utf-8")

        configure_supervisor(hysteria_ports=[admin_port])
        assert start_core("hysteria2", str(HYSTERIA_BIN_PATH), str(hy_cfg_file)) is True
        _wait_tcp_open("127.0.0.1", admin_port)
        _wait_udp_listening_delay(0.6)

        hy_client_cfg = {
            "server": f"127.0.0.1:{hy_port}",
            "auth": f"{user_email}:{user_password}",
            "tls": {"sni": "localhost", "insecure": True},
            "http": {"listen": f"127.0.0.1:{hy_client_http_port}"},
        }
        hy_client_file = tmp_path / "hysteria_client.json"
        hy_client_file.write_text(json.dumps(hy_client_cfg, indent=2), encoding="utf-8")

        client_proc = _launch_hysteria_client(hy_client_file, tmp_path / "hy_client.log", hy_client_http_port)

        proxy_url = f"http://127.0.0.1:{hy_client_http_port}"
        dl_size = 1_500_000
        ul_size = 250_000

        with httpx.Client(proxy=proxy_url, timeout=15.0) as hc:
            r_dl = hc.get(f"http://127.0.0.1:{target_http_server}/download?size={dl_size}")
            assert r_dl.status_code == 200 and len(r_dl.content) == dl_size
            r_ul = hc.post(f"http://127.0.0.1:{target_http_server}/upload", content=b"H" * ul_size)
            assert r_ul.status_code == 200 and f"UPLOADED:{ul_size}" in r_ul.text

        await asyncio.sleep(0.25)
        query_all_cores_traffic()
        await asyncio.sleep(0.15)
        query_all_cores_traffic()  # repeated poll must not double-count

        with db_session() as session:
            cs = session.query(ClientStats).filter_by(email=user_email).first()
            ib_row = session.query(Inbound).filter_by(id=ib_id).first()
            assert cs is not None and ib_row is not None
            # Verify rx -> DownBytes and tx -> UpBytes direction (not swapped!)
            assert cs.down >= dl_size and cs.down < dl_size * 1.4, f"Expected down ~1.5MB, got {cs.down}"
            assert cs.up >= ul_size and cs.up < ul_size * 1.8, f"Expected up ~250KB, got {cs.up}"
            assert cs.down > cs.up * 3, f"Hysteria tx/rx inverted check failed: down={cs.down}, up={cs.up}"
            assert ib_row.down == cs.down and ib_row.up == cs.up
            # Lower limit below used bytes to trigger automated enforcement + kick
            cs.total = cs.up + cs.down - 10
            session.commit()

        enforce_client_limits_and_rules(notify_admin_fn=lambda *a, **kw: None)
        await asyncio.sleep(0.3)

        with db_session() as session:
            cs_after = session.query(ClientStats).filter_by(email=user_email).first()
            assert cs_after.enable == 0, "Expected enforce_client_limits_and_rules to disable over-limit client"

        # Verify subsequent request is dropped/rejected (kicked from server & auth webhook denies reconnect)
        rejected = False
        for _ in range(3):
            try:
                r_after = httpx.get(f"http://127.0.0.1:{target_http_server}/", proxy=proxy_url, timeout=3.0)
                if r_after.status_code != 200:
                    rejected = True
                    break
            except Exception:
                rejected = True
                break
            await asyncio.sleep(0.2)
        assert rejected, "Expected kicked Hysteria 2 client to lose tunnel access"

        # Direct webhook verification: auth webhook now rejects disabled client
        secret = get_setting("hysteria_internal_secret")
        auth_resp = httpx.post(
            f"http://127.0.0.1:{panel_port}/api/hysteria/auth?secret={secret}",
            json={"addr": "198.51.100.42:5555", "auth": f"{user_email}:{user_password}", "tx": 0},
            timeout=3.0,
        )
        assert auth_resp.status_code == 200 and auth_resp.json().get("ok") is False
    finally:
        _terminate_proc(client_proc)
        panel_server.should_exit = True
        panel_thread.join(timeout=3.0)


@pytest.mark.asyncio
async def test_real_hysteria_routed_via_xray_no_double_counting_and_kick(tmp_path, target_http_server, monkeypatch):
    """
    Critical E2E Verification with REAL hysteria.exe v2.14+ + REAL xray.exe v26.11+:
    When Hysteria 2 has `routingViaXray: True` (even with `socksUsername="alice"` matching the prefix
    of Hysteria user `"alice@chain.test"` AND the same user also present on a separate Xray VLESS inbound):
    1. Compiled `inbound-{id}-socks` in Xray sets `"userLevel": 99`.
    2. Real traffic (~2 MB download + ~256 KB upload) traverses Hysteria -> Xray SOCKS bridge -> Xray direct -> target HTTP.
    3. `xray api statsquery` emits ZERO `user>>>alice...` metrics on the bridge inbound.
    4. Hysteria ClientStats, Inbound, and ClientTrafficDaily count exact 1x traffic (~2 MB down, NEVER ~4 MB).
    5. Secondary Xray VLESS Inbound and ClientStats stay at 0 (no cross-core double attribution).
    6. kick_client("alice@chain.test") drops the Hysteria->Xray chained session cleanly.
    """
    if not HYSTERIA_BIN_PATH.exists() or not XRAY_BIN_PATH.exists():
        pytest.skip("Hysteria or Xray binary missing")

    panel_port = _get_free_port()
    hy_port = _get_free_port()
    xray_vless_port = _get_free_port()
    xray_api_port = _get_free_port()
    socks_port = _get_free_port(20050)
    hy_inbound_id = socks_port - 20000
    hy_client_http_port = _get_free_port()
    cert_path, key_path = _ensure_hysteria_cert(tmp_path)

    user_email = "alice@chain.test"
    user_password = "chain_pwd_2026"
    socks_username = "alice"  # Worst-case: collides with `alice` prefix of `alice@chain.test`
    socks_password = "bridge_secret_password"

    set_setting("hysteria_internal_secret", "chain_hy_secret_123")
    set_setting("xray_loglevel", "info")
    monkeypatch.setattr(settings, "PANEL_PORT", panel_port, raising=False)
    monkeypatch.setattr("backend.cores.hysteria.config.SSL_CERT_PATH", tmp_path / "missing_panel.crt")
    monkeypatch.setattr("backend.cores.hysteria.config.SSL_KEY_PATH", tmp_path / "missing_panel.key")
    monkeypatch.setattr("backend.infra.service_restart.restart_services_background", lambda delay=0.5: None)

    panel_server, panel_thread = _start_panel_auth_server(panel_port)
    client_proc = None
    try:
        hy_stream_settings = {
            "hysteria": {
                "certMode": "custom",
                "certPath": cert_path,
                "keyPath": key_path,
                "routingViaXray": True,
                "socksUsername": socks_username,
                "socksPassword": socks_password,
            }
        }
        with db_session() as session:
            hy_ib = Inbound(
                id=hy_inbound_id,
                remark="Hy2-Via-Xray",
                port=hy_port,
                protocol="hysteria2",
                core="hysteria",
                stream_settings=json.dumps(hy_stream_settings),
                enable=1,
            )
            xr_ib = Inbound(
                id=hy_inbound_id + 1,
                remark="Xray-Secondary-VLESS",
                port=xray_vless_port,
                protocol="vless",
                core="xray",
                stream_settings=json.dumps({"security": "none", "network": "tcp"}),
                enable=1,
            )
            session.add_all([hy_ib, xr_ib])
            session.flush()
            xr_ib_id = xr_ib.id
            session.add_all(
                [
                    ClientStats(
                        inbound_id=hy_inbound_id,
                        email=user_email,
                        client_uuid_or_pwd=user_password,
                        enable=1,
                    ),
                    ClientStats(
                        inbound_id=xr_ib_id,
                        email=user_email,
                        client_uuid_or_pwd="10000000-0000-4000-8000-000000000401",
                        enable=1,
                    ),
                ]
            )
            session.commit()

        # 1. Compile BOTH real configs via panel + sentinel-core
        xray_cfg = compile_node_server_config("xray")
        assert xray_cfg and xray_cfg.get("inbounds")
        xray_cfg.setdefault("log", {})["loglevel"] = "info"
        xray_cfg["log"].pop("access", None)
        bridge_ib = None
        for ib in xray_cfg["inbounds"]:
            if ib.get("tag") == "api":
                ib["port"] = xray_api_port
                ib["listen"] = "127.0.0.1"
            elif ib.get("tag") == f"inbound-{hy_inbound_id}-socks":
                bridge_ib = ib
        assert bridge_ib is not None, f"Missing inbound-{hy_inbound_id}-socks in compiled Xray config"
        assert bridge_ib.get("settings", {}).get("userLevel") == 99, (
            f"Expected userLevel=99 on {bridge_ib['tag']}, got: {bridge_ib.get('settings')}"
        )
        _allow_loopback_in_xray_direct(xray_cfg)

        hy_cfg = generate_hysteria_config(
            inbound_id=hy_inbound_id,
            port=hy_port,
            clients=[{"email": user_email, "client_uuid_or_pwd": user_password, "enable": 1}],
            stream_settings=hy_stream_settings,
        )
        assert hy_cfg and "trafficStats" in hy_cfg and hy_cfg.get("outbounds"), "Failed to compile Hysteria via Xray config"
        hy_cfg.setdefault("log", {})["level"] = "info"
        hy_admin_port = int(str(hy_cfg["trafficStats"]["listen"]).rsplit(":", 1)[1])

        xray_cfg_file = tmp_path / "xray_chain_server.json"
        hy_cfg_file = tmp_path / "hysteria_chain_server.json"
        xray_cfg_file.write_text(json.dumps(xray_cfg, indent=2), encoding="utf-8")
        hy_cfg_file.write_text(json.dumps(hy_cfg, indent=2), encoding="utf-8")

        configure_supervisor(xray_api_addr=f"127.0.0.1:{xray_api_port}", hysteria_ports=[hy_admin_port])
        assert start_core("xray", str(XRAY_BIN_PATH), str(xray_cfg_file)) is True
        _wait_tcp_open("127.0.0.1", xray_api_port)
        _wait_tcp_open("127.0.0.1", socks_port)

        assert start_core("hysteria2", str(HYSTERIA_BIN_PATH), str(hy_cfg_file)) is True
        _wait_tcp_open("127.0.0.1", hy_admin_port)
        _wait_udp_listening_delay(0.6)

        # 2. Launch real hysteria.exe client -> hysteria server -> xray bridge -> local HTTP server
        hy_client_cfg = {
            "server": f"127.0.0.1:{hy_port}",
            "auth": f"{user_email}:{user_password}",
            "tls": {"sni": "localhost", "insecure": True},
            "http": {"listen": f"127.0.0.1:{hy_client_http_port}"},
        }
        hy_client_file = tmp_path / "hy_chain_client.json"
        hy_client_file.write_text(json.dumps(hy_client_cfg, indent=2), encoding="utf-8")

        client_proc = _launch_hysteria_client(hy_client_file, tmp_path / "hy_chain_client.log", hy_client_http_port)

        proxy_url = f"http://127.0.0.1:{hy_client_http_port}"
        dl_size = 2_000_000
        ul_size = 256_000

        with httpx.Client(proxy=proxy_url, timeout=20.0) as hc:
            r_dl = hc.get(f"http://127.0.0.1:{target_http_server}/download?size={dl_size}")
            assert r_dl.status_code == 200 and len(r_dl.content) == dl_size
            r_ul = hc.post(f"http://127.0.0.1:{target_http_server}/upload", content=b"C" * ul_size)
            assert r_ul.status_code == 200 and f"UPLOADED:{ul_size}" in r_ul.text

        await asyncio.sleep(0.35)

        # 3. Verify Xray gRPC statsquery has NO `user>>>alice...` entries for inbound-{id}-socks!
        stats_proc = subprocess.run(
            [str(XRAY_BIN_PATH), "api", "statsquery", f"--server=127.0.0.1:{xray_api_port}"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert stats_proc.returncode == 0, f"xray api statsquery failed: {stats_proc.stderr}"
        stats_json = json.loads(stats_proc.stdout or "{}")
        user_stats = [
            s for s in (stats_json.get("stat") or [])
            if str(s.get("name", "")).startswith("user>>>")
        ]
        assert not user_stats, f"Xray emitted duplicate user>>> stats on bridge inbound: {user_stats}"
        outbound_down = sum(
            int(s.get("value", 0) or 0)
            for s in (stats_json.get("stat") or [])
            if s.get("name") == "outbound>>>direct>>>traffic>>>downlink"
        )
        assert outbound_down >= dl_size, f"Expected traffic to actually pass through Xray direct outbound, got {outbound_down}"

        # 4. Run repeated query_all_cores_traffic() polls + enforce_client_limits_and_rules() daily accounting
        query_all_cores_traffic()
        await asyncio.sleep(0.15)
        query_all_cores_traffic()
        await asyncio.sleep(0.15)
        query_all_cores_traffic()
        enforce_client_limits_and_rules(notify_admin_fn=lambda *a, **kw: None)

        with db_session() as session:
            hy_cs = session.query(ClientStats).filter_by(inbound_id=hy_inbound_id, email=user_email).first()
            xr_cs = session.query(ClientStats).filter_by(inbound_id=xr_ib_id, email=user_email).first()
            hy_ib_row = session.query(Inbound).filter_by(id=hy_inbound_id).first()
            xr_ib_row = session.query(Inbound).filter_by(id=xr_ib_id).first()
            daily = session.query(ClientTrafficDaily).filter_by(email=user_email).first()

            assert hy_cs is not None and xr_cs is not None
            # Crucial non-duplication assertions: exact ~1x (never 2x!)
            assert hy_cs.down >= dl_size, f"Expected Hysteria down >= {dl_size}, got {hy_cs.down}"
            assert hy_cs.down < dl_size * 1.35, f"Double-counting suspected! Expected ~2MB, got down={hy_cs.down}"
            assert hy_cs.up >= ul_size and hy_cs.up < ul_size * 1.8, f"Expected up ~256KB, got up={hy_cs.up}"
            assert hy_ib_row.down == hy_cs.down and hy_ib_row.up == hy_cs.up
            assert xr_cs.down == 0 and xr_cs.up == 0, f"Secondary Xray ClientStats polluted: {xr_cs.down}/{xr_cs.up}"
            assert xr_ib_row.down == 0 and xr_ib_row.up == 0, f"Secondary Xray Inbound polluted: {xr_ib_row.down}/{xr_ib_row.up}"
            assert daily is not None
            assert daily.down == hy_cs.down and daily.up == hy_cs.up

        # Verify no phantom Xray session was created for socksUsername
        sessions = get_active_sessions() or []
        phantom_xray = [s for s in sessions if s.get("core") == "xray" and s.get("email") == socks_username]
        assert not phantom_xray, f"Phantom Xray bridge session recorded: {phantom_xray}"

        # 5. Disable & kick client on the Hysteria->Xray chain
        with db_session() as session:
            c_upd = session.query(ClientStats).filter_by(inbound_id=hy_inbound_id, email=user_email).first()
            c_upd.enable = 0
            session.commit()

        assert kick_client(user_email) is True
        await asyncio.sleep(0.3)

        rejected = False
        for _ in range(3):
            try:
                r_after = httpx.get(f"http://127.0.0.1:{target_http_server}/", proxy=proxy_url, timeout=3.0)
                if r_after.status_code != 200:
                    rejected = True
                    break
            except Exception:
                rejected = True
                break
            await asyncio.sleep(0.2)
        assert rejected, "Expected kicked Hysteria->Xray chained client to lose tunnel access"
    finally:
        _terminate_proc(client_proc)
        panel_server.should_exit = True
        panel_thread.join(timeout=3.0)


@pytest.mark.asyncio
async def test_real_hysteria_routed_via_xray_to_external_proxy_outbound_and_block_rules(tmp_path, target_http_server, monkeypatch):
    """
    Live end-to-end routing proof with real hysteria.exe + xray.exe:
    1. Hysteria 2 inbound (routingViaXray=True) connects to Xray bridge inbound-{id}-socks.
    2. Routing rule targeting inbound-{id} with domain:routed.example.test resolves to inbound-{id}-socks
       and steers traffic into external proxy outbound `proxy-up` (SOCKS5 relay -> target_http_server).
    3. Blocked domain rule (`domain:blocked.example.test`) blocks traffic inside Xray before reaching upstream/target.
    4. QUIC preset rule (`protocols=["udp"], ports=["443"]`) compiles to udp:443 without blocking direct TCP traffic.
    """
    if not HYSTERIA_BIN_PATH.exists() or not XRAY_BIN_PATH.exists():
        pytest.skip("hysteria or xray binary missing")

    from backend.database.crud.outbounds import add_outbound, delete_outbound
    from backend.database.crud.routing import add_routing_rule, delete_routing_rule

    # Minimal multi-threaded local SOCKS5 relay recording target domains routed through `proxy-up`
    upstream_hits: list[tuple[str, int]] = []
    upstream_lock = threading.Lock()
    socks_stop = threading.Event()
    upstream_port = _get_free_port()

    def _pipe_sockets(src: socket.socket, dst: socket.socket):
        try:
            while not socks_stop.is_set():
                chunk = src.recv(16384)
                if not chunk:
                    break
                dst.sendall(chunk)
        except OSError:
            pass
        finally:
            try:
                dst.shutdown(socket.SHUT_WR)
            except OSError:
                pass

    def _handle_socks5_client(conn: socket.socket):
        remote = None
        try:
            conn.settimeout(10.0)
            greeting = conn.recv(256)
            if len(greeting) < 2 or greeting[0] != 5:
                return
            conn.sendall(b"\x05\x00")
            hdr = conn.recv(4)
            if len(hdr) < 4 or hdr[0] != 5 or hdr[1] != 1:
                conn.sendall(b"\x05\x07\x00\x01\x00\x00\x00\x00\x00\x00")
                return
            atyp = hdr[3]
            if atyp == 1:
                host = socket.inet_ntoa(conn.recv(4))
            elif atyp == 3:
                dlen = conn.recv(1)[0]
                host = conn.recv(dlen).decode("utf-8", errors="replace")
            elif atyp == 4:
                host = socket.inet_ntop(socket.AF_INET6, conn.recv(16))
            else:
                conn.sendall(b"\x05\x08\x00\x01\x00\x00\x00\x00\x00\x00")
                return
            port_bytes = conn.recv(2)
            dst_port = int.from_bytes(port_bytes, "big")

            with upstream_lock:
                upstream_hits.append((host, dst_port))

            # Forward routed domains locally to our test target HTTP server
            remote_host = "127.0.0.1" if host in ("routed.example.test", "127.0.0.1") else host
            remote = socket.create_connection((remote_host, dst_port), timeout=5.0)
            conn.sendall(b"\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00")
            t1 = threading.Thread(target=_pipe_sockets, args=(conn, remote), daemon=True)
            t2 = threading.Thread(target=_pipe_sockets, args=(remote, conn), daemon=True)
            t1.start()
            t2.start()
            t1.join(timeout=10.0)
            t2.join(timeout=10.0)
        except Exception:
            try:
                conn.sendall(b"\x05\x04\x00\x01\x00\x00\x00\x00\x00\x00")
            except OSError:
                pass
        finally:
            try:
                conn.close()
            except OSError:
                pass
            if remote:
                try:
                    remote.close()
                except OSError:
                    pass

    socks_srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    socks_srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    socks_srv.bind(("127.0.0.1", upstream_port))
    socks_srv.listen(32)
    socks_srv.settimeout(0.25)

    def _accept_loop():
        while not socks_stop.is_set():
            try:
                c, _ = socks_srv.accept()
                threading.Thread(target=_handle_socks5_client, args=(c,), daemon=True).start()
            except socket.timeout:
                continue
            except OSError:
                break

    socks_thread = threading.Thread(target=_accept_loop, daemon=True)
    socks_thread.start()

    panel_port = _get_free_port()
    xray_api_port = _get_free_port()
    hy_port = _get_free_port()
    hy_client_http_port = _get_free_port()
    cert_path, key_path = _ensure_hysteria_cert(tmp_path)

    monkeypatch.setattr(settings, "PANEL_PORT", panel_port, raising=False)
    monkeypatch.setattr("backend.cores.hysteria.config.SSL_CERT_PATH", tmp_path / "missing_panel.crt")
    monkeypatch.setattr("backend.cores.hysteria.config.SSL_KEY_PATH", tmp_path / "missing_panel.key")
    monkeypatch.setattr("backend.infra.service_restart.restart_services_background", lambda delay=0.5: None)
    set_setting("hysteria_internal_secret", "hy_route_e2e_secret")
    panel_server, panel_thread = _start_panel_auth_server(panel_port)

    user_email = "router@hy.test"
    user_password = "hy_route_password_1"
    socks_username = "hy_bridge_router"
    socks_password = "hy_bridge_router_pass"

    hy_stream_settings = {
        "hysteria": {
            "routingViaXray": True,
            "socksUsername": socks_username,
            "socksPassword": socks_password,
            "certMode": "custom",
            "certPath": cert_path,
            "keyPath": key_path,
        }
    }

    with db_session() as session:
        hy_ib = Inbound(
            remark="Hysteria-Routed-E2E",
            port=hy_port,
            protocol="hysteria2",
            core="hysteria",
            stream_settings=json.dumps(hy_stream_settings),
            enable=1,
        )
        session.add(hy_ib)
        session.flush()
        hy_inbound_id = hy_ib.id
        session.add(
            ClientStats(
                inbound_id=hy_inbound_id,
                email=user_email,
                client_uuid_or_pwd=user_password,
                enable=1,
            )
        )
        session.commit()

    ob_proxy_id = add_outbound(
        remark="Upstream SOCKS Relay",
        protocol="socks",
        tag="proxy-up",
        settings_dict={"servers": [{"address": "127.0.0.1", "port": upstream_port}]},
    )
    r_proxy_id = add_routing_rule(
        remark="Hysteria Routed Domain to External SOCKS",
        outbound_tag="proxy-up",
        inbound_tags=[f"inbound-{hy_inbound_id}"],
        domains=["domain:routed.example.test"],
        enable=1,
        sort_order=10,
    )
    r_quic_id = add_routing_rule(
        remark="Block QUIC UDP 443",
        outbound_tag="blocked",
        protocols=["udp"],
        ports=["443"],
        enable=1,
        sort_order=20,
    )
    r_blk_id = add_routing_rule(
        remark="Block Forbidden Domain",
        outbound_tag="blocked",
        domains=["domain:blocked.example.test"],
        enable=1,
        sort_order=30,
    )

    client_proc = None
    try:
        xray_cfg = compile_node_server_config("xray")
        assert xray_cfg and xray_cfg.get("inbounds"), f"Failed to compile Xray routing bridge config: {xray_cfg}"
        xray_cfg.setdefault("log", {})["loglevel"] = "info"
        xray_cfg["log"].pop("access", None)

        bridge_tag = f"inbound-{hy_inbound_id}-socks"
        bridge_ib = next((ib for ib in xray_cfg["inbounds"] if ib.get("tag") == bridge_tag), None)
        assert bridge_ib is not None, f"Missing Hysteria bridge inbound {bridge_tag} in Xray config"
        socks_port = int(bridge_ib["port"])

        x_rules = xray_cfg.get("routing", {}).get("rules", [])
        routed_rule = next((r for r in x_rules if r.get("outboundTag") == "proxy-up"), None)
        assert routed_rule is not None and routed_rule.get("inboundTag") == [bridge_tag]
        quic_rule = next((r for r in x_rules if r.get("network") == "udp" and r.get("port") == "443"), None)
        assert quic_rule is not None and quic_rule.get("outboundTag") == "blocked"

        for ib in xray_cfg["inbounds"]:
            if ib.get("tag") == "api":
                ib["port"] = xray_api_port
                ib["listen"] = "127.0.0.1"
        _allow_loopback_in_xray_direct(xray_cfg)

        hy_cfg = generate_hysteria_config(
            hy_inbound_id,
            hy_port,
            clients=[{"email": user_email, "client_uuid_or_pwd": user_password, "enable": 1}],
            stream_settings=hy_stream_settings,
        )
        assert hy_cfg and "trafficStats" in hy_cfg and hy_cfg.get("outbounds")
        hy_cfg.setdefault("log", {})["level"] = "info"
        hy_admin_port = int(str(hy_cfg["trafficStats"]["listen"]).rsplit(":", 1)[1])

        xray_cfg_file = tmp_path / "xray_routed_server.json"
        hy_cfg_file = tmp_path / "hysteria_routed_server.json"
        xray_cfg_file.write_text(json.dumps(xray_cfg, indent=2), encoding="utf-8")
        hy_cfg_file.write_text(json.dumps(hy_cfg, indent=2), encoding="utf-8")

        configure_supervisor(xray_api_addr=f"127.0.0.1:{xray_api_port}", hysteria_ports=[hy_admin_port])
        assert start_core("xray", str(XRAY_BIN_PATH), str(xray_cfg_file)) is True
        _wait_tcp_open("127.0.0.1", xray_api_port)
        _wait_tcp_open("127.0.0.1", socks_port)

        assert start_core("hysteria2", str(HYSTERIA_BIN_PATH), str(hy_cfg_file)) is True
        _wait_tcp_open("127.0.0.1", hy_admin_port)
        _wait_udp_listening_delay(0.6)

        hy_client_cfg = {
            "server": f"127.0.0.1:{hy_port}",
            "auth": f"{user_email}:{user_password}",
            "tls": {"sni": "localhost", "insecure": True},
            "http": {"listen": f"127.0.0.1:{hy_client_http_port}"},
        }
        hy_client_file = tmp_path / "hy_routed_client.json"
        hy_client_file.write_text(json.dumps(hy_client_cfg, indent=2), encoding="utf-8")
        client_proc = _launch_hysteria_client(hy_client_file, tmp_path / "hy_routed_client.log", hy_client_http_port)

        proxy_url = f"http://127.0.0.1:{hy_client_http_port}"
        with httpx.Client(proxy=proxy_url, timeout=15.0) as hc:
            # 1) Routed domain -> must enter proxy-up SOCKS5 outbound
            routed_size = 65536
            r_routed = hc.get(f"http://routed.example.test:{target_http_server}/download?size={routed_size}")
            assert r_routed.status_code == 200 and len(r_routed.content) == routed_size

            # 2) Direct TCP to 127.0.0.1 -> must bypass proxy-up and still work (QUIC udp:443 must NOT break TCP)
            direct_size = 4096
            r_direct = hc.get(f"http://127.0.0.1:{target_http_server}/download?size={direct_size}")
            assert r_direct.status_code == 200 and len(r_direct.content) == direct_size

            # 3) Blocked domain -> must be dropped by Xray blackhole before reaching upstream or target
            blocked_ok = False
            try:
                r_blk_resp = hc.get(f"http://blocked.example.test:{target_http_server}/download?size=512", timeout=5.0)
                if r_blk_resp.status_code != 200:
                    blocked_ok = True
            except Exception:
                blocked_ok = True
            assert blocked_ok, "blocked.example.test unexpectedly succeeded through Hysteria->Xray"

        with upstream_lock:
            recorded_hosts = [h for h, _ in upstream_hits]
        assert "routed.example.test" in recorded_hosts, f"Expected routed.example.test via proxy-up, got {recorded_hosts}"
        assert "blocked.example.test" not in recorded_hosts
        assert "127.0.0.1" not in recorded_hosts

        await asyncio.sleep(0.25)
        stats_proc = subprocess.run(
            [str(XRAY_BIN_PATH), "api", "statsquery", f"--server=127.0.0.1:{xray_api_port}"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert stats_proc.returncode == 0, f"statsquery failed: {stats_proc.stderr}"
        stats_items = (json.loads(stats_proc.stdout or "{}").get("stat") or [])
        proxy_down = sum(int(s.get("value", 0) or 0) for s in stats_items if s.get("name") == "outbound>>>proxy-up>>>traffic>>>downlink")
        direct_down = sum(int(s.get("value", 0) or 0) for s in stats_items if s.get("name") == "outbound>>>direct>>>traffic>>>downlink")
        assert proxy_down >= routed_size, f"Expected proxy-up downlink >= {routed_size}, got {proxy_down}"
        assert direct_down >= direct_size, f"Expected direct downlink >= {direct_size}, got {direct_down}"
    finally:
        _terminate_proc(client_proc)
        socks_stop.set()
        try:
            socks_srv.close()
        except OSError:
            pass
        socks_thread.join(timeout=2.0)
        panel_server.should_exit = True
        panel_thread.join(timeout=3.0)
        delete_routing_rule(r_proxy_id)
        delete_routing_rule(r_quic_id)
        delete_routing_rule(r_blk_id)
        delete_outbound(ob_proxy_id)
