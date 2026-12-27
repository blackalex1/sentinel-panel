import { ui } from "../../../../facade/index.js";

function readElement(keys) {
    const list = Array.isArray(keys) ? keys : [keys];
    for (const key of list) {
        const el = ui.el(key);
        if (el) return el;
    }
    return null;
}

function readTrimmed(keys, fallback = "") {
    const el = readElement(keys);
    if (el) return (el.value || "").trim();
    return fallback == null ? "" : String(fallback).trim();
}

function readRawValue(keys, fallback = "") {
    const el = readElement(keys);
    if (el) return el.value ?? "";
    return fallback == null ? "" : String(fallback);
}

function readCheckbox(keys, fallback = false) {
    const el = readElement(keys);
    if (el) return Boolean(el.checked);
    return Boolean(fallback);
}

function parsePortValue(rawPort) {
    const portStr = String(rawPort ?? "").trim();
    if (!portStr) return 443;
    if (portStr.includes("-") || portStr.includes(",") || portStr.includes(":") || isNaN(Number(portStr))) {
        return portStr;
    }
    return parseInt(portStr, 10) || 443;
}

/**
 * Collects flat AST outbound fields directly from form inputs / cached values.
 * Canonical Xray / Sing-box JSON compilation is delegated to sentinel-core.
 */
export function buildOutboundPayload(vals = {}) {
    const protocol = (readRawValue("outboundModal.protocol", vals.protocol || "vless") || "vless").toLowerCase();
    const host = readTrimmed(["outboundModal.host", "outboundModal.address"], vals.host);
    const rawPort = readTrimmed("outboundModal.port", vals.port || 443);
    const port = parsePortValue(rawPort);
    const uuid = readTrimmed("outboundModal.uuid", vals.uuid || vals.password);
    const user = readTrimmed("outboundModal.username", vals.user || vals.username);
    const pass = readTrimmed(["outboundModal.userPass", "outboundModal.password"], vals.pass || vals.password || vals.uuid);
    const sni = readTrimmed("outboundModal.sni", vals.sni);
    const publicKey = readTrimmed("outboundModal.pbk", vals.publicKey || vals.pbk);
    const peerPublicKey = readTrimmed("outboundModal.peerPublicKey", vals.peerPublicKey || vals.publicKey);
    const privateKey = readTrimmed("outboundModal.privateKey", vals.privateKey || vals.secretKey);
    const localAddress = readTrimmed("outboundModal.localAddress", vals.localAddress);
    const reserved = readTrimmed("outboundModal.reserved", vals.reserved);
    const mtu = readTrimmed("outboundModal.mtu", vals.mtu);

    const flatValues = {
        ...vals,
        protocol,
        host,
        port,
        uuid,
        user,
        username: user,
        pass,
        password: pass,
        network: readRawValue("outboundModal.network", vals.network || ""),
        security: readRawValue("outboundModal.security", vals.security || ""),
        headerType: readRawValue("outboundModal.headerType", vals.headerType || ""),
        path: readTrimmed("outboundModal.path", vals.path),
        wsHost: readTrimmed("outboundModal.wsHost", vals.wsHost),
        serviceName: readTrimmed("outboundModal.serviceName", vals.serviceName),
        sni,
        fingerprint: readRawValue("outboundModal.fingerprint", vals.fingerprint || "chrome") || "chrome",
        xhttpMode: readRawValue("outboundModal.xhttpMode", vals.xhttpMode || "auto") || "auto",
        multiMode: readCheckbox("outboundModal.grpcMultiMode", vals.multiMode),
        publicKey,
        peerPublicKey,
        privateKey,
        shortId: readTrimmed("outboundModal.shortId", vals.shortId || vals.sid),
        spiderX: readTrimmed("outboundModal.spiderX", vals.spiderX || "/") || "/",
        alpn: readTrimmed("outboundModal.alpn", vals.alpn),
        pinnedPeerCertSha256: readTrimmed("outboundModal.pinSha256", vals.pinnedPeerCertSha256),
        allowInsecure: readCheckbox("outboundModal.allowInsecure", vals.allowInsecure),
        flow: readRawValue("outboundModal.flow", vals.flow || ""),
        encryption: readTrimmed("outboundModal.vlessEncryption", vals.encryption || "none") || "none",
        alterId: readTrimmed("outboundModal.alterId", vals.alterId || 0),
        method: readRawValue("outboundModal.ssMethod", vals.method || ""),
        upMbps: readTrimmed("outboundModal.upMbps", vals.upMbps),
        downMbps: readTrimmed("outboundModal.downMbps", vals.downMbps),
        obfs: readRawValue("outboundModal.obfsType", vals.obfs || vals.obfsType || ""),
        obfsPassword: readTrimmed("outboundModal.obfsPassword", vals.obfsPassword),
        portHopping: readTrimmed("outboundModal.portHopping", vals.portHopping || vals.port_hopping || vals.hop),
        shadowTlsVersion: readRawValue("outboundModal.shadowTlsVersion", vals.shadowTlsVersion || "3"),
        domainStrategy: readRawValue("outboundModal.domainStrategy", vals.domainStrategy || "AsIs") || "AsIs",
        localAddress,
        reserved,
        mtu,
    };

    if (typeof flatValues.xhttpExtra === "string" && flatValues.xhttpExtra.trim()) {
        try {
            flatValues.xhttpExtra = JSON.parse(flatValues.xhttpExtra);
        } catch (_) {
            delete flatValues.xhttpExtra;
        }
    }

    for (const containerKey of [
        "realitySettings", "tlsSettings", "wsSettings", "grpcSettings", "xhttpSettings",
        "httpupgradeSettings", "httpSettings", "kcpSettings", "hysteriaSettings",
        "vnext", "servers", "sockopt", "muxConfig",
        "insecure", "allow_insecure",
    ]) {
        delete flatValues[containerKey];
    }

    const supportsReality = protocol === "vless" || protocol === "trojan";
    if (!supportsReality && flatValues.security === "reality") {
        if (["hysteria2", "hysteria1", "tuic", "anytls", "naive", "vmess"].includes(protocol)) {
            flatValues.security = "tls";
        } else if (protocol === "shadowtls") {
            flatValues.security = "shadowtls";
        } else {
            flatValues.security = "none";
        }
    }
    if (["hysteria2", "hysteria1", "tuic"].includes(protocol) && !["quic", "hysteria"].includes(flatValues.network)) {
        flatValues.network = "quic";
    }
    if (!supportsReality || flatValues.security !== "reality") {
        for (const k of ["publicKey", "pbk", "shortId", "sid", "spiderX", "spx", "mldsa65Verify", "pqv"]) {
            delete flatValues[k];
        }
    }
    const activeEngine = String(readRawValue("outboundModal.engine", vals._engine || "")).trim().toLowerCase();
    if (activeEngine === "sing-box" || activeEngine === "singbox") {
        for (const k of ["spiderX", "spx", "mldsa65Verify", "pqv", "xhttpMode", "xhttpExtra", "encryption"]) {
            delete flatValues[k];
        }
    }
    if (!["vless", "vmess"].includes(protocol)) {
        for (const k of ["flow", "encryption", "alterId", "vmessSecurity", "globalPadding", "authenticatedLength"]) {
            delete flatValues[k];
        }
    }
    if (protocol !== "shadowtls") {
        delete flatValues.shadowTlsVersion;
    }

    return {
        protocol,
        host,
        rawPort,
        port,
        flatValues,
    };
}
