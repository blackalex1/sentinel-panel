import json
import pytest
from backend.cores.singbox.service import get_singbox_client_traffic_stats

pytestmark = pytest.mark.xdist_group("core_ops")

def test_singbox_traffic_stats_parsing(monkeypatch):
    """Test parsing Sing-box traffic stats via sentinel_core_bridge get_unified_traffic."""
    mock_traffic_data = {
        "client1@test.com": {
            "downBytes": 3096576,
            "upBytes": 1548288,
            "online": True
        },
        "client2@test.com": {
            "downBytes": 500000,
            "upBytes": 100000,
            "online": True
        }
    }

    monkeypatch.setattr("backend.sentinel_core_bridge.get_unified_traffic", lambda: mock_traffic_data)

    stats = get_singbox_client_traffic_stats()
    assert "client1@test.com" in stats
    assert stats["client1@test.com"]["down"] == 3096576
    assert stats["client1@test.com"]["up"] == 1548288
    assert stats["client2@test.com"]["down"] == 500000
    assert stats["client2@test.com"]["up"] == 100000



def test_routing_rules_export_import_api(client, monkeypatch):
    """Test exporting and importing routing rules presets via API."""
    import backend.routes.routing.rules
    monkeypatch.setattr(backend.routes.routing.rules, "check_auth", lambda r: True)

    # 1. Export rules
    res_export = client.get("/api/routing/rules/export")
    assert res_export.status_code == 200
    assert res_export.json()["success"] is True
    assert "preset" in res_export.json()
    assert "rules" in res_export.json()["preset"]

    # 2. Import preset rules (Append mode)
    preset_payload = {
        "mode": "append",
        "preset": {
            "version": 1,
            "rules": [
                {
                    "remark": "Test Imported Rule 1",
                    "outbound_tag": "direct",
                    "domains": ["geosite:test"],
                    "enable": 1
                }
            ]
        }
    }
    res_import = client.post("/api/routing/rules/import", json=preset_payload)
    assert res_import.status_code == 200
    assert res_import.json()["success"] is True
    assert res_import.json()["imported"] == 1

    # Verify rule was added
    res_rules = client.get("/api/routing/rules")
    assert res_rules.status_code == 200
    imported_rule = next((r for r in res_rules.json()["obj"] if r["remark"] == "Test Imported Rule 1"), None)
    assert imported_rule is not None
    assert imported_rule["outbound_tag"] == "direct"
    assert "geosite:test" in imported_rule["domains"]

    # Clean up imported rule
    client.post(f"/api/routing/rules/delete/{imported_rule['id']}")


def test_get_preset_details_from_core_api(client, monkeypatch):
    """Test fetching specific preset details dynamically from sentinel-core."""
    import backend.routes.routing.rules
    monkeypatch.setattr(backend.routes.routing.rules, "check_auth", lambda r: True)

    res = client.get("/api/v1/routing/presets/ru")
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    obj = data["obj"]
    assert obj["id"] == "ru"
    assert "geosite:yandex" in obj["domains"]
    assert "geoip:ru" in obj["ips"]



def test_get_ipv6_preset_details_from_core_api(client, monkeypatch):
    """Test fetching IPv6 preset details dynamically from sentinel-core."""
    import backend.routes.routing.rules
    monkeypatch.setattr(backend.routes.routing.rules, "check_auth", lambda r: True)

    res = client.get("/api/v1/routing/presets/ipv6")
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    obj = data["obj"]
    assert obj["id"] == "ipv6"
    assert "::/0" in obj["ips"]
    assert obj.get("ipVersion") == 6
    assert obj["defaultTarget"] == "block"


def test_quick_security_rules_ipv6_sync_and_compilation(client, monkeypatch):
    """Test enabling IPv6 block rule via /api/settings/update and compiling Sing-box & Xray configs."""
    import backend.routes.system as system_facade
    monkeypatch.setattr(system_facade, "check_auth", lambda r: True)

    # 1. Update settings with block_ipv6 = True
    payload = {
        "block_ipv6": True,
        "block_ipv6_outbound": "blocked"
    }
    res = client.post("/api/settings/update", json=payload)
    assert res.status_code == 200
    assert res.json()["success"] is True

    # 2. Check /api/settings returns block_ipv6
    res_get = client.get("/api/settings")
    assert res_get.status_code == 200
    data_get = res_get.json()
    assert data_get["block_ipv6"] is True
    assert data_get["block_ipv6_outbound"] == "blocked"

    # 3. Check sing-box compilation
    from backend.sentinel_core_bridge import compile_node_server_config
    sb_res = compile_node_server_config("sing-box")
    sb_cfg = json.loads(sb_res["config"]) if (isinstance(sb_res, dict) and "config" in sb_res and isinstance(sb_res["config"], str)) else sb_res
    rules = sb_cfg.get("route", {}).get("rules", [])
    ipv6_rule = next((r for r in rules if r.get("ip_version") == 6 or "::/0" in r.get("ip_cidr", [])), None)
    assert ipv6_rule is not None
    assert ipv6_rule.get("action") == "reject"

    # 4. Check Xray compilation
    xray_res = compile_node_server_config("xray")
    xray_cfg = json.loads(xray_res["config"]) if (isinstance(xray_res, dict) and "config" in xray_res and isinstance(xray_res["config"], str)) else xray_res
    x_rules = xray_cfg.get("routing", {}).get("rules", [])
    x_ipv6_rule = next((r for r in x_rules if "::/0" in r.get("ip", [])), None)
    assert x_ipv6_rule is not None
    assert x_ipv6_rule.get("outboundTag") in ("block", "blocked")


def test_all_9_presets_sync_ports_and_real_core_validation(client, monkeypatch):
    """
    Verifies all 9 built-in routing presets (ads, bittorrent, cn, ipv6, ip_checkers, lan, quic, ru, us):
    - sync_quick_security_rules persists protocols AND ports (specifically udp + port 443 for quic)
    - find_quick_rule distinguishes udp+443 from generic all-UDP rules
    - compile_node_server_config emits valid Xray & Sing-box rules for all 9 presets
    - Real xray.exe and sing-box.exe validate the generated configs with zero errors.
    """
    from backend.cores.adapters.routing_presets import sync_quick_security_rules, find_quick_rule
    from backend.database.crud.inbounds import add_inbound, delete_inbound
    from backend.database.crud.routing import (
        add_routing_rule,
        delete_routing_rule,
        get_all_routing_rules,
    )
    from backend.database.crud.settings import get_setting, set_setting
    from backend.sentinel_core_bridge import compile_node_server_config, get_routing_presets
    from tests.core_verifier import get_free_port, validate_singbox_config, validate_xray_config

    presets = get_routing_presets()
    preset_ids = {p.get("id") for p in presets}
    expected_9 = {"ads", "bittorrent", "cn", "ipv6", "ip_checkers", "lan", "quic", "ru", "us"}
    assert expected_9.issubset(preset_ids), f"Missing built-in presets: {expected_9 - preset_ids}"

    initial_rules = list(get_all_routing_rules())
    quick_keys = [
        "block_ads", "block_bittorrent", "block_cn", "block_ipv6",
        "ip_checkers", "block_lan", "block_quic", "block_ru", "block_us",
    ]
    setting_keys = quick_keys + [f"{k}_outbound" for k in quick_keys]
    initial_settings = {k: get_setting(k, "") for k in setting_keys}

    temp_inbound_ids = []
    try:
        for r in initial_rules:
            delete_routing_rule(r["id"])

        # Add one active inbound per core so compile_node_server_config compiles both cleanly
        xr_ib_id = add_inbound(
            "PresetTest-Xray",
            get_free_port(),
            "socks",
            {"auth": "noauth"},
            {"network": "tcp", "security": "none"},
            core="xray",
        )
        sb_ib_id = add_inbound(
            "PresetTest-Singbox",
            get_free_port(),
            "socks",
            {},
            {},
            core="sing-box",
        )
        temp_inbound_ids.extend([xr_ib_id, sb_ib_id])

        # Also add a separate custom all-UDP rule (ports=[]) before syncing presets to ensure
        # find_quick_rule("block_quic") matches udp+443 and does NOT overwrite the generic UDP rule.
        generic_udp_id = add_routing_rule(
            remark="Custom Generic UDP Direct",
            outbound_tag="direct",
            protocols=["udp"],
            ports=[],
            enable=1,
            sort_order=50,
        )

        sync_payload = {
            "block_ads": "1",
            "block_bittorrent": "1",
            "block_cn": "1",
            "block_ipv6": "1",
            "ip_checkers": "1",
            "block_lan": "1",
            "block_quic": "1",
            "block_ru": "1",
            "block_us": "1",
            "ip_checkers_outbound": "direct",
            "block_lan_outbound": "direct",
            "block_ru_outbound": "direct",
        }
        sync_quick_security_rules(sync_payload)

        all_rules = list(get_all_routing_rules())
        generic_after = next((r for r in all_rules if r["id"] == generic_udp_id), None)
        assert generic_after is not None
        assert generic_after["outbound_tag"] == "direct"
        assert generic_after["ports"] == []

        from backend.database import db_session
        with db_session() as session:
            quic_db_rule = find_quick_rule(session, "block_quic")
            assert quic_db_rule is not None
            assert quic_db_rule.id != generic_udp_id, "block_quic must not collide with generic all-UDP rule"
            assert json.loads(quic_db_rule.protocols) == ["udp"]
            assert json.loads(quic_db_rule.ports) == ["443"]

        # Verify all 9 preset rules exist in DB
        assert len(all_rules) >= 10  # 9 presets + generic_udp

        # Compile and validate Xray config
        xray_res = compile_node_server_config("xray")
        xray_cfg = json.loads(xray_res["config"]) if isinstance(xray_res, dict) and isinstance(xray_res.get("config"), str) else xray_res
        ok_x, err_x = validate_xray_config(xray_cfg)
        assert ok_x, f"Real xray binary validation failed for 9 presets: {err_x}"

        x_rules = xray_cfg.get("routing", {}).get("rules", [])
        x_quic = next((r for r in x_rules if r.get("network") == "udp" and r.get("port") == "443"), None)
        assert x_quic is not None, f"Missing Xray udp+443 QUIC rule in {x_rules}"
        assert x_quic["outboundTag"] in ("blocked", "block")
        assert next((r for r in x_rules if "geosite:category-ads-all" in r.get("domain", [])), None) is not None
        assert next((r for r in x_rules if "bittorrent" in r.get("protocol", [])), None) is not None
        assert next((r for r in x_rules if "geosite:cn" in r.get("domain", [])), None) is not None
        assert next((r for r in x_rules if "::/0" in r.get("ip", [])), None) is not None
        assert next((r for r in x_rules if "geoip:private" in r.get("ip", []) and r.get("outboundTag") == "direct"), None) is not None
        assert next((r for r in x_rules if "geosite:category-ru" in r.get("domain", []) and r.get("outboundTag") == "direct"), None) is not None
        assert next((r for r in x_rules if "geoip:us" in r.get("ip", [])), None) is not None
        assert next((r for r in x_rules if ("keyword:ipify" in r.get("domain", []) or "domain:ipinfo.io" in r.get("domain", [])) and r.get("outboundTag") == "direct"), None) is not None

        # Compile and validate Sing-box config
        sb_res = compile_node_server_config("sing-box")
        sb_cfg = json.loads(sb_res["config"]) if isinstance(sb_res, dict) and isinstance(sb_res.get("config"), str) else sb_res
        ok_s, err_s = validate_singbox_config(sb_cfg)
        assert ok_s, f"Real sing-box binary validation failed for 9 presets: {err_s}"

        sb_rules = sb_cfg.get("route", {}).get("rules", [])
        sb_quic = next(
            (
                r for r in sb_rules
                if (r.get("network") == ["udp"] or r.get("network") == "udp")
                and (r.get("port") == 443 or r.get("port") == [443])
            ),
            None,
        )
        assert sb_quic is not None, f"Missing Sing-box udp+443 QUIC rule in {sb_rules}"
        assert sb_quic.get("action") == "reject"
        assert next((r for r in sb_rules if "geosite-category-ads-all" in r.get("rule_set", [])), None) is not None
        assert next((r for r in sb_rules if "bittorrent" in r.get("protocol", [])), None) is not None
        assert next((r for r in sb_rules if "geosite-cn" in r.get("rule_set", [])), None) is not None
        assert next((r for r in sb_rules if r.get("ip_version") == 6 or "::/0" in r.get("ip_cidr", [])), None) is not None
        assert next((r for r in sb_rules if (r.get("ip_is_private") is True or "192.168.0.0/16" in r.get("ip_cidr", [])) and r.get("outbound") == "direct"), None) is not None
        assert next((r for r in sb_rules if "geosite-category-ru" in r.get("rule_set", []) and r.get("outbound") == "direct"), None) is not None
        assert next((r for r in sb_rules if "geoip-us" in r.get("rule_set", [])), None) is not None
        assert next((r for r in sb_rules if ("ipify" in r.get("domain_keyword", []) or "ipinfo.io" in r.get("domain_suffix", [])) and r.get("outbound") == "direct"), None) is not None
    finally:
        for r in get_all_routing_rules():
            delete_routing_rule(r["id"])
        for r in initial_rules:
            add_routing_rule(
                remark=r["remark"],
                outbound_tag=r["outbound_tag"],
                inbound_tags=r.get("inbound_tags", []),
                users=r.get("users", []),
                domains=r.get("domains", []),
                ips=r.get("ips", []),
                protocols=r.get("protocols", []),
                enable=r.get("enable", 1),
                sort_order=r.get("sort_order", 0),
                ports=r.get("ports", []),
            )
        for ib_id in temp_inbound_ids:
            delete_inbound(ib_id)
        for k, v in initial_settings.items():
            set_setting(k, v)


def test_routing_rules_api_ports_and_quick_sync(client, monkeypatch):
    """Verifies CRUD/import API preserves ports and update_rule_api cleanly syncs quick rules."""
    import backend.routes.routing.rules
    from backend.cores.adapters.routing_presets import sync_quick_security_rules
    from backend.database.crud.routing import delete_routing_rule
    from backend.database.crud.settings import get_setting, set_setting

    monkeypatch.setattr(backend.routes.routing.rules, "check_auth", lambda r: True)
    prev_quic = get_setting("block_quic", "")
    prev_quic_ob = get_setting("block_quic_outbound", "")
    created_ids = []

    try:
        # 1. Create rule with ports via API
        res_create = client.post(
            "/api/routing/rules/create",
            json={
                "remark": "QUIC Ports Test",
                "outbound_tag": "blocked",
                "protocols": ["udp"],
                "ports": ["443", "8443"],
                "enable": 1,
            },
        )
        assert res_create.status_code == 200 and res_create.json()["success"] is True

        rules_list = client.get("/api/routing/rules").json()["obj"]
        created = next((r for r in rules_list if r["remark"] == "QUIC Ports Test"), None)
        assert created is not None
        created_ids.append(created["id"])
        assert created["ports"] == ["443", "8443"]

        # 2. Update ports & remark via API (also exercises fixed find_quick_rule import)
        res_upd = client.post(
            f"/api/routing/rules/update/{created['id']}",
            json={
                "remark": "QUIC Ports Updated",
                "outbound_tag": "direct",
                "protocols": ["udp"],
                "ports": ["443"],
                "enable": 1,
            },
        )
        assert res_upd.status_code == 200 and res_upd.json()["success"] is True

        rules_list = client.get("/api/routing/rules").json()["obj"]
        updated = next((r for r in rules_list if r["id"] == created["id"]), None)
        assert updated is not None
        assert updated["ports"] == ["443"]
        assert updated["outbound_tag"] == "direct"

        # 3. Sync quick security rule when a matching UDP:443 rule exists
        sync_quick_security_rules({"block_quic": "1"})
        res_disable = client.post(
            f"/api/routing/rules/update/{created['id']}",
            json={
                "remark": updated["remark"],
                "outbound_tag": "blocked",
                "protocols": ["udp"],
                "ports": ["443"],
                "enable": 0,
            },
        )
        assert res_disable.status_code == 200 and res_disable.json()["success"] is True

        # 4. Export & import preset rule with ports
        res_imp = client.post(
            "/api/routing/rules/import",
            json={
                "mode": "append",
                "preset": {
                    "version": 1,
                    "rules": [
                        {
                            "remark": "Imported Port Range Rule",
                            "outbound_tag": "blocked",
                            "protocols": ["tcp", "udp"],
                            "ports": ["1000-2000", "443"],
                            "enable": 1,
                        }
                    ],
                },
            },
        )
        assert res_imp.status_code == 200 and res_imp.json()["success"] is True
        rules_list = client.get("/api/routing/rules").json()["obj"]
        imp_row = next((r for r in rules_list if r["remark"] == "Imported Port Range Rule"), None)
        assert imp_row is not None
        created_ids.append(imp_row["id"])
        assert imp_row["ports"] == ["1000-2000", "443"]
    finally:
        for rid in created_ids:
            delete_routing_rule(rid)
        set_setting("block_quic", prev_quic)
        set_setting("block_quic_outbound", prev_quic_ob)


def test_sync_quick_security_rules_recovers_from_stale_postgres_sequence(client, monkeypatch):
    """Saving quick auto-routing settings must recover when routing_rules_id_seq lags behind existing rows."""
    from types import SimpleNamespace
    from sqlalchemy.exc import IntegrityError
    import backend.database.connection as db_conn
    import backend.routes.system as system_facade
    from backend.database.crud.routing import delete_routing_rule, get_all_routing_rules
    from backend.database.crud.settings import get_setting, set_setting

    monkeypatch.setattr(system_facade, "check_auth", lambda r: True)

    initial_rules = list(get_all_routing_rules())
    prev_ads = get_setting("block_ads", "")
    prev_ads_ob = get_setting("block_ads_outbound", "")
    prev_bt = get_setting("block_bittorrent", "")

    # Remove any existing ads rule so saving block_ads=True creates "Реклама и трекеры"
    for r in initial_rules:
        if "geosite:category-ads-all" in (r.get("domains") or []) or "реклам" in (r.get("remark") or "").lower():
            delete_routing_rule(r["id"])

    class UniqueViolation(Exception):
        sqlstate = "23505"
        diag = SimpleNamespace(constraint_name="routing_rules_pkey")

    fake_pg = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    sync_calls = []
    orig_session_factory = db_conn.session_factory
    flush_attempts = {"n": 0}

    class _SeqDesyncSession:
        def __init__(self, inner):
            self._inner = inner

        def __getattr__(self, item):
            return getattr(self._inner, item)

        def flush(self, *args, **kwargs):
            flush_attempts["n"] += 1
            if flush_attempts["n"] == 1:
                raise IntegrityError(
                    "INSERT INTO routing_rules ...",
                    {},
                    UniqueViolation(
                        '(psycopg.errors.UniqueViolation) duplicate key value violates unique constraint "routing_rules_pkey" DETAIL: Key (id)=(2) already exists.'
                    ),
                )
            return self._inner.flush(*args, **kwargs)

    try:
        with monkeypatch.context() as mp:
            mp.setattr(db_conn, "engine", fake_pg)
            mp.setattr(
                db_conn,
                "sync_postgres_sequences",
                lambda bind_or_session=None, *, only_advance=True, tables=None: sync_calls.append((only_advance, tables)) or ["routing_rules"],
            )
            mp.setattr(db_conn, "session_factory", lambda: _SeqDesyncSession(orig_session_factory()))

            res = client.post(
                "/api/settings/update",
                json={
                    "block_ads": True,
                    "block_ads_outbound": "blocked",
                    "block_bittorrent": True,
                },
            )
            assert res.status_code == 200
            body = res.json()
            assert body["success"] is True, body
            assert sync_calls == [(True, ("routing_rules",))]

        rules = get_all_routing_rules()
        ads_rule = next((r for r in rules if "geosite:category-ads-all" in (r.get("domains") or [])), None)
        assert ads_rule is not None
        assert ads_rule["enable"] == 1
        assert ads_rule["outbound_tag"] == "blocked"
    finally:
        for r in get_all_routing_rules():
            delete_routing_rule(r["id"])
        from backend.database.crud.routing import add_routing_rule

        for r in initial_rules:
            add_routing_rule(
                remark=r["remark"],
                outbound_tag=r["outbound_tag"],
                inbound_tags=r.get("inbound_tags", []),
                users=r.get("users", []),
                domains=r.get("domains", []),
                ips=r.get("ips", []),
                protocols=r.get("protocols", []),
                enable=r.get("enable", 1),
                sort_order=r.get("sort_order", 0),
                ports=r.get("ports", []),
            )
        set_setting("block_ads", prev_ads)
        set_setting("block_ads_outbound", prev_ads_ob)
        set_setting("block_bittorrent", prev_bt)
