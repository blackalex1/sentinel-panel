import json
import socket
import pytest

from backend.database import delete_inbound, delete_outbound
from backend.cores.xray import generate_xray_config_json
from backend.links.generator import get_client_links, get_client_mihomo_proxy


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_xray_v26_keygen_routes(client):
    headers = {"Authorization": "Bearer test_bearer_token"}

    r_wg = client.get("/api/xray/wg-keypair", headers=headers)
    assert r_wg.status_code == 200
    wg = r_wg.json()
    assert wg["success"] is True
    assert wg.get("privateKey") and wg.get("publicKey")

    r_ml = client.get("/api/xray/mldsa65-keypair", headers=headers)
    assert r_ml.status_code == 200
    ml = r_ml.json()
    assert ml["success"] is True
    assert ml.get("seed") and ml.get("verify")

    # ECH without serverName must reject instead of substituting a hardcoded SNI
    r_ech_err = client.get("/api/xray/ech-keypair", headers=headers)
    assert r_ech_err.status_code == 200
    ech_err = r_ech_err.json()
    assert ech_err["success"] is False

    r_ech_ok = client.get("/api/xray/ech-keypair?serverName=ech.example.test", headers=headers)
    assert r_ech_ok.status_code == 200
    ech_ok = r_ech_ok.json()
    assert ech_ok["success"] is True
    assert ech_ok.get("echConfigList") and ech_ok.get("echServerKeys")


def test_xray_v26_inbound_validation_and_new_protocols(client, monkeypatch):
    monkeypatch.setattr("backend.routes.inbounds.crud.restart_services_background", lambda *a, **k: None)
    headers = {"Authorization": "Bearer test_bearer_token"}

    # 1. TLS without SNI or certs -> explicit failure
    p1 = _get_free_port()
    res_tls_no_sni = client.post("/api/inbounds/create", headers=headers, json={
        "remark": "TLS Missing SNI",
        "port": p1,
        "protocol": "vless",
        "core": "xray",
        "settings": {},
        "streamSettings": {"network": "tcp", "security": "tls", "tlsSettings": {}},
    })
    assert res_tls_no_sni.json()["success"] is False
    assert "SNI" in res_tls_no_sni.json()["msg"]

    # 2. REALITY with incompatible WS transport -> explicit failure
    res_bad_net = client.post("/api/inbounds/create", headers=headers, json={
        "remark": "Reality WS Bad",
        "port": _get_free_port(),
        "protocol": "vless",
        "core": "xray",
        "settings": {},
        "streamSettings": {
            "network": "ws",
            "security": "reality",
            "realitySettings": {"dest": "yahoo.com:443", "serverNames": ["yahoo.com"]},
        },
    })
    assert res_bad_net.json()["success"] is False

    # 3. VLESS decryption + fallbacks -> explicit failure
    res_dec_fb = client.post("/api/inbounds/create", headers=headers, json={
        "remark": "VLESS Dec Fallback Conflict",
        "port": _get_free_port(),
        "protocol": "vless",
        "core": "xray",
        "settings": {
            "decryption": "mlkem768x25519plus.native.0rtt.testkey",
            "encryption": "mlkem768x25519plus.native.0rtt.testenc",
            "fallbacks": [{"dest": "127.0.0.1:8080"}],
        },
        "streamSettings": {"network": "tcp", "security": "none"},
    })
    assert res_dec_fb.json()["success"] is False

    # 4. Valid WireGuard, Dokodemo-Door, TUN (port 0), Native Hysteria, MASQUE
    wg_keys = client.get("/api/xray/wg-keypair", headers=headers).json()
    created_ids = []
    try:
        cases = [
            {
                "remark": "WG Inbound",
                "port": _get_free_port(),
                "protocol": "wireguard",
                "core": "xray",
                "settings": {
                    "secretKey": wg_keys["privateKey"],
                    "publicKey": wg_keys["publicKey"],
                    "mtu": 1420,
                    "peers": [{"publicKey": wg_keys["publicKey"], "allowedIPs": ["10.9.0.2/32"]}],
                },
                "streamSettings": {},
            },
            {
                "remark": "Doko Inbound",
                "port": _get_free_port(),
                "protocol": "dokodemo-door",
                "core": "xray",
                "settings": {"address": "127.0.0.1", "port": 8080, "network": "tcp,udp"},
                "streamSettings": {},
            },
            {
                "remark": "TUN Inbound",
                "port": 0,
                "protocol": "tun",
                "core": "xray",
                "settings": {"name": "tun-test0", "MTU": 1500, "autoSystemRoutingTable": True},
                "streamSettings": {},
            },
            {
                "remark": "Native Hysteria Inbound",
                "port": _get_free_port(),
                "protocol": "hysteria",
                "core": "xray",
                "settings": {"version": 2},
                "streamSettings": {
                    "network": "hysteria",
                    "security": "tls",
                    "tlsSettings": {"serverName": "hy.example.test"},
                    "finalmask": {"quicParams": {"brutalUp": "50mbps", "brutalDown": "100mbps"}},
                },
            },
            {
                "remark": "MASQUE Inbound",
                "port": _get_free_port(),
                "protocol": "masque",
                "core": "xray",
                "settings": {"address": ["10.30.0.1/24"]},
                "streamSettings": {
                    "network": "masque",
                    "security": "tls",
                    "tlsSettings": {"serverName": "masque.example.test"},
                },
            },
        ]
        for body in cases:
            r = client.post("/api/inbounds/create", headers=headers, json=body)
            j = r.json()
            assert j["success"] is True, f"Failed creating {body['protocol']}: {j}"
            created_ids.append(j["id"])

        cfg = generate_xray_config_json()
        protos = {ib.get("protocol") for ib in cfg.get("inbounds", [])}
        assert {"wireguard", "dokodemo-door", "tun", "hysteria", "masque"}.issubset(protos)
    finally:
        for ib_id in created_ids:
            delete_inbound(ib_id)


def test_xray_v26_outbound_validation_and_backup_list(client, monkeypatch):
    monkeypatch.setattr("backend.cores.singbox.restart_singbox", lambda *a, **k: True)
    monkeypatch.setattr("backend.cores.xray.restart_xray", lambda *a, **k: True)
    monkeypatch.setattr("backend.cores.hysteria.restart_hysteria", lambda *a, **k: True)
    headers = {"Authorization": "Bearer test_bearer_token"}

    # 1. loopback without inboundTag -> reject
    r_loop = client.post("/api/routing/outbounds/create", headers=headers, json={
        "remark": "Bad Loopback",
        "protocol": "loopback",
        "tag": "bad-loop",
        "settings": {},
        "streamSettings": {},
    })
    assert r_loop.json()["success"] is False

    # 2. TLS outbound without SNI -> reject (no fallback SNI)
    r_sni = client.post("/api/routing/outbounds/create", headers=headers, json={
        "remark": "TLS Missing SNI",
        "protocol": "vless",
        "tag": "bad-vless-tls",
        "settings": {"vnext": [{"address": "1.2.3.4", "port": 443, "users": [{"id": "11111111-1111-1111-1111-111111111111"}]}]},
        "streamSettings": {"network": "tcp", "security": "tls", "tlsSettings": {}},
    })
    assert r_sni.json()["success"] is False
    assert "SNI" in r_sni.json()["msg"]

    # 3. Valid loopback + primary with backup_outbounds list
    created_obs = []
    try:
        r1 = client.post("/api/routing/outbounds/create", headers=headers, json={
            "remark": "Loopback Good",
            "protocol": "loopback",
            "tag": "loop-good",
            "settings": {"inboundTag": "socks-in"},
            "streamSettings": {},
        })
        assert r1.json()["success"] is True, r1.json()
        created_obs.append(r1.json()["id"])

        r2 = client.post("/api/routing/outbounds/create", headers=headers, json={
            "remark": "Ordered Failover",
            "protocol": "vless",
            "tag": "primary-ordered",
            "settings": {
                "vnext": [{"address": "example.org", "port": 443, "users": [{"id": "11111111-1111-1111-1111-111111111111"}]}],
                "backup_outbounds": ["direct", "loop-good"],
                "fallback_strategy": "priority",
                "health_check_interval": 30,
                "health_check_url": "https://cp.cloudflare.com/generate_204",
            },
            "streamSettings": {"network": "tcp", "security": "tls", "tlsSettings": {"serverName": "example.org"}},
        })
        assert r2.json()["success"] is True, r2.json()
        created_obs.append(r2.json()["id"])
    finally:
        for oid in created_obs:
            delete_outbound(oid)


def test_wireguard_and_native_hysteria_links_and_schema(client):
    headers = {"Authorization": "Bearer test_bearer_token"}
    r_schema = client.get("/api/v1/schema/capabilities", headers=headers)
    assert r_schema.status_code == 200
    schema = r_schema.json()["obj"]

    for proto in ("vless", "vmess", "trojan", "shadowsocks", "wireguard", "socks", "http", "dokodemo-door", "tun", "masque", "hysteria"):
        assert proto in schema["protocols"], f"Missing inbound protocol {proto} in live schema"

    for proto in ("vless", "vmess", "trojan", "shadowsocks", "wireguard", "socks", "http", "freedom", "blackhole", "dns", "loopback", "masque"):
        assert proto in schema["outboundProtocols"], f"Missing outbound protocol {proto} in live schema"

    wg_uri = get_client_links(
        {
            "protocol": "wireguard",
            "port": 51820,
            "remark": "WG",
            "settings": json.dumps({"publicKey": "srv_pub_123", "mtu": 1420, "peers": [{"email": "wg1", "preSharedKey": "psk_123", "allowedIPs": ["10.0.0.2/32"]}]}),
            "stream_settings": "{}",
        },
        {"email": "wg1", "client_uuid_or_pwd": "priv_key_123", "allowed_ips": "10.0.0.2/32"},
        "203.0.113.10",
    )[0]
    assert wg_uri and wg_uri.startswith("wireguard://")
    assert "publickey=srv_pub_123" in wg_uri

    wg_mihomo = get_client_mihomo_proxy(
        {
            "protocol": "wireguard",
            "port": 51820,
            "remark": "WG",
            "settings": json.dumps({"publicKey": "srv_pub_123", "mtu": 1420}),
            "stream_settings": "{}",
        },
        {"email": "wg1", "client_uuid_or_pwd": "priv_key_123", "allowed_ips": "10.0.0.2/32"},
        "203.0.113.10",
    )
    assert wg_mihomo["type"] == "wireguard"
    assert wg_mihomo["public-key"] == "srv_pub_123"

    hy_uri = get_client_links(
        {
            "protocol": "hysteria",
            "port": 9443,
            "remark": "HY",
            "settings": "{}",
            "stream_settings": json.dumps({
                "network": "hysteria",
                "security": "tls",
                "tlsSettings": {"serverName": "hy.example.test", "alpn": ["h3"]},
                "finalmask": {"quicParams": {"brutalUp": "50mbps", "brutalDown": "100mbps"}},
            }),
        },
        {"email": "hy1", "client_uuid_or_pwd": "hy_secret"},
        "203.0.113.10",
    )[0]
    assert hy_uri and hy_uri.startswith("hysteria2://hy_secret@")
    assert "sni=hy.example.test" in hy_uri


def test_inbound_and_outbound_validate_endpoints_contract(client):
    """Verifies Panel HTTP validation routes delegate cleanly (including port=0 for TUN)."""
    headers = {"Authorization": "Bearer test_bearer_token"}

    vlessenc = client.get("/api/xray/vlessenc", headers=headers).json()
    assert vlessenc.get("success") is True and "mlkem768" in vlessenc

    tun_ok = client.post(
        "/api/inbounds/validate",
        headers=headers,
        json={
            "remark": "TUN Validate",
            "port": 0,
            "protocol": "tun",
            "core": "xray-core",
            "settings": {"name": "xr-tun0", "MTU": 1500, "autoOutboundsInterface": "auto", "autoSystemRoutingTable": ["auto"]},
            "streamSettings": {},
        },
    ).json()
    assert tun_ok["valid"] is True, tun_ok

    bad_port = client.post(
        "/api/inbounds/validate",
        headers=headers,
        json={"remark": "Bad Port", "port": "", "protocol": "vless", "core": "xray-core", "settings": {}, "streamSettings": {}},
    ).json()
    assert bad_port["valid"] is False

    ob_ok = client.post(
        "/api/routing/outbounds/validate",
        headers=headers,
        json={
            "remark": "Loopback Validate",
            "tag": "loop-val",
            "protocol": "loopback",
            "engine": "xray-core",
            "settings": {"inboundTag": "socks-in"},
            "streamSettings": {},
        },
    ).json()
    assert ob_ok["valid"] is True, ob_ok
