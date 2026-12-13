"""Regression tests covering panel infrastructure, TLS cert-pinning, updater checks, and routing compilation."""

import asyncio
import datetime
import json
from types import SimpleNamespace

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from backend.config import settings
from backend.database import (
    add_client_db,
    add_inbound,
    db_session,
    delete_inbound,
)
from backend.models import ClientStats, Inbound


def test_update_rejects_bad_tag_and_missing_checksums(client, tmp_path, monkeypatch):
    """Core updater validates target_tag and fails closed if checksums.txt is missing."""
    from backend.routes.system.settings_routes import update as update_routes

    # Bad tag rejected at API level
    res = client.post(
        "/api/system/settings/update/core/apply",
        json={"version": "v1.0.0;rm -rf /"},
        headers={"Authorization": f"Bearer {settings.API_TOKEN}"},
    )
    assert res.status_code == 400

    # Standalone download delegates to Go bridge and propagates fail-closed errors
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setattr(
        "backend.routes.system.settings_routes.update.helpers.download_core_artifact",
        lambda target, bd, **kw: {"success": False, "error": "checksums.txt not found for release"},
    )
    dl_res = update_routes._standalone_download_core_sync(str(bin_dir), "v0.0.29", force=True)
    assert dl_res["success"] is False
    assert "checksums.txt" in dl_res["error"]

    # SentinelCoreManager.download_core also fails closed when metadata has no SHA-256 checksum
    from updater.core.sentinel_core import SentinelCoreManager
    mgr = SentinelCoreManager(bin_dir=str(bin_dir), auto_mode=True, force=True)
    monkeypatch.setattr(mgr, "_fetch_release_metadata", lambda tag: ({}, {}))
    monkeypatch.setattr(mgr.downloader, "download_file_with_mirrors", lambda url, dest, **kw: open(dest, "wb").write(b"UNVERIFIED") or True)
    assert mgr.download_core("v0.0.30") is False

    # apply_update does not claim Docker background update succeeded when docker CLI/socket are absent
    orig_isfile = update_routes.os.path.isfile
    monkeypatch.setattr(update_routes, "_query_host_agent", lambda payload, timeout=3.0: None)
    monkeypatch.setattr(
        update_routes.os.path,
        "isfile",
        lambda p: False if str(p).endswith(("update.sh", "docker-compose.yml")) else orig_isfile(p),
    )
    monkeypatch.setattr(update_routes.shutil, "which", lambda cmd: None)
    res_apply = client.post(
        "/api/system/settings/update/apply",
        headers={"Authorization": f"Bearer {settings.API_TOKEN}"},
    )
    assert res_apply.status_code == 200
    assert res_apply.json()["success"] is False

    # Built-in default theme resolves all 5 stylesheets instead of 0
    from backend.infra.themes import get_theme_manifest
    default_manifest = get_theme_manifest("default")
    assert len(default_manifest["stylesheets"]) == 5
    assert "themes/default/css/style.css" in default_manifest["stylesheets"]


def test_cert_pin_utils_endpoint_and_inbound_db_migration(client, tmp_path, monkeypatch):
    """Test CertPinFromPEM helper, fetch-cert-pin API, and DB allowInsecure migration."""
    from backend.sentinel_core_bridge import cert_pin_from_pem
    from backend.database.seeding import init_db

    # Generate valid self-signed PEM cert and compare FFI pin against DER SHA-256
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test.local")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1))
        .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    pem_path = tmp_path / "cert.pem"
    pem_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    expected_hex = cert.fingerprint(hashes.SHA256()).hex()
    pin_res = cert_pin_from_pem(pem_path.read_text(encoding="utf-8"))
    assert pin_res.get("pinSha256") == expected_hex

    # API endpoint fetch-cert-pin
    import backend.sentinel_core_bridge as bridge
    monkeypatch.setattr(
        bridge,
        "fetch_cert_pin_sha256",
        lambda address, port=443, sni="", timeout_ms=5000: {"success": True, "pinSha256": expected_hex, "subject": address},
    )
    res_pin = client.post(
        "/api/routing/outbounds/fetch-cert-pin",
        json={"address": "example.com", "port": "443", "sni": "example.com"},
        headers={"Authorization": f"Bearer {settings.API_TOKEN}"},
    )
    assert res_pin.status_code == 200
    assert res_pin.json()["success"] is True
    assert res_pin.json()["pinSha256"] == expected_hex

    # DB migration strips legacy allowInsecure from Xray inbound stream_settings
    ib_id = add_inbound(
        "Legacy TLS IB",
        41209,
        "vless",
        {},
        {"network": "tcp", "security": "tls", "tlsSettings": {"serverName": "a.com", "allowInsecure": True}},
        core="xray",
    )
    try:
        init_db()
        with db_session() as s:
            ib = s.query(Inbound).filter_by(id=ib_id).first()
            ss = json.loads(ib.stream_settings)
            assert "allowInsecure" not in ss["tlsSettings"]
    finally:
        delete_inbound(ib_id)

    # Duplicate Python sanitizer and core outbound builders were removed in favor of sentinel_core
    from pathlib import Path
    assert not (Path(__file__).resolve().parents[2] / "backend" / "cores" / "xray" / "config_builder" / "sanitizer.py").exists()
    assert not (Path(__file__).resolve().parents[2] / "backend" / "cores" / "adapters" / "xray.py").exists()
    assert not (Path(__file__).resolve().parents[2] / "backend" / "cores" / "adapters" / "singbox.py").exists()


def test_routing_via_xray_and_medium_low_fixes(client, monkeypatch):
    """Test Hysteria update core preservation, -socks user rule guard, traffic prefix isolation, trusted XFP, and ASGI drop."""
    from backend.database.crud.clients import update_client_traffic_by_email
    from backend.infra.runtime import is_https_request
    from backend.main import SecurityHeadersMiddleware
    from backend.auth.decoy import RawDropResponse
    from backend.infra import service_restart
    from backend.routes.inbounds import crud as inbounds_crud

    auth_headers = {"Authorization": f"Bearer {settings.API_TOKEN}"}
    restarted = []
    monkeypatch.setattr(service_restart, "restart_services_background", lambda delay=0.5, core=None: restarted.append(core))
    monkeypatch.setattr(inbounds_crud, "restart_services_background", lambda delay=0.5, core=None: restarted.append(core))

    # Create Hysteria inbound and update via API without clobbering core="xray"
    res_c = client.post(
        "/api/inbounds/create",
        json={
            "remark": "Hy2 Routing",
            "port": 41215,
            "protocol": "hysteria2",
            "core": "xray",  # wrong core sent by legacy caller should normalize to hysteria
            "streamSettings": {"hysteria": {"routingViaXray": True, "certMode": "self"}},
        },
        headers=auth_headers,
    )
    assert res_c.json()["success"] is True
    ib_id = res_c.json()["id"]
    try:
        with db_session() as s:
            ib = s.query(Inbound).filter_by(id=ib_id).first()
            assert ib.core == "hysteria"
        assert any(isinstance(c, (list, tuple, set)) and "xray" in c and "hysteria" in c for c in restarted)

        # Reject rule combining per-client users with only -socks bridge
        res_rule = client.post(
            "/api/routing/rules/create",
            json={
                "remark": "Bad Hy2 User Rule",
                "outboundTag": "proxy",
                "inboundTag": [f"inbound-{ib_id}-socks"],
                "user": ["alice@hysteria"],
            },
            headers=auth_headers,
        )
        assert res_rule.json()["success"] is False

        # Test traffic prefix isolation (alice@yahoo.com must NOT credit alice@gmail.com)
        ib2_id = add_inbound("SS Prefix", 41216, "shadowsocks", {"method": "2022-blake3-aes-128-gcm"})
        add_client_db(ib2_id, "alice@gmail.com", "pwd_alice_1")
        try:
            assert update_client_traffic_by_email("alice@yahoo.com", 5000, 5000) is False
            with db_session() as s:
                cs = s.query(ClientStats).filter_by(inbound_id=ib2_id, email="alice@gmail.com").first()
                assert cs.up == 0 and cs.down == 0
        finally:
            delete_inbound(ib2_id)
    finally:
        delete_inbound(ib_id)

    # Trusted proxy check for X-Forwarded-Proto
    req_public = SimpleNamespace(url=SimpleNamespace(scheme="http"), headers={"x-forwarded-proto": "https"}, client=SimpleNamespace(host="203.0.113.55"))
    req_local = SimpleNamespace(url=SimpleNamespace(scheme="http"), headers={"x-forwarded-proto": "https"}, client=SimpleNamespace(host="127.0.0.1"))
    assert is_https_request(req_public) is False
    assert is_https_request(req_local) is True

    # ASGI SecurityHeadersMiddleware runs RawDropResponse once with zero exception
    async def drop_app(scope, receive, send):
        resp = RawDropResponse()
        await resp(scope, receive, send)

    mw = SecurityHeadersMiddleware(drop_app)
    asyncio.run(mw({"type": "http", "path": "/unknown", "client": ("testclient", 1234)}, None, None))


def test_routing_testing_compiles_via_sentinel_core(monkeypatch):
    """Verify routing transit tester delegates end-to-end to sentinel-core and build_client_config produces HTTP transit configs."""
    import backend.routes.routing.testing as testing_mod
    from backend.sentinel_core_bridge import build_client_config, outbound_spec_to_server_profile

    transit_calls = []
    monkeypatch.setattr("backend.cores.singbox.ensure_singbox_installed", lambda: None)

    def spy_transit(payload):
        transit_calls.append(payload)
        return {"success": False, "core": "Sing-box" if payload.get("core") == "sing-box" else "Xray", "failureKind": "launch_failed"}

    monkeypatch.setattr("backend.sentinel_core_bridge.test_outbound_transit_via_core", spy_transit)

    res_xr = testing_mod.test_outbound_transit(
        "vless",
        {"address": "1.2.3.4", "port": 443, "uuid": "11111111-1111-1111-1111-111111111111"},
        {"security": "reality", "sni": "example.com", "realitySettings": {"publicKey": "pk", "shortId": "ab"}},
        core="xray",
    )
    assert res_xr["success"] is False

    res_sb = testing_mod.test_outbound_transit(
        "hysteria2",
        {"server": "1.2.3.4", "port": 8443, "password": "pw"},
        {"sni": "hy.example.com"},
        core="sing-box",
    )
    assert res_sb["success"] is False
    assert [c["core"] for c in transit_calls] == ["xray", "sing-box"]
    assert all("hysteriaBinPath" in c for c in transit_calls)

    monkeypatch.setattr(
        "backend.sentinel_core_bridge.test_outbound_transit_via_core",
        lambda payload: {
            "success": False,
            "core": "Hysteria 2",
            "failureKind": "launch_failed",
            "detail": "FATAL failed to initialize client",
        },
    )
    res_hy_fail = testing_mod.test_outbound_transit(
        "hysteria2",
        {"server": "1.2.3.4", "port": 8443, "password": "pw"},
        {"sni": "hy.example.com"},
        core="hysteria2",
    )
    assert res_hy_fail["success"] is False
    assert "FATAL failed to initialize client" in res_hy_fail["msg"]

    # Also verify direct core compilation produces expected HTTP inbound configs
    xr_prof = outbound_spec_to_server_profile("vless", transit_calls[0]["settings"], transit_calls[0]["streamSettings"], name="test-out")
    xr_cfg = build_client_config("xray", xr_prof, http_port=21080, listen_address="127.0.0.1", log_level="warning")
    sb_prof = outbound_spec_to_server_profile("hysteria2", transit_calls[1]["settings"], transit_calls[1]["streamSettings"], name="test-out")
    sb_cfg = build_client_config(
        "sing-box",
        sb_prof,
        http_port=21081,
        listen_address="127.0.0.1",
        log_level="warn",
        routing={"defaultAction": "proxy", "rules": [{"action": "proxy", "outboundTag": "test-out"}]},
    )
    assert xr_cfg["inbounds"][0]["protocol"] == "http"
    assert xr_cfg["outbounds"][0]["tag"] == "test-out"
    assert sb_cfg["inbounds"][0]["type"] == "http"
    assert sb_cfg["outbounds"][0]["type"] == "hysteria2"
    assert any(r.get("outbound") == "test-out" for r in sb_cfg["route"]["rules"])
