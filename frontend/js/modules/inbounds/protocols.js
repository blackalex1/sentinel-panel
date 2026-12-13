// Schema-backed Xray security/transport compatibility helpers (no hardcoded SNI/Host)
import { getByPath, setByPath } from "./schema-renderer.js";

export function compileXraySecuritySettings(security, streamSettings, formValues = {}) {
    if (security === "reality") {
        const rs = getByPath(formValues, "streamSettings.realitySettings") || {};
        streamSettings.realitySettings = { ...rs };
    } else if (security === "tls") {
        const ts = getByPath(formValues, "streamSettings.tlsSettings") || {};
        streamSettings.tlsSettings = { ...ts };
    }
}

export function populateXraySecuritySettings(security, streamSettings, formValues = {}) {
    if (!formValues.streamSettings) formValues.streamSettings = {};
    if (security === "reality" && streamSettings.realitySettings) {
        setByPath(formValues, "streamSettings.realitySettings", streamSettings.realitySettings);
    } else if (security === "tls" && streamSettings.tlsSettings) {
        setByPath(formValues, "streamSettings.tlsSettings", streamSettings.tlsSettings);
    }
}

export function compileXrayTransportSettings(network, streamSettings, formValues = {}) {
    const keyMap = {
        tcp: "tcpSettings",
        raw: "tcpSettings",
        ws: "wsSettings",
        grpc: "grpcSettings",
        h2: "httpSettings",
        http: "httpSettings",
        mkcp: "kcpSettings",
        kcp: "kcpSettings",
        httpupgrade: "httpupgradeSettings",
        xhttp: "xhttpSettings",
        splithttp: "xhttpSettings",
        hysteria: "hysteriaSettings",
    };
    const prop = keyMap[network];
    if (prop) {
        const val = getByPath(formValues, `streamSettings.${prop}`);
        if (val !== undefined) streamSettings[prop] = val;
    }
}

export function populateXrayTransportSettings(_network, streamSettings, formValues = {}) {
    if (streamSettings && typeof streamSettings === "object") {
        formValues.streamSettings = { ...(formValues.streamSettings || {}), ...streamSettings };
    }
}
