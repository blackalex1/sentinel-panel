from backend.sentinel_core_bridge import (
    cert_matches_domain_via_core,
    compare_versions,
    decrypt_payload,
    encrypt_payload,
    ensure_self_signed_cert,
    get_geo_files_status,
    get_unified_traffic_deltas,
    is_prerelease_tag,
    plan_panel_reconcile,
    reset_unified_traffic_stats,
    rotator_status,
    validate_routing_rule_via_core,
)
from backend.ssl.utils import cert_matches_domain, generate_custom_self_signed_cert


def test_live_go_ffi_new_contracts(tmp_path):
    """Verifies newly added C-FFI symbols load and execute cleanly against compiled libsentinel-core."""
    # 1. SemVer helpers
    cmp_res = compare_versions("v0.0.31", "v0.0.31-beta")
    assert cmp_res.get("is_newer") is True
    assert is_prerelease_tag("v0.0.31-beta") is True
    assert is_prerelease_tag("v0.0.31") is False

    # 2. AEAD v2 roundtrip
    enc = encrypt_payload('{"ok":true}', "secret-pass")
    assert enc.startswith("enc:v2:aes-gcm:")
    assert decrypt_payload(enc, "secret-pass") == '{"ok":true}'

    # 3. Cert generation + domain/wildcard matching
    cert_path = tmp_path / "panel.pem"
    key_path = tmp_path / "panel.key"
    assert ensure_self_signed_cert({
        "certPath": str(cert_path),
        "keyPath": str(key_path),
        "serverDomain": "panel.example.test",
        "snis": ["panel.example.test", "*.sub.test"],
        "expectedSnis": ["panel.example.test"],
        "validDays": 30,
        "force": True,
    }).get("valid") is True
    assert cert_matches_domain_via_core(str(cert_path), "panel.example.test") is True
    assert cert_matches_domain(cert_path, "panel.example.test") is True
    assert cert_matches_domain(cert_path, "other.example.com") is False
    assert generate_custom_self_signed_cert(tmp_path / "c2.pem", tmp_path / "c2.key", "custom.local") is True

    # 4. Routing rule validation
    bad_rule = validate_routing_rule_via_core({
        "outbound_tag": "warp-out",
        "inbound_tags": ["inbound-5-socks"],
        "users": ["alice@example"],
        "lang": "en",
    })
    assert bad_rule.get("valid") is False

    good_rule = validate_routing_rule_via_core({
        "outbound_tag": "direct",
        "domains": ["EXAMPLE.COM", "example.com"],
        "ips": ["1.1.1.1/32", "1.1.1.1/32"],
    })
    assert good_rule.get("valid") is True
    assert len(good_rule.get("normalized_domains", [])) == 1

    # 5. Rotator idle status, geo status, reconcile plan, and traffic deltas
    assert rotator_status().get("success") is True
    assert "geoip.dat" in get_geo_files_status(str(tmp_path))
    plan = plan_panel_reconcile()
    assert plan.get("success") is True and "active_cores" in plan
    reset_unified_traffic_stats()
    deltas = get_unified_traffic_deltas()
    assert deltas.get("success") is True and isinstance(deltas.get("deltas"), list)
