import asyncio
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from backend.database import db_session, Inbound, ClientStats, add_routing_rule, get_routing_rule_by_id, delete_routing_rule
from backend.sentinel_core_bridge import (
    traffic_sessions,
    optimize_rules,
    resolve_dns_spec,
    ping_host,
    batch_ping,
    proxy_ping,
    find_fastest_proxy,
    get_public_ip,
)


def test_removed_legacy_python_duplications():
    """Ensures duplicate direct traffic polling and Python delta caches are removed."""
    from backend.cores.hysteria import service as hy_svc
    from backend.cores.singbox import service as sb_svc
    from backend.cores.xray import service as xr_svc

    for attr in (
        "_fetch_hysteria_direct_traffic",
        "_fetch_singbox_direct_traffic",
        "_sb_user_cumulative",
        "_sb_last_totals",
        "_sb_last_conn_stats",
        "_sb_last_active_user",
        "_sb_conn_users",
    ):
        assert not hasattr(traffic_sessions, attr), f"{attr} still present on traffic_sessions"
    assert not hasattr(traffic_sessions, "_last_unified_stats"), "_last_unified_stats still present on traffic_sessions"

    assert not hasattr(hy_svc, "hysteria_processes")
    assert not hasattr(hy_svc, "_last_hysteria_stats")
    assert not hasattr(sb_svc, "_last_singbox_conn_stats")
    assert not hasattr(xr_svc, "process_stats_deltas")
    assert not hasattr(xr_svc, "_last_session_stats")


def test_singbox_failover_sync_forwards_clash_secret(monkeypatch):
    """Ensures Clash API Bearer secret is extracted and passed to configure_supervisor."""
    from backend.cores.singbox import service as sb_svc

    captured = {}
    monkeypatch.setattr(
        "backend.cores.singbox.config.read_singbox_config",
        lambda: {
            "experimental": {
                "clash_api": {
                    "external_controller": "127.0.0.1:9099",
                    "secret": "clash-secret-token",
                }
            }
        },
    )
    monkeypatch.setattr("backend.cores.singbox.config.get_all_outbounds", lambda: [])
    monkeypatch.setattr(
        "backend.sentinel_core_bridge.configure_supervisor",
        lambda **kwargs: captured.update(kwargs) or True,
    )
    monkeypatch.setattr("backend.sentinel_core_bridge.configure_singbox_failover", lambda *a, **kw: True)

    sb_svc.sync_singbox_failover_config(ensure_watcher=False)
    assert captured.get("clash_addr") == "127.0.0.1:9099"
    assert captured.get("clash_secret") == "clash-secret-token"


def test_disable_client_and_limits_single_kick(client, monkeypatch):
    """Ensures client disabling and limit enforcement call kick_client once without redundant kicks."""
    kicks = []
    monkeypatch.setattr("backend.sentinel_core_bridge.kick_client", lambda email: kicks.append(email) or True)
    monkeypatch.setattr("backend.infra.service_restart.restart_services_background", lambda *a, **kw: None)

    with db_session() as session:
        ib1 = Inbound(remark="Kick-Xray", port=41001, protocol="vless", core="xray", enable=1)
        ib2 = Inbound(remark="Kick-Hy2", port=41002, protocol="hysteria2", core="hysteria", enable=1)
        session.add_all([ib1, ib2])
        session.flush()
        c1 = ClientStats(inbound_id=ib1.id, email="dup_kick@test.local", client_uuid_or_pwd="uuid-k1", enable=1)
        c2 = ClientStats(inbound_id=ib2.id, email="dup_kick@test.local", client_uuid_or_pwd="pwd-k2", enable=1)
        session.add_all([c1, c2])
        session.commit()
        ib1_id, ib2_id = ib1.id, ib2.id

    try:
        headers = {"Authorization": "Bearer test_bearer_token"}
        resp = client.post("/api/security/disable-client", data={"email": "dup_kick@test.local"}, headers=headers)
        assert resp.status_code == 200
        assert resp.json()["success"] is True
        assert kicks == ["dup_kick@test.local"]

        # Re-enable with exceeded traffic and run direct limit enforcer (default None hooks)
        with db_session() as session:
            for row in session.query(ClientStats).filter_by(email="dup_kick@test.local").all():
                row.enable = 1
                row.down = 1000
                row.total = 500
            session.commit()

        kicks.clear()
        from backend.scheduler_jobs.limits import enforce_client_limits_and_rules

        enforce_client_limits_and_rules(notify_admin_fn=lambda *a, **kw: None)
        assert len(kicks) == 2  # once per inbound row, never double-kicked per row
        assert all(em == "dup_kick@test.local" for em in kicks)
    finally:
        with db_session() as session:
            session.query(ClientStats).filter_by(email="dup_kick@test.local").delete()
            session.query(Inbound).filter(Inbound.id.in_([ib1_id, ib2_id])).delete(synchronize_session=False)
            session.commit()


def test_geoip_get_server_ip_delegates_to_core(monkeypatch):
    """Ensures geoip.get_server_ip resolves via sentinel_core_bridge.get_public_ip."""
    from backend.alerts import geoip

    geoip._server_public_ip = None
    monkeypatch.setattr(
        "backend.sentinel_core_bridge.get_public_ip",
        lambda *a, **kw: {"ip": "203.0.113.55", "countryCode": "NL"},
    )
    ip = asyncio.run(geoip.get_server_ip())
    assert ip == "203.0.113.55"

    # Reset and verify fallback on core error
    geoip._server_public_ip = None
    monkeypatch.setattr("backend.sentinel_core_bridge.get_public_ip", lambda *a, **kw: {"error": "offline"})
    assert asyncio.run(geoip.get_server_ip()) == "127.0.0.1"
    geoip._server_public_ip = None


def test_tcp_ping_and_rotator_delegate_to_core(monkeypatch):
    """Verifies testing.tcp_ping and proxy_rotator.test_proxy_alive call sentinel-core bridges."""
    from backend.routes.routing import testing
    from backend.infra.proxy_rotator import proxy_rotator

    monkeypatch.setattr("backend.sentinel_core_bridge.ping_host", lambda h, p, t: {"success": True, "latencyMs": 14.567})
    res = testing.tcp_ping("example.com", 443)
    assert res == {"success": True, "ping": 14.57}

    monkeypatch.setattr("backend.sentinel_core_bridge.ping_host", lambda h, p, t: {"success": False, "error": "timeout"})
    err_res = testing.tcp_ping("example.com", 443)
    assert err_res["success"] is False

    monkeypatch.setattr(
        "backend.sentinel_core_bridge.rotator_probe_proxy",
        lambda proxy_url, **kw: {"success": True, "proxyUrl": proxy_url, "latencyMs": 22.5},
    )
    ok, lat = asyncio.run(proxy_rotator.test_proxy_alive("socks5://127.0.0.1:10818"))
    assert ok is True
    assert lat == pytest.approx(22.5)


def test_hysteria_cert_status_delegates_to_core(monkeypatch, tmp_path):
    """Ensures generate_self_signed_cert and get_hysteria_cert_status delegate to sentinel-core without Python X.509/RSA."""
    from backend.cores.hysteria import core as hy_core

    cert_file = tmp_path / "hys.crt"
    key_file = tmp_path / "hys.key"

    monkeypatch.setattr(hy_core, "HYSTERIA_CERT_PATH", cert_file)
    monkeypatch.setattr(hy_core, "HYSTERIA_KEY_PATH", key_file)
    monkeypatch.setattr("backend.database.get_all_inbounds", lambda: [])
    monkeypatch.setattr("backend.database.get_setting", lambda *a, **kw: "")

    assert hy_core.generate_self_signed_cert(force=True) is True
    assert cert_file.exists() and key_file.exists()

    status = hy_core.get_hysteria_cert_status()
    assert status["exists"] is True
    assert status["valid"] is True
    assert status["key_matches"] is True
    assert len(status["fingerprint_sha256"]) == 64

    called = []
    monkeypatch.setattr(
        "backend.sentinel_core_bridge.inspect_cert_status",
        lambda req: called.append(req) or {
            "exists": True,
            "valid": True,
            "fingerprint_sha256": "ab" * 32,
            "common_name": "test.local",
            "sans": ["test.local"],
            "key_matches": True,
            "expires_at": "2036-01-01 00:00:00 UTC",
            "days_left": 3650,
            "is_expired": False,
            "needs_reissue": False,
            "reissue_reasons": [],
        },
    )
    delegated = hy_core.get_hysteria_cert_status()
    assert len(called) == 1
    assert delegated["fingerprint_sha256"] == "ab" * 32
    assert delegated["valid"] is True


def test_optimize_rules_and_endpoint_and_uri_roundtrip(client, monkeypatch):
    """Tests native SentinelOptimizeRules integration, /api/routing/rules/optimize, and mKCP/VMess URI parity."""
    from backend.links.generator import get_client_links
    from backend.sentinel_core_bridge import parse_proxy_uri
    import base64
    import json

    monkeypatch.setattr("backend.routes.routing.rules.restart_services_background", lambda *a, **kw: None)

    opt = optimize_rules([
        {
            "id": "r1",
            "order": 1,
            "name": "Overlap",
            "enabled": True,
            "target": "direct",
            "domains": ["domain:sub.example.com", "domain:example.com"],
            "ips": ["10.2.3.0/24", "10.0.0.0/8"],
        }
    ])
    assert isinstance(opt, list) and len(opt) == 1
    assert opt[0]["domains"] == ["domain:example.com"]
    assert opt[0]["ips"] == ["10.0.0.0/8"]

    # DB rule creation + /api/routing/rules/optimize
    rid = add_routing_rule(
        remark="Unoptimized",
        outbound_tag="direct",
        domains=["domain:a.org", "domain:sub.a.org"],
        ips=["192.168.1.0/24", "192.168.0.0/16"],
    )
    try:
        headers = {"Authorization": "Bearer test_bearer_token"}
        res = client.post("/api/routing/rules/optimize", headers=headers)
        assert res.status_code == 200
        assert res.json()["success"] is True

        stored = get_routing_rule_by_id(rid)
        assert stored["domains"] == ["domain:a.org"]
        assert stored["ips"] == ["192.168.0.0/16"]
    finally:
        delete_routing_rule(rid)

    # mKCP seed parity via SentinelBuildClientShare / SentinelGenerateURI -> SentinelParseURI
    vless_kcp = get_client_links(
        {
            "protocol": "vless",
            "port": 443,
            "remark": "KCP",
            "settings": "{}",
            "stream_settings": json.dumps({"network": "mkcp", "security": "none", "kcpSettings": {"header": {"type": "srtp"}, "seed": "my-kcp-seed"}}),
        },
        {"client_uuid_or_pwd": "11111111-1111-1111-1111-111111111111", "email": "kcp"},
        "kcp.example.com",
    )[0]
    assert "seed=my-kcp-seed" in vless_kcp
    assert parse_proxy_uri(vless_kcp).get("seed") == "my-kcp-seed"

    # VMess alterId parity via SentinelBuildClientShare / SentinelGenerateURI
    vmess_link = get_client_links(
        {
            "protocol": "vmess",
            "port": 443,
            "remark": "VMAid",
            "settings": json.dumps({"clients": [{"email": "aid", "alterId": 32, "security": "auto"}]}),
            "stream_settings": json.dumps({"network": "tcp", "security": "none"}),
        },
        {"client_uuid_or_pwd": "11111111-1111-1111-1111-111111111111", "email": "aid"},
        "vm.example.com",
    )[0]
    decoded = json.loads(base64.b64decode(vmess_link.split("vmess://", 1)[1]).decode("utf-8"))
    assert str(decoded["aid"]) == "32"


def test_new_bridge_helpers_exist_and_resolve_dns_spec(monkeypatch):
    """Smoke-checks newly exported bridge helpers and shared DNS preset resolution."""
    assert callable(ping_host)
    assert callable(batch_ping)
    assert callable(proxy_ping)
    assert callable(find_fastest_proxy)
    assert callable(get_public_ip)

    monkeypatch.setattr(
        "backend.database.get_setting",
        lambda k, d=None: {"dns_preset": "cloudflare", "dns_strategy": "prefer_ipv4"}.get(k, d),
    )
    spec = resolve_dns_spec()
    assert spec["remoteServer"] == "https://1.1.1.1/dns-query"
    assert spec["directServer"] == "8.8.8.8"
    assert spec["strategy"] == "prefer_ipv4"


def test_stage5_geoip_icmp_geo_and_unified_updater(monkeypatch):
    """Verifies GeoIP lookup, ICMP injection defense, geo inspection, and Go rotator delegation."""
    from backend.alerts.geoip import get_geoip_info
    from backend.sentinel_core_bridge import lookup_geoip, ping_icmp, inspect_geo_files
    from backend.infra.proxy_rotator import SocksProxyRotator as BackendRotator
    from updater.core.network import NetworkManager
    import updater.core.sentinel_core_bridge as updater_bridge

    assert lookup_geoip("127.0.0.1")["local"] is True
    assert asyncio.run(get_geoip_info("192.168.1.1")) == "Локальная сеть"

    monkeypatch.setattr(
        "backend.sentinel_core_bridge.lookup_geoip",
        lambda ip, timeout_ms=3000: {"success": True, "ip": ip, "summary": "Germany - Frankfurt - ISP: TestNet"},
    )
    assert asyncio.run(get_geoip_info("203.0.113.10")) == "Germany - Frankfurt - ISP: TestNet"

    bad_ping = ping_icmp("127.0.0.1; id")
    assert bad_ping["success"] is False
    assert bad_ping["failureKind"] == "cannot_determine_address"

    rot = BackendRotator()
    assert hasattr(rot, "get_working_proxy")
    cli_bin, _, _ = NetworkManager("/tmp/panel", no_proxy=True)._resolve_rotator_paths()
    assert "sentinel-core" in cli_bin
    assert callable(updater_bridge.parse_proxy_uri)
    assert callable(inspect_geo_files)


def test_network_manager_uses_isolated_work_dir_and_cleans_up(tmp_path, monkeypatch):
    """Ensure updater and backend rotators pass isolated --work-dir distinct from bin/."""
    from backend.infra.proxy_rotator import SocksProxyRotator as BackendRotator
    from updater.core.network import NetworkManager

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exe_name = "sentinel-core.exe" if os.name == "nt" else "sentinel-core"
    (bin_dir / exe_name).write_text("stub", encoding="utf-8")
    (bin_dir / ("sing-box.exe" if os.name == "nt" else "sing-box")).write_text("stub", encoding="utf-8")
    lib_name = "libsentinel-core.dll" if os.name == "nt" else ("libsentinel-core.dylib" if sys.platform == "darwin" else "libsentinel-core.so")
    (bin_dir / lib_name).write_text("stub", encoding="utf-8")

    captured_cmds = []

    class FakeProc:
        def __init__(self):
            self.pid = 424242
            self._lines = iter([
                "[rotator] Fetching Tier 1 proxy lists...\n",
                '{"success": true, "proxyUrl": "socks5://127.0.0.1:10818"}\n',
                "",
            ])
            self.stdout = self

        def readline(self):
            return next(self._lines, "")

        def poll(self):
            return None

        def terminate(self):
            return None

        def wait(self, timeout=None):
            return 0

    def fake_popen(cmd, **kwargs):
        captured_cmds.append(cmd)
        return FakeProc()

    monkeypatch.setattr("subprocess.Popen", fake_popen)

    nm = NetworkManager(str(tmp_path), auto_mode=False)
    proxy_url = nm.setup_network()
    assert proxy_url == "socks5://127.0.0.1:10818"
    assert len(captured_cmds) == 1
    cmd = captured_cmds[0]
    assert "--work-dir" in cmd
    work_dir_arg = cmd[cmd.index("--work-dir") + 1]
    assert os.path.isdir(work_dir_arg)
    assert os.path.abspath(work_dir_arg) != os.path.abspath(str(bin_dir))

    nm.cleanup()
    assert not os.path.exists(work_dir_arg)

    seen_backend_kwargs = {}
    monkeypatch.setattr(
        "backend.sentinel_core_bridge.rotator_start",
        lambda bdir, **kw: seen_backend_kwargs.update({"bin_dir": bdir, **kw}) or {"success": True, "running": True, "proxyUrl": "socks5://127.0.0.1:10818"},
    )
    rot = BackendRotator()
    assert asyncio.run(rot.get_working_proxy()) == "socks5://127.0.0.1:10818"
    assert seen_backend_kwargs["work_dir"]
    assert os.path.abspath(seen_backend_kwargs["work_dir"]) != os.path.abspath(seen_backend_kwargs["bin_dir"])
