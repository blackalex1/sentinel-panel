// Hysteria 2 Core Inbound Compatibility Shim (delegates to Schema-Driven targetField state)
export function compileHysteriaSettings(streamSettings, settings, originalClients) {
    if (settings && Array.isArray(originalClients)) {
        settings.clients = originalClients.map((c) => {
            const copy = { ...c };
            delete copy.flow;
            return copy;
        });
    }
    return streamSettings;
}

export function populateHysteriaSettings(_streamSettings) {
    // Handled generically by schema-renderer hydration in core.js
}
