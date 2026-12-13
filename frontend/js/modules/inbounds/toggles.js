import {
    switchInboundModalTab,
    inboundFormValues,
    setInboundFormValues,
} from "./state.js";
import {
    renderDynamicInboundForm,
    normalizeEngineId,
    isSupportedByEngine,
    coerceSchemaFieldValue,
    getByPath,
    setByPath,
} from "./schema-renderer.js";
import { apiFetch } from "../../api.js";
import { ui } from "../../../facade/index.js";
import { discardPendingInboundCertDrafts } from "./cert_drafts.js";

let cachedCapabilitiesSchema = null;

const CORE_TO_ENGINE_ID = {
    xray: "xray-core",
    "xray-core": "xray-core",
    singbox: "sing-box",
    "sing-box": "sing-box",
    hysteria: "hysteria2",
    hysteria2: "hysteria2",
};

const ENGINE_TO_CORE_VALUE = {
    "xray-core": "xray",
    "sing-box": "singbox",
    hysteria2: "hysteria",
};

export function toSchemaEngineId(coreVal) {
    const k = String(coreVal || "").trim().toLowerCase();
    return CORE_TO_ENGINE_ID[k] || normalizeEngineId(k) || "xray-core";
}

export function toPanelCoreValue(engineId) {
    const norm = normalizeEngineId(engineId);
    return ENGINE_TO_CORE_VALUE[norm] || engineId || "xray";
}

export async function fetchCapabilitiesSchema() {
    if (!cachedCapabilitiesSchema) {
        try {
            const res = await apiFetch("/api/v1/schema/capabilities");
            if (res && res.success && res.obj) {
                cachedCapabilitiesSchema = res.obj;
            }
        } catch (e) {
            console.warn("Failed to fetch capabilities schema:", e);
        }
    }
    return cachedCapabilitiesSchema;
}

const SINGBOX_DEFAULT_PROTOCOLS = new Set([
    "tuic",
    "shadowtls",
    "anytls",
    "mixed",
    "naive",
    "direct",
    "redirect",
    "tproxy",
    "hysteria1",
]);

function defaultCoreForInbound(proto) {
    const p = String(proto || "").toLowerCase();
    if (p === "hysteria2") return "hysteria";
    if (SINGBOX_DEFAULT_PROTOCOLS.has(p)) return "singbox";
    return "xray";
}

function getProtocolCapability(schema, proto) {
    if (!schema || !schema.protocols) return null;
    const p = String(proto || "").toLowerCase();
    if (p === "tunnel" && schema.protocols["dokodemo-door"]) {
        return schema.protocols["dokodemo-door"];
    }
    if (p === "wg" && schema.protocols.wireguard) {
        return schema.protocols.wireguard;
    }
    return schema.protocols[p] || null;
}

export async function populateInboundProtocolOptions() {
    const protoSelect = ui.el("inboundModal.protocol");
    if (!protoSelect) return;

    const schema = await fetchCapabilitiesSchema();
    if (!schema || !schema.protocols || Object.keys(schema.protocols).length === 0) {
        return;
    }

    const order = [
        "vless", "vmess", "trojan", "shadowsocks", "wireguard",
        "anytls", "tuic", "shadowtls", "naive", "mixed",
        "socks", "http", "dokodemo-door", "direct", "redirect", "tproxy", "tun", "masque",
        "hysteria", "hysteria1", "hysteria2",
    ];
    const allKeys = [
        ...order.filter((k) => schema.protocols[k]),
        ...Object.keys(schema.protocols).filter((k) => !order.includes(k)).sort(),
    ];
    const prevVal = protoSelect.value || "vless";
    const curOpts = Array.from(protoSelect.options || []).map((o) => o.value);
    const same = curOpts.length === allKeys.length && curOpts.every((v, i) => v === allKeys[i]);
    if (!same) {
        protoSelect.innerHTML = "";
        allKeys.forEach((pk) => {
            const cap = schema.protocols[pk];
            const opt = document.createElement("option");
            opt.value = pk;
            opt.textContent = (cap && cap.displayName) || pk.toUpperCase();
            protoSelect.appendChild(opt);
        });
        if (allKeys.includes(prevVal)) {
            protoSelect.value = prevVal;
        } else if (allKeys.length > 0) {
            protoSelect.value = allKeys[0];
        }
    }
}

function syncDefaultsIntoValues(cap, activeEngine, vals, resetInvalidSelects = false) {
    if (!cap || !Array.isArray(cap.tabDefinitions)) return;

    if (vals.port === undefined || vals.port === null || resetInvalidSelects) {
        if (cap.defaultPort !== undefined && (resetInvalidSelects || vals.port === undefined)) {
            vals.port = cap.defaultPort;
        }
    }

    cap.tabDefinitions
        .filter((tab) => isSupportedByEngine(tab.supportedEngines, activeEngine))
        .forEach((tab) => {
            (tab.groups || [])
                .filter((g) => isSupportedByEngine(g.supportedEngines, activeEngine))
                .forEach((group) => {
                    (group.fields || [])
                        .filter((f) => isSupportedByEngine(f.supportedEngines, activeEngine))
                        .forEach((field) => {
                            if (!field.targetField || field.targetField === "port" || field.targetField === "protocol" || field.targetField === "core") {
                                return;
                            }
                            const existing = getByPath(vals, field.targetField);
                            if (field.type === "select" && Array.isArray(field.options) && field.options.length > 0) {
                                const allowedOpts = field.options
                                    .filter((o) => isSupportedByEngine(o.supportedEngines, activeEngine))
                                    .map((o) => String(o.value ?? ""));
                                if (allowedOpts.length > 0 && (existing === undefined || (resetInvalidSelects && !allowedOpts.includes(String(existing))))) {
                                    const defOpt = (field.default !== undefined && allowedOpts.includes(String(field.default)))
                                        ? field.default
                                        : allowedOpts[0];
                                    setByPath(vals, field.targetField, coerceSchemaFieldValue(field, defOpt));
                                } else if (existing !== undefined) {
                                    const coerced = coerceSchemaFieldValue(field, existing);
                                    if (coerced !== existing) {
                                        setByPath(vals, field.targetField, coerced);
                                    }
                                }
                            } else if (existing === undefined && field.default !== undefined) {
                                setByPath(vals, field.targetField, coerceSchemaFieldValue(field, field.default));
                            }
                        });
                });
        });

    if (cap.defaultTransport && !getByPath(vals, "streamSettings.network")) {
        setByPath(vals, "streamSettings.network", cap.defaultTransport);
    }
    if (cap.defaultSecurity && !getByPath(vals, "streamSettings.security")) {
        setByPath(vals, "streamSettings.security", cap.defaultSecurity);
    }
}

export function enforceMutualExclusions(vals = inboundFormValues) {
    const formContainer = ui.el("inboundModal.formTabsContainer");
    if (!formContainer || typeof formContainer.querySelector !== "function") return;

    const proto = String(vals.protocol || ui.getValue("inboundModal.protocol") || "").toLowerCase();
    if (proto !== "vless") return;

    const dec = String(getByPath(vals, "settings.decryption") || "none").trim();
    const fallbacks = getByPath(vals, "settings.fallbacks");
    const hasDecryption = dec !== "" && dec.toLowerCase() !== "none";
    const hasFallbacks = Array.isArray(fallbacks) && fallbacks.length > 0;

    const decInput = formContainer.querySelector('[data-target-field="settings.decryption"]');
    if (decInput) decInput.disabled = hasFallbacks && !hasDecryption;

    const fbGroup = formContainer.querySelector("#vless_fallbacks")?.closest(".settings-group-card");
    if (fbGroup) {
        fbGroup.style.opacity = hasDecryption ? "0.55" : "";
        fbGroup.querySelectorAll("input, select, button").forEach((el) => {
            el.disabled = hasDecryption;
        });
    }
}

export function updateFormToggles() {
    enforceMutualExclusions(inboundFormValues);
}

export async function updateCoreOptions(proto) {
    const coreSelect = ui.el("inboundModal.core");
    if (!coreSelect) return;

    try {
        const schema = await fetchCapabilitiesSchema();
        const cap = getProtocolCapability(schema, proto);
        if (schema && cap && Array.isArray(cap.supportedEngines) && cap.supportedEngines.length > 0) {
            const newOptions = [];
            (schema.engines || []).forEach((eng) => {
                const engId = eng.id;
                const val = toPanelCoreValue(engId);
                if (cap.supportedEngines.includes(engId) || cap.supportedEngines.includes(val)) {
                    newOptions.push({ name: eng.name, val });
                }
            });

            if (newOptions.length === 0) return;

            const currentOpts = Array.from(coreSelect.options || []).map((o) => o.value);
            const newOptVals = newOptions.map((o) => o.val);
            const isSame = currentOpts.length === newOptVals.length && currentOpts.every((v, i) => v === newOptVals[i]);

            if (!isSame) {
                const previousVal = coreSelect.value || inboundFormValues.core;
                coreSelect.innerHTML = "";
                newOptions.forEach((opt) => {
                    const oEl = document.createElement("option");
                    oEl.value = opt.val;
                    oEl.textContent = opt.name;
                    coreSelect.appendChild(oEl);
                });
                if (newOptVals.includes(previousVal)) {
                    coreSelect.value = previousVal;
                } else if (coreSelect.options.length > 0) {
                    coreSelect.value = coreSelect.options[0].value;
                }
                inboundFormValues.core = coreSelect.value;
            }
        }
    } catch (e) {
        console.warn("Error updating core options from schema:", e);
    }
}

export async function updateTabVisibility(proto, activeTabId = "basic") {
    await renderInboundSchemaForm(proto, { activeTabId });
}

export async function renderInboundSchemaForm(proto, options = {}) {
    const {
        coreOverride = null,
        activeTabId = null,
        resetInvalidSelects = false,
    } = options;

    const schema = await fetchCapabilitiesSchema();
    const cap = getProtocolCapability(schema, proto);
    if (!cap || !Array.isArray(cap.tabDefinitions) || cap.tabDefinitions.length === 0) {
        return;
    }

    const coreVal = coreOverride !== null
        ? coreOverride
        : String(ui.getValue("inboundModal.core") || inboundFormValues.core || defaultCoreForInbound(proto));
    const activeEngine = toSchemaEngineId(coreVal);

    if (!inboundFormValues || typeof inboundFormValues !== "object") {
        setInboundFormValues({});
    }
    inboundFormValues.protocol = proto;
    inboundFormValues.core = coreVal;

    syncDefaultsIntoValues(cap, activeEngine, inboundFormValues, resetInvalidSelects);

    const portEl = ui.el("inboundModal.port");
    if (resetInvalidSelects && portEl && cap.defaultPort !== undefined) {
        ui.setValue("inboundModal.port", cap.defaultPort);
    }

    const panelsContainer = ui.el("inboundModal.schemaPanels");
    const basicExtra = ui.el("inboundModal.basicExtraContainer");
    const tabsContainer = ui.el("inboundModal.tabsContainer");

    const activeBtn = (tabsContainer && typeof tabsContainer.querySelector === "function")
        ? tabsContainer.querySelector(".modal-tab-btn.active")
        : null;
    let nextTab = activeTabId || (activeBtn ? activeBtn.getAttribute("data-tab") : "basic") || "basic";

    const visibleTabs = renderDynamicInboundForm(
        panelsContainer,
        basicExtra,
        tabsContainer,
        cap.tabDefinitions,
        inboundFormValues,
        {
            activeEngine,
            activeTabId: nextTab,
            onTabClick: (tabId) => switchInboundModalTab(tabId),
            onFieldChange: () => updateFormToggles(),
        }
    );

    if (Array.isArray(visibleTabs) && visibleTabs.length > 0 && !visibleTabs.some((t) => t.id === nextTab)) {
        nextTab = "basic";
    }

    switchInboundModalTab(nextTab);
    updateFormToggles();
}

export async function syncInboundOptionsFromSchema(proto, coreOverride = null) {
    await renderInboundSchemaForm(proto, { coreOverride, resetInvalidSelects: true });
}

export async function handleProtocolChange(proto, options = {}) {
    const { preserveValues = false } = options;
    const normProto = String(proto || "vless").toLowerCase();

    if (!preserveValues) {
        discardPendingInboundCertDrafts();
        const remark = String(ui.getValue("inboundModal.remark") || "");
        const total = parseFloat(ui.getValue("inboundModal.totalLimit")) || 0;
        const expiryTime = String(ui.getValue("inboundModal.expiryTime") || "");
        setInboundFormValues({
            remark,
            protocol: normProto,
            core: defaultCoreForInbound(normProto),
            settings: {},
            streamSettings: {},
            sniffing: {
                enabled: true,
                destOverride: ["http", "tls", "quic"],
                routeOnly: true,
            },
            total: total * 1024 * 1024 * 1024,
            expiryTime: expiryTime ? new Date(expiryTime).getTime() : 0,
        });
    } else {
        inboundFormValues.protocol = normProto;
    }

    await populateInboundProtocolOptions();
    await updateCoreOptions(normProto);
    await renderInboundSchemaForm(normProto, {
        activeTabId: "basic",
        resetInvalidSelects: !preserveValues,
    });
}
