import pytest
import requests
import subprocess
import importlib

pytestmark = pytest.mark.xdist_group("core_ops")

from backend.database import add_inbound, add_client_db, get_clients_for_inbound, delete_inbound
from backend.cores.hysteria import generate_hysteria_config, kick_client_hysteria_api, get_latest_hysteria_version_info, download_hysteria_core


def test_hysteria_config_generation():
    """Test Hysteria 2 Config Generation."""
    hyst_settings = {"clients": []}
    hyst_stream_settings = {
        "hysteria": {
            "obfsPassword": "obfs_test_pwd",
            "upMbps": 50,
            "downMbps": 100
        }
    }
    ib_hyst_id = add_inbound(
        remark="Hysteria 2 Inbound",
        port=60003,
        protocol="hysteria2",
        settings_dict=hyst_settings,
        stream_settings_dict=hyst_stream_settings
    )
    
    # Add client to Hysteria 2 inbound
    add_client_db(ib_hyst_id, "client2@hysteria.com", "pass-client-2")

    try:
        # Generate Hysteria config and test
        clients = get_clients_for_inbound(ib_hyst_id)
        hyst_config = generate_hysteria_config(ib_hyst_id, 60003, clients, hyst_stream_settings)
        
        assert hyst_config["listen"] == ":60003"
        assert hyst_config["auth"]["type"] == "http"
        assert "api/hysteria/auth" in hyst_config["auth"]["http"]["url"]
        assert "secret=" in hyst_config["auth"]["http"]["url"]
        assert hyst_config["trafficStats"]["listen"].startswith("127.0.0.1:")
        assert hyst_config["obfs"]["type"] == "salamander"
        assert hyst_config["obfs"]["salamander"]["password"] == "obfs_test_pwd"
        assert hyst_config["bandwidth"]["up"] == "50 mbps"
        from tests.core_verifier import validate_hysteria_config
        valid, msg = validate_hysteria_config(hyst_config)
        assert valid is True, f"Real Hysteria binary validation failed: {msg}"
    finally:
        # Cleanup test inbound
        delete_inbound(ib_hyst_id)


def test_advanced_hysteria_configs():
    """Test Hysteria 2 config generator with custom certificates, masquerades, and port hopping."""
    stream_settings = {
        "hysteria": {
            "upMbps": 20,
            "downMbps": 40,
            "certMode": "custom",
            "certPath": "/path/to/cert.pem",
            "keyPath": "/path/to/key.pem",
            "masqType": "status",
            "masqValue": "403",
            "hop": "30000-40000"
        }
    }
    clients = [
        {"email": "user1", "client_uuid_or_pwd": "password123", "enable": True}
    ]

    config = generate_hysteria_config(1, 60020, clients, stream_settings)

    # Verify custom certificates
    assert config["tls"]["cert"] == "/path/to/cert.pem"
    assert config["tls"]["key"] == "/path/to/key.pem"

    # Verify status masquerade
    assert config["masquerade"]["type"] == "string"
    assert config["masquerade"]["string"]["statusCode"] == 403

    # Verify port hopping listen preserves primary port alongside hop range
    assert config["listen"] == ":60020,30000-40000"


    # Verify routingViaXray config
    stream_settings_routing = {
        "hysteria": {
            "routingViaXray": True,
            "socksUsername": "test_user",
            "socksPassword": "test_password"
        }
    }
    config_routing = generate_hysteria_config(1, 60020, clients, stream_settings_routing)
    assert config_routing["outbounds"][0]["type"] == "socks5"
    assert config_routing["outbounds"][0]["socks5"]["addr"] == "127.0.0.1:20001"
    assert config_routing["outbounds"][0]["socks5"]["username"] == "test_user"
    assert config_routing["outbounds"][0]["socks5"]["password"] == "test_password"


def test_hysteria_endpoints(client):
    """Test Hysteria 2 API endpoints for status, actions, logs, version, and update."""
    headers = {"Authorization": "Bearer test_bearer_token"}

    # 1. Status without auth -> 404 Nginx
    response = client.get("/api/hysteria/status")
    assert response.status_code == 404

    # 2. Status with auth -> 200
    response = client.get("/api/hysteria/status", headers=headers)
    assert response.status_code == 200
    assert isinstance(response.json()["running"], bool)

    # 3. Action without auth -> 404
    response = client.post("/api/hysteria/action", json={"action": "restart"})
    assert response.status_code == 404

    # 4. Action with auth -> 200
    response = client.post("/api/hysteria/action", json={"action": "restart"}, headers=headers)
    assert response.status_code == 200
    assert response.json()["success"] is True

    # 5. Logs without auth -> 404
    response = client.get("/api/hysteria/logs")
    assert response.status_code == 404

    # 6. Logs with auth -> 200
    response = client.get("/api/hysteria/logs", headers=headers)
    assert response.status_code == 200
    assert isinstance(response.json()["logs"], list)

    # 7. Version without auth -> 404
    response = client.get("/api/hysteria/version")
    assert response.status_code == 404

    # 8. Version with auth -> 200
    response = client.get("/api/hysteria/version", headers=headers)
    assert response.status_code == 200
    assert response.json()["success"] is True
    current_ver = response.json()["current"]
    assert current_ver == "Not Installed" or current_ver.startswith("v2.")

    # 9. Update without auth -> 404
    response = client.post("/api/hysteria/update", json={"download_url": "https://github.com/HyNetworks/hysteria/releases/download/v2.5.0/hysteria-linux-amd64"})
    assert response.status_code == 404

    # 10. Update with auth -> 200
    response = client.post("/api/hysteria/update", json={"download_url": "https://github.com/HyNetworks/hysteria/releases/download/v2.5.0/hysteria-linux-amd64"}, headers=headers)
    assert response.status_code == 200
    assert isinstance(response.json()["success"], bool)


def test_instant_disconnect_hysteria_api(monkeypatch):
    """Test calling Hysteria kick client via sentinel_core_bridge kick_client."""
    kicked_emails = []
    def mock_kick(email: str) -> bool:
        kicked_emails.append(email)
        return True

    monkeypatch.setattr("backend.sentinel_core_bridge.kick_client", mock_kick)
    
    res = kick_client_hysteria_api(1, "test@client.com")
    assert res is True
    assert "test@client.com" in kicked_emails



def test_hysteria_config_port_hopping():
    """Test Hysteria 2 configuration listen address generation under various port range scenarios."""
    clients = [{"email": "test@mail.com", "client_uuid_or_pwd": "pass", "enable": True}]
    
    # Scenario 1: Port hopping range specified (main port already inside range)
    config1 = generate_hysteria_config(999, 20000, clients, {"hysteria": {"hop": "20000-30000"}})
    assert config1["listen"] == ":20000-30000"
    
    # Scenario 2: Port hopping range preserves base port when outside range
    config2 = generate_hysteria_config(999, 8443, clients, {"hysteria": {"hop": "20000-30000"}})
    assert config2["listen"] == ":8443,20000-30000"

    
    # Scenario 3: Invalid range format (no hyphen)
    config3 = generate_hysteria_config(999, 8443, clients, {"hysteria": {"hop": "invalid_hop"}})
    assert config3["listen"] == ":8443"

    
    # Scenario 4: Non-range input
    config4 = generate_hysteria_config(999, 8443, clients, {"hysteria": {"hop": "20000"}})
    assert config4["listen"] == ":8443"


def test_hysteria_version_api(client, monkeypatch):
    """Test Hysteria latest version parsing and API response via Go bridge."""
    import backend.routes.hysteria
    monkeypatch.setattr(backend.routes.hysteria, "check_auth", lambda r: True)

    monkeypatch.setattr(
        "backend.sentinel_core_bridge.artifacts.check_release_update",
        lambda target, **kw: {
            "success": True,
            "latest_version": "v2.9.2",
            "download_url": "https://github.com/HyNetworks/hysteria/releases/download/app/v2.9.2/hysteria-linux-amd64",
            "is_prerelease": False,
        },
    )
    monkeypatch.setattr(
        "backend.sentinel_core_bridge.list_releases",
        lambda target, **kw: [{"tag": "v2.9.2", "download_url": "https://github.com/HyNetworks/hysteria/releases/download/app/v2.9.2/hysteria-linux-amd64", "is_prerelease": False}],
    )

    info = get_latest_hysteria_version_info()
    assert info is not None
    assert info["version"] == "v2.9.2"
    assert "releases/download/app/v2.9.2" in info["download_url"]

    response = client.get("/api/hysteria/version")
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["success"] is True
    assert res_data["latest"] == "v2.9.2"


def test_download_hysteria_core_verification_failure_actual(monkeypatch, tmp_path):
    from backend.cores.hysteria import core as hy_core

    monkeypatch.setattr(hy_core, "BIN_DIR", tmp_path)
    monkeypatch.setattr(hy_core, "HYSTERIA_BIN_PATH", tmp_path / "hysteria")
    monkeypatch.setattr(
        "backend.sentinel_core_bridge.download_core_artifact",
        lambda target, bin_dir, **kw: {"success": False, "error": "downloaded binary failed self-test verification"},
    )

    with pytest.raises(Exception) as excinfo:
        hy_core.download_hysteria_core()
    assert "failed self-test verification" in str(excinfo.value)
    assert not (tmp_path / "hysteria").exists()


def test_update_online_emails_hysteria(monkeypatch):
    """Test update_online_emails properly queries Hysteria 2 online users via sentinel_core_bridge get_unified_traffic."""
    from backend.routes.clients.actions import update_online_emails
    import backend.routes.clients.actions
    
    # 1. Mock inbounds in database
    mock_inbounds = [
        {"id": 1, "protocol": "hysteria2", "enable": True}
    ]
    monkeypatch.setattr("backend.database.get_all_inbounds", lambda: mock_inbounds)
    
    # Mock db_session to return mock clients
    class MockClient:
        def __init__(self, email):
            self.email = email
            self.enable = 1

    class MockSession:
        def query(self, model):
            class MockQuery:
                def filter_by(self, **kwargs):
                    class MockResult:
                        def all(self):
                            return [MockClient("user_traffic@mail.com"), MockClient("user_online@mail.com")]
                    return MockResult()
            return MockQuery()
        def commit(self): pass
        def rollback(self): pass

    import contextlib
    @contextlib.contextmanager
    def mock_db_session():
        yield MockSession()

    monkeypatch.setattr("backend.database.db_session", mock_db_session)
    
    # 2. Mock sentinel_core_bridge.get_unified_traffic
    monkeypatch.setattr("backend.sentinel_core_bridge.get_unified_traffic", lambda: {
        "user_traffic@mail.com": {"online": True, "up": 100, "down": 200},
        "user_online@mail.com": {"connections": 2, "up": 50, "down": 50},
        "user_zero_conn@mail.com": {"connections": 0, "online": False}
    })
    
    # 3. Clear existing _online_emails
    backend.routes.clients.actions._online_emails = []
    
    # 4. Call update_online_emails
    update_online_emails()
    
    # 5. Verify results
    assert "user_traffic@mail.com" in backend.routes.clients.actions._online_emails
    assert "user_online@mail.com" in backend.routes.clients.actions._online_emails
    assert "user_zero_conn@mail.com" not in backend.routes.clients.actions._online_emails



def test_hysteria_auth_endpoint(client, monkeypatch):
    """Test `/api/hysteria/auth` with internal secret authentication and real-time limit checks."""
    from backend.config import settings

    hy_secret = "test_hysteria_internal_secret_xyz"
    monkeypatch.setattr(
        "backend.database.get_setting",
        lambda key, default=None: hy_secret if key == "hysteria_internal_secret" else default,
    )

    # 1. Access without token -> decoy 404
    response = client.post("/api/hysteria/auth", json={"auth": "test@mail.com:pwd"})
    assert response.status_code == 404

    # 2. Access with wrong token or panel API_TOKEN -> decoy 404
    response = client.post("/api/hysteria/auth?secret=wrong_token", json={"auth": "test@mail.com:pwd"})
    assert response.status_code == 404
    response = client.post(f"/api/hysteria/auth?secret={settings.API_TOKEN}", json={"auth": "test@mail.com:pwd"})
    assert response.status_code == 404
    
    # 3. Access with correct token but client not found -> {"ok": False}
    import contextlib
    class MockSessionNone:
        def query(self, model):
            class MockQuery:
                def filter_by(self, **kwargs):
                    class MockResult:
                        def first(self):
                            return None
                    return MockResult()
            return MockQuery()
    @contextlib.contextmanager
    def mock_db_session_none():
        yield MockSessionNone()
        
    monkeypatch.setattr("backend.database.db_session", mock_db_session_none)
    
    response = client.post(f"/api/hysteria/auth?secret={hy_secret}", json={"auth": "test@mail.com:pwd"})
    assert response.status_code == 200
    assert response.json() == {"ok": False}
    
    # 4. Access with correct token and valid enabled client -> {"ok": True}
    class MockClient:
        def __init__(self, email, pwd, enable=1, total=0, up=0, down=0, expiry_time=0, limit_ip=0, allowed_ips=""):
            self.email = email
            self.client_uuid_or_pwd = pwd
            self.enable = enable
            self.total = total
            self.up = up
            self.down = down
            self.expiry_time = expiry_time
            self.limit_ip = limit_ip
            self.allowed_ips = allowed_ips

    class MockSessionValid:
        def __init__(self, client_obj):
            self.client_obj = client_obj
        def query(self, model):
            class MockQuery:
                def __init__(self, outer):
                    self.outer = outer
                def filter_by(self, **kwargs):
                    class MockResult:
                        def __init__(self, outer):
                            self.outer = outer
                        def first(self):
                            return self.outer.outer.client_obj
                    return MockResult(self)
            return MockQuery(self)
            
    c_valid = MockClient("test@mail.com", "pwd")
    @contextlib.contextmanager
    def mock_db_session_valid():
        yield MockSessionValid(c_valid)
    monkeypatch.setattr("backend.database.db_session", mock_db_session_valid)
    
    response = client.post(f"/api/hysteria/auth?secret={hy_secret}", json={"auth": "test@mail.com:pwd"})
    assert response.status_code == 200
    assert response.json() == {"ok": True, "id": "test@mail.com"}
    
    # 5. Traffic limit exceeded -> {"ok": False}
    c_traffic = MockClient("test@mail.com", "pwd", total=1000, up=600, down=400)
    @contextlib.contextmanager
    def mock_db_session_traffic():
        yield MockSessionValid(c_traffic)
    monkeypatch.setattr("backend.database.db_session", mock_db_session_traffic)
    
    response = client.post(f"/api/hysteria/auth?secret={hy_secret}", json={"auth": "test@mail.com:pwd"})
    assert response.json() == {"ok": False}
    
    # 6. Subscription expired -> {"ok": False}
    import time
    c_expired = MockClient("test@mail.com", "pwd", expiry_time=int(time.time() * 1000) - 5000)
    @contextlib.contextmanager
    def mock_db_session_expired():
        yield MockSessionValid(c_expired)
    monkeypatch.setattr("backend.database.db_session", mock_db_session_expired)
    
    response = client.post(f"/api/hysteria/auth?secret={hy_secret}", json={"auth": "test@mail.com:pwd"})
    assert response.json() == {"ok": False}

    # 7. IP limit exceeded -> {"ok": False}
    class MockClient:
        def __init__(self, email, pwd, enable=1, total=0, up=0, down=0, expiry_time=0, limit_ip=0, allowed_ips=""):
            self.email = email
            self.client_uuid_or_pwd = pwd
            self.enable = enable
            self.total = total
            self.up = up
            self.down = down
            self.expiry_time = expiry_time
            self.limit_ip = limit_ip
            self.allowed_ips = allowed_ips

    c_ip_limit = MockClient("test@mail.com", "pwd", limit_ip=1)
    @contextlib.contextmanager
    def mock_db_session_ip_limit():
        yield MockSessionValid(c_ip_limit)
    monkeypatch.setattr("backend.database.db_session", mock_db_session_ip_limit)
    
    # Clear ACTIVE_IP_CACHE to ensure test is clean
    from backend.scheduler_jobs.limits import ACTIVE_IP_CACHE
    ACTIVE_IP_CACHE.clear()

    # First IP connect -> True
    response = client.post(f"/api/hysteria/auth?secret={hy_secret}", json={
        "auth": "test@mail.com:pwd",
        "req": {"ip": "1.1.1.1"}
    })
    assert response.json() == {"ok": True, "id": "test@mail.com"}
    
    # Second IP connect -> False (since limit_ip = 1)
    response = client.post(f"/api/hysteria/auth?secret={hy_secret}", json={
        "auth": "test@mail.com:pwd",
        "req": {"ip": "2.2.2.2"}
    })
    assert response.json() == {"ok": False}

    # 8. Allowed IPs (IP Whitelist / Binding) check
    c_allowed = MockClient("test@mail.com", "pwd", allowed_ips="198.51.100.1, 203.0.113.0/24")
    @contextlib.contextmanager
    def mock_db_session_allowed():
        yield MockSessionValid(c_allowed)
    monkeypatch.setattr("backend.database.db_session", mock_db_session_allowed)

    # Allowed exact IP -> True
    res_allowed1 = client.post(f"/api/hysteria/auth?secret={hy_secret}", json={
        "auth": "test@mail.com:pwd",
        "req": {"ip": "198.51.100.1"}
    })
    assert res_allowed1.json() == {"ok": True, "id": "test@mail.com"}

    # Allowed CIDR subnet IP -> True
    res_allowed2 = client.post(f"/api/hysteria/auth?secret={hy_secret}", json={
        "auth": "test@mail.com:pwd",
        "req": {"ip": "203.0.113.14"}
    })
    assert res_allowed2.json() == {"ok": True, "id": "test@mail.com"}

    # Non-allowed IP -> False
    res_denied = client.post(f"/api/hysteria/auth?secret={hy_secret}", json={
        "auth": "test@mail.com:pwd",
        "req": {"ip": "99.99.99.99"}
    })
    assert res_denied.json() == {"ok": False}

    # 9. URL-encoded username/email authentication (e.g. test%40mail.com:pwd)
    c_encoded = MockClient("test@mail.com", "pwd")
    @contextlib.contextmanager
    def mock_db_session_encoded():
        yield MockSessionValid(c_encoded)
    monkeypatch.setattr("backend.database.db_session", mock_db_session_encoded)

    res_encoded = client.post(f"/api/hysteria/auth?secret={hy_secret}", json={
        "auth": "test%40mail.com:pwd",
        "addr": "127.0.0.1:54321"
    })
    assert res_encoded.status_code == 200
    assert res_encoded.json() == {"ok": True, "id": "test@mail.com"}

    # 10. Direct user:pass authentication (e.g. mock_user:mock_password)
    c_custom = MockClient("mock_user", "mock_password")
    @contextlib.contextmanager
    def mock_db_session_custom():
        yield MockSessionValid(c_custom)
    monkeypatch.setattr("backend.database.db_session", mock_db_session_custom)

    res_custom = client.post(f"/api/hysteria/auth?secret={hy_secret}", json={
        "auth": "mock_user:mock_password",
        "addr": "127.0.0.1:54321"
    })
    assert res_custom.status_code == 200
    assert res_custom.json() == {"ok": True, "id": "mock_user"}


def test_hysteria_bridge_methods():
    """Verify sentinel_core_bridge methods: build_server_config, validate_core_config, get_core_version."""
    from backend.sentinel_core_bridge import (
        build_server_config,
        validate_core_config,
        get_core_version
    )
    from backend.cores.hysteria import HYSTERIA_BIN_PATH

    inbounds = [{
        "id": 1,
        "port": 443,
        "protocol": "hysteria2",
        "tag": "inbound-1",
        "settings": {},
        "streamSettings": {"security": "tls"}
    }]
    compiled = build_server_config("hysteria2", inbounds)
    assert isinstance(compiled, dict)

    ver = get_core_version("hysteria2", str(HYSTERIA_BIN_PATH))
    assert isinstance(ver, str)


def test_hysteria_v214_decoupled_obfs_masq_ech_quic_acl(client, monkeypatch, tmp_path):
    """Verify decoupled obfs + masquerade, gecko, ECH endpoint, QUIC, ACL, and real hysteria.exe boot."""
    import json
    import shutil
    import subprocess
    import backend.routes.hysteria
    from backend.cores.hysteria import generate_hysteria_config, HYSTERIA_BIN_PATH, HYSTERIA_CERT_PATH, HYSTERIA_KEY_PATH, generate_self_signed_cert
    from backend.routes.inbounds.validation import validate_hysteria_inbound_semantics, validate_xray_outbound_semantics
    from backend.routes.inbounds.crud import _sanitize_hysteria_payload, InboundCreate

    monkeypatch.setattr(backend.routes.hysteria, "check_auth", lambda r: True)

    # 1. Verify sanitization preserves BOTH obfs and masquerade without mutual exclusion
    payload = InboundCreate(
        remark="hy2-combo",
        port=60051,
        protocol="hysteria2",
        streamSettings={
            "hysteria": {
                "mode": "obfs",
                "obfsType": "gecko",
                "obfsPassword": "gecko-secret-psk",
                "masqType": "string",
                "masqValue": "Denied",
                "masqStatusCode": 418,
                "ignoreClientBandwidth": True,
                "upMbps": 150,
            }
        },
    )
    _sanitize_hysteria_payload(payload)
    hy_clean = payload.streamSettings["hysteria"]
    assert "mode" not in hy_clean
    assert hy_clean["obfsType"] == "gecko"
    assert hy_clean["obfsPassword"] == "gecko-secret-psk"
    assert hy_clean["masqType"] == "string"
    assert hy_clean["masqValue"] == "Denied"
    assert hy_clean["masqStatusCode"] == 418
    assert hy_clean["upMbps"] == 150

    # 2. Test real ECH keypair generation API using hysteria.exe v2.14.0
    if HYSTERIA_BIN_PATH.exists():
        r_no_pub = client.get("/api/hysteria/ech-keypair")
        assert r_no_pub.json()["success"] is False

        r_ech = client.get("/api/hysteria/ech-keypair?publicName=ech-test.example.org")
        ech_data = r_ech.json()
        assert ech_data["success"] is True, ech_data
        assert ech_data["echConfigList"]
        ech_path = ech_data["echKeyPath"]
    else:
        ech_path = ""

    # 3. Compile full v2.14 config with decoupled gecko + string masquerade + ECH + QUIC + ACL + Sniff
    generate_self_signed_cert()
    clients = [{"email": "v214@test.com", "client_uuid_or_pwd": "pass-v214", "enable": True}]
    cfg = generate_hysteria_config(15, 60443, clients, {
        "hysteria": {
            "obfsType": "gecko",
            "obfsPassword": "gecko-secret-psk",
            "masqType": "string",
            "masqValue": "Custom Body",
            "masqStatusCode": 418,
            "masqHeaders": {"X-Custom": "1"},
            "ignoreClientBandwidth": True,
            "disableUDP": True,
            "udpIdleTimeout": "30s",
            "speedTest": True,
            "echKeyPath": ech_path,
            "sniGuard": "strict",
            "sniffEnable": True,
            "sniffTimeout": "2s",
            "sniffRewriteDomain": True,
            "aclInline": "direct(all)",
            "trafficStatsSecret": "ts-secret",
            "quic": {
                "initStreamReceiveWindow": 4194304,
                "maxStreamReceiveWindow": 8388608,
                "maxIdleTimeout": "25s",
                "maxIncomingStreams": 1024,
                "disablePathMTUDiscovery": True,
            },
        }
    })
    assert cfg["ignoreClientBandwidth"] is True
    assert cfg["obfs"] == {"type": "gecko", "gecko": {"password": "gecko-secret-psk"}}
    assert cfg["masquerade"] == {"type": "string", "string": {"statusCode": 418, "content": "Custom Body", "headers": {"X-Custom": "1"}}}
    assert cfg["tls"]["cert"] == str(HYSTERIA_CERT_PATH)
    assert cfg["tls"]["sniGuard"] == "strict"
    assert cfg["disableUDP"] is True
    assert cfg["speedTest"] is True
    assert cfg["sniff"] == {"enable": True, "timeout": "2s", "rewriteDomain": True}
    assert cfg["acl"] == {"inline": ["direct(all)"]}
    assert cfg["trafficStats"]["secret"] == "ts-secret"
    assert cfg["quic"]["disablePathMTUDiscovery"] is True

    # Real binary load verification (Windows supports listen :0 without port range)
    if HYSTERIA_BIN_PATH.exists():
        cfg_file = tmp_path / "hy2_v214_live.json"
        cfg_test = dict(cfg)
        cfg_test["listen"] = "127.0.0.1:0"
        cfg_test["trafficStats"] = {"listen": "127.0.0.1:0", "secret": "ts-secret"}
        cfg_file.write_text(json.dumps(cfg_test), encoding="utf-8")
        proc = subprocess.Popen(
            [str(HYSTERIA_BIN_PATH), "server", "-c", str(cfg_file), "--disable-update-check"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            _, stderr = proc.communicate(timeout=0.7)
            pytest.fail(f"hysteria.exe failed on v2.14 config: rc={proc.returncode} err={stderr}")
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()

    # 4. Semantic validation checks (explicit errors, zero silent fallbacks)
    assert validate_hysteria_inbound_semantics("hysteria2", "hysteria", {}, {"hysteria": {"certMode": "acme"}}) is not None
    assert validate_hysteria_inbound_semantics("hysteria2", "hysteria", {}, {"hysteria": {"certMode": "custom", "certPath": ""}}) is not None
    assert validate_hysteria_inbound_semantics("hysteria2", "hysteria", {}, {"hysteria": {"obfsType": "gecko", "obfsPassword": "abc"}}) is not None
    assert validate_xray_outbound_semantics("hysteria2", {"password": "p"}, {"tlsSettings": {}}) is not None
    assert validate_xray_outbound_semantics("hysteria2", {"password": "p"}, {"tlsSettings": {"pinnedPeerCertSha256": "deadbeef"}}) is None


def _write_self_signed_cert(cert_path, key_path) -> str:
    """Create an ephemeral self-signed P-256 certificate for localhost and return its PEM."""
    import datetime
    import ipaddress
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime.now(datetime.timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    san = x509.SubjectAlternativeName([
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(san, critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode("ascii")
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")
    cert_path.write_text(cert_pem, encoding="utf-8")
    key_path.write_text(key_pem, encoding="utf-8")
    return cert_pem


def test_hysteria2_transit_pinned_self_signed_via_sentinel_core(tmp_path):
    """Verify FFI transit test connects to a self-signed Hysteria 2 server using pinnedPeerCertSha256."""
    import json
    import socket
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from backend.routes.routing.testing import _resolve_hysteria_bin_path
    from backend.sentinel_core_bridge import (
        cert_pin_from_pem,
        normalize_outbound_payload,
        test_outbound_transit_via_core,
    )

    hysteria_bin = _resolve_hysteria_bin_path()
    if not hysteria_bin:
        pytest.skip("hysteria binary not found")

    cert_path = tmp_path / "hy2-cert.pem"
    key_path = tmp_path / "hy2-key.pem"
    cert_pem = _write_self_signed_cert(cert_path, key_path)
    pin_res = cert_pin_from_pem(cert_pem)
    assert pin_res.get("success") is True, f"cert_pin_from_pem failed: {pin_res}"
    pin_hex = pin_res["pinSha256"]
    assert len(pin_hex) == 64

    # Check normalization keeps allowInsecure=True alongside pin even with stale insecure=False.
    norm = normalize_outbound_payload(
        "hysteria2",
        settings={"address": "127.0.0.1", "port": 8443, "password": "secret", "insecure": False},
        stream_settings={
            "security": "tls",
            "tlsSettings": {
                "serverName": "localhost",
                "allowInsecure": True,
                "pinnedPeerCertSha256": pin_hex,
            },
        },
    )
    tls_norm = norm or {}
    assert tls_norm.get("insecure") is True
    assert tls_norm.get("pinnedPeerCertSha256") == pin_hex

    class _NoContentHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(204)
            self.end_headers()

        def log_message(self, format, *args):
            return

    http_srv = ThreadingHTTPServer(("127.0.0.1", 0), _NoContentHandler)
    echo_port = http_srv.server_address[1]
    http_thread = threading.Thread(target=http_srv.serve_forever, daemon=True)
    http_thread.start()

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp_sock:
        udp_sock.bind(("127.0.0.1", 0))
        hy_port = udp_sock.getsockname()[1]

    srv_cfg_path = tmp_path / "hy2-server.json"
    srv_cfg_path.write_text(
        json.dumps({
            "listen": f"127.0.0.1:{hy_port}",
            "tls": {"cert": str(cert_path), "key": str(key_path)},
            "auth": {"type": "password", "password": "PinTestPassword123"},
        }),
        encoding="utf-8",
    )

    ready = threading.Event()
    logs = []
    proc = subprocess.Popen(
        [hysteria_bin, "server", "-c", str(srv_cfg_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    def _drain_logs():
        assert proc.stdout is not None
        for line in proc.stdout:
            logs.append(line)
            if "server up and running" in line.lower():
                ready.set()

    log_thread = threading.Thread(target=_drain_logs, daemon=True)
    log_thread.start()

    try:
        assert ready.wait(timeout=5.0), f"Hysteria server failed to start:\n{''.join(logs)}"
        test_url = f"http://127.0.0.1:{echo_port}/generate_204"
        base_settings = {"address": "127.0.0.1", "port": hy_port, "password": "PinTestPassword123"}

        # Case A: pinSHA256 set + allowInsecure=False + core=auto (must emit tls.insecure=true + pinSHA256)
        res_pin = test_outbound_transit_via_core({
            "protocol": "hysteria2",
            "settings": base_settings,
            "streamSettings": {
                "security": "tls",
                "tlsSettings": {
                    "serverName": "localhost",
                    "allowInsecure": False,
                    "pinnedPeerCertSha256": pin_hex,
                },
            },
            "core": "auto",
            "hysteriaBinPath": hysteria_bin,
            "timeoutMs": 5000,
            "waitMs": 6000,
            "testUrls": [test_url],
        })
        assert res_pin.get("success") is True, f"Pinned self-signed transit failed: {res_pin}; srv={''.join(logs)}"
        assert res_pin.get("core") == "Hysteria 2"

        # Case B: allowInsecure=True without pin
        res_insecure = test_outbound_transit_via_core({
            "protocol": "hysteria2",
            "settings": base_settings,
            "streamSettings": {
                "security": "tls",
                "tlsSettings": {
                    "serverName": "localhost",
                    "allowInsecure": True,
                },
            },
            "core": "hysteria2",
            "hysteriaBinPath": hysteria_bin,
            "timeoutMs": 5000,
            "waitMs": 6000,
            "testUrls": [test_url],
        })
        assert res_insecure.get("success") is True, f"Insecure self-signed transit failed: {res_insecure}"

        # Case C: wrong pinSHA256 must still reject the server cert
        wrong_pin = ("f" if pin_hex[0] != "f" else "0") + pin_hex[1:]
        res_wrong = test_outbound_transit_via_core({
            "protocol": "hysteria2",
            "settings": base_settings,
            "streamSettings": {
                "security": "tls",
                "tlsSettings": {
                    "serverName": "localhost",
                    "allowInsecure": False,
                    "pinnedPeerCertSha256": wrong_pin,
                },
            },
            "core": "hysteria2",
            "hysteriaBinPath": hysteria_bin,
            "timeoutMs": 4000,
            "waitMs": 4000,
            "testUrls": [test_url],
        })
        assert res_wrong.get("success") is False, f"Wrong pin unexpectedly succeeded: {res_wrong}"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
        http_srv.shutdown()
        http_srv.server_close()



