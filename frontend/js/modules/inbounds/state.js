export let editInboundId = null;
export let originalClients = [];
export let inboundFormValues = {
    remark: "",
    port: 443,
    protocol: "vless",
    core: "xray",
    settings: {},
    streamSettings: {},
    sniffing: {
        enabled: true,
        destOverride: ["http", "tls", "quic"],
        routeOnly: true,
    },
    total: 0,
    expiryTime: 0,
};

export function setEditInboundId(val) {
    editInboundId = val;
}

export function setOriginalClients(val) {
    originalClients = Array.isArray(val) ? val : [];
}

export function setInboundFormValues(val) {
    inboundFormValues = (val && typeof val === "object") ? val : {};
}

export function resetInboundFormValues() {
    inboundFormValues = {
        remark: "",
        port: 443,
        protocol: "vless",
        core: "xray",
        settings: {},
        streamSettings: {},
        sniffing: {
            enabled: true,
            destOverride: ["http", "tls", "quic"],
            routeOnly: true,
        },
        total: 0,
        expiryTime: 0,
    };
}

export function generateRandomPassword(length = 16) {
    const chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
    let password = "";
    for (let i = 0; i < length; i++) {
        password += chars.charAt(Math.floor(Math.random() * chars.length));
    }
    return password;
}

let _tabSwitchHandler = null;

export function registerTabSwitchHandler(fn) {
    _tabSwitchHandler = fn;
}

const pendingCertDrafts = new Set();

export function registerPendingCertDrafts(...paths) {
    paths.filter(Boolean).forEach((p) => pendingCertDrafts.add(String(p)));
}

export function unregisterPendingCertDrafts(...paths) {
    paths.filter(Boolean).forEach((p) => pendingCertDrafts.delete(String(p)));
}

export function getPendingCertDrafts() {
    return Array.from(pendingCertDrafts);
}

export function hasPendingCertDraft(path) {
    return pendingCertDrafts.has(String(path || ""));
}

export function clearPendingCertDrafts() {
    pendingCertDrafts.clear();
}

export function switchInboundModalTab(tabName) {
    return _tabSwitchHandler ? _tabSwitchHandler(tabName) : false;
}
