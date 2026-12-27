import { apiFetch } from "../../../api.js";
import { showToast } from "../../../ui.js";
import { t, tHtml } from "../../../i18n.js";
import { renderDynamicOutboundForm, isSupportedByEngine, normalizeEngineId } from "../../inbounds/schema-renderer.js";
import { outboundsCache, loadOutbounds } from "./table_render.js";
import { enhanceAllSelects } from "../../../components/customSelect.js";
import { ui } from "../../../../facade/index.js";

let cachedSchema = null;
let currentOutboundValues = {};
let cachedOutboundsList = Array.isArray(outboundsCache) ? outboundsCache : [];

function outboundSupportsReality(proto, cap) {
    if (cap && Array.isArray(cap.supportedSecurity) && cap.supportedSecurity.length > 0) {
        return cap.supportedSecurity.includes("reality");
    }
    return proto === "vless" || proto === "trojan";
}

function defaultSecurityForProtocol(proto, cap) {
    if (cap && cap.defaultSecurity) return cap.defaultSecurity;
    if (proto === "vless") return "reality";
    if (["hysteria2", "hysteria1", "trojan", "tuic", "anytls", "naive", "vmess"].includes(proto)) return "tls";
    if (proto === "shadowtls") return "shadowtls";
    return "none";
}

function defaultTransportForProtocol(proto, cap) {
    if (cap && cap.defaultTransport) return cap.defaultTransport;
    if (["hysteria2", "hysteria1", "tuic"].includes(proto)) return "quic";
    if (proto === "masque") return "masque";
    if (proto === "vmess") return "ws";
    return "tcp";
}

function sanitizeOutboundValues(values, proto, engine, outboundProtocols = {}) {
    if (!values || typeof values !== "object") return;
    const p = String(proto || values.protocol || "vless").toLowerCase();
    const normEngine = normalizeEngineId(engine);
    const cap = outboundProtocols[p];

    const allowedSecurities = (cap && cap.engineSecurity && normEngine && Array.isArray(cap.engineSecurity[normEngine]))
        ? cap.engineSecurity[normEngine]
        : (cap && Array.isArray(cap.supportedSecurity) ? cap.supportedSecurity : []);
    if (allowedSecurities.length > 0 && !allowedSecurities.includes(values.security)) {
        values.security = (cap && cap.defaultSecurity && allowedSecurities.includes(cap.defaultSecurity))
            ? cap.defaultSecurity
            : allowedSecurities[0];
    } else if (!outboundSupportsReality(p, cap) && values.security === "reality") {
        values.security = defaultSecurityForProtocol(p, cap);
    }

    const allowedTransports = (cap && cap.engineTransports && normEngine && Array.isArray(cap.engineTransports[normEngine]))
        ? cap.engineTransports[normEngine]
        : (cap && Array.isArray(cap.supportedTransports) ? cap.supportedTransports : []);
    if (allowedTransports.length > 0 && !allowedTransports.includes(values.network)) {
        values.network = (cap && cap.defaultTransport && allowedTransports.includes(cap.defaultTransport))
            ? cap.defaultTransport
            : allowedTransports[0];
    } else if (["hysteria2", "hysteria1", "tuic"].includes(p) && !["quic", "hysteria"].includes(values.network)) {
        values.network = defaultTransportForProtocol(p, cap);
    }

    for (const containerKey of [
        "realitySettings", "tlsSettings", "wsSettings", "grpcSettings", "xhttpSettings",
        "httpupgradeSettings", "httpSettings", "kcpSettings", "hysteriaSettings",
        "vnext", "servers", "sockopt", "muxConfig",
    ]) {
        delete values[containerKey];
    }

    if (!outboundSupportsReality(p, cap) || values.security !== "reality") {
        for (const k of ["publicKey", "pbk", "shortId", "sid", "spiderX", "spx", "mldsa65Verify", "pqv"]) {
            delete values[k];
        }
    }

    if (normEngine === "sing-box") {
        for (const k of ["spiderX", "spx", "mldsa65Verify", "pqv", "xhttpMode", "xhttpExtra", "encryption", "headerType"]) {
            delete values[k];
        }
        if (p === "hysteria2") {
            const parseMbps = (raw) => {
                const n = parseInt(String(raw || "").trim(), 10);
                return Number.isFinite(n) && n > 0 ? n : 0;
            };
            if ((!values.upMbps || values.upMbps === 100) && values.brutalUp) {
                const parsedUp = parseMbps(values.brutalUp);
                if (parsedUp > 0) values.upMbps = parsedUp;
            }
            if ((!values.downMbps || values.downMbps === 100) && values.brutalDown) {
                const parsedDown = parseMbps(values.brutalDown);
                if (parsedDown > 0) values.downMbps = parsedDown;
            }
            delete values.brutalUp;
            delete values.brutalDown;
        }
    }

    if (!["hysteria2", "hysteria1"].includes(p)) {
        for (const k of [
            "portHopping", "hopInterval", "hopIntervalMax", "upMbps", "downMbps",
            "brutalUp", "brutalDown", "obfs", "obfsType", "obfsPassword",
            "bbrProfile", "brutalDebug", "disableChromeParrot", "fastOpen", "lazy",
        ]) {
            delete values[k];
        }
    }

    if (!["vless", "vmess"].includes(p)) {
        for (const k of ["flow", "encryption", "alterId", "vmessSecurity", "globalPadding", "authenticatedLength", "packetEncoding"]) {
            delete values[k];
        }
        if (p !== "tuic") {
            delete values.uuid;
        }
    }
}

function pickConcreteEngine(proto, cap, enginesList = [], settingsObj = null, streamObj = null, preferredEngine = "") {
    const engineIds = (Array.isArray(enginesList) ? enginesList : []).map(e => normalizeEngineId(e.id || e)).filter(Boolean);
    const capEngines = (cap && Array.isArray(cap.supportedEngines) ? cap.supportedEngines : [])
        .map(e => normalizeEngineId(e))
        .filter(e => engineIds.length === 0 || engineIds.includes(e));
    const allowed = capEngines.length > 0 ? capEngines : (engineIds.length > 0 ? engineIds : ["xray-core"]);

    const normPref = normalizeEngineId(preferredEngine);
    if (normPref && allowed.includes(normPref)) {
        return normPref;
    }

    const tls = (streamObj && streamObj.tlsSettings) || {};
    const hasPin = Boolean(tls.pinnedPeerCertSha256 || (settingsObj && (settingsObj.pinnedPeerCertSha256 || settingsObj.pin_sha256)));
    const hasAllowInsecure = Boolean(tls.allowInsecure === true || (settingsObj && (settingsObj.allowInsecure === true || settingsObj.insecure === true)));
    const hasSingboxMarkers = Boolean(
        (settingsObj && (
            settingsObj.detour
            || settingsObj.connectTimeout
            || settingsObj.domainResolver
            || settingsObj.multiplexProtocol
            || settingsObj.udpOverTcp
            || settingsObj.udpOverStream
            || settingsObj.workers
            || settingsObj.system
            || settingsObj.bbrProfile
            || settingsObj.idleSessionCheckInterval
            || settingsObj.quicCongestionControl
        ))
        || tls.certificatePublicKeySha256
        || tls.disableSni
        || tls.fragment
        || tls.recordFragment
        || tls.echQueryServerName
        || tls.clientCertificatePath
    );

    if (["tuic", "shadowtls", "anytls", "naive", "hysteria1"].includes(proto)) {
        if (allowed.includes("sing-box")) return "sing-box";
    }
    if (hasSingboxMarkers && allowed.includes("sing-box")) {
        return "sing-box";
    }
    const canReality = outboundSupportsReality(proto, cap);
    if (streamObj && (
        streamObj.network === "xhttp"
        || streamObj.xhttpSettings
        || streamObj.hysteriaSettings
        || (canReality && streamObj.realitySettings && !streamObj.tlsSettings && String(streamObj.security || "").toLowerCase() !== "tls")
    )) {
        if (allowed.includes("xray-core")) return "xray-core";
    }
    if (hasPin) {
        if (allowed.includes("xray-core")) return "xray-core";
    }
    if (hasAllowInsecure && !hasPin) {
        if (proto === "hysteria2" && allowed.includes("hysteria2")) return "hysteria2";
        if (allowed.includes("sing-box")) return "sing-box";
    }
    if (allowed.includes("xray-core")) return "xray-core";
    return allowed[0] || "xray-core";
}

const PREFERRED_PROTOCOL_ORDER = [
    "vless", "hysteria2", "trojan", "shadowsocks", "vmess",
    "anytls", "naive", "tuic", "shadowtls", "hysteria1",
    "wireguard", "socks", "http", "masque", "warp",
    "loopback", "dns", "freedom", "blackhole",
];

function populateProtocolOptions(protocolSelect, outboundProtocols, activeEngine = "", preferredProto = "") {
    if (!protocolSelect) return;
    const prevProto = preferredProto || protocolSelect.value || currentOutboundValues.protocol || "vless";
    protocolSelect.innerHTML = "";

    const addOptionIfSupported = (pk) => {
        const cap = outboundProtocols[pk];
        if (activeEngine && cap && !isSupportedByEngine(cap.supportedEngines, activeEngine)) {
            return;
        }
        const opt = document.createElement("option");
        opt.value = pk;
        opt.textContent = cap ? cap.displayName : pk.toUpperCase();
        protocolSelect.appendChild(opt);
    };

    PREFERRED_PROTOCOL_ORDER.forEach(addOptionIfSupported);
    Object.keys(outboundProtocols).forEach(pk => {
        if (!PREFERRED_PROTOCOL_ORDER.includes(pk) && pk !== "direct" && pk !== "block" && pk !== "ss" && pk !== "socks5" && pk !== "wg") {
            addOptionIfSupported(pk);
        }
    });

    const allowedVals = Array.from(protocolSelect.options).map(o => o.value);
    if (allowedVals.includes(prevProto)) {
        protocolSelect.value = prevProto;
    } else if (allowedVals.length > 0) {
        protocolSelect.value = allowedVals[0];
        currentOutboundValues.protocol = allowedVals[0];
    }
}

function chooseEngineForImportedLink(parsed, cap, enginesList = []) {
    const proto = String((parsed && parsed.protocol) || "").toLowerCase();
    const engineIds = (Array.isArray(enginesList) ? enginesList : []).map(e => normalizeEngineId(e.id || e)).filter(Boolean);
    const rawCapEngines = (cap && Array.isArray(cap.supportedEngines) && cap.supportedEngines.length > 0)
        ? cap.supportedEngines
        : ["xray-core"];
    const allowed = rawCapEngines
        .map(e => normalizeEngineId(e))
        .filter(e => engineIds.length === 0 || engineIds.includes(e));
    const candidates = allowed.length > 0 ? allowed : (engineIds.length > 0 ? engineIds : ["xray-core"]);

    if (["tuic", "shadowtls", "anytls", "naive", "hysteria1"].includes(proto)) {
        if (candidates.includes("sing-box")) return "sing-box";
    }
    if (proto === "hysteria2") {
        if (candidates.includes("hysteria2")) return "hysteria2";
        if (candidates.includes("sing-box")) return "sing-box";
        if (candidates.includes("xray-core")) return "xray-core";
    }
    if (parsed && parsed.allowInsecure && !parsed.pinnedPeerCertSha256) {
        if (candidates.includes("sing-box")) return "sing-box";
        if (candidates.includes("hysteria2")) return "hysteria2";
    }
    if (candidates.includes("xray-core")) return "xray-core";
    return candidates[0] || "xray-core";
}

function syncDefaultsForProtocol(cap, valuesObj, resetSelectsToAllowed = false) {
    if (!cap || !Array.isArray(cap.tabDefinitions) || !valuesObj) return;
    for (const tab of cap.tabDefinitions) {
        for (const group of (tab.groups || [])) {
            for (const field of (group.fields || [])) {
                if (!field.targetField) continue;
                const cur = valuesObj[field.targetField];
                if (field.type === "select" && Array.isArray(field.options) && field.options.length > 0) {
                    const allowed = field.options.map(o => String(o.value ?? ""));
                    if (cur === undefined || (resetSelectsToAllowed && !allowed.includes(String(cur)))) {
                        valuesObj[field.targetField] = field.default !== undefined ? field.default : (field.options[0].value ?? "");
                    }
                } else if (cur === undefined && field.default !== undefined) {
                    valuesObj[field.targetField] = field.default;
                }
            }
        }
    }
}

export async function fetchOutboundSchema() {
    if (cachedSchema && cachedSchema.outboundProtocols) {
        return cachedSchema;
    }
    try {
        const res = await apiFetch("/api/schema/capabilities");
        if (res && res.success && res.obj) {
            cachedSchema = res.obj;
            return cachedSchema;
        }
    } catch (e) {
        console.warn("Failed to fetch schema from core:", e);
    }
    return null;
}

export async function openOutboundModal(id = null) {
    const modal = ui.el("outboundModal.root");
    if (!modal) return;

    const form = ui.el("outboundModal.form");
    if (form) form.reset();

    ui.setText(
        "outboundModal.title",
        id ? t("routing_modal_edit_outbound", "Редактирование исходящего подключения") : t("routing_modal_create_outbound", "Создание исходящего подключения")
    );

    ui.setValue("outboundModal.id", id || "");
    ui.setValue("outboundModal.importLink", "");

    const schema = await fetchOutboundSchema();
    const outboundProtocols = (schema && schema.outboundProtocols) ? schema.outboundProtocols : {};
    const engineSelect = ui.el("outboundModal.engine");
    const protocolSelect = ui.el("outboundModal.protocol");

    const enginesList = (schema && Array.isArray(schema.engines)) ? schema.engines : [];

    // 1a. Populate Target Engine Selector dynamically from schema.engines (no Auto mixing)
    if (engineSelect) {
        engineSelect.innerHTML = "";
        enginesList.forEach(eng => {
            const opt = document.createElement("option");
            opt.value = eng.id;
            opt.textContent = eng.name || eng.id;
            engineSelect.appendChild(opt);
        });
    }

    const populateProtocolSelect = (activeEngine = "") => {
        populateProtocolOptions(protocolSelect, outboundProtocols, activeEngine);
    };

    // 2. Prepare Current Values & Select Concrete Engine
    currentOutboundValues = {};
    let initialEngine = pickConcreteEngine("vless", outboundProtocols["vless"], enginesList);

    if (id) {
        // Load existing outbound
        const listRes = await apiFetch("/api/routing/outbounds");
        const allObs = (listRes && listRes.success) ? listRes.obj : outboundsCache;
        const ob = (allObs || []).find(x => String(x.id) === String(id));
        if (ob) {
            let settingsObj = {};
            let streamObj = {};
            try { settingsObj = JSON.parse(ob.settings || "{}"); } catch(e) {}
            try { streamObj = JSON.parse(ob.stream_settings || "{}"); } catch(e) {}

            let proto = (ob.protocol || "vless").toLowerCase();
            if (proto === "direct") proto = "freedom";
            if (proto === "block") proto = "blackhole";

            initialEngine = pickConcreteEngine(proto, outboundProtocols[proto], enginesList, settingsObj, streamObj);
            if (engineSelect) {
                engineSelect.value = initialEngine;
            }
            populateProtocolSelect(engineSelect ? engineSelect.value : initialEngine);

            const backupList = Array.isArray(settingsObj.backup_outbounds)
                ? settingsObj.backup_outbounds.filter(Boolean)
                : (settingsObj.fallback_outbound ? [settingsObj.fallback_outbound] : []);

            currentOutboundValues = {
                remark: ob.remark || "",
                tag: ob.tag || "",
                protocol: proto,
                enable: ob.enable !== 0,
                backup_outbounds: backupList,
                fallback_outbound: settingsObj.fallback_outbound || backupList[0] || "",
                fallback_strategy: settingsObj.fallback_strategy || "priority",
                health_check_interval: settingsObj.health_check_interval || 30,
                health_check_url: settingsObj.health_check_url || "",
                ...settingsObj,
                ...streamObj
            };

            if (settingsObj.response && typeof settingsObj.response === "object" && settingsObj.response.type) {
                currentOutboundValues.responseType = settingsObj.response.type;
            }
            if (settingsObj.muxConfig && typeof settingsObj.muxConfig === "object") {
                currentOutboundValues.mux = Boolean(settingsObj.muxConfig.enabled);
                if (settingsObj.muxConfig.concurrency !== undefined) currentOutboundValues.muxConcurrency = settingsObj.muxConfig.concurrency;
                if (settingsObj.muxConfig.xudpConcurrency !== undefined) currentOutboundValues.xudpConcurrency = settingsObj.muxConfig.xudpConcurrency;
                if (settingsObj.muxConfig.xudpProxyUDP443) currentOutboundValues.xudpProxyUDP443 = settingsObj.muxConfig.xudpProxyUDP443;
            }
            if (settingsObj.peers && settingsObj.peers[0] && settingsObj.peers[0].preSharedKey) {
                currentOutboundValues.preSharedKey = settingsObj.peers[0].preSharedKey;
            }
            if (streamObj.sockopt && typeof streamObj.sockopt === "object") {
                const so = streamObj.sockopt;
                if (so.mark !== undefined) {
                    currentOutboundValues.mark = so.mark;
                    currentOutboundValues.sockoptMark = so.mark;
                }
                if (so.tcpFastOpen !== undefined) currentOutboundValues.tcpFastOpen = Boolean(so.tcpFastOpen);
                if (so.dialerProxy) currentOutboundValues.dialerProxy = so.dialerProxy;
                if (so.detour) currentOutboundValues.detour = so.detour;
                if (so.connectTimeout) currentOutboundValues.connectTimeout = so.connectTimeout;
                if (so.domainResolver) currentOutboundValues.domainResolver = so.domainResolver;
                if (so.udpFragment !== undefined) currentOutboundValues.udpFragment = Boolean(so.udpFragment);
                if (so.reuseAddr !== undefined) currentOutboundValues.reuseAddr = Boolean(so.reuseAddr);
                if (so.interface) currentOutboundValues.interface = so.interface;
                if (so.domainStrategy) currentOutboundValues.domainStrategy = so.domainStrategy;
                if (so.tcpMptcp !== undefined) currentOutboundValues.tcpMptcp = Boolean(so.tcpMptcp);
            }
            if (streamObj.finalmask && typeof streamObj.finalmask === "object") {
                currentOutboundValues.finalmask = streamObj.finalmask;
                if (streamObj.finalmask.quicParams) {
                    if (streamObj.finalmask.quicParams.brutalUp) currentOutboundValues.brutalUp = streamObj.finalmask.quicParams.brutalUp;
                    if (streamObj.finalmask.quicParams.brutalDown) currentOutboundValues.brutalDown = streamObj.finalmask.quicParams.brutalDown;
                }
            }

            // Extract direct settings fields with aliases
            currentOutboundValues.host = settingsObj.host || settingsObj.address || settingsObj.server || currentOutboundValues.host || "";
            currentOutboundValues.port = settingsObj.port || settingsObj.server_port || settingsObj.port_hopping || settingsObj.hop || currentOutboundValues.port || 443;
            currentOutboundValues.portHopping = settingsObj.port_hopping || settingsObj.portHopping || settingsObj.hop || settingsObj.ports || currentOutboundValues.portHopping || "";
            currentOutboundValues.hopInterval = settingsObj.hopInterval || settingsObj.hop_interval || currentOutboundValues.hopInterval || "";
            currentOutboundValues.fastOpen = Boolean(settingsObj.fastOpen || settingsObj.fast_open || currentOutboundValues.fastOpen);
            currentOutboundValues.lazy = Boolean(settingsObj.lazy || currentOutboundValues.lazy);
            currentOutboundValues.password = settingsObj.password || settingsObj.auth || settingsObj.auth_str || settingsObj.auth_password || currentOutboundValues.password || "";
            currentOutboundValues.uuid = settingsObj.uuid || settingsObj.id || currentOutboundValues.uuid || currentOutboundValues.password;
            const parseRawMbps = (raw) => {
                const n = parseInt(String(raw || "").trim(), 10);
                return Number.isFinite(n) && n > 0 ? n : 0;
            };
            const fmQuic = (streamObj.finalmask && streamObj.finalmask.quicParams) || {};
            currentOutboundValues.upMbps = settingsObj.upMbps || settingsObj.up_mbps || parseRawMbps(settingsObj.brutalUp) || parseRawMbps(fmQuic.brutalUp) || currentOutboundValues.upMbps || 100;
            currentOutboundValues.downMbps = settingsObj.downMbps || settingsObj.down_mbps || parseRawMbps(settingsObj.brutalDown) || parseRawMbps(fmQuic.brutalDown) || currentOutboundValues.downMbps || 100;
            currentOutboundValues.obfs = settingsObj.obfs_type || (settingsObj.obfs && typeof settingsObj.obfs === "object" ? settingsObj.obfs.type : settingsObj.obfs) || currentOutboundValues.obfs || "";
            currentOutboundValues.obfsPassword = settingsObj.obfs_password || (settingsObj.obfs && settingsObj.obfs.salamander && settingsObj.obfs.salamander.password) || (settingsObj.obfs && settingsObj.obfs.gecko && settingsObj.obfs.gecko.password) || (settingsObj.obfs && settingsObj.obfs.password) || settingsObj.obfsPassword || "";
            currentOutboundValues.sni = settingsObj.sni || settingsObj.server_name || currentOutboundValues.sni || "";
            currentOutboundValues.pinnedPeerCertSha256 = settingsObj.pinnedPeerCertSha256 || settingsObj.pin_sha256 || currentOutboundValues.pinnedPeerCertSha256 || "";
            currentOutboundValues.allowInsecure = (settingsObj.allowInsecure === true || settingsObj.insecure === true || currentOutboundValues.allowInsecure === true);

            // Extract nested structures if present
            if (settingsObj.vnext && settingsObj.vnext[0]) {
                const vn = settingsObj.vnext[0];
                currentOutboundValues.host = vn.address || currentOutboundValues.host;
                currentOutboundValues.port = vn.port || currentOutboundValues.port;
                if (vn.users && vn.users[0]) {
                    currentOutboundValues.uuid = vn.users[0].id || vn.users[0].uuid || currentOutboundValues.uuid;
                    currentOutboundValues.flow = vn.users[0].flow || currentOutboundValues.flow;
                    currentOutboundValues.encryption = vn.users[0].encryption || currentOutboundValues.encryption;
                    if (vn.users[0].alterId !== undefined) currentOutboundValues.alterId = vn.users[0].alterId;
                    if (vn.users[0].security) currentOutboundValues.vmessSecurity = vn.users[0].security;
                    if (vn.users[0].packetEncoding) currentOutboundValues.packetEncoding = vn.users[0].packetEncoding;
                    if (vn.users[0].globalPadding !== undefined) currentOutboundValues.globalPadding = Boolean(vn.users[0].globalPadding);
                    if (vn.users[0].authenticatedLength !== undefined) currentOutboundValues.authenticatedLength = Boolean(vn.users[0].authenticatedLength);
                }
            }

            if (settingsObj.servers && settingsObj.servers[0]) {
                const srv = settingsObj.servers[0];
                currentOutboundValues.host = srv.address || srv.server || currentOutboundValues.host;
                currentOutboundValues.port = srv.port || srv.server_port || currentOutboundValues.port;
                currentOutboundValues.password = srv.password || srv.auth || currentOutboundValues.password;
                currentOutboundValues.method = srv.method || currentOutboundValues.method;
                currentOutboundValues.user = srv.user || currentOutboundValues.user;
                currentOutboundValues.pass = srv.pass || currentOutboundValues.pass;
            }

            if (streamObj.hysteriaSettings) {
                if (streamObj.hysteriaSettings.hop) {
                    currentOutboundValues.portHopping = streamObj.hysteriaSettings.hop;
                    if (!settingsObj.port && !settingsObj.server_port) {
                        currentOutboundValues.port = streamObj.hysteriaSettings.hop;
                    }
                }
                if (streamObj.hysteriaSettings.auth) currentOutboundValues.password = streamObj.hysteriaSettings.auth;
                if (streamObj.hysteriaSettings.upMbps) currentOutboundValues.upMbps = streamObj.hysteriaSettings.upMbps;
                if (streamObj.hysteriaSettings.downMbps) currentOutboundValues.downMbps = streamObj.hysteriaSettings.downMbps;
                if (streamObj.hysteriaSettings.obfs) currentOutboundValues.obfs = streamObj.hysteriaSettings.obfs;
                if (streamObj.hysteriaSettings.obfsPassword) currentOutboundValues.obfsPassword = streamObj.hysteriaSettings.obfsPassword;
            }

            const explicitSecurity = String(streamObj.security || "").toLowerCase();
            const canReality = outboundSupportsReality(proto, outboundProtocols[proto]);
            if (canReality && streamObj.realitySettings && (explicitSecurity === "reality" || (!explicitSecurity && !streamObj.tlsSettings))) {
                currentOutboundValues.security = "reality";
                currentOutboundValues.publicKey = streamObj.realitySettings.publicKey || currentOutboundValues.publicKey;
                currentOutboundValues.shortId = streamObj.realitySettings.shortId || currentOutboundValues.shortId;
                currentOutboundValues.spiderX = streamObj.realitySettings.spiderX || currentOutboundValues.spiderX;
                currentOutboundValues.fingerprint = streamObj.realitySettings.fingerprint || currentOutboundValues.fingerprint;
                currentOutboundValues.sni = streamObj.realitySettings.serverName || currentOutboundValues.sni;
                if (streamObj.realitySettings.mldsa65Verify) currentOutboundValues.mldsa65Verify = streamObj.realitySettings.mldsa65Verify;
            } else if (explicitSecurity === "tls" || streamObj.tlsSettings || ["hysteria2", "hysteria1", "tuic", "anytls", "naive"].includes(proto)) {
                currentOutboundValues.security = "tls";
                if (streamObj.tlsSettings) {
                    currentOutboundValues.sni = streamObj.tlsSettings.serverName || currentOutboundValues.sni;
                    currentOutboundValues.fingerprint = streamObj.tlsSettings.fingerprint || currentOutboundValues.fingerprint;
                    if (streamObj.tlsSettings.allowInsecure !== undefined || streamObj.tlsSettings.insecure !== undefined) {
                        currentOutboundValues.allowInsecure = Boolean(streamObj.tlsSettings.allowInsecure ?? streamObj.tlsSettings.insecure);
                    }
                    currentOutboundValues.disableSystemRoot = streamObj.tlsSettings.disableSystemRoot === true;
                    if (streamObj.tlsSettings.pinnedPeerCertSha256) currentOutboundValues.pinnedPeerCertSha256 = streamObj.tlsSettings.pinnedPeerCertSha256;
                    if (streamObj.tlsSettings.certificatePublicKeySha256) currentOutboundValues.certificatePublicKeySha256 = streamObj.tlsSettings.certificatePublicKeySha256;
                    if (streamObj.tlsSettings.disableSni !== undefined) currentOutboundValues.disableSni = Boolean(streamObj.tlsSettings.disableSni);
                    if (streamObj.tlsSettings.fragment !== undefined || streamObj.tlsSettings.tlsFragment !== undefined) {
                        currentOutboundValues.tlsFragment = Boolean(streamObj.tlsSettings.fragment ?? streamObj.tlsSettings.tlsFragment);
                    }
                    if (streamObj.tlsSettings.recordFragment !== undefined || streamObj.tlsSettings.tlsRecordFragment !== undefined) {
                        currentOutboundValues.tlsRecordFragment = Boolean(streamObj.tlsSettings.recordFragment ?? streamObj.tlsSettings.tlsRecordFragment);
                    }
                    if (streamObj.tlsSettings.fragmentFallbackDelay || streamObj.tlsSettings.tlsFragmentFallbackDelay) {
                        currentOutboundValues.tlsFragmentFallbackDelay = streamObj.tlsSettings.fragmentFallbackDelay || streamObj.tlsSettings.tlsFragmentFallbackDelay;
                    }
                    if (streamObj.tlsSettings.minVersion) currentOutboundValues.minVersion = streamObj.tlsSettings.minVersion;
                    if (streamObj.tlsSettings.maxVersion) currentOutboundValues.maxVersion = streamObj.tlsSettings.maxVersion;
                    if (streamObj.tlsSettings.clientCertificatePath) currentOutboundValues.clientCertificatePath = streamObj.tlsSettings.clientCertificatePath;
                    if (streamObj.tlsSettings.clientKeyPath) currentOutboundValues.clientKeyPath = streamObj.tlsSettings.clientKeyPath;
                    if (streamObj.tlsSettings.echConfigList) currentOutboundValues.echConfigList = streamObj.tlsSettings.echConfigList;
                    if (streamObj.tlsSettings.echQueryServerName) currentOutboundValues.echQueryServerName = streamObj.tlsSettings.echQueryServerName;
                    if (streamObj.tlsSettings.curves) {
                        currentOutboundValues.curves = Array.isArray(streamObj.tlsSettings.curves) ? streamObj.tlsSettings.curves.join(",") : streamObj.tlsSettings.curves;
                    }
                    if (streamObj.tlsSettings.alpn) {
                        currentOutboundValues.alpn = Array.isArray(streamObj.tlsSettings.alpn) ? streamObj.tlsSettings.alpn.join(",") : streamObj.tlsSettings.alpn;
                    }
                }
            } else if (explicitSecurity === "none") {
                currentOutboundValues.security = "none";
            }

            if (streamObj.tcpSettings) {
                currentOutboundValues.network = currentOutboundValues.network || "tcp";
                const hdr = streamObj.tcpSettings.header;
                if (hdr && hdr.type) {
                    currentOutboundValues.headerType = hdr.type === "none" ? "" : hdr.type;
                }
                if (hdr && hdr.request) {
                    if (Array.isArray(hdr.request.path) && hdr.request.path[0] && !currentOutboundValues.path) {
                        currentOutboundValues.path = hdr.request.path[0];
                    }
                    const hdrHosts = hdr.request.headers && hdr.request.headers.Host;
                    if (Array.isArray(hdrHosts) && hdrHosts[0] && !currentOutboundValues.wsHost) {
                        currentOutboundValues.wsHost = hdrHosts[0];
                    }
                }
            } else if (streamObj.wsSettings) {
                currentOutboundValues.network = "ws";
                currentOutboundValues.path = streamObj.wsSettings.path || currentOutboundValues.path;
                if (streamObj.wsSettings.maxEarlyData !== undefined) currentOutboundValues.maxEarlyData = streamObj.wsSettings.maxEarlyData;
                if (streamObj.wsSettings.earlyDataHeaderName) currentOutboundValues.earlyDataHeaderName = streamObj.wsSettings.earlyDataHeaderName;
                if (streamObj.wsSettings.headers) {
                    currentOutboundValues.headers = streamObj.wsSettings.headers;
                    currentOutboundValues.wsHost = streamObj.wsSettings.headers.Host || currentOutboundValues.wsHost;
                }
            } else if (streamObj.httpupgradeSettings) {
                currentOutboundValues.network = "httpupgrade";
                currentOutboundValues.path = streamObj.httpupgradeSettings.path || currentOutboundValues.path;
                currentOutboundValues.wsHost = streamObj.httpupgradeSettings.host || currentOutboundValues.wsHost;
                if (streamObj.httpupgradeSettings.headers) currentOutboundValues.headers = streamObj.httpupgradeSettings.headers;
            } else if (streamObj.xhttpSettings) {
                currentOutboundValues.network = "xhttp";
                currentOutboundValues.path = streamObj.xhttpSettings.path || currentOutboundValues.path;
                currentOutboundValues.wsHost = streamObj.xhttpSettings.host || currentOutboundValues.wsHost;
                currentOutboundValues.xhttpMode = streamObj.xhttpSettings.mode || currentOutboundValues.xhttpMode || "auto";
                if (streamObj.xhttpSettings.extra) currentOutboundValues.xhttpExtra = streamObj.xhttpSettings.extra;
            } else if (streamObj.httpSettings) {
                currentOutboundValues.network = "h2";
                currentOutboundValues.path = streamObj.httpSettings.path || currentOutboundValues.path;
                if (streamObj.httpSettings.method) currentOutboundValues.method = streamObj.httpSettings.method;
                if (streamObj.httpSettings.headers) currentOutboundValues.headers = streamObj.httpSettings.headers;
                if (streamObj.httpSettings.idleTimeout) currentOutboundValues.idleTimeout = streamObj.httpSettings.idleTimeout;
                if (streamObj.httpSettings.pingTimeout) currentOutboundValues.pingTimeout = streamObj.httpSettings.pingTimeout;
                const h2Hosts = streamObj.httpSettings.host;
                if (Array.isArray(h2Hosts) && h2Hosts[0]) {
                    currentOutboundValues.wsHost = h2Hosts[0];
                }
            } else if (streamObj.grpcSettings) {
                currentOutboundValues.network = "grpc";
                currentOutboundValues.serviceName = streamObj.grpcSettings.serviceName || currentOutboundValues.serviceName;
                currentOutboundValues.authority = streamObj.grpcSettings.authority || currentOutboundValues.authority;
                currentOutboundValues.multiMode = Boolean(streamObj.grpcSettings.multiMode);
                if (streamObj.grpcSettings.idle_timeout) currentOutboundValues.grpcIdleTimeout = streamObj.grpcSettings.idle_timeout;
                if (streamObj.grpcSettings.health_check_timeout) currentOutboundValues.grpcHealthCheckTimeout = streamObj.grpcSettings.health_check_timeout;
                if (streamObj.grpcSettings.permit_without_stream !== undefined) currentOutboundValues.grpcPermitWithoutStream = Boolean(streamObj.grpcSettings.permit_without_stream);
                if (streamObj.grpcSettings.initial_windows_size) currentOutboundValues.grpcInitialWindowsSize = streamObj.grpcSettings.initial_windows_size;
            } else if (streamObj.kcpSettings) {
                currentOutboundValues.network = "mkcp";
                const ks = streamObj.kcpSettings;
                if (ks.header && ks.header.type) currentOutboundValues.mkcpHeaderType = ks.header.type;
                if (ks.seed) currentOutboundValues.seed = ks.seed;
                if (ks.mtu) currentOutboundValues.mkcpMtu = ks.mtu;
                if (ks.tti) currentOutboundValues.mkcpTti = ks.tti;
                if (ks.uplinkCapacity) currentOutboundValues.mkcpUplinkCapacity = ks.uplinkCapacity;
                if (ks.downlinkCapacity) currentOutboundValues.mkcpDownlinkCapacity = ks.downlinkCapacity;
                if (ks.readBufferSize) currentOutboundValues.mkcpReadBufferSize = ks.readBufferSize;
                if (ks.writeBufferSize) currentOutboundValues.mkcpWriteBufferSize = ks.writeBufferSize;
                if (ks.congestion !== undefined) currentOutboundValues.mkcpCongestion = Boolean(ks.congestion);
            }
            if (settingsObj.congestionControl || settingsObj.congestion_control) {
                currentOutboundValues.congestionControl = settingsObj.congestionControl || settingsObj.congestion_control;
            }
            if (settingsObj.udpRelayMode || settingsObj.udp_relay_mode) {
                currentOutboundValues.udpRelayMode = settingsObj.udpRelayMode || settingsObj.udp_relay_mode;
            }
            if (settingsObj.zeroRttHandshake !== undefined || settingsObj.zero_rtt_handshake !== undefined) {
                currentOutboundValues.zeroRttHandshake = Boolean(settingsObj.zeroRttHandshake ?? settingsObj.zero_rtt_handshake);
            }
            if (settingsObj.shadowTlsVersion || settingsObj.version) {
                currentOutboundValues.shadowTlsVersion = String(settingsObj.shadowTlsVersion || settingsObj.version);
            }
            if (settingsObj.user && !currentOutboundValues.user) currentOutboundValues.user = settingsObj.user;
            if (settingsObj.pass && !currentOutboundValues.pass) currentOutboundValues.pass = settingsObj.pass;
            if (settingsObj.sockoptMark !== undefined) currentOutboundValues.sockoptMark = settingsObj.sockoptMark;
            if (settingsObj.mark !== undefined && currentOutboundValues.sockoptMark === undefined) {
                currentOutboundValues.sockoptMark = settingsObj.mark;
            }
            if (Array.isArray(settingsObj.peers) && settingsObj.peers.length > 0 && !currentOutboundValues.peerPublicKey) {
                currentOutboundValues.peerPublicKey = settingsObj.peers[0].publicKey || "";
                if (settingsObj.peers[0].endpoint) {
                    const ep = String(settingsObj.peers[0].endpoint);
                    const lastColon = ep.lastIndexOf(":");
                    if (lastColon > 0 && !currentOutboundValues.host) {
                        currentOutboundValues.host = ep.slice(0, lastColon).replace(/^\[|\]$/g, "");
                        currentOutboundValues.port = parseInt(ep.slice(lastColon + 1), 10) || 51820;
                    }
                }
            }

            if (protocolSelect) {
                protocolSelect.value = proto;
                if (ob.is_system === 1) {
                    protocolSelect.disabled = true;
                } else {
                    protocolSelect.disabled = false;
                }
            }
        }
    } else {
        // New Outbound Defaults
        if (engineSelect) {
            engineSelect.value = initialEngine;
        }
        populateProtocolSelect(engineSelect ? engineSelect.value : initialEngine);
        const activeProto = protocolSelect ? protocolSelect.value || "vless" : "vless";
        currentOutboundValues = {
            remark: "VLESS Reality",
            tag: `out-${Math.random().toString(36).substring(2, 7)}`,
            protocol: activeProto,
            host: "",
            port: 443,
            security: "reality",
            network: "tcp",
            fingerprint: "chrome",
            allowInsecure: false,
            enable: true
        };
        if (protocolSelect) {
            protocolSelect.disabled = false;
            protocolSelect.value = activeProto;
        }
    }

    function renderCurrentProtocolForm(resetInvalidSelects = false) {
        const proto = protocolSelect ? protocolSelect.value : (currentOutboundValues.protocol || "vless");
        const activeEngine = (engineSelect && engineSelect.value) ? engineSelect.value : pickConcreteEngine(proto, outboundProtocols[proto], enginesList);
        if (engineSelect && engineSelect.value !== activeEngine) {
            engineSelect.value = activeEngine;
        }
        sanitizeOutboundValues(currentOutboundValues, proto, activeEngine, outboundProtocols);
        const cap = outboundProtocols[proto] || outboundProtocols["vless"] || { tabDefinitions: [] };
        syncDefaultsForProtocol(cap, currentOutboundValues, resetInvalidSelects);
        
        const tabsContainer = ui.el("outboundModal.tabsContainer");
        const schemaContainer = ui.el("outboundModal.schemaContainer");

        renderDynamicOutboundForm(schemaContainer, tabsContainer, cap.tabDefinitions || [], currentOutboundValues, (updatedValues) => {
            currentOutboundValues = updatedValues;
        }, activeEngine, cachedOutboundsList);

        // Populate fallback routes dropdown options dynamically
        populateFallbackDropdown(currentOutboundValues);
    }

    if (engineSelect) {
        engineSelect.onchange = () => {
            populateProtocolSelect(engineSelect.value || "xray-core");
            if (protocolSelect && protocolSelect.value) {
                currentOutboundValues.protocol = protocolSelect.value;
            }
            renderCurrentProtocolForm(true);
            enhanceAllSelects(modal);
        };
    }

    if (protocolSelect) {
        protocolSelect.onchange = () => {
            currentOutboundValues.protocol = protocolSelect.value;
            const cap = outboundProtocols[protocolSelect.value];
            if (engineSelect && cap && !isSupportedByEngine(cap.supportedEngines, engineSelect.value)) {
                engineSelect.value = pickConcreteEngine(protocolSelect.value, cap, enginesList);
                populateProtocolSelect(engineSelect.value);
                protocolSelect.value = currentOutboundValues.protocol;
            }
            renderCurrentProtocolForm(true);
            enhanceAllSelects(modal);
        };
    }

    await ensureOutboundsList();
    renderCurrentProtocolForm(false);
    enhanceAllSelects(modal);

    ui.openModal("outboundModal.root");
}

async function ensureOutboundsList() {
    if (Array.isArray(outboundsCache) && outboundsCache.length > 0) {
        cachedOutboundsList = outboundsCache;
        return cachedOutboundsList;
    }
    if (cachedOutboundsList.length > 0) return cachedOutboundsList;
    try {
        const listRes = await apiFetch("/api/routing/outbounds");
        if (listRes && listRes.success && Array.isArray(listRes.obj)) {
            cachedOutboundsList = listRes.obj;
        }
    } catch (_e) {}
    return cachedOutboundsList;
}

export async function applyImportedOutboundToModal(parsed) {
    const schema = await fetchOutboundSchema();
    const outboundProtocols = (schema && schema.outboundProtocols) ? schema.outboundProtocols : {};
    const enginesList = (schema && Array.isArray(schema.engines)) ? schema.engines : [];
    const proto = String((parsed && parsed.protocol) || "vless").toLowerCase();
    const cap = outboundProtocols[proto] || outboundProtocols["vless"] || { tabDefinitions: [] };

    const activeEngine = chooseEngineForImportedLink(parsed, cap, enginesList);
    currentOutboundValues = { ...parsed, protocol: proto };
    syncDefaultsForProtocol(cap, currentOutboundValues, false);

    const engineSelect = ui.el("outboundModal.engine");
    const protocolSelect = ui.el("outboundModal.protocol");
    if (engineSelect) {
        engineSelect.value = activeEngine;
    }
    populateProtocolOptions(protocolSelect, outboundProtocols, activeEngine, proto);
    if (protocolSelect) {
        protocolSelect.disabled = false;
        protocolSelect.value = proto;
    }

    const tabsContainer = ui.el("outboundModal.tabsContainer");
    const schemaContainer = ui.el("outboundModal.schemaContainer");
    const obsList = await ensureOutboundsList();

    renderDynamicOutboundForm(
        schemaContainer,
        tabsContainer,
        cap.tabDefinitions || [],
        currentOutboundValues,
        (updated) => {
            currentOutboundValues = { ...currentOutboundValues, ...updated };
        },
        activeEngine,
        obsList
    );

    const obModalEl = ui.el("outboundModal.root");
    if (obModalEl) {
        enhanceAllSelects(obModalEl);
    }
    await populateFallbackDropdown(currentOutboundValues);
    return { activeEngine, protocol: proto };
}

export async function populateFallbackDropdown(customOutboundValues = null) {
    const fallbackSelect = ui.el("outboundModal.fallbackOutbound");
    if (!fallbackSelect) return;

    const values = customOutboundValues || currentOutboundValues || {};
    const listRes = await apiFetch("/api/routing/outbounds");
    const allObs = (listRes && listRes.success) ? listRes.obj : outboundsCache;
    const currentTag = values.tag;
    
    fallbackSelect.innerHTML = `<option value="">${tHtml("routing_opt_no_fallback", "Без резервного маршрута")}</option>`;
    (allObs || []).forEach(o => {
        if (o.tag && o.tag !== "api" && o.tag !== currentTag) {
            const opt = document.createElement("option");
            opt.value = o.tag;
            opt.textContent = `${o.remark || o.tag} (${o.tag})`;
            if (values.fallback_outbound === o.tag) {
                opt.selected = true;
            }
            fallbackSelect.appendChild(opt);
        }
    });
    enhanceAllSelects(fallbackSelect.parentElement);
}

export function getCurrentOutboundValues() {
    return currentOutboundValues;
}

export function setCurrentOutboundValues(newValues, { replace = false } = {}) {
    currentOutboundValues = replace ? { ...newValues } : { ...currentOutboundValues, ...newValues };
}

