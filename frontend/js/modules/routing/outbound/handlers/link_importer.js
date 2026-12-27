import { apiFetch } from "../../../../api.js";
import { showToast } from "../../../../ui.js";
import { t } from "../../../../i18n.js";
import { applyImportedOutboundToModal, getCurrentOutboundValues } from "../modal_manager.js";
import { outboundsCache } from "../table_render.js";
import { ui } from "../../../../../facade/index.js";

const SUPPORTED_SCHEMES = [
    "vless://", "vmess://", "trojan://", "ss://", "socks://", "socks5://",
    "http://", "https://", "hysteria2://", "hy2://", "hysteria://",
    "wireguard://", "wg://", "tuic://", "shadowtls://", "anytls://",
    "naive+https://", "naive+quic://", "naive://"
];

const PROTOCOL_ALIASES = {
    ss: "shadowsocks",
    wg: "wireguard",
    socks5: "socks",
    hy2: "hysteria2",
    hysteria: "hysteria2",
};

function defaultSecurityForProtocol(proto) {
    if (proto === "vless") return "reality";
    if (["hysteria2", "hysteria1", "trojan", "tuic", "anytls", "naive"].includes(proto)) return "tls";
    if (proto === "shadowtls") return "shadowtls";
    return "none";
}

function defaultNetworkForProtocol(proto, rawObj) {
    if (rawObj.network || rawObj.type) return rawObj.network || rawObj.type;
    if (["hysteria2", "hysteria1", "tuic"].includes(proto)) return "quic";
    if (proto === "naive" && rawObj.quic) return "quic";
    return "tcp";
}

export function bindLinkImporterListener() {
    const importLinkInput = ui.el("outboundModal.importLink");
    if (!importLinkInput) return;

    let importRequestSeq = 0;

    async function processImportLink(rawVal, { notifyUnsupported = false } = {}) {
        const val = String(rawVal || "").trim();
        if (!val) return;

        const lowerVal = val.toLowerCase();
        if (!SUPPORTED_SCHEMES.some(prefix => lowerVal.startsWith(prefix))) {
            if (notifyUnsupported) {
                showToast(t("routing_modal_import_error", "Не удалось распознать ссылку. Проверьте формат."), "error");
            }
            return;
        }

        const seq = ++importRequestSeq;
        let parsed = null;
        try {
            const res = await apiFetch("/api/routing/outbounds/parse-link", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ link: val })
            });
            if (seq !== importRequestSeq) return;
            if (res && res.success && res.obj) {
                const obj = res.obj;
                const rawProto = String(obj.protocol || "").toLowerCase();
                const proto = PROTOCOL_ALIASES[rawProto] || rawProto;

                const hopPort = obj.portHopping || obj.hop || obj.ports || obj.mport || "";
                const username = obj.username || obj.user || "";
                const password = obj.password || obj.shadowTlsPassword || obj.uuid || "";
                const obfs = obj.obfs || obj.obfsType || obj.obfs_type || "";
                parsed = {
                    protocol: proto,
                    remark: obj.name || obj.remark || `${proto.toUpperCase()} Proxy`,
                    tag: `${proto}-${(obj.address || "out").replace(/[^a-zA-Z0-9]/g, "-").toLowerCase()}`,
                    host: obj.address || "",
                    port: hopPort || obj.port || 443,
                    uuid: obj.uuid || "",
                    username,
                    user: username,
                    password,
                    userPass: obj.password || obj.shadowTlsPassword || "",
                    security: obj.security || defaultSecurityForProtocol(proto),
                    sni: obj.sni || obj.shadowTlsSni || "",
                    publicKey: obj.publicKey || "",
                    shortId: obj.shortId || "",
                    spiderX: obj.spiderX || "",
                    fingerprint: obj.fingerprint || "chrome",
                    alpn: obj.alpn ? (Array.isArray(obj.alpn) ? obj.alpn.join(",") : obj.alpn) : "",
                    flow: obj.flow || "",
                    encryption: obj.encryption || "",
                    alterId: obj.alterId ?? 0,
                    method: obj.method || "2022-blake3-aes-128-gcm",
                    allowInsecure: Boolean(obj.allowInsecure || obj.insecure || obj.allow_insecure),
                    disableSni: Boolean(obj.disableSni || obj.disable_sni),
                    upMbps: parseInt(obj.upMbps || obj.bandwidthUp || obj.up || 100, 10) || 100,
                    downMbps: parseInt(obj.downMbps || obj.bandwidthDown || obj.down || 100, 10) || 100,
                    obfs,
                    obfsType: obfs,
                    obfsPassword: obj.obfsPassword || obj.obfs_password || "",
                    pinnedPeerCertSha256: obj.pinnedPeerCertSha256 || obj.pinSHA256 || obj.pin_sha256 || "",
                    network: defaultNetworkForProtocol(proto, obj),
                    headerType: obj.headerType || obj.header_type || "",
                    portHopping: hopPort || "",
                    hopInterval: obj.hopInterval || obj.hop_interval || "",
                    fastOpen: Boolean(obj.fastOpen || obj.fast_open),
                    lazy: Boolean(obj.lazy),
                    quic: Boolean(obj.quic),
                    congestionControl: obj.congestionControl || obj.congestion_control || "",
                    udpRelayMode: obj.udpRelayMode || obj.udp_relay_mode || "",
                    zeroRttHandshake: Boolean(obj.zeroRttHandshake || obj.zero_rtt_handshake || obj.zeroRtt),
                    shadowTlsVersion: String(obj.shadowTlsVersion || obj.version || "3"),
                    path: obj.path || "",
                    wsHost: obj.host || obj.wsHost || "",
                    serviceName: obj.serviceName || "",
                    privateKey: obj.privateKey || obj.secretKey || "",
                    peerPublicKey: obj.peerPublicKey || "",
                    preSharedKey: obj.preSharedKey || "",
                    localAddress: obj.localAddress || (Array.isArray(obj.address) ? obj.address.join(",") : ""),
                    mtu: obj.mtu || 1420,
                    reserved: obj.reserved ? (Array.isArray(obj.reserved) ? obj.reserved.join(",") : obj.reserved) : "",
                    mldsa65Verify: obj.mldsa65Verify || "",
                    echConfigList: obj.echConfigList || "",
                    enable: true
                };
            }
        } catch (err) {
            console.warn("Failed to parse via sentinel-core:", err);
        }

        if (seq !== importRequestSeq) return;

        if (parsed && parsed.protocol) {
            const editingIdRaw = ui.getValue("outboundModal.id");
            const editingId = editingIdRaw ? parseInt(editingIdRaw, 10) : null;
            const existingVals = getCurrentOutboundValues() || {};

            let targetTag = parsed.tag;
            let targetRemark = parsed.remark;

            if (editingId) {
                if (existingVals.tag) targetTag = existingVals.tag;
                if (existingVals.remark) targetRemark = existingVals.remark;
            }

            if (Array.isArray(outboundsCache) && outboundsCache.length > 0) {
                const isTagTaken = (candidate) => outboundsCache.some(ob => (!editingId || ob.id !== editingId) && ob.tag === candidate);
                if (isTagTaken(targetTag)) {
                    let counter = 2;
                    let candidate = `${targetTag}-${counter}`;
                    while (isTagTaken(candidate)) {
                        counter++;
                        candidate = `${targetTag}-${counter}`;
                    }
                    targetTag = candidate;
                }
            }

            parsed.tag = targetTag;
            parsed.remark = targetRemark;

            let autoPinned = false;
            let autoPinFailed = false;
            const isQuicProtocol = ["hysteria2", "hysteria1", "tuic"].includes(parsed.protocol);
            if (!isQuicProtocol && parsed.allowInsecure && !parsed.pinnedPeerCertSha256 && parsed.host) {
                try {
                    const pinRes = await apiFetch("/api/routing/outbounds/fetch-cert-pin", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            address: parsed.host,
                            port: parsed.port || 443,
                            sni: parsed.sni || parsed.host
                        })
                    });
                    if (seq !== importRequestSeq) return;
                    if (pinRes && pinRes.success && pinRes.pinSha256) {
                        parsed.pinnedPeerCertSha256 = pinRes.pinSha256;
                        parsed.allowInsecure = false;
                        autoPinned = true;
                    } else {
                        autoPinFailed = true;
                    }
                } catch (_pinErr) {
                    autoPinFailed = true;
                }
            }

            if (seq !== importRequestSeq) return;

            if (editingId && existingVals.fallback_outbound) {
                parsed.fallback_outbound = existingVals.fallback_outbound;
                parsed.fallback_strategy = existingVals.fallback_strategy || "priority";
                parsed.health_check_interval = existingVals.health_check_interval || 30;
            }

            await applyImportedOutboundToModal(parsed);

            if (autoPinned) {
                showToast(t("routing_link_import_pin_auto", "Ссылка импортирована, SHA-256 сертификата получен автоматически"));
            } else if (autoPinFailed) {
                showToast(t("routing_link_import_pin_manual", "Ссылка импортирована, не удалось авто-получить SHA-256 сертификата — проверьте вручную"), "warning");
            } else {
                showToast(t("routing_link_imported_success", "Ссылка успешно импортирована из ядра!"));
            }
        } else {
            showToast(t("routing_link_parse_failed", "Не удалось распознать ссылку"), "error");
        }
    }

    importLinkInput.addEventListener("input", async (e) => {
        await processImportLink(e.target.value);
    });

    const pasteLinkBtn = ui.el("outboundModal.pasteLinkBtn");
    if (pasteLinkBtn) {
        pasteLinkBtn.addEventListener("click", async () => {
            const clip = (typeof navigator !== "undefined" && navigator.clipboard) ? navigator.clipboard : null;
            if (!clip || typeof clip.readText !== "function") {
                importLinkInput.focus();
                showToast(t("routing_clipboard_permission_denied", "Нет доступа к буферу обмена — вставьте ссылку вручную (Ctrl+V)"), "warning");
                return;
            }
            try {
                const clipText = await clip.readText();
                const trimmed = String(clipText || "").trim();
                if (!trimmed) {
                    importLinkInput.focus();
                    showToast(t("routing_clipboard_empty", "Буфер обмена пуст"), "warning");
                    return;
                }
                importLinkInput.value = trimmed;
                await processImportLink(trimmed, { notifyUnsupported: true });
            } catch (_clipErr) {
                importLinkInput.focus();
                showToast(t("routing_clipboard_permission_denied", "Нет доступа к буферу обмена — вставьте ссылку вручную (Ctrl+V)"), "warning");
            }
        });
    }
}
