import os
from backend.database import set_setting, get_setting
import backend.config
from backend.infra.i18n import t, get_available_languages
from backend.infra.host_client import HostClient

def test_server_status_via_agent(client):
    """Test server status endpoint collects stats from mocked host agent."""
    headers = {"Authorization": "Bearer test_bearer_token"}
    response = client.get("/panel/api/server/status", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    obj = data["obj"]
    assert obj["cpu"] == 12.5
    assert obj["mem"]["current"] == 1000000000
    assert obj["mem"]["total"] == 4000000000
    assert obj["swap"]["current"] == 500000000
    assert obj["swap"]["total"] == 2000000000
    assert obj["swap"]["percent"] == 25.0
    assert obj["uptime"] == 7200
    assert obj["netIO"]["up"] == 500000
    assert obj["netIO"]["down"] == 1500000


def test_bbr_endpoints(client, monkeypatch):
    """Test BBR query and enable API endpoints with authentication."""
    import backend.routes.system.settings_routes.network as net_routes

    orig_exists = net_routes.os.path.exists
    monkeypatch.setattr(
        net_routes.os.path,
        "exists",
        lambda p: False if "tcp_congestion_control" in str(p) else orig_exists(p),
    )
    monkeypatch.setattr(net_routes.sys, "platform", "test-mock")

    client.cookies.clear()
    headers = {"Authorization": "Bearer test_bearer_token"}

    # 1. Access BBR status without auth -> decoy 404
    response = client.get("/api/system/bbr")
    assert response.status_code == 404
    assert "404 Not Found" in response.text

    # 2. Access BBR status with auth -> success
    response = client.get("/api/system/bbr", headers=headers)
    assert response.status_code == 200
    assert response.json()["success"] is True
    assert response.json()["bbr_enabled"] is True

    # 3. Access enable BBR without auth -> decoy 404
    response = client.post("/api/system/bbr/enable")
    assert response.status_code == 404

    # 4. Access enable BBR with auth -> success
    response = client.post("/api/system/bbr/enable", headers=headers)
    assert response.status_code == 200
    assert response.json()["success"] is True
    assert "successfully" in response.json()["msg"]


def test_settings_update_api(client, monkeypatch):
    import backend.routes.system
    monkeypatch.setattr(backend.routes.system, "check_auth", lambda r: True)
    
    orig_path = backend.config.settings.PANEL_SECRET_PATH
    orig_type = get_setting("decoy_type", "none")
    orig_val = get_setting("decoy_value", "company_landing")
    
    patched_saves = []
    def mock_save(new_settings):
        patched_saves.append(new_settings)
        for k, v in new_settings.items():
            setattr(backend.config.settings, k, v)
            
    monkeypatch.setattr(backend.routes.system, "save_settings_to_env", mock_save)
    
    try:
        response = client.get("/api/settings")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["decoy_type"] == orig_type
        
        payload = {
            "secret_path": "newsecretpath",
            "decoy_type": "proxy",
            "decoy_value": "https://wikipedia.org"
        }
        response = client.post("/api/settings/update", json=payload)
        assert response.status_code == 200
        assert response.json()["success"] is True
        
        assert len(patched_saves) == 1
        assert patched_saves[0]["PANEL_SECRET_PATH"] == "newsecretpath"
        
        assert get_setting("decoy_type") == "proxy"
        assert get_setting("decoy_value") == "https://wikipedia.org"
        assert backend.config.settings.PANEL_SECRET_PATH == "newsecretpath"
        
    finally:
        backend.config.settings.PANEL_SECRET_PATH = orig_path
        set_setting("decoy_type", orig_type)
        set_setting("decoy_value", orig_val)


def test_ssl_generation_api(client, monkeypatch):
    """Test SSL generation API route."""
    import backend.routes.system
    monkeypatch.setattr(backend.routes.system, "check_auth", lambda r: True)
    monkeypatch.setattr("backend.ssl.utils.request_ssl_cert", lambda d, e: (True, "Cert generated"))
    
    # Test with full credentials
    payload = {"domain": "test.com", "email": "admin@test.com"}
    response = client.post("/api/ssl/generate", json=payload)
    assert response.status_code == 200
    assert response.json()["success"] is True
    assert response.json()["msg"] == "Cert generated"

    # Test with empty email (should succeed now)
    payload_no_email = {"domain": "test.com", "email": ""}
    response = client.post("/api/ssl/generate", json=payload_no_email)
    assert response.status_code == 200
    assert response.json()["success"] is True
    assert response.json()["msg"] == "Cert generated"

    # Test with empty domain (should fail)
    payload_no_domain = {"domain": "", "email": "admin@test.com"}
    response = client.post("/api/ssl/generate", json=payload_no_domain)
    assert response.status_code == 200
    assert response.json()["success"] is False
    assert "Домен обязателен" in response.json()["msg"]


def test_settings_saving(client, monkeypatch):
    """Test saving system settings options."""
    import backend.routes.system
    import backend.config
    monkeypatch.setattr(backend.routes.system, "check_auth", lambda r: True)

    orig_decoy = get_setting("decoy_type", "none")
    orig_path = backend.config.settings.PANEL_SECRET_PATH

    try:
        payload = {
            "secret_path": "testsecret",
            "decoy_type": "none",
        }
        response = client.post("/api/settings/update", json=payload)
        assert response.status_code == 200
        assert response.json()["success"] is True

        assert get_setting("decoy_type") == "none"
    finally:
        backend.config.settings.PANEL_SECRET_PATH = orig_path
        set_setting("decoy_type", orig_decoy)


def test_i18n_translation_helper():
    """Test backend i18n translation helper function t()."""
    
    # Test RU translations
    ru_val = t("traffic_limit_exceeded", lang="ru", category="backend")
    assert ru_val == "Лимит трафика исчерпан"
    
    # Test EN translations
    en_val = t("traffic_limit_exceeded", lang="en", category="backend")
    assert en_val == "Traffic limit exceeded"
    
    # Test parameterized RU translations
    ru_param = t("ip_limit_exceeded", lang="ru", category="backend", count=5, limit=3)
    assert ru_param == "Превышен лимит IP (5 > 3)"
    
    # Test parameterized EN translations
    en_param = t("ip_limit_exceeded", lang="en", category="backend", count=5, limit=3)
    assert en_param == "IP limit exceeded (5 > 3)"
    
    # Test fallback to RU if requested language not found
    fallback_val = t("traffic_limit_exceeded", lang="nonexistent", category="backend")
    assert fallback_val == "Лимит трафика исчерпан"
    
    # Test fallback to key if key not found
    key_val = t("nonexistent_key_123", lang="ru", category="backend")
    assert key_val == "nonexistent_key_123"
    
    # Test get_available_languages list
    langs = get_available_languages()
    # Should at least contain RU and EN
    lang_codes = [x["code"] for x in langs]
    assert "ru" in lang_codes
    assert "en" in lang_codes


def test_locales_endpoints(client, monkeypatch):
    """Test locales list and dictionary API endpoints."""
    import backend.routes.system
    monkeypatch.setattr(backend.routes.system, "check_auth", lambda r: True)
    
    # Test GET /api/locales
    response = client.get("/api/locales")
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["success"] is True
    assert any(x["code"] == "ru" for x in res_data["obj"])
    assert any(x["code"] == "en" for x in res_data["obj"])
    
    # Test GET /api/locales/ru
    response = client.get("/api/locales/ru")
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["success"] is True
    assert "nav_dashboard" in res_data["obj"]
    assert res_data["obj"]["nav_dashboard"] == "Панель"
    
    # Test GET /api/locales/en
    response = client.get("/api/locales/en")
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["success"] is True
    assert "nav_dashboard" in res_data["obj"]
    assert res_data["obj"]["nav_dashboard"] == "Dashboard"
    
    # Test GET /api/locales/invalid fallback
    response = client.get("/api/locales/invalid_lang")
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["success"] is True
    assert "nav_dashboard" in res_data["obj"]


def test_system_optimization_endpoints(client, monkeypatch):
    """Test network optimization status and apply endpoints."""
    from tests.conftest import mock_opt_state
    import backend.routes.system
    import backend.routes.system.settings_routes.network as net_routes

    mock_opt_state["optimized"] = False
    monkeypatch.setattr(backend.routes.system, "check_auth", lambda r: True)
    monkeypatch.setattr(net_routes.sys, "platform", "test-mock")
    
    # Test GET /api/system/optimization/status
    response = client.get("/api/system/optimization/status")
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["success"] is True
    assert res_data["optimized"] is False
    
    # Test POST /api/system/optimization/apply
    response = client.post("/api/system/optimization/apply")
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["success"] is True
    assert "[Mock] Network optimized." in res_data["msg"]

    # Verify that status now reflects optimized is True
    response = client.get("/api/system/optimization/status")
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["success"] is True
    assert res_data["optimized"] is True


def test_host_client_dynamic_mock(tmp_path):
    """Test that HostClient switches mock mode dynamically depending on socket presence."""
    socket_file = tmp_path / "test_agent.sock"
    client = HostClient(socket_path=str(socket_file))
    
    # Force self.is_linux = True to test Linux behavior on any platform
    client.is_linux = True
    
    # Initially socket file does not exist -> is_mock is True
    assert client.is_mock is True
    
    # Create the socket file
    with open(socket_file, "w") as f:
        f.write("")
        
    # Socket file exists -> is_mock is False
    assert client.is_mock is False
    
    # Remove socket file
    os.remove(socket_file)
    
    # Socket file removed -> is_mock is True again
    assert client.is_mock is True


def test_warp_endpoints(client, monkeypatch):
    """Test Cloudflare WARP query, install, register, connect, disconnect, and uninstall API endpoints."""
    import backend.routes.system
    import backend.routes.system.warp as warp_route
    monkeypatch.setattr(backend.routes.system, "check_auth", lambda r: True)

    sim_state = {"installed": False, "connected": False, "type": "free", "license": ""}

    def sim_warp_agent(action, params=None, timeout=3.0):
        if action == "get_warp_status":
            is_plus = sim_state["type"] == "plus"
            return {
                "installed": sim_state["installed"],
                "connected": sim_state["connected"],
                "registration": sim_state["type"],
                "type": sim_state["type"],
                "license": sim_state["license"],
                "socks_port": 40000,
                "quota": 100 * 1024 * 1024 * 1024 if is_plus else 0,
                "usage": 25 * 1024 * 1024 * 1024 if is_plus else 0,
            }
        if action == "install_warp":
            sim_state.update({"installed": True, "connected": True, "type": "free", "license": ""})
            return {"success": True, "msg": "WARP installed and connected."}
        if action == "register_warp":
            if not sim_state["installed"]:
                return {"success": False, "msg": "WARP is not installed."}
            license_key = (params or {}).get("license_key")
            if license_key:
                if len(license_key.strip()) < 15:
                    return {"success": False, "msg": "License key validation failed: key is too short or invalid"}
                sim_state["type"] = "plus"
                sim_state["license"] = license_key.strip()
                return {"success": True, "msg": "WARP+ License key applied."}
            sim_state["type"] = "free"
            sim_state["license"] = ""
            return {"success": True, "msg": "Registered free WARP account."}
        if action == "connect_warp":
            if not sim_state["installed"]:
                return {"success": False, "msg": "WARP is not installed."}
            sim_state["connected"] = True
            return {"success": True, "msg": "WARP connected."}
        if action == "disconnect_warp":
            sim_state["connected"] = False
            return {"success": True, "msg": "WARP disconnected."}
        if action == "uninstall_warp":
            sim_state.update({"installed": False, "connected": False, "type": "free", "license": ""})
            return {"success": True, "msg": "WARP uninstalled."}
        return {"success": False, "msg": f"Unexpected action: {action}"}

    monkeypatch.setattr(warp_route.host_client, "send_command", sim_warp_agent)
    
    # Access status initially (Mock: not installed, not connected)
    response = client.get("/api/system/warp/status")
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["installed"] is False
    assert res_data["connected"] is False
    assert res_data["dependent_rules"] == []
    assert res_data.get("quota") == 0
    assert res_data.get("usage") == 0

    # Install WARP
    response = client.post("/api/system/warp/install")
    assert response.status_code == 200
    assert response.json()["success"] is True

    # Status check after install (should be installed & connected in mock)
    response = client.get("/api/system/warp/status")
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["installed"] is True
    assert res_data["connected"] is True
    assert res_data["type"] == "free"
    assert res_data.get("quota") == 0
    assert res_data.get("usage") == 0

    # Try applying invalid short license key (should fail)
    response = client.post("/api/system/warp/register", json={"license_key": "short"})
    assert response.status_code == 200
    assert response.json()["success"] is False

    # Try applying valid long license key (should succeed)
    response = client.post("/api/system/warp/register", json={"license_key": "valid_license_key_long_enough"})
    assert response.status_code == 200
    assert response.json()["success"] is True

    # Check status again (type should be plus now)
    response = client.get("/api/system/warp/status")
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["type"] == "plus"
    assert res_data["license"] == "valid_license_key_long_enough"
    assert res_data.get("quota") == 100 * 1024 * 1024 * 1024
    assert res_data.get("usage") == 25 * 1024 * 1024 * 1024

    # Disconnect WARP
    response = client.post("/api/system/warp/disconnect")
    assert response.status_code == 200
    assert response.json()["success"] is True

    # Status check after disconnect
    response = client.get("/api/system/warp/status")
    assert response.status_code == 200
    assert response.json()["connected"] is False

    # Connect WARP again
    response = client.post("/api/system/warp/connect")
    assert response.status_code == 200
    assert response.json()["success"] is True

    # Status check after connect
    response = client.get("/api/system/warp/status")
    assert response.status_code == 200
    assert response.json()["connected"] is True

    # Uninstall WARP
    response = client.post("/api/system/warp/uninstall")
    assert response.status_code == 200
    assert response.json()["success"] is True

    # Status check after uninstall
    response = client.get("/api/system/warp/status")
    assert response.status_code == 200
    assert response.json()["installed"] is False
    assert response.json()["connected"] is False


def test_telegram_settings_api(client, monkeypatch):
    """Test saving and loading Telegram settings via database, ensuring masking works."""
    import backend.routes.system
    monkeypatch.setattr(backend.routes.system, "check_auth", lambda r: True)
    
    # Mock bot restart
    monkeypatch.setattr("backend.infra.bot_manager.restart_telegram_bot", lambda: True)
    
    orig_token = get_setting("telegram_bot_token", "")
    orig_ids = get_setting("telegram_admin_ids", "")
    orig_bot_enabled = get_setting("telegram_bot_enabled", "true")
    
    try:
        # Save new values
        payload = {
            "telegram_bot_token": "987654:XYZ-TEST",
            "telegram_admin_ids": "11111,22222",
            "telegram_bot_enabled": False
        }
        response = client.post("/api/settings/update", json=payload)
        assert response.status_code == 200
        assert response.json()["success"] is True
        
        # Verify saved in database
        assert get_setting("telegram_bot_token") == "987654:XYZ-TEST"
        assert get_setting("telegram_admin_ids") == "11111,22222"
        assert get_setting("telegram_bot_enabled") == "false"
        
        # Verify retrieved in GET route (should be masked with dots)
        response = client.get("/api/settings")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["telegram_bot_token"] == "••••••••"
        assert data["telegram_admin_ids"] == "11111,22222"
        assert data["telegram_bot_enabled"] is False

        # Verify updating with "••••••••" preserves the token in DB
        payload = {
            "telegram_bot_token": "••••••••",
            "telegram_admin_ids": "33333,44444",
            "telegram_bot_enabled": True
        }
        response = client.post("/api/settings/update", json=payload)
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert get_setting("telegram_bot_token") == "987654:XYZ-TEST"
        assert get_setting("telegram_admin_ids") == "33333,44444"
        assert get_setting("telegram_bot_enabled") == "true"

        # Verify empty token is returned as empty string, not masked
        payload = {
            "telegram_bot_token": "",
            "telegram_admin_ids": "33333,44444",
            "telegram_bot_enabled": True
        }
        response = client.post("/api/settings/update", json=payload)
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert get_setting("telegram_bot_token") == ""
        
        response = client.get("/api/settings")
        assert response.status_code == 200
        data = response.json()
        assert data["telegram_bot_token"] == ""
        
    finally:
        set_setting("telegram_bot_token", orig_token)
        set_setting("telegram_admin_ids", orig_ids)
        set_setting("telegram_bot_enabled", orig_bot_enabled)


def test_get_telegram_token_api(client, monkeypatch):
    """Test retrieving raw Telegram token via the dedicated protected API endpoint."""
    import backend.routes.system
    
    orig_token = get_setting("telegram_bot_token", "")
    try:
        set_setting("telegram_bot_token", "my-secret-bot-token")
        
        # 1. Unauthenticated request -> should return decoy (404)
        monkeypatch.setattr(backend.routes.system, "check_auth", lambda r: False)
        response = client.get("/api/settings/telegram/token")
        assert response.status_code == 404
        assert "404 Not Found" in response.text
        
        # 2. Authenticated request -> should return the actual token
        monkeypatch.setattr(backend.routes.system, "check_auth", lambda r: True)
        response = client.get("/api/settings/telegram/token")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["token"] == "my-secret-bot-token"
        
        # 3. Authenticated request when token is empty
        set_setting("telegram_bot_token", "")
        response = client.get("/api/settings/telegram/token")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["token"] == ""
        
    finally:
        set_setting("telegram_bot_token", orig_token)


def test_restart_telegram_bot_api(client, monkeypatch):
    """Test the manual Telegram bot restart API endpoint."""
    import backend.routes.system
    monkeypatch.setattr(backend.routes.system, "check_auth", lambda r: True)
    
    # Mock bot restart to return True
    monkeypatch.setattr("backend.infra.bot_manager.restart_telegram_bot", lambda: True)
    response = client.post("/api/system/telegram/restart")
    assert response.status_code == 200
    assert response.json()["success"] is True
    assert "успешно перезапущен" in response.json()["msg"]
    
    # Mock bot restart to return False (error state)
    monkeypatch.setattr("backend.infra.bot_manager.restart_telegram_bot", lambda: False)
    response = client.post("/api/system/telegram/restart")
    assert response.status_code == 200
    assert response.json()["success"] is False
    assert "Не удалось запустить" in response.json()["msg"]

def test_change_backup_password_api(client, monkeypatch):
    """Test the POST /api/settings/backup/password API endpoint."""
    import backend.routes.system
    monkeypatch.setattr(backend.routes.system, "check_auth", lambda r: True)
    
    orig_pwd = get_setting("backup_password", "")
    orig_encrypt = get_setting("backup_encrypt", "false")
    set_setting("backup_password", "initial-backup-pwd")
    set_setting("backup_encrypt", "true")
    
    try:
        headers = {"Authorization": "Bearer test_bearer_token"}
        
        # 1. Mismatching current password
        payload = {
            "current_password": "wrong-current-pwd",
            "new_password": "new-backup-pwd"
        }
        response = client.post("/api/settings/backup/password", json=payload, headers=headers)
        assert response.status_code == 200
        assert response.json()["success"] is False
        assert "Неверный текущий пароль" in response.json()["msg"]
        
        # 2. Empty fields
        payload = {
            "current_password": "",
            "new_password": "new-backup-pwd"
        }
        response = client.post("/api/settings/backup/password", json=payload, headers=headers)
        assert response.status_code == 200
        assert response.json()["success"] is False
        assert "Заполните все поля" in response.json()["msg"]
        
        # 3. Successful password change
        payload = {
            "current_password": "initial-backup-pwd",
            "new_password": "new-backup-pwd"
        }
        response = client.post("/api/settings/backup/password", json=payload, headers=headers)
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert "успешно изменен" in response.json()["msg"]
        
        # Check database value has changed
        assert get_setting("backup_password") == "new-backup-pwd"
    finally:
        set_setting("backup_password", orig_pwd)
        set_setting("backup_encrypt", orig_encrypt)


def test_init_db_does_not_seed_default_hysteria_inbound():
    """Fresh or empty inbounds table must NOT auto-seed Default Hysteria 2 / default_client."""
    from backend.database import db_session, init_db
    from backend.models import ClientStats, Inbound

    with db_session() as session:
        session.query(ClientStats).delete()
        session.query(Inbound).delete()
        session.commit()

    init_db()

    with db_session() as session:
        assert session.query(Inbound).count() == 0
        assert session.query(Inbound).filter_by(remark="Default Hysteria 2").first() is None
        assert session.query(ClientStats).filter_by(email="default_client").first() is None


def test_decoy_templates_discovery_and_settings_api(client, monkeypatch, tmp_path):
    """Verify folder-based decoy site discovery, filtering of error/mode folders and XSS names, and API validation."""
    import backend.routes.system
    import backend.auth.decoy as decoy_mod
    from backend.auth import (
        is_valid_decoy_template_name,
        list_decoy_templates,
        resolve_static_decoy_template_path,
    )

    # Build isolated decoy directory with folder-based sites, error pages, reserved mode folders, and invalid names
    decoy_dir = tmp_path / "frontend" / "decoy"
    decoy_dir.mkdir(parents=True)
    for folder in ("company_landing", "alpha-saas", "cloud_portal"):
        d = decoy_dir / folder
        d.mkdir()
        (d / "index.html").write_text(f"<html>{folder}</html>", encoding="utf-8")

    # Root HTML files (404.html, _error_layout.html, stray flat HTML) must never appear as site templates
    for root_html in ("_error_layout.html", "404.html", "503.htm", "flat_stray.html"):
        (decoy_dir / root_html).write_text("<html>root</html>", encoding="utf-8")

    # Reserved folders for error pages and decoy modes (drop, proxy, redirect, none, 404, etc.) must be excluded
    for reserved in ("404", "403", "500", "502", "drop", "proxy", "redirect", "none", "static", "error", "errors", "assets", "_hidden", ".hidden"):
        d = decoy_dir / reserved
        d.mkdir()
        (d / "index.html").write_text(f"<html>{reserved}</html>", encoding="utf-8")

    # Folders with spaces, quotes, punctuation, leading hyphen, or oversized names must never be listed
    for unsafe_dir in ("bad space", "quote'test", "-leading-dash", "a" * 65, "sub.dot"):
        d = decoy_dir / unsafe_dir
        d.mkdir()
        (d / "index.html").write_text("<html>unsafe</html>", encoding="utf-8")

    # Folder without index.html/htm must be ignored
    (decoy_dir / "empty_folder").mkdir()

    discovered = list_decoy_templates(decoy_dir=decoy_dir)
    assert discovered == ["company_landing", "alpha-saas", "cloud_portal"]
    assert resolve_static_decoy_template_path("company_landing", decoy_dir=decoy_dir) == decoy_dir / "company_landing" / "index.html"
    assert resolve_static_decoy_template_path("alpha-saas", decoy_dir=decoy_dir) == decoy_dir / "alpha-saas" / "index.html"
    assert resolve_static_decoy_template_path("cloud_portal", decoy_dir=decoy_dir) == decoy_dir / "cloud_portal" / "index.html"

    for bad_name in (
        "flat_stray",
        "flat_stray.html",
        "company_landing.html",
        "_error_layout",
        "_hidden",
        ".hidden",
        "404",
        "502",
        "drop",
        "proxy",
        "redirect",
        "none",
        "static",
        "error",
        "errors",
        "assets",
        "empty_folder",
        "bad space",
        "quote'test",
        "-leading-dash",
        "sub.dot",
        "<script>alert(1)</script>",
        "a\x00b",
        "../secret",
    ):
        assert resolve_static_decoy_template_path(bad_name, decoy_dir=decoy_dir) is None
    assert not is_valid_decoy_template_name("<img src=x onerror=alert(1)>")
    assert not is_valid_decoy_template_name("a\x00b")

    monkeypatch.setattr(decoy_mod, "BASE_DIR", tmp_path)
    monkeypatch.setattr(backend.routes.system, "check_auth", lambda r: True)
    orig_type = get_setting("decoy_type", "none")
    orig_val = get_setting("decoy_value", "company_landing")

    try:
        r_tpls = client.get("/api/settings/decoy-templates")
        assert r_tpls.status_code == 200
        assert r_tpls.json()["success"] is True
        assert r_tpls.json()["templates"] == ["company_landing", "alpha-saas", "cloud_portal"]

        r_set = client.get("/api/settings")
        assert r_set.status_code == 200
        assert r_set.json()["decoy_templates"] == ["company_landing", "alpha-saas", "cloud_portal"]

        # Valid folder template updates cleanly
        r_ok = client.post("/api/settings/update", json={"decoy_type": "static", "decoy_value": "alpha-saas"})
        assert r_ok.status_code == 200 and r_ok.json()["success"] is True
        assert get_setting("decoy_value") == "alpha-saas"

        # Invalid, flat .html, reserved, traversal, or XSS decoy values are rejected without mutating decoy_type
        set_setting("decoy_type", "none")
        set_setting("decoy_value", "company_landing")
        for bad in (
            "does_not_exist",
            "company_landing.html",
            "flat_stray",
            "_error_layout",
            "404",
            "drop",
            "proxy",
            "redirect",
            "none",
            "errors",
            "../escape",
            "<script>alert(1)</script>",
            "a\x00b",
        ):
            r_bad = client.post("/api/settings/update", json={"decoy_type": "static", "decoy_value": bad})
            assert r_bad.status_code == 200 and r_bad.json()["success"] is False
            assert get_setting("decoy_type") == "none"

        # Invalid redirect/proxy schemes like http:evil or javascript:alert(1) are rejected
        for bad_url in ("javascript:alert(1)", "http:evil", "https://evil.example\r\nInjected: 1"):
            r_bad_url = client.post("/api/settings/update", json={"decoy_type": "redirect", "decoy_value": bad_url})
            assert r_bad_url.status_code == 200 and r_bad_url.json()["success"] is False

        # Switch back from tmp_path decoy_dir to real frontend/decoy for live response & header checks
        monkeypatch.undo()
        monkeypatch.setattr(backend.routes.system, "check_auth", lambda r: True)

        # Switching from proxy URL to static without decoy_value resets invalid URL to default template
        set_setting("decoy_type", "proxy")
        set_setting("decoy_value", "https://wikipedia.org")
        r_switch = client.post("/api/settings/update", json={"decoy_type": "static"})
        assert r_switch.status_code == 200 and r_switch.json()["success"] is True
        assert get_setting("decoy_value") == "company_landing"

        # Security headers and Host-header JS escaping on real company_landing/index.html + .svg probe
        r_decoy_html = client.get("/", headers={"Host": 'evil.example";alert(1);//'})
        assert r_decoy_html.status_code == 200
        assert "Boreal Edge Systems" in r_decoy_html.text
        assert r_decoy_html.headers.get("x-content-type-options") == "nosniff"
        assert r_decoy_html.headers.get("x-frame-options") == "SAMEORIGIN"
        csp_html = r_decoy_html.headers.get("content-security-policy", "")
        assert "object-src 'none'" in csp_html
        assert "base-uri 'self'" in csp_html
        assert 'alert(1);//' not in r_decoy_html.text

        r_svg_probe = client.get("/company_landing/probe.svg")
        csp_svg = r_svg_probe.headers.get("content-security-policy", "")
        assert r_svg_probe.headers.get("x-content-type-options") == "nosniff"
        assert "sandbox;" in csp_svg
        assert "script-src 'none'" in csp_svg
    finally:
        set_setting("decoy_type", orig_type)
        set_setting("decoy_value", orig_val)


def test_host_client_blocks_false_mock_success_in_production_linux(monkeypatch, tmp_path):
    """Mock mode (without sentinel-agent) must return explicit warnings and never fake success/enabled."""
    hc = HostClient(socket_path=str(tmp_path / "missing.sock"))
    hc.is_linux = True

    # 1. Mock mode enabled (e.g., local dev / Windows / no system service) -> explicit warning, NOT enabled!
    monkeypatch.setattr(HostClient, "allow_mock", property(lambda self: True))
    for action in ("enable_bbr", "apply_optimizations", "set_ipv6_disabled", "install_warp", "connect_warp", "register_warp", "reboot_system"):
        res = hc.send_command(action)
        assert res["success"] is False, f"{action} must never pretend success in mock mode"
        assert res.get("warning") is True
        assert res.get("mock_mode") is True
        assert res.get("agent_unavailable") is True
        assert "enabled" not in str(res.get("msg", "")).lower()
        assert "mock" in str(res.get("msg", "")).lower()

    assert hc.send_command("get_bbr_status")["bbr_enabled"] is False
    assert hc.send_command("get_optimization_status")["optimized"] is False
    warp_mock_st = hc.send_command("get_warp_status")
    assert warp_mock_st["success"] is False and warp_mock_st["installed"] is False and warp_mock_st["warning"] is True

    # 2. Real Linux mode without socket -> honest system service unavailable warning
    monkeypatch.setattr(HostClient, "allow_mock", property(lambda self: False))
    for action in ("enable_bbr", "apply_optimizations", "set_ipv6_disabled", "install_warp", "connect_warp", "register_warp"):
        res = hc.send_command(action)
        assert res["success"] is False, f"{action} must fail when sentinel-agent socket is absent"
        assert res.get("warning") is True
        assert res.get("agent_unavailable") is True
        assert "[Mock]" not in str(res.get("msg", ""))

    warp_st = hc.send_command("get_warp_status")
    assert warp_st["success"] is False
    assert warp_st["installed"] is False
    assert warp_st["connected"] is False
    assert warp_st.get("agent_unavailable") is True


def test_warp_agent_status_parses_disconnected_vs_connected(monkeypatch):
    """Ensure 'Status update: Disconnected' never matches as connected=True."""
    import subprocess
    from host.agent import warp as host_warp

    monkeypatch.setattr(host_warp, "is_warp_installed", lambda: True)
    monkeypatch.setattr(host_warp, "load_reg_credentials", lambda: ("", ""))

    class _Proc:
        def __init__(self, rc, stdout):
            self.returncode = rc
            self.stdout = stdout
            self.stderr = ""

    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: _Proc(0, "Status update: Disconnected\n") if cmd[:2] == ["warp-cli", "status"] else _Proc(1, ""))
    st_disc = host_warp.get_warp_status()
    assert st_disc["installed"] is True
    assert st_disc["connected"] is False

    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: _Proc(0, "Status update: Connected\n") if cmd[:2] == ["warp-cli", "status"] else _Proc(1, ""))
    st_conn = host_warp.get_warp_status()
    assert st_conn["installed"] is True
    assert st_conn["connected"] is True


def test_host_optimizations_does_not_trust_stale_conf_file(monkeypatch, tmp_path):
    """get_optimization_status() must verify real kernel procfs values, not just conf file presence."""
    from host.agent import optimizations as host_opt

    conf_only = tmp_path / "99-sentinel-profile.conf"
    conf_only.write_text("net.ipv4.tcp_fastopen = 3\n", encoding="utf-8")

    # Point procfs checks at non-existent paths -> must report False even if sysctl.d file exists
    monkeypatch.setattr(host_opt.os.path, "exists", lambda p: False)
    assert host_opt.get_optimization_status() is False





