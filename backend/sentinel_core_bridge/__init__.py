"""
Sentinel-Core Bridge Package for Sentinel-Panel.
Provides high-performance C-FFI and CLI interfaces to the Go sentinel-core engine.

Submodules:
- ffi: Dynamic library loading, C-FFI invocations, memory management, and CLI runner.
- config_builder: Multi-protocol server/client config compilation and DNS preset resolution.
- outbound_adapter: Panel outbound AST normalization, compilation, and bridge extraction.
- validation: Inbound/outbound semantic validation, port picking, and config summary.
- lifecycle: Core process supervision (start, stop, restart, validate, status, version).
- crypto: Keypairs generation (X25519, VLESS-ENC) and authenticated payload AEAD encryption.
- traffic_sessions: Unified traffic telemetry, active online sessions, disconnections.
- logs: File log retrieval and memory ring-buffer log streaming/clearing.
- routing: Presets, schema capabilities, proxy URI links, subscriptions, rules, client share.
- diagnostics: Proxy latency probing, TLS cert pins, GeoIP, ICMP ping, transit testing.
"""

from backend.sentinel_core_bridge.ffi import (
    _find_sentinel_core_lib_path,
    _init_sentinel_lib,
    get_sentinel_lib,
    set_sentinel_lib,
    get_loaded_core_version,
)

from backend.sentinel_core_bridge.crypto import (
    generate_x25519_keypair,
    generate_wg_keypair,
    generate_vlessenc_keypair,
    generate_shadowsocks_key,
    generate_mldsa65_keypair,
    generate_ech_keypair,
    ensure_self_signed_cert,
    inspect_cert_status,
    encrypt_payload,
    decrypt_payload,
    register_warp_via_core,
    cert_matches_domain_via_core,
)

from backend.sentinel_core_bridge.artifacts import (
    list_releases,
    get_latest_release_info,
    check_release_update,
    download_core_artifact,
    get_download_progress,
    invalidate_release_cache,
    download_geo_files,
    get_geo_files_status,
    compare_versions,
    is_prerelease_tag,
)

from backend.sentinel_core_bridge.rotator import (
    rotator_start,
    rotator_start_node,
    rotator_stop,
    rotator_status,
    rotator_refresh_cache,
    rotator_probe_proxy,
)

from backend.sentinel_core_bridge.lifecycle import (
    start_core,
    stop_core,
    restart_core,
    validate_core_config,
    get_cores_status,
    get_core_version,
    configure_supervisor,
    configure_singbox_failover,
    ensure_singbox_failover,
    step_singbox_failover,
)

from backend.sentinel_core_bridge.traffic_sessions import (
    get_unified_traffic,
    get_active_sessions,
    get_online_emails_core,
    get_recent_session_events,
    register_external_connect,
    register_hysteria_port,
    kick_client,
    query_all_cores_traffic,
    get_unified_traffic_deltas,
    compute_traffic_deltas,
    reset_unified_traffic_stats,
    sync_unified_traffic_baseline,
    sync_client_traffic_baseline,
)

from backend.sentinel_core_bridge.logs import (
    get_core_logs,
    pop_core_log_line,
    push_core_log_line,
    get_in_memory_core_logs,
    clear_in_memory_core_logs,
    find_xray_client_email,
    find_hysteria_client_email,
    find_client_ip_for_email_in_hysteria_log,
)

from backend.sentinel_core_bridge.routing import (
    get_capabilities_schema,
    get_routing_presets,
    get_preset_details,
    parse_proxy_uri,
    generate_proxy_uri,
    parse_subscription,
    optimize_rules,
    build_client_share,
    set_core_language,
    get_core_language,
)

from backend.sentinel_core_bridge.diagnostics import (
    check_proxies,
    ping_host,
    batch_ping,
    proxy_ping,
    find_fastest_proxy,
    get_public_ip,
    cert_pin_from_pem,
    fetch_cert_pin_sha256,
    lookup_geoip,
    ping_icmp,
    inspect_geo_files,
    test_outbound_transit_via_core,
)

from backend.sentinel_core_bridge.config_builder import (
    build_server_config,
    compile_panel_snapshot,
    collect_panel_settings,
    build_client_config,
    compile_node_server_config,
    plan_panel_reconcile,
    detect_best_engine,
    detect_inbound_core,
    parse_json_or_dict,
    build_failover_client_config,
    resolve_dns_spec,
)

from backend.sentinel_core_bridge.outbound_adapter import (
    compile_outbound_via_core,
    outbound_spec_to_server_profile,
    extract_common_outbound_params,
    normalize_outbound_payload,
    extract_singbox_failover_groups,
    sync_custom_xray_hysteria_bridges,
)

from backend.sentinel_core_bridge.validation import (
    validate_inbound_spec,
    validate_outbound_spec,
    pick_free_port,
    parse_hop_ports_via_core,
    summarize_core_config,
    validate_routing_rule_via_core,
)
from backend.infra.log_streamer import register_core_log_source

register_core_log_source(get_in_memory_core_logs, pop_core_log_line)

__all__ = [
    # FFI
    "_find_sentinel_core_lib_path",
    "_init_sentinel_lib",
    "get_sentinel_lib",
    "set_sentinel_lib",
    "get_loaded_core_version",
    # Crypto
    "generate_x25519_keypair",
    "generate_wg_keypair",
    "generate_vlessenc_keypair",
    "generate_shadowsocks_key",
    "generate_mldsa65_keypair",
    "generate_ech_keypair",
    "ensure_self_signed_cert",
    "inspect_cert_status",
    "encrypt_payload",
    "decrypt_payload",
    "register_warp_via_core",
    "cert_matches_domain_via_core",
    # Artifacts & Updates
    "list_releases",
    "get_latest_release_info",
    "check_release_update",
    "download_core_artifact",
    "get_download_progress",
    "invalidate_release_cache",
    "download_geo_files",
    "get_geo_files_status",
    "compare_versions",
    "is_prerelease_tag",
    # Rotator
    "rotator_start",
    "rotator_start_node",
    "rotator_stop",
    "rotator_status",
    "rotator_refresh_cache",
    "rotator_probe_proxy",
    # Lifecycle
    "start_core",
    "stop_core",
    "restart_core",
    "validate_core_config",
    "get_cores_status",
    "get_core_version",
    "configure_supervisor",
    "configure_singbox_failover",
    "ensure_singbox_failover",
    "step_singbox_failover",
    # Traffic & Sessions
    "get_unified_traffic",
    "get_active_sessions",
    "get_online_emails_core",
    "get_recent_session_events",
    "register_external_connect",
    "register_hysteria_port",
    "kick_client",
    "query_all_cores_traffic",
    "get_unified_traffic_deltas",
    "compute_traffic_deltas",
    "reset_unified_traffic_stats",
    "sync_unified_traffic_baseline",
    "sync_client_traffic_baseline",
    # Logs
    "get_core_logs",
    "pop_core_log_line",
    "push_core_log_line",
    "get_in_memory_core_logs",
    "clear_in_memory_core_logs",
    # Routing
    "get_capabilities_schema",
    "get_routing_presets",
    "get_preset_details",
    "parse_proxy_uri",
    "generate_proxy_uri",
    "parse_subscription",
    "check_proxies",
    "ping_host",
    "batch_ping",
    "proxy_ping",
    "find_fastest_proxy",
    "get_public_ip",
    "optimize_rules",
    "cert_pin_from_pem",
    "fetch_cert_pin_sha256",
    "build_client_share",
    "set_core_language",
    "get_core_language",
    "lookup_geoip",
    "ping_icmp",
    "inspect_geo_files",
    "test_outbound_transit_via_core",
    # Config Builder & Panel Adapter
    "build_server_config",
    "compile_panel_snapshot",
    "collect_panel_settings",
    "build_client_config",
    "compile_node_server_config",
    "plan_panel_reconcile",
    "compile_outbound_via_core",
    "outbound_spec_to_server_profile",
    "extract_common_outbound_params",
    "normalize_outbound_payload",
    "detect_best_engine",
    "detect_inbound_core",
    "parse_json_or_dict",
    "build_failover_client_config",
    "resolve_dns_spec",
    "extract_singbox_failover_groups",
    "sync_custom_xray_hysteria_bridges",
    "validate_inbound_spec",
    "validate_outbound_spec",
    "pick_free_port",
    "parse_hop_ports_via_core",
    "summarize_core_config",
    "validate_routing_rule_via_core",
]
