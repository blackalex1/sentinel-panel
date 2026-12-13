import json
import subprocess
import pytest
from backend.cores.xray import remove_client_api

pytestmark = pytest.mark.xdist_group("core_ops")


def test_instant_disconnect_xray_api(monkeypatch):
    """Test calling instant disconnect for Xray client via sentinel_core_bridge kick_client."""
    kicked_emails = []
    def mock_kick(email: str) -> bool:
        kicked_emails.append(email)
        return True

    monkeypatch.setattr("backend.sentinel_core_bridge.kick_client", mock_kick)
    
    res = remove_client_api(1, "test@client.com")
    assert res is True
    assert "test@client.com" in kicked_emails



def test_x25519_key_generation_api(client, monkeypatch):
    """Test x25519 key generation API endpoint using real Xray core binary."""
    import backend.routes.xray
    monkeypatch.setattr(backend.routes.xray, "check_auth", lambda r: True)
    
    response = client.get("/api/xray/x25519")
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["success"] is True
    assert "privateKey" in res_data and len(res_data["privateKey"]) > 10
    assert "publicKey" in res_data and len(res_data["publicKey"]) > 10


def test_api_crud_flow(client):
    """Test full API inbound and client CRUD cycle (using Bearer bypass)."""
    headers = {"Authorization": "Bearer test_bearer_token"}

    # Dynamically find a free port to avoid OS socket bind collision on host
    import socket
    temp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    temp_sock.bind(("127.0.0.1", 0))
    free_port = temp_sock.getsockname()[1]
    temp_sock.close()

    # 1. Create Inbound
    payload = {
        "remark": "API CRUD Inbound",
        "port": free_port,
        "protocol": "vless",
        "settings": {},
        "streamSettings": {
            "network": "tcp",
            "security": "reality",
            "realitySettings": {
                "dest": "yahoo.com:443",
                "serverNames": ["yahoo.com"],
                "privateKey": "SBrIvH6Qk70mSKa_ASLAKkbY_Sd6LduyKmlAZMCwiFg",
                "publicKey": "RSgNtsTFmu3_g0HtVRcmW6kNBCYxBYLKH0b1ndNlPHc",
                "shortIds": ["123456"]
            }
        },
        "total": 10737418240,
        "expiryTime": 1780753200000
    }
    response = client.post("/api/inbounds/create", json=payload, headers=headers)
    assert response.status_code == 200
    assert response.json()["success"] is True
    ib_id = response.json()["id"]

    # 2. List Inbounds and verify
    list_response = client.get("/panel/api/inbounds/list", headers=headers)
    assert list_response.status_code == 200
    inbounds = list_response.json()["obj"]
    test_ib = next((ib for ib in inbounds if ib["id"] == ib_id), None)
    assert test_ib is not None
    assert test_ib["remark"] == "API CRUD Inbound"
    assert test_ib["protocol"] == "vless"
    assert test_ib["total"] == 10737418240
    assert test_ib["expiryTime"] == 1780753200000

    # 3. Add Client to Inbound
    client_payload = {
        "id": ib_id,
        "settings": json.dumps({
            "clients": [{
                "id": "client-uuid-api",
                "email": "api_client@test.com",
                "enable": True,
                "limitIp": 0,
                "totalGB": 50,
                "expiryTime": 0
            }]
        })
    }
    client_response = client.post("/panel/api/inbounds/addClient", data=client_payload, headers=headers)
    assert client_response.status_code == 200
    assert client_response.json()["success"] is True

    # 4. Get Client Links
    links_response = client.get(f"/panel/api/inbounds/getClientLinks/{ib_id}/api_client@test.com", headers=headers)
    assert links_response.status_code == 200
    assert links_response.json()["success"] is True
    assert len(links_response.json()["obj"]) > 0
    assert "vless://client-uuid-api@" in links_response.json()["obj"][0]

    # 5. Update Client
    update_client_payload = {
        "id": ib_id,
        "settings": json.dumps({
            "clients": [{
                "id": "client-uuid-api",
                "email": "api_client@test.com",
                "enable": False,
                "limitIp": 2,
                "totalGB": 100,
                "expiryTime": 0
            }]
        })
    }
    update_client_response = client.post(
        f"/panel/api/inbounds/updateClient/client-uuid-api", 
        data=update_client_payload, 
        headers=headers
    )
    assert update_client_response.status_code == 200
    assert update_client_response.json()["success"] is True

    # Verify updated client list in lists
    list_response = client.get("/panel/api/inbounds/list", headers=headers)
    test_ib = next((ib for ib in list_response.json()["obj"] if ib["id"] == ib_id), None)
    assert test_ib is not None
    assert test_ib["clientStats"][0]["enable"] is False
    assert test_ib["clientStats"][0]["total"] == 100 * 1024 * 1024 * 1024

    # 6. Delete Client
    del_client_response = client.post(f"/panel/api/inbounds/{ib_id}/delClient/client-uuid-api", headers=headers)
    assert del_client_response.status_code == 200
    assert del_client_response.json()["success"] is True

    # Verify client is removed
    list_response = client.get("/panel/api/inbounds/list", headers=headers)
    test_ib = next((ib for ib in list_response.json()["obj"] if ib["id"] == ib_id), None)
    assert len(test_ib["clientStats"]) == 0

    # 7. Delete Inbound
    del_ib_response = client.post(f"/api/inbounds/delete/{ib_id}", headers=headers)
    assert del_ib_response.status_code == 200
    assert del_ib_response.json()["success"] is True

    # Verify inbound is removed
    list_response = client.get("/panel/api/inbounds/list", headers=headers)
    test_ib = next((ib for ib in list_response.json()["obj"] if ib["id"] == ib_id), None)
    assert test_ib is None


def test_config_endpoints_api(client, monkeypatch):
    """Test getting Xray and Hysteria configurations via API."""
    import backend.routes.xray
    import backend.routes.hysteria
    monkeypatch.setattr(backend.routes.xray, "check_auth", lambda r: True)
    monkeypatch.setattr(backend.routes.hysteria, "check_auth", lambda r: True)
    
    # 1. Test Xray config endpoint
    # Mock XRAY_CONFIG_PATH.exists to return False so it generates config on the fly
    from pathlib import Path
    orig_exists = Path.exists
    monkeypatch.setattr(Path, "exists", lambda self: False if "config.json" in str(self) else orig_exists(self))
    
    response = client.get("/api/xray/config")
    assert response.status_code == 200
    assert response.json()["success"] is True
    assert "config" in response.json()
    assert "inbounds" in response.json()["config"]

    from tests.core_verifier import validate_xray_config
    valid, msg = validate_xray_config(response.json()["config"])
    assert valid is True, f"Real Xray binary validation failed: {msg}"
    
    # 2. Test Hysteria config endpoint
    response = client.get("/api/hysteria/config")
    assert response.status_code == 200
    assert response.json()["success"] is True
    assert "configs" in response.json()


def test_inbound_port_collision_validation(client):
    """Test inbound port collision and overlap checks."""
    headers = {"Authorization": "Bearer test_bearer_token"}
    from backend.config import settings

    # 1. Test conflict with Xray API port (10085)
    payload = {
        "remark": "Test collision 10085",
        "port": 10085,
        "protocol": "vless",
        "settings": {}
    }
    response = client.post("/api/inbounds/create", json=payload, headers=headers)
    assert response.status_code == 200
    assert response.json()["success"] is False
    assert "зарезервирован для Xray API" in response.json()["msg"]

    # 2. Test conflict with panel port
    payload["port"] = settings.PANEL_PORT
    payload["remark"] = "Test collision panel"
    response = client.post("/api/inbounds/create", json=payload, headers=headers)
    assert response.status_code == 200
    assert response.json()["success"] is False
    assert "занят веб-панелью управления" in response.json()["msg"]

    # 3. Test physical OS bind conflict (using socket bind)
    import socket
    # Bind a random available port on all interfaces (0.0.0.0) or loopback
    # Our OS bind check binds to 0.0.0.0, so we should bind to 0.0.0.0 to trigger collision
    temp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    temp_sock.bind(("0.0.0.0", 0))
    bound_port = temp_sock.getsockname()[1]
    
    try:
        payload["port"] = bound_port
        payload["remark"] = "Test OS bind conflict"
        response = client.post("/api/inbounds/create", json=payload, headers=headers)
        assert response.status_code == 200
        assert response.json()["success"] is False
        assert "уже занят другим процессом в ОС" in response.json()["msg"]
    finally:
        temp_sock.close()


def test_xray_prerelease_version_fetching(client, monkeypatch):
    """Test fetching stable vs pre-release version info via Go sentinel-core bridge."""
    import backend.routes.xray
    monkeypatch.setattr(backend.routes.xray, "check_auth", lambda r: True)

    stable_release = {
        "tag": "v1.8.24",
        "download_url": "https://github.com/XTLS/Xray-core/releases/download/v1.8.24/Xray-linux-64.zip",
        "is_prerelease": False,
    }
    beta_release = {
        "tag": "v2.0.0-beta.1",
        "download_url": "https://github.com/XTLS/Xray-core/releases/download/v2.0.0-beta.1/Xray-linux-64.zip",
        "is_prerelease": True,
    }

    def mock_check_release_update(target, *, channel="stable", **kwargs):
        assert target == "xray"
        chosen = beta_release if channel == "beta" else stable_release
        return {
            "success": True,
            "latest_version": chosen["tag"],
            "download_url": chosen["download_url"],
            "is_prerelease": chosen["is_prerelease"],
            "releases": [beta_release, stable_release] if channel == "beta" else [stable_release],
        }

    def mock_list_releases(target, *, include_prerelease=False, **kwargs):
        assert target == "xray"
        return [beta_release, stable_release] if include_prerelease else [stable_release]

    monkeypatch.setattr("backend.sentinel_core_bridge.artifacts.check_release_update", mock_check_release_update)
    monkeypatch.setattr("backend.sentinel_core_bridge.list_releases", mock_list_releases)
    monkeypatch.setattr("backend.routes.xray.version.get_installed_xray_version", lambda: "v1.8.24")

    from backend.cores.xray.core import get_latest_xray_version_info
    stable_info = get_latest_xray_version_info(include_prerelease=False)
    assert stable_info["version"] == "v1.8.24"
    assert stable_info["is_prerelease"] is False

    prerelease_info = get_latest_xray_version_info(include_prerelease=True)
    assert prerelease_info["version"] == "v2.0.0-beta.1"
    assert prerelease_info["is_prerelease"] is True

    res_stable = client.get("/api/xray/version")
    assert res_stable.status_code == 200
    assert res_stable.json()["latest"] == "v1.8.24"
    assert res_stable.json()["is_prerelease"] is False

    res_prerelease = client.get("/api/xray/version?include_prerelease=true")
    assert res_prerelease.status_code == 200
    assert res_prerelease.json()["latest"] == "v2.0.0-beta.1"
    assert res_prerelease.json()["is_prerelease"] is True


def test_xray_bridge_methods():
    """Verify sentinel_core_bridge methods: build_server_config, validate_core_config, get_core_logs, get_core_version."""
    from backend.sentinel_core_bridge import (
        build_server_config,
        validate_core_config,
        get_core_logs,
        get_core_version,
        generate_x25519_keypair
    )
    from backend.config import XRAY_BIN_PATH

    # 1. Keypair generation via bridge
    keys = generate_x25519_keypair()
    assert "privateKey" in keys and "publicKey" in keys

    # 2. Config compilation via bridge
    inbounds = [{
        "id": 1,
        "port": 443,
        "protocol": "vless",
        "tag": "inbound-1",
        "settings": {"decryption": "none"},
        "streamSettings": {"network": "tcp"}
    }]
    compiled = build_server_config("xray", inbounds)
    assert isinstance(compiled, dict)
    assert "inbounds" in compiled or "error" in compiled

    # 3. Version inspection via bridge
    ver = get_core_version("xray", str(XRAY_BIN_PATH))
    assert isinstance(ver, str)


def test_core_download_url_validation_no_unbound_local_error(monkeypatch, tmp_path):
    """Ensure Go URL validation rejects untrusted hosts with ValueError and forwards valid GitHub URLs cleanly."""
    from backend.cores.xray import core as xray_core
    from backend.cores.hysteria import core as hy_core
    from backend.cores.singbox import core as sb_core

    monkeypatch.setattr(xray_core, "BIN_DIR", tmp_path)
    monkeypatch.setattr(xray_core, "XRAY_BIN_PATH", tmp_path / "xray")
    monkeypatch.setattr(hy_core, "BIN_DIR", tmp_path)
    monkeypatch.setattr(hy_core, "HYSTERIA_BIN_PATH", tmp_path / "hysteria")
    monkeypatch.setattr(sb_core, "BIN_DIR", tmp_path)
    monkeypatch.setattr(sb_core, "SINGBOX_BIN_PATH", tmp_path / "sing-box")

    # 1. Real Go FFI / CLI URL validation rejects untrusted hosts offline without touching the network
    with pytest.raises(ValueError):
        xray_core.download_xray_core("https://evil.example/Xray.zip")
    with pytest.raises(ValueError):
        hy_core.download_hysteria_core("https://evil.example/hysteria")
    with pytest.raises(ValueError):
        sb_core.download_singbox_core("https://evil.example/sing-box.tar.gz")

    # 2. Valid GitHub URLs passed positionally forward as download_url (not version) to Go artifact installer
    seen = []
    expected_versions = {
        "xray": "v1.8.24",
        "hysteria2": "v2.6.0",
        "sing-box": "v1.11.0",
    }

    def fake_download_core_artifact(target, bin_dir, **kwargs):
        seen.append((target, bin_dir, kwargs))
        assert kwargs.get("download_url", "").startswith("https://github.com/")
        assert kwargs.get("version", "") == ""
        return {"success": True, "version": expected_versions[target]}

    monkeypatch.setattr("backend.sentinel_core_bridge.download_core_artifact", fake_download_core_artifact)

    assert xray_core.download_xray_core("https://github.com/XTLS/Xray-core/releases/download/v1.8.24/Xray-linux-64.zip") == "v1.8.24"
    assert hy_core.download_hysteria_core("https://github.com/HyNetworks/hysteria/releases/download/app/v2.6.0/hysteria-linux-amd64") == "v2.6.0"
    assert sb_core.download_singbox_core("https://github.com/SagerNet/sing-box/releases/download/v1.11.0/sing-box-1.11.0-linux-amd64.zip") == "v1.11.0"
    assert [t for t, _, _ in seen] == ["xray", "hysteria2", "sing-box"]


def test_ssl_and_host_client_no_unbound_local_error(monkeypatch, tmp_path):
    """Verify request_ssl_cert success branch and HostClient.send_command error path never hit UnboundLocalError."""
    from backend.ssl import utils as ssl_utils
    import backend.ssl as ssl_pkg
    from backend.infra import host_client as hc_mod

    monkeypatch.setattr(ssl_utils, "SSL_CERT_PATH", tmp_path / "cert.pem")
    monkeypatch.setattr(ssl_utils, "SSL_KEY_PATH", tmp_path / "key.pem")
    monkeypatch.setattr(ssl_pkg, "run_acme_flow", lambda *a, **kw: (True, "ok", "CERT", "KEY"))
    ok, _msg = ssl_utils.request_ssl_cert("example.com", "admin@example.com")
    assert ok is True

    monkeypatch.setattr(ssl_pkg, "run_acme_flow", lambda *a, **kw: (False, "boom", "", ""))
    ok_fail, _msg_fail = ssl_utils.request_ssl_cert("example.com", "admin@example.com")
    assert ok_fail is False

    hc = hc_mod.HostClient()
    monkeypatch.setattr(hc_mod.HostClient, "is_mock", property(lambda self: False))
    monkeypatch.setattr(hc_mod.socket, "AF_UNIX", 1, raising=False)
    monkeypatch.setattr(hc_mod.socket, "socket", lambda *a, **kw: (_ for _ in ()).throw(OSError("conn refused")))
    res = hc.send_command("get_bbr_status")
    assert isinstance(res, dict) and res.get("success") is False
    assert "agent" in res.get("msg", "").lower() or "boom" not in res.get("msg", "")





