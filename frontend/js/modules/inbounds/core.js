import { apiFetch } from "../../api.js";
import { showToast } from "../../ui.js";
import { t } from "../../i18n.js";
import { switchActiveSchemaTab, getByPath, setByPath } from "./schema-renderer.js";
import {
    getPendingCertDrafts,
    clearPendingCertDrafts,
    discardCertDraftPaths,
    discardPendingInboundCertDrafts,
} from "./cert_drafts.js";
import {
    updateFormToggles,
    handleProtocolChange,
    populateInboundProtocolOptions,
    renderInboundSchemaForm,
} from "./toggles.js";
import { validateInboundForm } from "./validation.js";
import { ui } from "../../../facade/index.js";
import {
    editInboundId,
    originalClients,
    inboundFormValues,
    setEditInboundId,
    setOriginalClients,
    setInboundFormValues,
    generateRandomPassword,
    registerTabSwitchHandler,
} from "./state.js";

export { editInboundId, originalClients, setEditInboundId, setOriginalClients, generateRandomPassword };

const COMMA_ARRAY_PATHS = [
    "streamSettings.realitySettings.serverNames",
    "streamSettings.realitySettings.shortIds",
    "streamSettings.tlsSettings.alpn",
    "streamSettings.tlsSettings.curves",
    "streamSettings.tlsSettings.clientCertificatePath",
    "streamSettings.tlsSettings.clientCertificate",
    "streamSettings.tlsSettings.certificate",
    "streamSettings.tlsSettings.key",
    "streamSettings.tlsSettings.acme.domains",
    "streamSettings.tlsSettings.certificatePublicKeySha256",
    "streamSettings.hysteria.acmeDomains",
    "streamSettings.httpSettings.host",
    "streamSettings.tcpSettings.header.request.path",
    "streamSettings.tcpSettings.header.request.headers.Host",
    "settings.DNS",
    "settings.address",
    "settings.padding_scheme",
    "settings.route_address",
    "settings.route_exclude_address",
];

function deepClone(obj) {
    return JSON.parse(JSON.stringify(obj || {}));
}

function normalizeArrayPaths(payload) {
    const proto = String(payload.protocol || "").toLowerCase();
    for (const p of COMMA_ARRAY_PATHS) {
        const cur = getByPath(payload, p);
        if (typeof cur === "string") {
            const list = cur.split(",").map((s) => s.trim()).filter(Boolean);
            setByPath(payload, p, list);
        }
    }
    if (proto === "masque") {
        const addr = getByPath(payload, "settings.address");
        if (typeof addr === "string") {
            setByPath(payload, "settings.address", addr.split(",").map((s) => s.trim()).filter(Boolean));
        }
    }
    if (proto === "vless") {
        const dec = String(getByPath(payload, "settings.decryption") || "none").trim();
        if (dec && dec.toLowerCase() !== "none") {
            if (payload.settings) delete payload.settings.fallbacks;
        }
    }
    const rawXver = getByPath(payload, "streamSettings.realitySettings.xver");
    if (rawXver !== undefined && rawXver !== null && typeof rawXver !== "number") {
        const parsedXver = parseInt(String(rawXver).trim(), 10);
        setByPath(payload, "streamSettings.realitySettings.xver", Number.isFinite(parsedXver) ? parsedXver : 0);
    }
    if (proto === "hysteria2" && payload.core !== "singbox" && payload.core !== "sing-box") {
        const hyst = getByPath(payload, "streamSettings.hysteria");
        if (hyst && typeof hyst === "object") {
            delete hyst.mode;
            const obfsType = String(hyst.obfsType || "").trim().toLowerCase();
            if (obfsType === "none") {
                hyst.obfsPassword = "";
            } else if (!obfsType && hyst.obfsPassword) {
                hyst.obfsType = "salamander";
            }
            const mv = String(hyst.masqValue || "").trim();
            if ((hyst.masqType || "proxy") === "proxy" && mv && !mv.startsWith("http://") && !mv.startsWith("https://")) {
                hyst.masqValue = `https://${mv}`;
            }
        }
    }
}

export function switchInboundModalTab(tabName) {
    const tabsContainer = ui.el("inboundModal.tabsContainer");
    const requestedBtn = (tabsContainer && typeof tabsContainer.querySelector === "function")
        ? tabsContainer.querySelector(`[data-tab="${tabName}"]`)
        : null;
    if (tabsContainer && !requestedBtn) {
        tabName = "basic";
    }
    const activeTabBtn = (tabsContainer && typeof tabsContainer.querySelector === "function")
        ? tabsContainer.querySelector(".modal-tab-btn.active")
        : null;
    const currentTab = activeTabBtn ? activeTabBtn.getAttribute("data-tab") : "basic";

    if (currentTab === "advanced" && tabName !== "advanced") {
        const rawVal = String(ui.getValue("inboundModal.jsonEditor") || "").trim();
        if (rawVal) {
            try {
                const parsed = JSON.parse(rawVal);
                populateFormFromJson(parsed);
            } catch (err) {
                showToast(t("invalid_json_toast", "Неверный формат JSON!") + " " + err.message, "error");
                return false;
            }
        }
    }

    if (tabName === "advanced" && currentTab !== "advanced") {
        const payload = serializeFormToJson();
        ui.setValue("inboundModal.jsonEditor", JSON.stringify(payload, null, 2));
    }

    switchActiveSchemaTab(tabsContainer, tabName);

    try {
        updateFormToggles();
    } catch (e) {
        console.warn("updateFormToggles on tab switch error:", e);
    }

    return true;
}

registerTabSwitchHandler(switchInboundModalTab);

export function serializeFormToJson() {
    const base = deepClone(inboundFormValues);
    const remark = String(ui.getValue("inboundModal.remark") || "");
    const rawPort = parseInt(ui.getValue("inboundModal.port"), 10);
    const port = Number.isNaN(rawPort) ? 0 : rawPort;
    const protocol = String(ui.getValue("inboundModal.protocol") || base.protocol || "vless");
    const singboxOnlyProtos = ["tuic", "shadowtls", "anytls", "mixed", "naive", "direct", "redirect", "tproxy", "hysteria1"];
    const fallbackCore = protocol.toLowerCase() === "hysteria2"
        ? "hysteria"
        : (singboxOnlyProtos.includes(protocol.toLowerCase()) ? "singbox" : "xray");
    const core = String(ui.getValue("inboundModal.core") || base.core || fallbackCore);
    const totalGB = parseFloat(ui.getValue("inboundModal.totalLimit")) || 0;
    const total = Math.round(totalGB * 1024 * 1024 * 1024);

    const expiryTimeInput = String(ui.getValue("inboundModal.expiryTime") || "");
    const expiryTime = expiryTimeInput ? new Date(expiryTimeInput).getTime() : 0;

    const settings = (base.settings && typeof base.settings === "object") ? base.settings : {};
    if (!["wireguard", "wg", "tun", "dokodemo-door", "tunnel", "direct", "redirect", "tproxy"].includes(protocol.toLowerCase())) {
        if (Array.isArray(originalClients) && originalClients.length > 0) {
            settings.clients = originalClients;
        } else if (!Array.isArray(settings.clients)) {
            settings.clients = [];
        }
    }

    const payload = {
        remark,
        port,
        protocol,
        core,
        settings,
        streamSettings: (base.streamSettings && typeof base.streamSettings === "object") ? base.streamSettings : {},
        sniffing: (base.sniffing && typeof base.sniffing === "object") ? base.sniffing : { enabled: true, destOverride: ["http", "tls", "quic"] },
        total,
        expiryTime,
    };

    normalizeArrayPaths(payload);
    return payload;
}

export async function populateFormFromJson(payload) {
    if (!payload || typeof payload !== "object") return;

    const protocol = payload.protocol || "vless";
    const singboxOnly = ["tuic", "shadowtls", "anytls", "mixed", "naive", "direct", "redirect", "tproxy", "hysteria1"];
    const coreVal = payload.core || (protocol === "hysteria2" ? "hysteria" : (singboxOnly.includes(String(protocol || "").toLowerCase()) ? "singbox" : "xray"));

    if (payload.remark !== undefined) ui.setValue("inboundModal.remark", payload.remark || "");
    if (payload.port !== undefined) ui.setValue("inboundModal.port", payload.port ?? 0);
    if (payload.protocol !== undefined) ui.setValue("inboundModal.protocol", protocol);
    if (payload.core !== undefined) ui.setValue("inboundModal.core", coreVal);

    if (payload.total !== undefined) {
        ui.setValue("inboundModal.totalLimit", payload.total ? (payload.total / (1024 * 1024 * 1024)) : 0);
    }
    if (payload.expiryTime !== undefined) {
        if (payload.expiryTime > 0) {
            const date = new Date(payload.expiryTime);
            const pad = (num) => String(num).padStart(2, "0");
            const formatted = `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
            ui.setValue("inboundModal.expiryTime", formatted);
        } else {
            ui.setValue("inboundModal.expiryTime", "");
        }
    }

    const hydrated = deepClone({
        remark: payload.remark || "",
        port: payload.port ?? 0,
        protocol,
        core: coreVal,
        settings: payload.settings || {},
        streamSettings: payload.streamSettings || {},
        sniffing: payload.sniffing || { enabled: true, destOverride: ["http", "tls", "quic"] },
        total: payload.total || 0,
        expiryTime: payload.expiryTime || 0,
    });
    if (hydrated.streamSettings && hydrated.streamSettings.hysteria) {
        const hy = hydrated.streamSettings.hysteria;
        if (!hy.obfsType) {
            hy.obfsType = hy.obfsPassword ? "salamander" : "";
        }
        if (hy.mode === "obfs" && !hy.masqType) {
            hy.masqType = "none";
        }
        if (hy.masqType === "status" && !hy.masqStatusCode && hy.masqValue) {
            const parsedCode = parseInt(hy.masqValue, 10);
            if (!isNaN(parsedCode) && parsedCode > 0) hy.masqStatusCode = parsedCode;
            hy.masqType = "string";
        }
        delete hy.mode;
    }

    setInboundFormValues(hydrated);
    if (hydrated.settings && Array.isArray(hydrated.settings.clients)) {
        setOriginalClients(hydrated.settings.clients);
    }

    await handleProtocolChange(protocol, { preserveValues: true });
    ui.setValue("inboundModal.core", coreVal);
    await renderInboundSchemaForm(protocol, { coreOverride: coreVal, activeTabId: "basic" });
    updateFormToggles();
}

export async function handleInboundFormSubmit(e, loadInboundsCallback) {
    e.preventDefault();

    const advBtn = ui.el("inboundModal.tabAdvancedBtn");
    const advancedTabActive = Boolean(advBtn && advBtn.classList && advBtn.classList.contains("active"));

    let payload;
    if (advancedTabActive) {
        const rawJson = String(ui.getValue("inboundModal.jsonEditor") || "");
        try {
            payload = JSON.parse(rawJson);
        } catch (err) {
            showToast(t("invalid_json_toast", "Неверный формат JSON!") + " " + err.message, "error");
            return;
        }
    } else {
        payload = serializeFormToJson();
        if (!(await validateInboundForm(payload))) {
            return;
        }
    }

    if (editInboundId !== null) {
        payload.settings = payload.settings || {};
        if (!["wireguard", "wg", "tun", "dokodemo-door", "tunnel", "direct", "redirect", "tproxy"].includes((payload.protocol || "").toLowerCase())) {
            payload.settings.clients = originalClients;
        }
    }

    const { remark, port, protocol, core, settings, streamSettings, sniffing, total, expiryTime } = payload;

    let res;
    if (editInboundId !== null) {
        res = await apiFetch(`/panel/api/inbounds/update/${editInboundId}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ remark, port, protocol, core, settings, streamSettings, sniffing, enable: 1, total, expiryTime }),
        });
    } else {
        res = await apiFetch("/api/inbounds/create", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ remark, port, protocol, core, settings, streamSettings, sniffing, total, expiryTime }),
        });
    }

    if (res && res.success) {
        const savedPaths = new Set();
        const savedCerts = getByPath(payload, "streamSettings.tlsSettings.certificates");
        if (Array.isArray(savedCerts)) {
            savedCerts.forEach((c) => {
                if (c && typeof c === "object") {
                    if (c.certificateFile) savedPaths.add(String(c.certificateFile));
                    if (c.keyFile) savedPaths.add(String(c.keyFile));
                }
            });
        }
        const unusedDrafts = getPendingCertDrafts().filter((p) => !savedPaths.has(p));
        clearPendingCertDrafts();
        if (unusedDrafts.length > 0) {
            discardCertDraftPaths(unusedDrafts);
        }
        ui.closeModal("inboundModal.root");
        if (editInboundId !== null) {
            showToast(t("inbound_updated_toast", "Подключение успешно обновлено!"));
            setEditInboundId(null);
        } else {
            showToast(t("inbound_created_toast", "Подключение успешно создано!"));
        }
        if (res.custom_xray_warning) {
            showToast(t("inbound_custom_xray_sync_warn", "Активен кастомный конфиг Xray: системный SOCKS-мост синхронизирован, но ваши ручные правила маршрутизации не перезаписываются."), "info");
        }
        loadInboundsCallback();
    } else {
        const errMsg = (res && (res.msg || res.error))
            ? (res.msg || res.error)
            : (editInboundId !== null
                ? t("inbound_update_error_toast", "Ошибка обновления подключения")
                : t("inbound_create_error_toast", "Ошибка создания подключения"));
        showToast(errMsg, "error");
    }
}

export async function openEditInboundModal(id) {
    await discardPendingInboundCertDrafts();
    const listRes = await apiFetch("/panel/api/inbounds/list");
    if (!listRes || !listRes.success) return;
    const target = listRes.obj.find((x) => x.id === id);
    if (!target) return;

    await populateInboundProtocolOptions();

    setEditInboundId(id);

    ui.setValue("inboundModal.remark", target.remark);
    ui.setValue("inboundModal.port", target.port);
    ui.setValue("inboundModal.protocol", target.protocol);
    ui.setDisabled("inboundModal.protocol", true);

    ui.setText("inboundModal.title", t("inbound_edit_title", "Редактирование подключения"));
    ui.setText("inboundModal.submitBtn", t("client_btn_save", "Сохранить"));

    const settings = JSON.parse(target.settings || "{}");
    const streamSettings = JSON.parse(target.streamSettings || "{}");
    const sniffing = JSON.parse(target.sniffing || "{}");
    const singboxOnly = ["tuic", "shadowtls", "anytls", "mixed", "naive", "direct", "redirect", "tproxy", "hysteria1"];
    const inboundCore = target.core || (target.protocol === "hysteria2" ? "hysteria" : (singboxOnly.includes(String(target.protocol || "").toLowerCase()) ? "singbox" : "xray"));

    setOriginalClients(settings.clients || []);

    await populateFormFromJson({
        remark: target.remark,
        port: target.port,
        protocol: target.protocol,
        core: inboundCore,
        settings,
        streamSettings,
        sniffing,
        total: target.total || 0,
        expiryTime: target.expiryTime || 0,
    });

    ui.openModal("inboundModal.root");
}
