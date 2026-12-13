"""Standalone tests for proxy link generation via Go sentinel-core — no database needed."""
import json
import base64

from backend.links.generator import get_client_links


def _build_single_link(
    protocol: str,
    *,
    client: dict,
    host: str,
    port: int,
    display_name: str = "test-user",
    settings: dict | None = None,
    stream_settings: dict | None = None,
) -> str:
    remark, _, email = display_name.partition("-")
    if not email:
        email = client.get("email") or "user"
    inbound = {
        "protocol": protocol,
        "port": port,
        "remark": remark or display_name,
        "settings": json.dumps(settings or {}),
        "stream_settings": json.dumps(stream_settings or {}),
    }
    client_payload = {**client, "email": email}
    links = get_client_links(inbound, client_payload, host)
    assert links, f"Empty links returned for {protocol}"
    return links[0]


# ─── VLESS ────────────────────────────────────────────────────────────────────

def test_vless_reality_link():
    link = _build_single_link(
        "vless",
        client={"client_uuid_or_pwd": "uuid-1"},
        host="1.2.3.4",
        port=443,
        display_name="test-u1",
        settings={"clients": [{"email": "u1", "flow": "xtls-rprx-vision"}]},
        stream_settings={
            "network": "tcp",
            "security": "reality",
            "realitySettings": {
                "publicKey": "pk123", "serverNames": ["google.com"],
                "shortIds": ["ab12"], "fingerprint": "chrome", "spiderX": "/"
            }
        },
    )
    assert "vless://uuid-1@1.2.3.4:443" in link
    assert "security=reality" in link
    assert "pbk=pk123" in link
    assert "sni=google.com" in link
    assert "sid=ab12" in link
    assert "flow=xtls-rprx-vision" in link
    assert "fp=chrome" in link


def test_vless_tls_ws_link():
    link = _build_single_link(
        "vless",
        client={"client_uuid_or_pwd": "uuid-tls"},
        host="example.com",
        port=443,
        display_name="test-tls",
        stream_settings={
            "network": "ws",
            "security": "tls",
            "tlsSettings": {"serverName": "example.com", "alpn": ["h2", "http/1.1"], "fingerprint": "firefox"}
        },
    )
    assert "fp=firefox" in link
    assert "alpn=" in link
    assert "sni=example.com" in link
    assert "type=ws" in link


def test_vless_httpupgrade_link():
    link = _build_single_link(
        "vless",
        client={"client_uuid_or_pwd": "uuid-hu"},
        host="hu.com",
        port=443,
        display_name="test-hu",
        stream_settings={
            "network": "httpupgrade",
            "security": "none",
            "httpupgradeSettings": {"path": "/upgrade", "host": "hu.com"}
        },
    )
    assert "type=httpupgrade" in link
    assert "path=%2Fupgrade" in link
    assert "host=hu.com" in link


def test_vless_xhttp_link():
    link = _build_single_link(
        "vless",
        client={"client_uuid_or_pwd": "uuid-xh"},
        host="xh.com",
        port=443,
        display_name="test-xh",
        stream_settings={
            "network": "xhttp",
            "security": "none",
            "xhttpSettings": {"path": "/xhttp", "host": "xh.com", "mode": "packet-up"}
        },
    )
    assert "type=xhttp" in link
    assert "path=%2Fxhttp" in link
    assert "mode=packet-up" in link


# ─── VMess ────────────────────────────────────────────────────────────────────

def test_vmess_tls_link():
    link = _build_single_link(
        "vmess",
        client={"client_uuid_or_pwd": "vmess-uuid"},
        host="vmess.com",
        port=443,
        display_name="test-vmess",
        settings={"clients": [{"email": "vmess", "alterId": 0, "security": "auto"}]},
        stream_settings={
            "network": "ws",
            "security": "tls",
            "tlsSettings": {"serverName": "vmess.com", "alpn": ["h2", "http/1.1"], "fingerprint": "safari"}
        },
    )
    b64 = link.split("vmess://")[1]
    decoded = json.loads(base64.b64decode(b64).decode())
    assert decoded.get("alpn") == "h2,http/1.1", f"got alpn: {decoded.get('alpn')}"
    assert decoded.get("fp") == "safari", f"got fp: {decoded.get('fp')}"
    assert decoded.get("sni") == "vmess.com"


def test_vmess_httpupgrade_link():
    link = _build_single_link(
        "vmess",
        client={"client_uuid_or_pwd": "vmess-hu"},
        host="hu.com",
        port=443,
        display_name="vmess-hu",
        stream_settings={
            "network": "httpupgrade",
            "security": "none",
            "httpupgradeSettings": {"path": "/vmess-up", "host": "hu.com"}
        },
    )
    b64 = link.split("vmess://")[1]
    decoded = json.loads(base64.b64decode(b64).decode())
    assert decoded["net"] == "httpupgrade"
    assert decoded["path"] == "/vmess-up"


# ─── Trojan ───────────────────────────────────────────────────────────────────

def test_trojan_tcp_tls_link():
    link = _build_single_link(
        "trojan",
        client={"client_uuid_or_pwd": "trojan-pw"},
        host="trojan.com",
        port=443,
        display_name="test-trojan",
        stream_settings={
            "network": "tcp",
            "security": "tls",
            "tlsSettings": {"serverName": "trojan.com", "alpn": ["h2"], "fingerprint": "edge"},
            "tcpSettings": {"header": {"type": "none"}}
        },
    )
    assert "security=tls" in link
    assert "fp=edge" in link
    assert "alpn=" in link


def test_trojan_httpupgrade_link():
    link = _build_single_link(
        "trojan",
        client={"client_uuid_or_pwd": "trojan-pw"},
        host="tru.com",
        port=443,
        display_name="trojan-hu",
        stream_settings={
            "network": "httpupgrade",
            "security": "tls",
            "httpupgradeSettings": {"path": "/trojan-up"}
        },
    )
    assert "type=httpupgrade" in link
    assert "path=%2Ftrojan-up" in link


# ─── Hysteria2 ────────────────────────────────────────────────────────────────

def test_hysteria2_password_url_encoding():
    link = _build_single_link(
        "hysteria2",
        client={"client_uuid_or_pwd": "p@ss:word/test#123", "email": "user1"},
        host="1.2.3.4",
        port=443,
        display_name="hyst-user1",
        stream_settings={"hysteria": {}},
    )
    assert "p%40ss%3Aword%2Ftest%23123" in link, f"password not URL-encoded in: {link}"
    assert "p@ss:word" not in link, "raw special chars leaked into link"


def test_hysteria2_custom_sni():
    link = _build_single_link(
        "hysteria2",
        client={"client_uuid_or_pwd": "pass123", "email": "user1"},
        host="1.2.3.4",
        port=443,
        display_name="hyst-user1",
        stream_settings={"hysteria": {"sni": "custom.example.com"}},
    )
    assert "sni=custom.example.com" in link


def test_hysteria2_no_sni_for_ip_host():
    """When host is a raw IP, SNI should not be set to the IP address."""
    link = _build_single_link(
        "hysteria2",
        client={"client_uuid_or_pwd": "pass", "email": "user1"},
        host="1.2.3.4",
        port=443,
        display_name="hyst-user1",
        stream_settings={"hysteria": {}},
    )
    assert "sni=" not in link, f"unexpected sni in IP-only link: {link}"


# ─── Shadowsocks ──────────────────────────────────────────────────────────────

def test_shadowsocks_link():
    link = _build_single_link(
        "shadowsocks",
        client={"client_uuid_or_pwd": "ss-pass"},
        host="1.2.3.4",
        port=8388,
        display_name="ss-test",
        settings={"method": "2022-blake3-aes-256-gcm"},
    )
    assert link.startswith("ss://")
    assert "1.2.3.4:8388" in link
