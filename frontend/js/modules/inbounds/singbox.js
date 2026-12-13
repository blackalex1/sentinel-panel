// Sing-box Core Inbound Compatibility Shim (delegates to Schema-Driven targetField state)
export function compileSingboxSettings(_protocol, _security, _network, _streamSettings, _settings) {
    // Handled generically by targetField serialization in core.js
}

export function populateSingboxSettings(_protocol, _security, _network, _streamSettings, _settings) {
    // Handled generically by schema-renderer hydration in core.js
}
