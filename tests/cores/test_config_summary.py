"""Tests for universal core config summary parser + core-specific mini-parsers."""
from backend.cores.config_summary import (
    summarize_core_config,
    summarize_hysteria_config,
    summarize_singbox_config,
    summarize_xray_config,
)


def test_xray_config_summary_parses_common_and_specific_fields():
    cfg = {
        "log": {"loglevel": "warning", "access": "", "error": "/var/log/xray/error.log"},
        "dns": {"servers": ["https://1.1.1.1/dns-query", {"address": "8.8.8.8", "domains": ["domain:ru"]}], "queryStrategy": "UseIPv4"},
        "api": {"tag": "api", "services": ["HandlerService", "StatsService"]},
        "stats": {},
        "observatory": {"subjectSelector": ["proxy-a", "proxy-b"]},
        "inbounds": [
            {
                "protocol": "vless",
                "port": 443,
                "tag": "inbound-1",
                "settings": {"clients": [{"email": "u1@test", "id": "uuid-1", "flow": "xtls-rprx-vision"}]},
                "streamSettings": {
                    "network": "ws",
                    "wsSettings": {"path": "/ws"},
                    "security": "reality",
                    "realitySettings": {"dest": "yahoo.com:443", "serverNames": ["yahoo.com"], "shortIds": ["aa11"]},
                },
                "sniffing": {"enabled": True, "destOverride": ["http", "tls"]},
            },
            {"protocol": "dokodemo-door", "port": 10085, "listen": "127.0.0.1", "tag": "api"},
            {"protocol": "shadowsocks", "port": 8388, "tag": "ss-legacy", "settings": {"method": "aes-256-gcm", "password": "secret"}},
        ],
        "outbounds": [
            {"protocol": "vless", "tag": "proxy-1", "settings": {"vnext": [{"address": "1.2.3.4", "port": 443, "users": [{"id": "u1"}]}]}, "streamSettings": {"network": "tcp", "security": "reality"}},
            {"protocol": "freedom", "tag": "direct"},
        ],
        "routing": {
            "domainStrategy": "IPIfNonMatch",
            "balancers": [{"tag": "bal-1", "selector": ["proxy"]}],
            "rules": [
                {"type": "field", "port": "53", "network": "udp", "outboundTag": "dns-out"},
                {"type": "field", "domain": ["domain:example.com"], "balancerTag": "bal-1"},
            ],
        },
    }

    summary = summarize_xray_config(cfg)
    assert summary["core"] == "xray"
    controls_by_id = {c["id"]: c for c in summary["logging"]["controls"]}
    assert controls_by_id["xray-loglevel-select"]["value"] == "warning"
    assert controls_by_id["xray-access-select"]["value"] == "console"
    assert controls_by_id["xray-error-select"]["value"] == "/var/log/xray/error.log"

    card_titles = {c["title"]: c for c in summary["system_cards"]}
    assert "DNS & Resolver" in card_titles
    assert "API & Telemetry" in card_titles

    assert summary["inbounds"]["can_add"] is True
    vless_ib = summary["inbounds"]["items"][0]
    assert vless_ib["security"] == "reality"
    assert any(d["label"] == "Path" and d["value"] == "/ws" for d in vless_ib["details"])
    assert any(d["label"] == "Reality Dest" and d["value"] == "yahoo.com:443" for d in vless_ib["details"])
    assert vless_ib["users"][0]["name"] == "u1@test"
    assert summary["inbounds"]["items"][1]["users_note_i18n"] == "config_grpc_api"
    assert summary["inbounds"]["items"][2]["users"][0]["secret"] == "secret"

    rules = summary["routing"]["rules"]
    assert any(c["label"] == "Port" and c["value"] == "53" for c in rules[0]["conditions"])
    assert rules[1]["target"] == "balancer:bal-1"


def test_singbox_config_summary_parses_reality_transport_endpoints_and_actions():
    cfg = {
        "log": {"level": "info", "output": "/var/log/sing-box.log", "timestamp": True},
        "dns": {
            "servers": [{"tag": "dns-remote", "type": "https", "server": "1.1.1.1", "server_port": 443}],
            "strategy": "ipv4_only",
            "final": "dns-remote",
            "rules": [{"domain_suffix": [".ru"], "server": "dns-direct"}],
        },
        "experimental": {"clash_api": {"external_controller": "127.0.0.1:9090"}, "cache_file": {"enabled": True, "path": "cache.db"}},
        "inbounds": [
            {
                "type": "vless",
                "tag": "inbound-1",
                "listen": "::",
                "listen_port": 443,
                "users": [{"name": "alice", "uuid": "u-1", "flow": "xtls-rprx-vision"}],
                "transport": {"type": "grpc", "service_name": "tun"},
                "tls": {
                    "enabled": True,
                    "server_name": "yahoo.com",
                    "reality": {"enabled": True, "short_id": ["12ab"], "handshake": {"server": "yahoo.com", "server_port": 443}},
                },
            },
            {
                "type": "hysteria2",
                "tag": "inbound-2",
                "listen": "::",
                "listen_port": 8443,
                "up_mbps": 100,
                "down_mbps": 200,
                "obfs": {"type": "salamander"},
                "masquerade": {"type": "proxy", "url": "https://example.com"},
            },
        ],
        "outbounds": [
            {"type": "urltest", "tag": "auto-fallback", "outbounds": ["node-1", "node-2"]},
            {"type": "direct", "tag": "direct"},
        ],
        "endpoints": [
            {"type": "wireguard", "tag": "wg-warp", "address": ["172.16.0.2/32"], "peers": [{"address": "162.159.192.1"}]},
        ],
        "route": {
            "final": "direct",
            "default_domain_resolver": "dns-direct",
            "rules": [
                {"action": "sniff", "inbound": "inbound-1"},
                {"action": "hijack-dns", "port": 53},
                {"domain_suffix": [".openai.com"], "rule_set": ["geosite-openai"], "outbound": "auto-fallback"},
            ],
        },
    }

    summary = summarize_singbox_config(cfg)
    assert summary["core"] == "singbox"
    assert summary["logging"]["controls"][0]["value"] == "info"
    assert any(m["label"] == "Output" for m in summary["logging"]["meta"])

    ib0 = summary["inbounds"]["items"][0]
    assert ib0["security"] == "reality"
    assert any(d["label"] == "ServiceName" and d["value"] == "tun" for d in ib0["details"])
    assert any(d["label"] == "Reality Dest" and d["value"] == "yahoo.com:443" for d in ib0["details"])

    ib1 = summary["inbounds"]["items"][1]
    assert any(d["label"] == "Bandwidth" for d in ib1["details"])
    assert any(d["label"] == "Obfs" and d["value"] == "salamander" for d in ib1["details"])

    obs = summary["outbounds"]["items"]
    assert any(o["tag"] == "auto-fallback" and any(d["label"] == "Members" for d in o["details"]) for o in obs)
    wg_ep = next(o for o in obs if o["tag"] == "wg-warp")
    assert wg_ep["json_target"] == "singbox-endpoints"
    assert any(d["label"] == "Peers" and "162.159.192.1" in d["value"] for d in wg_ep["details"])

    rules = summary["routing"]["rules"]
    assert rules[0]["target"] == "action:sniff"
    assert rules[1]["target"] == "action:hijack-dns"
    assert rules[2]["target"] == "auto-fallback"


def test_hysteria_config_summary_parses_string_masquerade_sni_and_acl():
    cfg = {
        "listen": ":8443",
        "log": {"level": "warn"},
        "tls": {"cert": "/app/cert.pem", "key": "/app/key.pem", "sni": "hy2.example.com"},
        "obfs": {"type": "salamander", "salamander": {"password": "obfs-secret"}},
        "masquerade": {"type": "string", "string": {"statusCode": 404, "content": "Not Found"}},
        "bandwidth": {"up": "100 mbps", "down": "200 mbps"},
        "trafficStats": {"listen": "127.0.0.1:10101"},
        "quic": {"initStreamReceiveWindow": 8388608},
        "auth": {"type": "http", "http": {"url": "http://127.0.0.1:2053/api/hysteria/auth"}},
        "resolver": {"type": "https", "https": {"addr": "8.8.8.8:443", "sni": "dns.google", "timeout": "4s"}},
        "outbounds": [{"name": "xray-routing", "type": "socks5", "socks5": {"addr": "127.0.0.1:20001"}}],
        "acl": {"inline": ["reject(geoip:cn)"]},
    }
    clients = [{"email": "hy@test", "client_uuid_or_pwd": "pass123"}]

    summary = summarize_core_config("hysteria2", cfg, clients=clients)
    assert summary["core"] == "hysteria"
    assert summary["inbounds"]["visible"] is False
    assert summary["auth_users"]["visible"] is True
    assert summary["auth_users"]["items"][0] == {"name": "hy@test", "secret": "pass123", "extra": "—"}

    cards = {c["title"]: c for c in summary["system_cards"]}
    assert any(r["label"] == "SNI" and r["value"] == "hy2.example.com" for r in cards["TLS Certificates"]["rows"])
    assert any(r["label"] == "Status Code" and r["value"] == "404" for r in cards["Masquerade (Decoy)"]["rows"])
    assert any(r["label"] == "Webhook URL" for r in cards["Auth Mode"]["rows"])
    assert "DNS & Resolver" in cards

    assert summary["routing"]["json_target"] == "hysteria-routing"
    assert summary["routing"]["rules"][0]["conditions"][0]["value"] == "reject(geoip:cn)"


def test_core_config_api_routes_include_summary(client, monkeypatch):
    import backend.routes.xray
    import backend.routes.singbox
    import backend.routes.hysteria

    monkeypatch.setattr(backend.routes.xray, "check_auth", lambda r: True)
    monkeypatch.setattr(backend.routes.singbox, "check_auth", lambda r: True)
    monkeypatch.setattr(backend.routes.hysteria, "check_auth", lambda r: True)

    res_xray = client.get("/api/xray/config")
    assert res_xray.status_code == 200
    assert res_xray.json()["summary"]["core"] == "xray"

    res_sb = client.get("/api/singbox/config")
    assert res_sb.status_code == 200
    assert res_sb.json()["summary"]["core"] == "singbox"

    res_hy = client.get("/api/hysteria/config")
    assert res_hy.status_code == 200
    for item in res_hy.json().get("configs", []):
        assert item["summary"]["core"] == "hysteria"
