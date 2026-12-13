/**
 * Lazy tab & modal module loaders.
 * Keeps initial dashboard boot minimal by loading secondary screens on demand
 * while guaranteeing single-shot listener registration via memoized promises.
 */

let inboundsPromise = null;
let clientsPromise = null;
let xrayPromise = null;
let hysteriaPromise = null;
let singboxPromise = null;
let routingPromise = null;
let settingsPromise = null;

const loadedModules = {};

export function getLoadedTabModule(name) {
    return loadedModules[name] || null;
}

export async function ensureInboundsReady() {
    if (!inboundsPromise) {
        inboundsPromise = import("../inbound-modal.js").then((mod) => {
            mod.setupInboundListeners(mod.loadInbounds);
            loadedModules.inbounds = mod;
            return mod;
        }).catch((err) => {
            inboundsPromise = null;
            throw err;
        });
    }
    return await inboundsPromise;
}

export async function ensureClientsReady() {
    if (!clientsPromise) {
        clientsPromise = Promise.all([
            import("../clients.js"),
            ensureInboundsReady(),
        ]).then(([clientsMod, inboundsMod]) => {
            clientsMod.setLoadInboundsCallback(inboundsMod.loadInbounds);
            clientsMod.setupClientListeners(inboundsMod.loadInbounds);
            loadedModules.clients = clientsMod;
            return clientsMod;
        }).catch((err) => {
            clientsPromise = null;
            throw err;
        });
    }
    return await clientsPromise;
}

export async function ensureXrayReady() {
    if (!xrayPromise) {
        xrayPromise = import("./xray/index.js").then((mod) => {
            mod.setupXrayModule();
            loadedModules.xray = mod;
            return mod;
        }).catch((err) => {
            xrayPromise = null;
            throw err;
        });
    }
    return await xrayPromise;
}

export async function ensureHysteriaReady() {
    if (!hysteriaPromise) {
        hysteriaPromise = import("../hysteria.js").then((mod) => {
            mod.setupHysteriaListeners();
            loadedModules.hysteria = mod;
            return mod;
        }).catch((err) => {
            hysteriaPromise = null;
            throw err;
        });
    }
    return await hysteriaPromise;
}

export async function ensureSingboxReady() {
    if (!singboxPromise) {
        singboxPromise = Promise.all([
            import("./singbox/core.js"),
            import("./singbox/config.js"),
        ]).then(([core, config]) => {
            core.setupSingboxCoreListeners();
            const bundle = { core, config };
            loadedModules.singbox = bundle;
            return bundle;
        }).catch((err) => {
            singboxPromise = null;
            throw err;
        });
    }
    return await singboxPromise;
}

export async function ensureRoutingReady() {
    if (!routingPromise) {
        routingPromise = import("../routing.js").then((mod) => {
            mod.setupRoutingListeners();
            loadedModules.routing = mod;
            return mod;
        }).catch((err) => {
            routingPromise = null;
            throw err;
        });
    }
    return await routingPromise;
}

export async function ensureSettingsReady() {
    if (!settingsPromise) {
        settingsPromise = Promise.all([
            import("./settings/index.js"),
            import("./settings/ssl.js"),
            import("./settings/appearance.js"),
            import("./settings/audit-logs.js"),
            import("./warp/status.js"),
        ]).then(([settings, ssl, appearance, auditLogs, warp]) => {
            ssl.setupSslListeners();
            settings.setupSettingsListeners();
            const bundle = { settings, appearance, auditLogs, warp };
            loadedModules.settings = bundle;
            return bundle;
        }).catch((err) => {
            settingsPromise = null;
            throw err;
        });
    }
    return await settingsPromise;
}
