"""
Strict Integrity Tests for Sentinel Capabilities Schema and Tab Generation
Ensures that Hysteria 2, Shadowsocks, TUIC, VLESS, etc. have 100% correct engines,
security options, transports, and tab definitions without cross-contamination.
"""
import pytest
from backend.sentinel_core_bridge import get_capabilities_schema

def test_schema_integrity_protocols_and_engines():
    schema = get_capabilities_schema(lang="ru")
    assert schema is not None, "Schema should not be None"
    
    protocols = schema.get("protocols", {})
    engines = schema.get("engines", [])
    
    engine_ids = [e.get("id") for e in engines]
    assert "xray-core" in engine_ids
    assert "sing-box" in engine_ids
    assert "hysteria2" in engine_ids

    # 1. Hysteria 2 Verification
    hy2 = protocols.get("hysteria2")
    assert hy2 is not None, "hysteria2 protocol must exist in schema"
    assert "xray-core" not in hy2.get("supportedEngines", []), "Hysteria 2 must NOT support xray-core"
    assert "hysteria2" in hy2.get("supportedEngines", []), "Hysteria 2 must support native hysteria2 engine"
    assert "sing-box" in hy2.get("supportedEngines", []), "Hysteria 2 must support sing-box engine"
    assert hy2.get("supportedTransports") == ["quic"], "Hysteria 2 must only use quic transport"
    assert "reality" not in hy2.get("supportedSecurity", []), "Hysteria 2 must NOT have reality security mode"
    assert "none" not in hy2.get("supportedSecurity", []), "Hysteria 2 must NOT have none security mode"
    assert "protocol" not in hy2.get("tabs", []), "Hysteria 2 must NOT have protocol tab"
    assert "security" not in hy2.get("tabs", []), "Hysteria 2 must NOT have security tab"
    
    # 2. VLESS Verification
    vless = protocols.get("vless")
    assert vless is not None, "vless protocol must exist in schema"
    assert "xray-core" in vless.get("supportedEngines", [])
    assert "reality" in vless.get("supportedSecurity", [])
    assert "tls" in vless.get("supportedSecurity", [])
    assert "protocol" in vless.get("tabs", [])
    assert "security" in vless.get("tabs", [])
    
    # 3. Shadowsocks Verification
    ss = protocols.get("shadowsocks")
    assert ss is not None, "shadowsocks protocol must exist in schema"
    assert "reality" not in ss.get("supportedSecurity", [])
    assert "tls" not in ss.get("supportedSecurity", [])
    assert "stream" not in ss.get("tabs", [])
    assert "security" not in ss.get("tabs", [])
    
    # 4. TUIC Verification
    tuic = protocols.get("tuic")
    assert tuic is not None, "tuic protocol must exist in schema"
    assert tuic.get("supportedEngines") == ["sing-box"], "TUIC must only support sing-box"
    assert "reality" not in tuic.get("supportedSecurity", [])
    assert "protocol" not in tuic.get("tabs", [])
    assert "security" not in tuic.get("tabs", [])

def test_schema_tab_definitions_fields_validity():
    schema = get_capabilities_schema(lang="ru")
    protocols = schema.get("protocols", {})
    
    hy2 = protocols.get("hysteria2", {})
    tab_defs = hy2.get("tabDefinitions", [])
    assert len(tab_defs) >= 3, "Hysteria 2 must have at least 3 tab definitions (basic, stream, sniffing/advanced)"
    
    # Verify no reality or decryption fields in hysteria2 tab definitions
    for tab in tab_defs:
        assert tab.get("id") not in ["protocol", "security"], f"Invalid tab {tab.get('id')} in Hysteria 2"
        for grp in tab.get("groups", []):
            for field in grp.get("fields", []):
                target = field.get("targetField", "")
                assert "realitySettings" not in target, f"Field {target} should not be in Hysteria 2"
                assert "decryption" not in target, f"Field {target} should not be in Hysteria 2"

def test_schema_engine_specific_outbound_options():
    schema = get_capabilities_schema(lang="ru")
    outbounds = schema.get("outboundProtocols", {})
    vless_ob = outbounds.get("vless", {})
    eng_transports = vless_ob.get("engineTransports", {})
    assert "xhttp" in eng_transports.get("xray-core", [])
    assert "xhttp" not in eng_transports.get("sing-box", [])
    assert "h2" not in eng_transports.get("xray-core", [])
    assert "h2" in eng_transports.get("sing-box", [])
    fps = vless_ob.get("engineFingerprints", {}).get("xray-core", [])
    assert "chrome" in fps and "opera" not in fps
    assert "tuic" in outbounds and outbounds["tuic"].get("supportedEngines") == ["sing-box"]
    assert "shadowtls" in outbounds and outbounds["shadowtls"].get("supportedEngines") == ["sing-box"]

    # Strict engine isolation checks on inbound + outbound tabDefinitions
    vless_in = schema.get("protocols", {}).get("vless", {})
    for tab in vless_in.get("tabDefinitions", []):
        for grp in tab.get("groups", []):
            for field in grp.get("fields", []):
                if field.get("targetField") == "streamSettings.realitySettings.spiderX":
                    assert field.get("supportedEngines") == ["xray-core"]

    hy2_in = schema.get("protocols", {}).get("hysteria2", {})
    sniff_tabs = [t for t in hy2_in.get("tabDefinitions", []) if t.get("id") == "sniffing"]
    assert len(sniff_tabs) == 1 and sniff_tabs[0].get("supportedEngines") == ["hysteria2", "sing-box"]
    sniff_groups = {g.get("id"): g for g in sniff_tabs[0].get("groups", [])}
    assert sniff_groups["sniffing_group"].get("supportedEngines") == ["sing-box"]
    assert sniff_groups["hysteria_native_routing_group"].get("supportedEngines") == ["hysteria2"]

    hy2_ob = outbounds.get("hysteria2", {})
    hy2_fields = {
        f.get("targetField"): f
        for tab in hy2_ob.get("tabDefinitions", [])
        for grp in tab.get("groups", [])
        for f in grp.get("fields", [])
        if f.get("targetField")
    }
    assert hy2_fields["upMbps"].get("supportedEngines") == ["hysteria2", "sing-box"]
    assert hy2_fields["downMbps"].get("supportedEngines") == ["hysteria2", "sing-box"]
    assert hy2_fields["pinnedPeerCertSha256"].get("supportedEngines") == ["xray-core", "hysteria2"]


def test_singbox_1147_protocols_and_fields_schema():
    """Verify full Sing-box 1.14.7 protocols and schema fields are exported via FFI."""
    schema = get_capabilities_schema("ru")
    in_protos = schema["protocols"]
    out_protos = schema["outboundProtocols"]

    for expected_in in (
        "vless", "vmess", "trojan", "shadowsocks", "wireguard",
        "tuic", "shadowtls", "anytls", "mixed", "naive",
        "direct", "redirect", "tproxy", "hysteria1", "hysteria2", "tun",
    ):
        assert expected_in in in_protos, f"Missing inbound protocol {expected_in}"

    for expected_out in (
        "vless", "vmess", "trojan", "shadowsocks", "wireguard",
        "tuic", "shadowtls", "anytls", "naive", "hysteria1", "hysteria2",
    ):
        assert expected_out in out_protos, f"Missing outbound protocol {expected_out}"

    def _collect_targets(cap):
        found = set()
        for tab in cap.get("tabDefinitions") or []:
            for grp in tab.get("groups") or []:
                for fld in grp.get("fields") or []:
                    if fld.get("targetField"):
                        found.add(fld["targetField"])
        return found

    vless_in_targets = _collect_targets(in_protos["vless"])
    assert "settings.detour" in vless_in_targets
    assert "settings.multiplex.enabled" in vless_in_targets
    assert "settings.multiplex.brutal.enabled" in vless_in_targets
    assert "streamSettings.tlsSettings.acme.domains" in vless_in_targets
    assert "streamSettings.tlsSettings.clientAuthentication" in vless_in_targets

    trojan_in_targets = _collect_targets(in_protos["trojan"])
    assert "settings.fallback" in trojan_in_targets
    assert "settings.fallback_for_alpn" in trojan_in_targets

    vless_out_targets = _collect_targets(out_protos["vless"])
    for key in (
        "detour", "multiplexProtocol", "muxBrutal", "disableSni",
        "tlsFragment", "tlsRecordFragment", "certificatePublicKeySha256",
        "echQueryServerName",
    ):
        assert key in vless_out_targets, f"Missing outbound field {key} in VLESS"

    vmess_out_targets = _collect_targets(out_protos["vmess"])
    assert "globalPadding" in vmess_out_targets
    assert "authenticatedLength" in vmess_out_targets

    wg_out_targets = _collect_targets(out_protos["wireguard"])
    assert "workers" in wg_out_targets
    assert "system" in wg_out_targets

    hy2_out_targets = _collect_targets(out_protos["hysteria2"])
    for key in (
        "hopIntervalMax", "bbrProfile", "brutalDebug",
        "disableChromeParrot", "quicMaxIdleTimeout", "quicKeepAlivePeriod",
    ):
        assert key in hy2_out_targets, f"Missing Hysteria2 field {key}"
