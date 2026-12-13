/**
 * Sentinel Schema-Driven UI Engine
 * Dynamically renders tabs, field groups, inputs, generators, repeatable editors, and conditional visibility
 * for both Inbound and Outbound forms directly from sentinel-core capabilities schema.
 */
import { escapeHtml, t, tHtml } from "../../i18n.js";
import { apiFetch } from "../../api.js";
import { showToast } from "../../ui.js";
import { ui } from "../../../facade/index.js";
import {
    discardCertDraftPaths,
    hasPendingCertDraft,
    isManagedInboundCertPath,
    registerPendingCertDrafts,
} from "./cert_drafts.js";

const OUTBOUND_ID_TO_CONTRACT = {
    "ob-remark": "outboundModal.remark",
    "ob-tag": "outboundModal.tag",
    "ob-host": "outboundModal.host",
    "ob-address": "outboundModal.address",
    "ob-port": "outboundModal.port",
    "ob-sni": "outboundModal.sni",
    "ob-uuid": "outboundModal.uuid",
    "ob-password": "outboundModal.password",
    "ob-security": "outboundModal.security",
    "ob-pbk": "outboundModal.pbk",
    "ob-hysteria-obfs": "outboundModal.hysteriaObfs",
    "ob-obfs-type": "outboundModal.obfsType",
    "ob-obfs-password": "outboundModal.obfsPassword",
    "ob-hysteria-obfs-password": "outboundModal.obfsPassword",
    "ob-pin-sha256": "outboundModal.pinSha256",
    "ob-pinned-sha256": "outboundModal.pinSha256",
    "ob-network": "outboundModal.network",
    "ob-header-type": "outboundModal.headerType",
    "ob-path": "outboundModal.path",
    "ob-ws-host": "outboundModal.wsHost",
    "ob-service-name": "outboundModal.serviceName",
    "ob-fp": "outboundModal.fingerprint",
    "ob-fingerprint": "outboundModal.fingerprint",
    "ob-xhttp-mode": "outboundModal.xhttpMode",
    "ob-grpc-multi-mode": "outboundModal.grpcMultiMode",
    "ob-sid": "outboundModal.shortId",
    "ob-shortid": "outboundModal.shortId",
    "ob-spx": "outboundModal.spiderX",
    "ob-alpn": "outboundModal.alpn",
    "ob-insecure": "outboundModal.allowInsecure",
    "ob-allow-insecure": "outboundModal.allowInsecure",
    "ob-domain-strategy": "outboundModal.domainStrategy",
    "ob-private-key": "outboundModal.privateKey",
    "ob-peer-public-key": "outboundModal.peerPublicKey",
    "ob-local-address": "outboundModal.localAddress",
    "ob-mtu": "outboundModal.mtu",
    "ob-reserved": "outboundModal.reserved",
    "ob-flow": "outboundModal.flow",
    "ob-vless-encryption": "outboundModal.vlessEncryption",
    "ob-alterid": "outboundModal.alterId",
    "ob-up-mbps": "outboundModal.upMbps",
    "ob-down-mbps": "outboundModal.downMbps",
    "ob-port-hopping": "outboundModal.portHopping",
    "ob-tuic-cc": "outboundModal.tuicCc",
    "ob-tuic-udp-relay": "outboundModal.tuicUdpRelay",
    "ob-tuic-zero-rtt": "outboundModal.tuicZeroRtt",
    "ob-shadowtls-version": "outboundModal.shadowTlsVersion",
    "ob-method": "outboundModal.ssMethod",
    "ob-ss-method": "outboundModal.ssMethod",
    "ob-user": "outboundModal.username",
    "ob-username": "outboundModal.username",
    "ob-pass": "outboundModal.userPass",
    "ob-enable": "outboundModal.enable",
    "fallback_outbound": "outboundModal.fallbackOutbound",
    "ob-fallback-outbound": "outboundModal.fallbackOutbound",
    "backup_outbounds": "outboundModal.backupOutbounds",
    "fallback_strategy": "outboundModal.fallbackStrategy",
    "health_check_interval": "outboundModal.healthCheckInterval",
    "health_check_url": "outboundModal.healthCheckUrl",
};

// Comma-separated UI text fields stored natively as arrays in Xray/Sing-box JSON
const COMMA_ARRAY_FIELD_IDS = new Set([
    "serverNames",
    "shortIds",
    "tls_alpn",
    "tls_curves",
    "h2_host",
    "tcp_http_host",
    "tcp_http_path",
    "masque_address",
    "tun_dns",
    "sb_acme_domains",
    "sb_tls_client_cert_path",
    "sb_tls_client_cert_pem",
    "sb_tls_cert_pem",
    "sb_tls_key_pem",
    "sb_ech_config",
    "sb_ech_key",
    "sb_spki_sha256",
    "sb_ob_spki_sha256",
    "sb_ob_ech_config",
    "sb_ob_tls_cert_pem",
    "sb_ob_tls_client_cert_pem",
    "sb_ob_tls_client_key_pem",
    "tun_address",
    "tun_route_address",
    "tun_route_exclude_address",
    "anytls_padding_scheme",
]);

const COMMA_ARRAY_PATHS = new Set([
    "streamSettings.realitySettings.serverNames",
    "streamSettings.realitySettings.shortIds",
    "settings.address",
    "settings.padding_scheme",
    "settings.route_address",
    "settings.route_exclude_address",
    "streamSettings.tlsSettings.clientCertificatePath",
    "streamSettings.tlsSettings.clientCertificate",
    "streamSettings.tlsSettings.certificate",
    "streamSettings.tlsSettings.key",
    "streamSettings.tlsSettings.acme.domains",
    "streamSettings.tlsSettings.certificatePublicKeySha256",
    "certificatePublicKeySha256",
    "curves",
    "streamSettings.tlsSettings.curves",
    "streamSettings.hysteria.acmeDomains",
]);

function isCommaArrayField(field) {
    return COMMA_ARRAY_FIELD_IDS.has(field && field.id) || COMMA_ARRAY_PATHS.has(field && field.targetField);
}

const STATIC_INBOUND_BASIC_TARGETS = new Set([
    "remark",
    "port",
    "protocol",
    "core",
    "total",
    "expiryTime",
]);

const MASK_TYPE_OPTIONS = [
    "header-dns",
    "header-dtls",
    "header-srtp",
    "header-utp",
    "header-wechat",
    "header-wireguard",
    "header-custom",
    "mkcp-original",
    "mkcp-aes128gcm",
    "salamander",
    "xdns",
    "sudoku",
    "noise",
];

function safeSetAttr(el, name, val) {
    if (el && typeof el.setAttribute === "function") {
        el.setAttribute(name, val);
    }
}

function applySchemaFieldContract(el, fieldId, control, mode = "outbound") {
    if (mode === "outbound") {
        const facadeKey = OUTBOUND_ID_TO_CONTRACT[fieldId];
        if (facadeKey) {
            ui.applyContract(el, facadeKey);
            return;
        }
    }
    safeSetAttr(el, "data-ui-kind", "field");
    if (control) safeSetAttr(el, "data-ui-control", control);
}

const NUMERIC_INT_TARGET_PATHS = new Set([
    "streamSettings.realitySettings.xver",
    "streamSettings.realitySettings.maxTimeDiff",
    "streamSettings.tlsSettings.ocspStapling",
    "streamSettings.hysteriaSettings.version",
    "settings.version",
]);

export function coerceSchemaFieldValue(field, rawVal) {
    const targetPath = field && field.targetField;
    if (NUMERIC_INT_TARGET_PATHS.has(targetPath) || (field && field.type === "number")) {
        if (rawVal === undefined || rawVal === null || rawVal === "") {
            return 0;
        }
        const parsed = parseInt(String(rawVal).trim(), 10);
        return Number.isFinite(parsed) ? parsed : 0;
    }
    return rawVal;
}

export function getByPath(obj, path, defaultValue = undefined) {
    if (!obj || !path) return defaultValue;
    const parts = path.split(".");
    let current = obj;
    for (const part of parts) {
        if (part === "__proto__" || part === "constructor" || part === "prototype") return defaultValue;
        if (current === undefined || current === null) return defaultValue;
        current = current[part];
    }
    return current !== undefined ? current : defaultValue;
}

export function setByPath(obj, path, value) {
    if (!obj || !path) return;
    const parts = path.split(".");
    let current = obj;
    for (let i = 0; i < parts.length - 1; i++) {
        const part = parts[i];
        if (part === "__proto__" || part === "constructor" || part === "prototype") return;
        if (!current[part] || typeof current[part] !== "object" || Array.isArray(current[part])) {
            current[part] = {};
        }
        current = current[part];
    }
    const lastKey = parts[parts.length - 1];
    if (lastKey !== "__proto__" && lastKey !== "constructor" && lastKey !== "prototype") {
        current[lastKey] = value;
    }
}

export function evaluateShowIfCondition(showIf, formValues) {
    if (!showIf || typeof showIf !== "object") return true;
    for (const [path, expectedVal] of Object.entries(showIf)) {
        const actualVal = getByPath(formValues, path);
        if (Array.isArray(expectedVal)) {
            if (!expectedVal.includes(actualVal)) return false;
        } else if (typeof expectedVal === "boolean") {
            if (Boolean(actualVal) !== expectedVal) return false;
        } else {
            if (actualVal !== expectedVal) return false;
        }
    }
    return true;
}

export function generateRandomPort() {
    return Math.floor(Math.random() * (65535 - 10000 + 1)) + 10000;
}

export function generateRandomPassword(length = 16) {
    const chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
    let res = "";
    for (let i = 0; i < length; i++) {
        res += chars.charAt(Math.floor(Math.random() * chars.length));
    }
    return res;
}

export function normalizeEngineId(engine) {
    const raw = String(engine || "").trim().toLowerCase();
    if (!raw || raw === "auto") return "";
    if (raw === "xray" || raw === "xray-core") return "xray-core";
    if (raw === "singbox" || raw === "sing-box") return "sing-box";
    if (raw === "hysteria" || raw === "hysteria2" || raw === "hy2") return "hysteria2";
    return raw;
}

export function isSupportedByEngine(supportedEngines, activeEngine) {
    const normEngine = normalizeEngineId(activeEngine);
    if (!normEngine) return true;
    if (!Array.isArray(supportedEngines) || supportedEngines.length === 0) return true;
    return supportedEngines.map((e) => normalizeEngineId(e)).includes(normEngine);
}

const SCHEMA_FIELD_LABEL_I18N = {
    tcp_accept_proxy: ["schema_field_tcp_accept_proxy", "Принимать PROXY Protocol (TCP)"],
    ws_accept_proxy: ["schema_field_ws_accept_proxy", "Принимать PROXY Protocol (WS)"],
    httpupgrade_accept_proxy: ["schema_field_httpupgrade_accept_proxy", "Принимать PROXY Protocol"],
};

function translateFieldLabel(field) {
    const raw = String((field && field.label) || (field && field.id) || "");
    const entry = field && SCHEMA_FIELD_LABEL_I18N[field.id];
    if (entry) {
        return t(entry[0], entry[1]);
    }
    return raw;
}

function translateOptionLabel(rawLabel) {
    const labelText = String(rawLabel || "");
    if (labelText === "UI_OPT_NONE") return t("opt_none_obfs", "Отсутствует (Без обфускации)");
    if (labelText === "UI_OPT_NO_FLOW") return t("opt_no_flow", "Без flow");
    if (labelText === "UI_OPT_NO_ENCRYPTION") return t("opt_no_encryption", "Без шифрования");
    return labelText;
}

function createActionRowInput(inputEl, buttonEl) {
    const row = document.createElement("div");
    row.className = "schema-action-input-row";
    inputEl.style.flex = "1";
    inputEl.style.minWidth = "0";
    row.appendChild(inputEl);
    row.appendChild(buttonEl);
    return row;
}

function updateDomFieldValue(containerEl, targetField, value) {
    if (!containerEl || !targetField) return;
    const selector = `[data-target-field="${targetField}"]`;
    const match = containerEl.querySelector(selector);
    if (!match) return;
    if (match.type === "checkbox") {
        match.checked = Boolean(value);
    } else if (Array.isArray(value)) {
        match.value = value.join(", ");
    } else {
        match.value = value ?? "";
    }
}

function parseCommaList(raw) {
    return String(raw || "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
}

function createRepeatableListWidget({
    items,
    emptyText,
    addBtnLabel,
    renderRowContent,
    createDefaultItem,
    onChange,
    onRemoveItem = null,
    renderExtraActions = null,
    footerNoteEl = null,
}) {
    const wrapper = document.createElement("div");
    wrapper.style.cssText = "display: flex; flex-direction: column; gap: 8px; width: 100%;";

    const listEl = document.createElement("div");
    listEl.style.cssText = "display: flex; flex-direction: column; gap: 8px;";

    let currentList = Array.isArray(items) ? items.map((x) => (x && typeof x === "object" ? { ...x } : x)) : [];

    const commit = () => {
        onChange(currentList);
    };

    const redraw = () => {
        listEl.innerHTML = "";
        if (currentList.length === 0) {
            const empty = document.createElement("div");
            empty.style.cssText = "font-size: 12px; color: var(--text-muted); padding: 8px 10px; border: 1px dashed var(--border-color); border-radius: 8px;";
            empty.textContent = emptyText;
            listEl.appendChild(empty);
            return;
        }
        currentList.forEach((item, idx) => {
            const card = document.createElement("div");
            card.style.cssText = "display: flex; gap: 8px; align-items: flex-start; padding: 10px; border: 1px solid var(--border-color); border-radius: 8px; background: rgba(15, 23, 42, 0.35);";

            const body = document.createElement("div");
            body.style.cssText = "flex: 1; display: flex; flex-wrap: wrap; gap: 8px;";
            renderRowContent(body, item, idx, currentList, redraw, commit);

            const delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "btn secondary-btn";
            delBtn.style.cssText = "padding: 6px 10px; color: var(--accent-rose); flex-shrink: 0;";
            delBtn.innerHTML = `<i class="fa-solid fa-trash"></i>`;
            delBtn.addEventListener("click", () => {
                const [removed] = currentList.splice(idx, 1);
                if (typeof onRemoveItem === "function" && removed) {
                    onRemoveItem(removed);
                }
                redraw();
                commit();
            });

            card.appendChild(body);
            card.appendChild(delBtn);
            listEl.appendChild(card);
        });
    };

    const addBtn = document.createElement("button");
    addBtn.type = "button";
    addBtn.className = "btn secondary-btn";
    addBtn.style.cssText = "padding: 6px 12px; font-size: 12.5px;";
    addBtn.innerHTML = `<i class="fa-solid fa-plus" style="margin-right: 6px;"></i><span>${escapeHtml(addBtnLabel)}</span>`;
    addBtn.addEventListener("click", () => {
        currentList.push(createDefaultItem());
        redraw();
        commit();
    });

    const actionsRow = document.createElement("div");
    actionsRow.className = "schema-widget-actions";
    actionsRow.appendChild(addBtn);
    if (typeof renderExtraActions === "function") {
        const extra = renderExtraActions({
            getItems: () => currentList,
            redraw,
            commit,
        });
        if (Array.isArray(extra)) {
            extra.filter(Boolean).forEach((el) => actionsRow.appendChild(el));
        } else if (extra) {
            actionsRow.appendChild(extra);
        }
    }

    redraw();
    wrapper.appendChild(listEl);
    wrapper.appendChild(actionsRow);
    if (footerNoteEl) wrapper.appendChild(footerNoteEl);
    return wrapper;
}

function makeMiniInput(labelText, value, type = "text", placeholder = "", onInput) {
    const wrap = document.createElement("div");
    wrap.style.cssText = "flex: 1 1 150px; display: flex; flex-direction: column; gap: 4px;";
    const lbl = document.createElement("span");
    lbl.style.cssText = "font-size: 11px; color: var(--text-muted);";
    lbl.textContent = labelText;
    const inp = document.createElement("input");
    inp.type = type;
    inp.className = "glass-input";
    inp.placeholder = placeholder;
    inp.value = value ?? "";
    inp.addEventListener("input", () => onInput(type === "number" && inp.value !== "" ? Number(inp.value) : inp.value));
    wrap.appendChild(lbl);
    wrap.appendChild(inp);
    return wrap;
}

function makeMiniSelect(labelText, value, options, onChange) {
    const wrap = document.createElement("div");
    wrap.style.cssText = "flex: 1 1 120px; display: flex; flex-direction: column; gap: 4px;";
    const lbl = document.createElement("span");
    lbl.style.cssText = "font-size: 11px; color: var(--text-muted);";
    lbl.textContent = labelText;
    const sel = document.createElement("select");
    sel.className = "glass-select";
    options.forEach((o) => {
        const opt = document.createElement("option");
        opt.value = o.value;
        opt.textContent = o.label;
        if (String(value) === String(o.value)) opt.selected = true;
        sel.appendChild(opt);
    });
    sel.addEventListener("change", () => onChange(sel.value));
    wrap.appendChild(lbl);
    wrap.appendChild(sel);
    return wrap;
}

function renderCustomWidget(field, val, ctx) {
    const { containerEl, currentValues, refreshVisibility, onFieldChange, outboundsList, mode } = ctx;
    const notify = (nextVal) => {
        setByPath(currentValues, field.targetField, nextVal);
        refreshVisibility();
        if (typeof onFieldChange === "function") onFieldChange(currentValues);
    };

    if (field.type === "select_multi") {
        const row = document.createElement("div");
        row.style.cssText = "display: flex; flex-wrap: wrap; gap: 8px;";
        let selected = Array.isArray(val) ? [...val] : parseCommaList(val);
        const opts = Array.isArray(field.options) ? field.options : [];
        opts.forEach((opt) => {
            const label = document.createElement("label");
            label.style.cssText = "display: inline-flex; align-items: center; gap: 6px; padding: 6px 10px; border: 1px solid var(--border-color); border-radius: 8px; cursor: pointer; font-size: 12.5px;";
            const cb = document.createElement("input");
            cb.type = "checkbox";
            cb.checked = selected.includes(opt.value);
            cb.addEventListener("change", () => {
                if (cb.checked) {
                    if (!selected.includes(opt.value)) selected.push(opt.value);
                } else {
                    selected = selected.filter((v) => v !== opt.value);
                }
                notify([...selected]);
            });
            const span = document.createElement("span");
            span.textContent = opt.label || opt.value;
            label.appendChild(cb);
            label.appendChild(span);
            row.appendChild(label);
        });
        return row;
    }

    if (field.type === "port_generator") {
        const input = document.createElement("input");
        input.id = field.id;
        input.type = "number";
        input.className = "glass-input";
        safeSetAttr(input, "data-target-field", field.targetField);
        applySchemaFieldContract(input, field.id, "number", mode);
        input.value = (val !== undefined && val !== null) ? val : "";
        input.placeholder = field.placeholder || "";
        input.addEventListener("input", () => notify(input.value === "" ? 0 : Number(input.value)));

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn secondary-btn";
        btn.innerHTML = `<i class="fa-solid fa-wand-magic-sparkles"></i>`;
        btn.addEventListener("click", async () => {
            btn.disabled = true;
            const res = await apiFetch("/api/system/free-port");
            btn.disabled = false;
            if (res && res.success && res.port) {
                input.value = res.port;
                notify(res.port);
            } else {
                showToast((res && res.msg) || t("toast_inbound_port_fail", "Не удалось подобрать свободный порт"), "error");
            }
        });
        return createActionRowInput(input, btn);
    }

    if (field.type === "password_generator") {
        const input = document.createElement("input");
        input.id = field.id;
        input.type = "text";
        input.className = "glass-input";
        safeSetAttr(input, "data-target-field", field.targetField);
        applySchemaFieldContract(input, field.id, "text", mode);
        input.value = val ?? "";
        input.placeholder = field.placeholder || "";
        input.addEventListener("input", () => notify(input.value));

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn secondary-btn";
        btn.innerHTML = `<i class="fa-solid fa-wand-magic-sparkles"></i>`;
        btn.addEventListener("click", () => {
            const gen = generateRandomPassword(16);
            input.value = gen;
            notify(gen);
        });
        return createActionRowInput(input, btn);
    }

    if (field.type === "keypair_generator") {
        if (field.id === "vless_decryption" || field.targetField === "settings.decryption") {
            const wrap = document.createElement("div");
            wrap.style.cssText = "display: flex; flex-direction: column; gap: 8px; width: 100%;";
            const input = document.createElement("input");
            input.id = field.id;
            input.type = "text";
            input.className = "glass-input";
            safeSetAttr(input, "data-target-field", field.targetField);
            safeSetAttr(input, "data-ui-kind", "field");
            safeSetAttr(input, "data-ui-control", "text");
            input.value = val || "none";
            input.placeholder = field.placeholder || "none";
            input.addEventListener("input", () => notify(input.value));

            const btnRow = document.createElement("div");
            btnRow.style.cssText = "display: flex; gap: 8px; flex-wrap: wrap;";

            const runVlessGen = async (kind) => {
                const res = await apiFetch("/api/xray/vlessenc");
                if (res && res.success && res[kind]) {
                    const keys = res[kind];
                    input.value = keys.decryption || "none";
                    setByPath(currentValues, "settings.decryption", keys.decryption || "none");
                    setByPath(currentValues, "settings.encryption", keys.encryption || "none");
                    setByPath(currentValues, "settings.fallbacks", []);
                    updateDomFieldValue(containerEl, "settings.encryption", keys.encryption || "none");
                    refreshVisibility();
                    if (typeof onFieldChange === "function") onFieldChange(currentValues);
                    showToast(t("vless_enc_generated_success", "Ключи VLESS Encryption успешно сгенерированы!"));
                } else {
                    showToast((res && res.msg) || t("toast_inbound_keys_fail", "Не удалось сгенерировать ключи"), "error");
                }
            };

            const btnX25519 = document.createElement("button");
            btnX25519.type = "button";
            btnX25519.className = "btn secondary-btn";
            btnX25519.style.cssText = "padding: 6px 10px; font-size: 12px;";
            btnX25519.innerHTML = `<i class="fa-solid fa-key" style="margin-right: 5px;"></i><span>${tHtml("ib_btn_auth_x25519", "X25519 Auth")}</span>`;
            btnX25519.addEventListener("click", () => runVlessGen("x25519"));

            const btnMlkem = document.createElement("button");
            btnMlkem.type = "button";
            btnMlkem.className = "btn secondary-btn";
            btnMlkem.style.cssText = "padding: 6px 10px; font-size: 12px;";
            btnMlkem.innerHTML = `<i class="fa-solid fa-shield-halved" style="margin-right: 5px;"></i><span>${tHtml("ib_btn_auth_mlkem", "ML-KEM-768")}</span>`;
            btnMlkem.addEventListener("click", () => runVlessGen("mlkem768"));

            const btnClear = document.createElement("button");
            btnClear.type = "button";
            btnClear.className = "btn secondary-btn";
            btnClear.style.cssText = "padding: 6px 10px; font-size: 12px; color: var(--accent-rose);";
            btnClear.innerHTML = `<i class="fa-solid fa-eraser" style="margin-right: 5px;"></i><span>${tHtml("ib_btn_clear", "Очистить")}</span>`;
            btnClear.addEventListener("click", () => {
                input.value = "none";
                setByPath(currentValues, "settings.decryption", "none");
                setByPath(currentValues, "settings.encryption", "none");
                updateDomFieldValue(containerEl, "settings.encryption", "none");
                refreshVisibility();
                if (typeof onFieldChange === "function") onFieldChange(currentValues);
            });

            btnRow.appendChild(btnX25519);
            btnRow.appendChild(btnMlkem);
            btnRow.appendChild(btnClear);
            wrap.appendChild(input);
            wrap.appendChild(btnRow);
            return wrap;
        }

        const input = document.createElement("input");
        input.id = field.id;
        input.type = "text";
        input.className = "glass-input";
        safeSetAttr(input, "data-target-field", field.targetField);
        applySchemaFieldContract(input, field.id, "text", mode);
        input.value = val ?? "";
        input.placeholder = field.placeholder || "";
        input.addEventListener("input", () => notify(input.value));

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn secondary-btn";
        btn.innerHTML = `<i class="fa-solid fa-wand-magic-sparkles"></i>`;
        btn.addEventListener("click", async () => {
            btn.disabled = true;
            const res = await apiFetch("/api/xray/x25519");
            btn.disabled = false;
            if (res && res.success) {
                input.value = res.privateKey || "";
                setByPath(currentValues, field.targetField, res.privateKey || "");
                setByPath(currentValues, "streamSettings.realitySettings.publicKey", res.publicKey || "");
                updateDomFieldValue(containerEl, "streamSettings.realitySettings.publicKey", res.publicKey || "");
                refreshVisibility();
                if (typeof onFieldChange === "function") onFieldChange(currentValues);
                showToast(t("reality_keys_generated", "Ключи Reality успешно сгенерированы!"));
            } else {
                showToast((res && res.msg) || t("reality_keys_error", "Не удалось сгенерировать ключи"), "error");
            }
        });
        return createActionRowInput(input, btn);
    }

    if (field.type === "wg_keypair_generator") {
        const wrap = document.createElement("div");
        wrap.style.cssText = "display: flex; flex-direction: column; gap: 6px; width: 100%;";
        const input = document.createElement("input");
        input.id = field.id;
        input.type = "text";
        input.className = "glass-input";
        safeSetAttr(input, "data-target-field", field.targetField);
        applySchemaFieldContract(input, field.id, "text", mode);
        input.value = val ?? "";
        input.placeholder = field.placeholder || "";
        input.addEventListener("input", () => notify(input.value));

        const pubBadge = document.createElement("span");
        pubBadge.style.cssText = "font-size: 11px; color: var(--text-muted); font-family: monospace;";
        const updatePubText = () => {
            const pk = getByPath(currentValues, "settings.publicKey") || getByPath(currentValues, "publicKey") || "";
            pubBadge.textContent = pk ? `Public Key: ${pk}` : "";
        };
        updatePubText();

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn secondary-btn";
        btn.style.cssText = "white-space: nowrap; flex-shrink: 0;";
        btn.innerHTML = `<i class="fa-solid fa-key" style="margin-right: 5px;"></i><span>${tHtml("wg_btn_gen_keys", "Ключи WG")}</span>`;
        btn.addEventListener("click", async () => {
            btn.disabled = true;
            const res = await apiFetch("/api/xray/wg-keypair");
            btn.disabled = false;
            if (res && res.success) {
                input.value = res.privateKey || "";
                setByPath(currentValues, field.targetField, res.privateKey || "");
                setByPath(currentValues, mode === "inbound" ? "settings.publicKey" : "publicKey", res.publicKey || "");
                updatePubText();
                if (typeof onFieldChange === "function") onFieldChange(currentValues);
                showToast(t("wg_keys_generated", "Ключи WireGuard сгенерированы"));
            } else {
                showToast((res && res.msg) || t("toast_inbound_keys_fail", "Не удалось сгенерировать ключи"), "error");
            }
        });
        wrap.appendChild(createActionRowInput(input, btn));
        wrap.appendChild(pubBadge);
        return wrap;
    }

    if (field.type === "mldsa65_generator") {
        const input = document.createElement("input");
        input.id = field.id;
        input.type = "text";
        input.className = "glass-input";
        safeSetAttr(input, "data-target-field", field.targetField);
        safeSetAttr(input, "data-ui-kind", "field");
        safeSetAttr(input, "data-ui-control", "text");
        input.value = val ?? "";
        input.placeholder = field.placeholder || "";
        input.addEventListener("input", () => notify(input.value));

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn secondary-btn";
        btn.style.cssText = "white-space: nowrap; flex-shrink: 0;";
        btn.innerHTML = `<i class="fa-solid fa-shield-halved" style="margin-right: 5px;"></i><span>ML-DSA-65</span>`;
        btn.addEventListener("click", async () => {
            btn.disabled = true;
            const res = await apiFetch("/api/xray/mldsa65-keypair");
            btn.disabled = false;
            if (res && res.success) {
                input.value = res.seed || "";
                setByPath(currentValues, field.targetField, res.seed || "");
                setByPath(currentValues, "streamSettings.realitySettings.mldsa65Verify", res.verify || "");
                updateDomFieldValue(containerEl, "streamSettings.realitySettings.mldsa65Verify", res.verify || "");
                if (typeof onFieldChange === "function") onFieldChange(currentValues);
                showToast(t("mldsa65_keys_generated", "Ключи ML-DSA-65 сгенерированы"));
            } else {
                showToast((res && res.msg) || t("toast_inbound_keys_fail", "Не удалось сгенерировать ключи"), "error");
            }
        });
        return createActionRowInput(input, btn);
    }

    if (field.type === "ech_generator") {
        const wrap = document.createElement("div");
        wrap.style.cssText = "display: flex; flex-direction: column; gap: 6px; width: 100%;";
        const ta = document.createElement("textarea");
        ta.id = field.id;
        ta.className = "glass-input";
        ta.rows = 2;
        ta.style.cssText = "font-family: monospace; font-size: 12px;";
        safeSetAttr(ta, "data-target-field", field.targetField);
        safeSetAttr(ta, "data-ui-kind", "field");
        safeSetAttr(ta, "data-ui-control", "code");
        ta.value = val ?? "";
        ta.placeholder = field.placeholder || "";
        ta.addEventListener("input", () => notify(ta.value));

        const cfgBadge = document.createElement("span");
        cfgBadge.style.cssText = "font-size: 11px; color: var(--text-muted); font-family: monospace; word-break: break-all;";
        const updateCfgText = () => {
            const cfg = getByPath(currentValues, "streamSettings.tlsSettings.echConfigList") || getByPath(currentValues, "echConfigList") || "";
            cfgBadge.textContent = cfg ? `echConfigList: ${cfg}` : "";
        };
        updateCfgText();

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn secondary-btn";
        btn.style.cssText = "align-self: flex-start; padding: 6px 12px; font-size: 12px;";
        btn.innerHTML = `<i class="fa-solid fa-key" style="margin-right: 5px;"></i><span>${tHtml("ech_btn_gen_keys", "Сгенерировать ECH ключи")}</span>`;
        btn.addEventListener("click", async () => {
            const sniDom = containerEl.querySelector('[data-target-field="streamSettings.tlsSettings.serverName"]')
                || containerEl.querySelector('[data-target-field="streamSettings.hysteria.sni"]');
            const sni = String(
                (sniDom ? sniDom.value : "")
                || getByPath(currentValues, "streamSettings.tlsSettings.serverName")
                || getByPath(currentValues, "streamSettings.hysteria.sni")
                || getByPath(currentValues, "sni")
                || ""
            ).trim();
            if (!sni) {
                showToast(t("ech_err_sni_required", "Сначала укажите SNI (serverName) для генерации ключей ECH"), "error");
                return;
            }
            btn.disabled = true;
            const endpoint = (ctx && (ctx.activeEngine === "sing-box" || ctx.activeEngine === "singbox"))
                ? `/api/singbox/ech-keypair?serverName=${encodeURIComponent(sni)}`
                : `/api/xray/ech-keypair?serverName=${encodeURIComponent(sni)}`;
            const res = await apiFetch(endpoint);
            btn.disabled = false;
            if (res && res.success) {
                ta.value = res.echServerKeys || "";
                setByPath(currentValues, field.targetField, res.echServerKeys || "");
                setByPath(currentValues, "streamSettings.tlsSettings.echConfigList", res.echConfigList || "");
                updateDomFieldValue(containerEl, "streamSettings.tlsSettings.echConfigList", res.echConfigList || "");
                updateCfgText();
                if (typeof onFieldChange === "function") onFieldChange(currentValues);
                showToast(t("ech_keys_generated", "ECH ключи сгенерированы"));
            } else {
                showToast((res && (res.msg || res.error)) || t("toast_inbound_keys_fail", "Не удалось сгенерировать ключи"), "error");
            }
        });

        wrap.appendChild(ta);
        wrap.appendChild(btn);
        wrap.appendChild(cfgBadge);
        return wrap;
    }

    if (field.type === "hysteria_ech_generator") {
        const wrap = document.createElement("div");
        wrap.style.cssText = "display: flex; flex-direction: column; gap: 6px; width: 100%;";
        const row = document.createElement("div");
        row.style.cssText = "display: flex; gap: 8px; align-items: center;";
        const input = document.createElement("input");
        input.id = field.id;
        input.type = "text";
        input.className = "glass-input";
        input.style.cssText = "flex: 1; font-family: monospace; font-size: 12px;";
        safeSetAttr(input, "data-target-field", field.targetField);
        safeSetAttr(input, "data-ui-kind", "field");
        safeSetAttr(input, "data-ui-control", "text");
        input.value = val ?? "";
        input.placeholder = field.placeholder || "";
        input.addEventListener("input", () => notify(input.value));

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn secondary-btn";
        btn.style.cssText = "white-space: nowrap; padding: 6px 12px; font-size: 12px;";
        btn.innerHTML = `<i class="fa-solid fa-key" style="margin-right: 5px;"></i><span>${tHtml("ech_btn_gen_keys", "Сгенерировать ECH ключи")}</span>`;

        const cfgBadge = document.createElement("span");
        cfgBadge.style.cssText = "font-size: 11px; color: var(--text-muted); font-family: monospace; word-break: break-all;";
        const updateCfgText = () => {
            const cfg = getByPath(currentValues, "streamSettings.hysteria.echConfigList") || "";
            cfgBadge.textContent = cfg ? `echConfigList: ${cfg}` : "";
        };
        updateCfgText();

        btn.addEventListener("click", async () => {
            const pubDom = containerEl.querySelector('[data-target-field="streamSettings.hysteria.echPublicName"]');
            const sniDom = containerEl.querySelector('[data-target-field="streamSettings.hysteria.sni"]');
            const acmeDom = containerEl.querySelector('[data-target-field="streamSettings.hysteria.acmeDomains"]');
            const acmeFirst = String((acmeDom ? acmeDom.value : "") || getByPath(currentValues, "streamSettings.hysteria.acmeDomains") || "").split(",")[0].trim();
            const publicName = String(
                (pubDom ? pubDom.value : "") ||
                getByPath(currentValues, "streamSettings.hysteria.echPublicName") ||
                (sniDom ? sniDom.value : "") ||
                getByPath(currentValues, "streamSettings.hysteria.sni") ||
                acmeFirst ||
                ""
            ).trim();
            if (!publicName) {
                showToast(t("hy_ech_err_public_name_required", "Сначала укажите ECH Public Name или SNI для генерации ключей ECH"), "error");
                return;
            }
            btn.disabled = true;
            const res = await apiFetch(`/api/hysteria/ech-keypair?publicName=${encodeURIComponent(publicName)}`);
            btn.disabled = false;
            if (res && res.success) {
                input.value = res.echKeyPath || "";
                setByPath(currentValues, field.targetField, res.echKeyPath || "");
                setByPath(currentValues, "streamSettings.hysteria.echConfigList", res.echConfigList || "");
                const cfgInput = containerEl.querySelector('[data-target-field="streamSettings.hysteria.echConfigList"]');
                if (cfgInput) cfgInput.value = res.echConfigList || "";
                updateCfgText();
                if (typeof onFieldChange === "function") onFieldChange(currentValues);
                showToast(t("ech_keys_generated", "ECH ключи сгенерированы"));
            } else {
                showToast((res && (res.msg || res.error)) || t("toast_inbound_keys_fail", "Не удалось сгенерировать ключи"), "error");
            }
        });

        row.appendChild(input);
        row.appendChild(btn);
        wrap.appendChild(row);
        wrap.appendChild(cfgBadge);
        return wrap;
    }

    if (field.type === "certificates_list") {
        const metaNote = document.createElement("span");
        metaNote.className = "schema-cert-hint";
        metaNote.style.display = "none";

        const isDraftRow = (item) => Boolean(
            item && (hasPendingCertDraft(item.certificateFile) || hasPendingCertDraft(item.keyFile))
        );

        return createRepeatableListWidget({
            items: val,
            emptyText: t("tls_certs_empty", "Сертификаты не добавлены"),
            addBtnLabel: t("tls_certs_add", "Добавить сертификат"),
            createDefaultItem: () => ({ certificateFile: "", keyFile: "", usage: "encipherment", ocspStapling: 3600 }),
            onChange: notify,
            onRemoveItem: (removed) => {
                if (isDraftRow(removed)) {
                    discardCertDraftPaths([removed.certificateFile, removed.keyFile]);
                    metaNote.style.display = "none";
                    metaNote.textContent = "";
                }
            },
            footerNoteEl: metaNote,
            renderExtraActions: ({ getItems, redraw, commit }) => {
                const genBtn = document.createElement("button");
                genBtn.type = "button";
                genBtn.className = "btn secondary-btn";
                genBtn.style.cssText = "padding: 6px 12px; font-size: 12.5px;";
                const genLabelHtml = `<i class="fa-solid fa-wand-magic-sparkles" style="margin-right: 6px;"></i><span>${tHtml("tls_certs_gen_self_signed", "Сгенерировать самоподписанный")}</span>`;
                genBtn.innerHTML = genLabelHtml;
                genBtn.addEventListener("click", async () => {
                    const sniDom = containerEl.querySelector('[data-target-field="streamSettings.tlsSettings.serverName"]');
                    const sni = String(
                        (sniDom ? sniDom.value : "")
                        || getByPath(currentValues, "streamSettings.tlsSettings.serverName")
                        || ""
                    ).trim();
                    const protoEl = ui.el("inboundModal.protocol");
                    const portEl = ui.el("inboundModal.port");
                    const protocol = String((protoEl ? protoEl.value : "") || currentValues?.protocol || "vmess").trim();
                    const port = parseInt((portEl ? portEl.value : "") || currentValues?.port || "0", 10) || 0;

                    genBtn.disabled = true;
                    genBtn.textContent = t("tls_certs_generating", "Генерация...");
                    try {
                        const res = await apiFetch("/api/inbounds/certs/generate-self-signed", {
                            method: "POST",
                            headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({ sni, protocol, port }),
                        });
                        if (!res || !res.success || !res.certPath || !res.keyPath) {
                            showToast((res && (res.msg || res.error)) || t("tls_certs_gen_failed", "Не удалось сгенерировать сертификат"), "error");
                            return;
                        }

                        const list = getItems();
                        let replaceIdx = list.findIndex((it) => isDraftRow(it));
                        if (replaceIdx >= 0) {
                            const prevDraft = list[replaceIdx];
                            discardCertDraftPaths([prevDraft.certificateFile, prevDraft.keyFile]);
                        }
                        if (replaceIdx < 0) {
                            replaceIdx = list.findIndex((it) => it && !String(it.certificateFile || "").trim() && !String(it.keyFile || "").trim());
                        }
                        if (replaceIdx < 0 && list.length === 1 && (isManagedInboundCertPath(list[0]?.certificateFile) || isManagedInboundCertPath(list[0]?.keyFile))) {
                            replaceIdx = 0;
                        }

                        const nextItem = {
                            certificateFile: res.certPath,
                            keyFile: res.keyPath,
                            usage: (replaceIdx >= 0 && list[replaceIdx]?.usage) ? list[replaceIdx].usage : "encipherment",
                            ocspStapling: (replaceIdx >= 0 && list[replaceIdx]?.ocspStapling !== undefined) ? list[replaceIdx].ocspStapling : 3600,
                        };
                        if (replaceIdx >= 0) {
                            list[replaceIdx] = nextItem;
                        } else {
                            list.push(nextItem);
                        }

                        registerPendingCertDrafts(res.certPath, res.keyPath);
                        const sanText = Array.isArray(res.sans) && res.sans.length > 0 ? res.sans.join(", ") : (res.commonName || "localhost");
                        const fpText = res.fingerprintSha256 ? ` | SHA-256: ${res.fingerprintSha256}` : "";
                        metaNote.textContent = `SAN: ${sanText}${fpText}`;
                        metaNote.style.display = "block";

                        redraw();
                        commit();
                        showToast(t("tls_certs_generated_toast", "Самоподписанный сертификат создан (будет сохранён вместе с подключением)"));
                    } finally {
                        genBtn.disabled = false;
                        genBtn.innerHTML = genLabelHtml;
                    }
                });
                return genBtn;
            },
            renderRowContent: (body, item, _idx, _list, _redraw, commit) => {
                body.appendChild(makeMiniInput(t("tls_cert_file_label", "Сертификат (certificateFile)"), item.certificateFile, "text", "/path/to/fullchain.pem", (v) => { item.certificateFile = v; commit(); }));
                body.appendChild(makeMiniInput(t("tls_key_file_label", "Ключ (keyFile)"), item.keyFile, "text", "/path/to/privkey.pem", (v) => { item.keyFile = v; commit(); }));
                body.appendChild(makeMiniSelect(t("tls_cert_usage_label", "Назначение (usage)"), item.usage || "encipherment", [
                    { value: "encipherment", label: "encipherment" },
                    { value: "verify", label: "verify" },
                    { value: "issue", label: "issue" },
                ], (v) => { item.usage = v; commit(); }));
                body.appendChild(makeMiniInput(t("tls_cert_ocsp_label", "OCSP Stapling (сек)"), item.ocspStapling ?? 3600, "number", "3600", (v) => { item.ocspStapling = v; commit(); }));
            },
        });
    }

    if (field.type === "fallbacks_list") {
        return createRepeatableListWidget({
            items: val,
            emptyText: t("fallbacks_empty", "Правила fallback не добавлены"),
            addBtnLabel: t("fallbacks_add", "Добавить Fallback"),
            createDefaultItem: () => ({ dest: "", path: "", xver: 0, alpn: "", name: "" }),
            onChange: notify,
            renderRowContent: (body, item, _idx, _list, _redraw, commit) => {
                body.appendChild(makeMiniInput("dest", item.dest, "text", "127.0.0.1:8080", (v) => { item.dest = v; commit(); }));
                body.appendChild(makeMiniInput("path", item.path, "text", "/ws", (v) => { item.path = v; commit(); }));
                body.appendChild(makeMiniInput("alpn", item.alpn, "text", "h2", (v) => { item.alpn = v; commit(); }));
                body.appendChild(makeMiniInput("name", item.name, "text", "example.com", (v) => { item.name = v; commit(); }));
                body.appendChild(makeMiniSelect("xver", item.xver ?? 0, [
                    { value: "0", label: "0" },
                    { value: "1", label: "1" },
                    { value: "2", label: "2" },
                ], (v) => { item.xver = parseInt(v, 10) || 0; commit(); }));
            },
        });
    }

    if (field.type === "accounts_list") {
        return createRepeatableListWidget({
            items: val,
            emptyText: t("accounts_empty", "Учётные записи не добавлены"),
            addBtnLabel: t("accounts_add", "Добавить аккаунт"),
            createDefaultItem: () => ({ user: "", pass: "" }),
            onChange: notify,
            renderRowContent: (body, item, _idx, _list, _redraw, commit) => {
                body.appendChild(makeMiniInput("user", item.user, "text", "username", (v) => { item.user = v; commit(); }));
                body.appendChild(makeMiniInput("pass", item.pass, "text", "password", (v) => { item.pass = v; commit(); }));
            },
        });
    }

    if (field.type === "peers_list") {
        return createRepeatableListWidget({
            items: val,
            emptyText: t("wg_peers_empty", "Пиры WireGuard не добавлены"),
            addBtnLabel: t("wg_peers_add", "Добавить Peer"),
            createDefaultItem: () => ({ publicKey: "", preSharedKey: "", allowedIPs: ["10.0.0.2/32"], keepAlive: 0 }),
            onChange: notify,
            renderRowContent: (body, item, _idx, _list, redraw, commit) => {
                const allowedStr = Array.isArray(item.allowedIPs) ? item.allowedIPs.join(", ") : (item.allowedIPs || "");
                body.appendChild(makeMiniInput("publicKey", item.publicKey, "text", "Client Public Key", (v) => { item.publicKey = v; commit(); }));
                body.appendChild(makeMiniInput("preSharedKey", item.preSharedKey, "text", "Optional PSK", (v) => { item.preSharedKey = v; commit(); }));
                body.appendChild(makeMiniInput("allowedIPs", allowedStr, "text", "10.0.0.2/32", (v) => { item.allowedIPs = parseCommaList(v); commit(); }));
                body.appendChild(makeMiniInput("keepAlive", item.keepAlive ?? 0, "number", "25", (v) => { item.keepAlive = v; commit(); }));
                const genBtn = document.createElement("button");
                genBtn.type = "button";
                genBtn.className = "btn secondary-btn";
                genBtn.style.cssText = "align-self: flex-end; padding: 6px 10px; font-size: 11.5px;";
                genBtn.innerHTML = `<i class="fa-solid fa-key" style="margin-right: 4px;"></i><span>Keygen</span>`;
                genBtn.addEventListener("click", async () => {
                    const res = await apiFetch("/api/xray/wg-keypair");
                    if (res && res.success) {
                        item.publicKey = res.publicKey || "";
                        item._clientPrivateKey = res.privateKey || "";
                        redraw();
                        commit();
                        showToast(`Client PrivateKey: ${res.privateKey}`, "info");
                    }
                });
                body.appendChild(genBtn);
            },
        });
    }

    if (field.type === "kv_headers") {
        const initialObj = (val && typeof val === "object" && !Array.isArray(val)) ? val : {};
        const entries = Object.entries(initialObj).map(([k, v]) => ({
            key: k,
            value: Array.isArray(v) ? v.join(", ") : String(v ?? ""),
        }));
        const commitKv = (rows) => {
            const obj = {};
            rows.forEach((r) => {
                const k = String(r.key || "").trim();
                if (k) obj[k] = r.value ?? "";
            });
            notify(obj);
        };
        return createRepeatableListWidget({
            items: entries,
            emptyText: t("headers_empty", "Дополнительные заголовки не заданы"),
            addBtnLabel: t("headers_add", "Добавить Header"),
            createDefaultItem: () => ({ key: "", value: "" }),
            onChange: commitKv,
            renderRowContent: (body, item, _idx, rows, _redraw, commit) => {
                body.appendChild(makeMiniInput("Header Name", item.key, "text", "User-Agent", (v) => { item.key = v; commitKv(rows); }));
                body.appendChild(makeMiniInput("Value", item.value, "text", "Mozilla/5.0", (v) => { item.value = v; commitKv(rows); }));
            },
        });
    }

    if (field.type === "backup_outbounds_list") {
        const wrapper = document.createElement("div");
        wrapper.id = field.id;
        safeSetAttr(wrapper, "data-target-field", field.targetField);
        applySchemaFieldContract(wrapper, field.id, "list", mode);
        wrapper.style.cssText = "display: flex; flex-direction: column; gap: 8px; width: 100%;";

        let list = Array.isArray(val) ? val.filter(Boolean) : [];
        const singleFallback = getByPath(currentValues, "fallback_outbound");
        if (list.length === 0 && singleFallback) {
            list = [singleFallback];
        }

        const addRow = document.createElement("div");
        addRow.className = "schema-action-toolbar";
        const selWrap = document.createElement("div");
        selWrap.className = "schema-select-flex-item";
        const sel = document.createElement("select");
        sel.className = "glass-select";
        selWrap.appendChild(sel);

        const populateSelect = (obs) => {
            const curTag = getByPath(currentValues, "tag") || "";
            sel.innerHTML = `<option value="">${tHtml("routing_opt_no_fallback", "Выберите резервный outbound...")}</option>`;
            (obs || []).forEach((o) => {
                if (o.tag && o.tag !== "api" && o.tag !== curTag && !list.includes(o.tag)) {
                    const opt = document.createElement("option");
                    opt.value = o.tag;
                    opt.textContent = `${o.remark || o.tag} (${o.tag})`;
                    sel.appendChild(opt);
                }
            });
        };

        const listBox = document.createElement("div");
        listBox.style.cssText = "display: flex; flex-direction: column; gap: 6px;";

        const syncList = (nextList) => {
            list = nextList;
            setByPath(currentValues, "backup_outbounds", [...list]);
            setByPath(currentValues, "fallback_outbound", list[0] || "");
            updateDomFieldValue(containerEl, "fallback_outbound", list[0] || "");
            redraw();
            populateSelect(outboundsList || []);
            if (typeof onFieldChange === "function") onFieldChange(currentValues);
        };

        const redraw = () => {
            listBox.innerHTML = "";
            if (list.length === 0) {
                const empty = document.createElement("div");
                empty.style.cssText = "font-size: 12px; color: var(--text-muted); padding: 6px 10px; border: 1px dashed var(--border-color); border-radius: 8px;";
                empty.textContent = t("backup_outbounds_empty", "Список резервных каналов пуст");
                listBox.appendChild(empty);
                return;
            }
            list.forEach((tag, idx) => {
                const row = document.createElement("div");
                row.style.cssText = "display: flex; align-items: center; gap: 8px; padding: 6px 10px; border: 1px solid var(--border-color); border-radius: 8px; background: rgba(15, 23, 42, 0.4);";
                const lbl = document.createElement("span");
                lbl.style.cssText = "flex: 1; font-size: 13px; font-family: monospace;";
                lbl.textContent = `${idx + 1}. ${tag}`;
                row.appendChild(lbl);

                const upBtn = document.createElement("button");
                upBtn.type = "button";
                upBtn.className = "btn secondary-btn";
                upBtn.style.padding = "4px 8px";
                upBtn.disabled = idx === 0;
                upBtn.innerHTML = `<i class="fa-solid fa-arrow-up"></i>`;
                upBtn.addEventListener("click", () => {
                    const copy = [...list];
                    [copy[idx - 1], copy[idx]] = [copy[idx], copy[idx - 1]];
                    syncList(copy);
                });

                const downBtn = document.createElement("button");
                downBtn.type = "button";
                downBtn.className = "btn secondary-btn";
                downBtn.style.padding = "4px 8px";
                downBtn.disabled = idx === list.length - 1;
                downBtn.innerHTML = `<i class="fa-solid fa-arrow-down"></i>`;
                downBtn.addEventListener("click", () => {
                    const copy = [...list];
                    [copy[idx], copy[idx + 1]] = [copy[idx + 1], copy[idx]];
                    syncList(copy);
                });

                const rmBtn = document.createElement("button");
                rmBtn.type = "button";
                rmBtn.className = "btn secondary-btn";
                rmBtn.style.cssText = "padding: 4px 8px; color: var(--accent-rose);";
                rmBtn.innerHTML = `<i class="fa-solid fa-xmark"></i>`;
                rmBtn.addEventListener("click", () => {
                    syncList(list.filter((_, i) => i !== idx));
                });

                row.appendChild(upBtn);
                row.appendChild(downBtn);
                row.appendChild(rmBtn);
                listBox.appendChild(row);
            });
        };

        const addBtn = document.createElement("button");
        addBtn.type = "button";
        addBtn.className = "btn secondary-btn";
        addBtn.style.cssText = "white-space: nowrap; padding: 8px 12px;";
        addBtn.innerHTML = `<i class="fa-solid fa-plus" style="margin-right: 4px;"></i><span>${tHtml("btn_add", "Добавить")}</span>`;
        addBtn.addEventListener("click", () => {
            const chosen = sel.value;
            if (!chosen || list.includes(chosen)) return;
            syncList([...list, chosen]);
        });

        populateSelect(outboundsList || []);
        redraw();
        addRow.appendChild(selWrap);
        addRow.appendChild(addBtn);
        wrapper.appendChild(addRow);
        wrapper.appendChild(listBox);
        return wrapper;
    }

    if (field.type === "finalmask_editor") {
        const wrap = document.createElement("div");
        wrap.id = field.id;
        wrap.className = "finalmask-editor";
        safeSetAttr(wrap, "data-target-field", field.targetField);
        safeSetAttr(wrap, "data-ui-kind", "field");

        const fmObj = (val && typeof val === "object" && !Array.isArray(val)) ? { ...val } : {};
        const quickRow = document.createElement("div");
        quickRow.className = "finalmask-toolbar";

        const makeFinalmaskControl = (colClass, labelText, el) => {
            const col = document.createElement("div");
            col.className = `finalmask-control ${colClass}`;
            const caption = document.createElement("span");
            caption.className = "finalmask-control-label";
            caption.textContent = labelText;
            col.appendChild(caption);
            col.appendChild(el);
            return col;
        };

        const layerSel = document.createElement("select");
        layerSel.className = "glass-select";
        ["udp", "tcp"].forEach((layer) => {
            const opt = document.createElement("option");
            opt.value = layer;
            opt.textContent = layer.toUpperCase();
            layerSel.appendChild(opt);
        });
        layerSel.value = Array.isArray(fmObj.tcp) && fmObj.tcp.length > 0 ? "tcp" : "udp";

        const maskSel = document.createElement("select");
        maskSel.className = "glass-select";
        MASK_TYPE_OPTIONS.forEach((mt) => {
            const opt = document.createElement("option");
            opt.value = mt;
            opt.textContent = mt;
            maskSel.appendChild(opt);
        });

        const addMaskWrap = document.createElement("div");
        addMaskWrap.className = "finalmask-action";
        const addMaskBtn = document.createElement("button");
        addMaskBtn.type = "button";
        addMaskBtn.className = "btn secondary-btn finalmask-add-btn";
        addMaskBtn.innerHTML = `<i class="fa-solid fa-plus"></i><span>${tHtml("finalmask_add_chain", "Добавить маску")}</span>`;
        addMaskWrap.appendChild(addMaskBtn);

        const jsonGroup = document.createElement("div");
        jsonGroup.className = "finalmask-json-group";
        const jsonCaption = document.createElement("span");
        jsonCaption.className = "finalmask-control-label";
        jsonCaption.textContent = t("finalmask_json_label", "Конфигурация масок (JSON)");

        const ta = document.createElement("textarea");
        ta.className = "glass-input finalmask-json-textarea";
        ta.rows = 4;
        safeSetAttr(ta, "data-ui-control", "code");
        ta.placeholder = field.placeholder || '{"udp": [{"type": "salamander", "settings": {"password": "secret"}}]}';
        ta.value = Object.keys(fmObj).length > 0 ? JSON.stringify(fmObj, null, 2) : "";

        addMaskBtn.addEventListener("click", () => {
            let cur = {};
            try {
                cur = ta.value.trim() ? JSON.parse(ta.value) : {};
            } catch (_) {
                cur = {};
            }
            if (!cur || typeof cur !== "object" || Array.isArray(cur)) cur = {};
            const layer = layerSel.value || "udp";
            if (!Array.isArray(cur[layer])) cur[layer] = [];
            cur[layer].push({ type: maskSel.value, settings: {} });
            ta.value = JSON.stringify(cur, null, 2);
            notify(cur);
        });

        ta.addEventListener("input", () => {
            const raw = ta.value.trim();
            if (!raw) {
                notify({});
                return;
            }
            try {
                const parsed = JSON.parse(raw);
                if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
                    notify(parsed);
                }
            } catch (_) {
                // wait until valid JSON
            }
        });

        quickRow.appendChild(makeFinalmaskControl("finalmask-control-layer", t("finalmask_layer_label", "Слой"), layerSel));
        quickRow.appendChild(makeFinalmaskControl("finalmask-control-type", t("finalmask_type_label", "Тип маски"), maskSel));
        quickRow.appendChild(addMaskWrap);
        jsonGroup.appendChild(jsonCaption);
        jsonGroup.appendChild(ta);
        wrap.appendChild(quickRow);
        wrap.appendChild(jsonGroup);
        return wrap;
    }

    if (field.type === "textarea") {
        const ta = document.createElement("textarea");
        ta.id = field.id;
        ta.className = "glass-input";
        ta.rows = 4;
        ta.style.cssText = "font-family: monospace; font-size: 12px; width: 100%; resize: vertical;";
        safeSetAttr(ta, "data-target-field", field.targetField);
        safeSetAttr(ta, "data-ui-kind", "field");
        safeSetAttr(ta, "data-ui-control", "text");
        ta.placeholder = field.placeholder || "";
        ta.value = Array.isArray(val) ? val.join("\n") : (val ?? "");
        ta.addEventListener("input", () => notify(ta.value));
        return ta;
    }

    if (field.type === "json_editor") {
        const ta = document.createElement("textarea");
        ta.id = field.id;
        ta.className = "glass-input";
        ta.rows = 4;
        ta.style.cssText = "font-family: monospace; font-size: 12px; width: 100%; resize: vertical;";
        safeSetAttr(ta, "data-target-field", field.targetField);
        safeSetAttr(ta, "data-ui-kind", "field");
        safeSetAttr(ta, "data-ui-control", "code");
        ta.placeholder = field.placeholder || "{}";
        if (val && typeof val === "object") {
            ta.value = Object.keys(val).length > 0 ? JSON.stringify(val, null, 2) : "";
        } else {
            ta.value = val ?? "";
        }
        ta.addEventListener("input", () => {
            const raw = ta.value.trim();
            if (!raw) {
                notify(undefined);
                return;
            }
            try {
                const parsed = JSON.parse(raw);
                notify(parsed);
            } catch (_) {
                // wait for valid JSON
            }
        });
        return ta;
    }

    return null;
}

function renderSchemaGroups(panel, groups, ctx) {
    const { activeEngine, currentValues, containerEl, onFieldChange, mode } = ctx;
    if (!Array.isArray(groups)) return;

    const refreshVisibility = ctx.refreshVisibility;

    groups
        .filter((g) => isSupportedByEngine(g.supportedEngines, activeEngine))
        .forEach((group) => {
            const groupCard = document.createElement("div");
            groupCard.className = "settings-group-card";
            groupCard.style.cssText = "background: rgba(15, 23, 42, 0.45); border: 1px solid var(--border-color); border-radius: 12px; padding: 18px 22px; margin-bottom: 18px;";

            if (group.title || group.description) {
                const headerDiv = document.createElement("div");
                headerDiv.style.marginBottom = "14px";
                if (group.title) {
                    const h4 = document.createElement("h4");
                    h4.style.cssText = "margin: 0 0 4px 0; font-size: 14.5px; font-weight: 600; color: var(--text-primary);";
                    h4.textContent = group.title;
                    headerDiv.appendChild(h4);
                }
                if (group.description) {
                    const p = document.createElement("p");
                    p.style.cssText = "margin: 0; font-size: 12px; color: var(--text-secondary);";
                    p.textContent = group.description;
                    headerDiv.appendChild(p);
                }
                groupCard.appendChild(headerDiv);
            }

            if (group.showIf) {
                safeSetAttr(groupCard, "data-show-if", JSON.stringify(group.showIf));
            }

            const row = document.createElement("div");
            row.className = "input-row schema-group-row";
            row.style.cssText = "display: flex; flex-wrap: wrap; gap: 14px;";

            const visibleFields = Array.isArray(group.fields)
                ? group.fields.filter((f) => {
                    if (!isSupportedByEngine(f.supportedEngines, activeEngine)) return false;
                    if (f.type === "clients_manager") return false;
                    if (ctx.skipStaticBasic && STATIC_INBOUND_BASIC_TARGETS.has(f.targetField)) return false;
                    if (f.id === "rawJson") return false;
                    return true;
                })
                : [];
            const groupHasLabeledField = visibleFields.some((f) => f.type !== "checkbox");

            visibleFields.forEach((field) => {
                const fieldWrap = document.createElement("div");
                fieldWrap.className = `input-group ${field.gridColumn || "col-12"}${field.type === "checkbox" ? " schema-checkbox-group" : ""}`;

                let flexBasis = "100%";
                let minWidth = "0";
                if (field.gridColumn === "col-6") {
                    flexBasis = "calc(50% - 7px)";
                    minWidth = "220px";
                } else if (field.gridColumn === "col-4") {
                    flexBasis = "calc(33.33% - 10px)";
                    minWidth = "180px";
                } else if (field.gridColumn === "col-8") {
                    flexBasis = "calc(66.66% - 10px)";
                    minWidth = "240px";
                } else if (field.gridColumn === "col-3") {
                    flexBasis = "calc(25% - 11px)";
                    minWidth = "150px";
                }
                fieldWrap.style.cssText = `flex: 1 1 ${flexBasis}; min-width: ${minWidth}; display: flex; flex-direction: column; gap: 6px;`;

                if (field.showIf) {
                    safeSetAttr(fieldWrap, "data-show-if", JSON.stringify(field.showIf));
                }

                const translatedLabel = translateFieldLabel(field);
                const hideDuplicateLabel = (
                    visibleFields.length === 1
                    && Boolean(group.title)
                    && field.type !== "checkbox"
                    && String(group.title).trim().toLowerCase() === String(translatedLabel).trim().toLowerCase()
                );

                if (field.type !== "checkbox" && !hideDuplicateLabel) {
                    const label = document.createElement("label");
                    label.htmlFor = field.id;
                    label.style.cssText = "font-size: 12.5px; font-weight: 500; color: var(--text-secondary);";
                    label.textContent = translatedLabel;
                    fieldWrap.appendChild(label);
                } else if (field.type === "checkbox" && groupHasLabeledField && (field.gridColumn || "col-12") !== "col-12") {
                    const spacer = document.createElement("span");
                    spacer.className = "schema-label-spacer";
                    spacer.setAttribute("aria-hidden", "true");
                    spacer.textContent = "\u00a0";
                    fieldWrap.appendChild(spacer);
                }

                        let val = getByPath(currentValues, field.targetField, (field.default !== undefined ? field.default : ""));
                        if (isCommaArrayField(field) && Array.isArray(val)) {
                            val = val.join(", ");
                        }

                        const customEl = renderCustomWidget(field, val, ctx);
                        if (customEl) {
                            fieldWrap.appendChild(customEl);
                        } else if (field.type === "select") {
                            const sel = document.createElement("select");
                            sel.id = field.id;
                            sel.className = "glass-select";
                            safeSetAttr(sel, "data-target-field", field.targetField);
                            applySchemaFieldContract(sel, field.id, "select", mode);
                            const filteredOpts = Array.isArray(field.options)
                                ? field.options.filter((opt) => isSupportedByEngine(opt.supportedEngines, activeEngine))
                                : [];
                            filteredOpts.forEach((opt) => {
                                const optEl = document.createElement("option");
                                optEl.value = opt.value;
                                optEl.textContent = translateOptionLabel(opt.label);
                                if (opt.showIf) {
                                    safeSetAttr(optEl, "data-show-if", JSON.stringify(opt.showIf));
                                }
                                if (String(val) === String(opt.value)) {
                                    optEl.selected = true;
                                }
                                sel.appendChild(optEl);
                            });
                            if (val !== undefined && val !== null && !filteredOpts.some((o) => String(o.value) === String(val))) {
                                if (filteredOpts.length > 0) {
                                    const defVal = field.default !== undefined && filteredOpts.some((o) => String(o.value) === String(field.default))
                                        ? field.default
                                        : filteredOpts[0].value;
                                    sel.value = defVal;
                                    setByPath(currentValues, field.targetField, coerceSchemaFieldValue(field, defVal));
                                }
                            }
                            sel.addEventListener("change", (e) => {
                                const nextVal = e.target.value;
                                setByPath(currentValues, field.targetField, coerceSchemaFieldValue(field, nextVal));
                                if (mode === "outbound") {
                                    if (field.targetField === "network" && ["ws", "httpupgrade", "h2"].includes(nextVal) && currentValues.security === "reality") {
                                        setByPath(currentValues, "security", "tls");
                                        const secSel = containerEl.querySelector("#ob-security");
                                        if (secSel) secSel.value = "tls";
                                    }
                                } else if (field.targetField === "streamSettings.network" && ["ws", "httpupgrade", "h2", "mkcp", "kcp"].includes(nextVal)) {
                                    if (getByPath(currentValues, "streamSettings.security") === "reality") {
                                        setByPath(currentValues, "streamSettings.security", "tls");
                                        updateDomFieldValue(containerEl, "streamSettings.security", "tls");
                                    }
                                }
                                refreshVisibility();
                                if (typeof onFieldChange === "function") onFieldChange(currentValues);
                            });
                            fieldWrap.appendChild(sel);
                        } else if (field.type === "checkbox") {
                            const checkLabel = document.createElement("label");
                            checkLabel.className = "schema-switch-card";

                            const textSpan = document.createElement("span");
                            textSpan.className = "schema-switch-text";
                            textSpan.textContent = translateFieldLabel(field);

                            const switchWrap = document.createElement("span");
                            switchWrap.className = "switch-toggle";

                            const checkInput = document.createElement("input");
                            checkInput.type = "checkbox";
                            checkInput.id = field.id;
                            safeSetAttr(checkInput, "data-target-field", field.targetField);
                            checkInput.checked = Boolean(val);
                            applySchemaFieldContract(checkInput, field.id, "switch", mode);

                            const slider = document.createElement("span");
                            slider.className = "switch-slider";

                            switchWrap.appendChild(checkInput);
                            switchWrap.appendChild(slider);
                            checkLabel.appendChild(textSpan);
                            checkLabel.appendChild(switchWrap);

                            checkInput.addEventListener("change", (e) => {
                                setByPath(currentValues, field.targetField, e.target.checked);
                                refreshVisibility();
                                if (typeof onFieldChange === "function") onFieldChange(currentValues);
                            });
                            fieldWrap.appendChild(checkLabel);
                        } else {
                            const isNumeric = (
                                field.type === "number" &&
                                field.targetField !== "port" &&
                                field.id !== "ob-port" &&
                                !String(val).includes("-") &&
                                !String(val).includes(",") &&
                                !String(val).includes(":")
                            );
                            const input = document.createElement("input");
                            input.id = field.id;
                            input.type = isNumeric ? "number" : (field.type === "password" ? "password" : "text");
                            input.className = "glass-input";
                            applySchemaFieldContract(input, field.id, input.type, mode);
                            safeSetAttr(input, "data-target-field", field.targetField);
                            input.autocomplete = field.type === "password" ? "new-password" : "off";
                            input.placeholder = field.placeholder || "";
                            input.value = (val !== undefined && val !== null) ? val : "";

                            const presetOpts = Array.isArray(field.options)
                                ? field.options.filter((opt) => isSupportedByEngine(opt.supportedEngines, activeEngine))
                                : [];
                            if (presetOpts.length > 0 && field.type !== "password") {
                                const listId = `${field.id}-presets`;
                                const datalist = document.createElement("datalist");
                                datalist.id = listId;
                                presetOpts.forEach((opt) => {
                                    const oEl = document.createElement("option");
                                    oEl.value = opt.value;
                                    if (opt.label && opt.label !== opt.value) {
                                        oEl.label = opt.label;
                                    }
                                    datalist.appendChild(oEl);
                                });
                                safeSetAttr(input, "list", listId);
                                fieldWrap.appendChild(datalist);
                            }

                            input.addEventListener("input", (e) => {
                                const raw = e.target.value;
                                let inputVal = raw;
                                if (isNumeric && raw !== "") {
                                    inputVal = Number(raw);
                                } else if (isCommaArrayField(field)) {
                                    inputVal = parseCommaList(raw);
                                }
                                setByPath(currentValues, field.targetField, inputVal);
                                refreshVisibility();
                                if (typeof onFieldChange === "function") onFieldChange(currentValues);
                            });

                            if (field.id === "ob-pin-sha256") {
                                const fetchPinBtn = document.createElement("button");
                                fetchPinBtn.type = "button";
                                fetchPinBtn.id = "ob-fetch-cert-pin-btn";
                                fetchPinBtn.className = "btn secondary-btn";
                                ui.applyContract(fetchPinBtn, "outboundModal.fetchCertPinBtn");
                                fetchPinBtn.style.cssText = "white-space: nowrap; flex-shrink: 0; padding: 8px 12px;";
                                fetchPinBtn.innerHTML = `<i class="fa-solid fa-fingerprint" style="margin-right: 6px;"></i><span>${tHtml("routing_btn_fetch_cert_pin", "Получить SHA-256")}</span>`;
                                fetchPinBtn.addEventListener("click", async () => {
                                    const hostEl = ui.el("outboundModal.host") || ui.el("outboundModal.address");
                                    const portEl = ui.el("outboundModal.port");
                                    const sniEl = ui.el("outboundModal.sni");
                                    const address = ((hostEl ? hostEl.value : currentValues.host) || "").trim();
                                    if (!address) {
                                        showToast(t("routing_err_host_required", "Сначала укажите адрес сервера"), "error");
                                        return;
                                    }
                                    const rawPort = String((portEl ? portEl.value : currentValues.port) || "443").trim();
                                    const sni = ((sniEl ? sniEl.value : currentValues.sni) || address || "").trim();
                                    const prevHtml = fetchPinBtn.innerHTML;
                                    fetchPinBtn.disabled = true;
                                    fetchPinBtn.textContent = t("routing_fetching_cert_pin", "Запрос...");
                                    try {
                                        const res = await apiFetch("/api/routing/outbounds/fetch-cert-pin", {
                                            method: "POST",
                                            headers: { "Content-Type": "application/json" },
                                            body: JSON.stringify({ address, port: rawPort, sni }),
                                        });
                                        if (res && res.success && res.pinSha256) {
                                            input.value = res.pinSha256;
                                            setByPath(currentValues, field.targetField, res.pinSha256);
                                            refreshVisibility();
                                            if (typeof onFieldChange === "function") onFieldChange(currentValues);
                                            showToast(t("routing_cert_pin_fetched", "SHA-256 отпечаток сертификата получен"));
                                        } else {
                                            showToast((res && res.msg) || t("routing_cert_pin_fetch_failed", "Не удалось получить SHA-256 сертификата"), "error");
                                        }
                                    } catch (_err) {
                                        showToast(t("routing_cert_pin_fetch_failed", "Не удалось получить SHA-256 сертификата"), "error");
                                    } finally {
                                        fetchPinBtn.disabled = false;
                                        fetchPinBtn.innerHTML = prevHtml;
                                    }
                                });
                                fieldWrap.appendChild(createActionRowInput(input, fetchPinBtn));
                            } else {
                                fieldWrap.appendChild(input);
                            }
                        }

                        if (field.helpText) {
                            const help = document.createElement("span");
                            help.style.cssText = "font-size: 11px; color: var(--text-secondary); opacity: 0.8;";
                            help.textContent = field.helpText;
                            fieldWrap.appendChild(help);
                        }

                        row.appendChild(fieldWrap);
            });

            if (row.children.length > 0) {
                groupCard.appendChild(row);
                panel.appendChild(groupCard);
            }
        });
}

function makeVisibilityRefresher(rootEl, currentValues) {
    return () => {
        if (!rootEl || typeof rootEl.querySelectorAll !== "function") return;
        rootEl.querySelectorAll("[data-show-if]").forEach((el) => {
            try {
                const condition = JSON.parse(el.getAttribute("data-show-if"));
                const isVisible = evaluateShowIfCondition(condition, currentValues);
                el.style.display = isVisible ? "" : "none";
            } catch (_e) {
                // ignore malformed showIf
            }
        });
    };
}

const TAB_ICON_ALIASES = {
    "bi-shield-lock": "fa-shield-halved",
    "bi-shield-shaded": "fa-shield-halved",
    "bi-lightning-charge": "fa-bolt",
    "bi-diagram-2": "fa-arrows-split-up-and-left",
    "bi-diagram-3": "fa-wave-square",
    "bi-arrow-right-circle": "fa-circle-arrow-right",
    "bi-browser-chrome": "fa-globe",
    "bi-signpost-split": "fa-route",
    "bi-hdd-network": "fa-network-wired",
};

const TAB_FALLBACK_ICONS = {
    basic: "fa-sliders",
    protocol: "fa-arrows-split-up-and-left",
    stream: "fa-wave-square",
    security: "fa-shield-halved",
    sniffing: "fa-magnifying-glass",
    advanced: "fa-code",
};

function resolveTabIconClass(rawIcon, tabId) {
    const clean = String(rawIcon || "").trim();
    if (!clean) {
        return TAB_FALLBACK_ICONS[tabId] || "";
    }
    if (TAB_ICON_ALIASES[clean]) {
        return TAB_FALLBACK_ICONS[tabId] && clean.startsWith("bi-diagram-3")
            ? TAB_FALLBACK_ICONS[tabId]
            : TAB_ICON_ALIASES[clean];
    }
    if (clean.startsWith("bi-")) {
        return TAB_FALLBACK_ICONS[tabId] || "fa-sliders";
    }
    return clean;
}

/**
 * Dynamically renders tab navigation buttons based on schema tab definitions
 */
export function renderDynamicModalTabs(tabsContainer, tabDefinitions, currentActiveTab, onTabClick) {
    if (!tabsContainer || !Array.isArray(tabDefinitions)) return;

    tabsContainer.innerHTML = "";
    tabDefinitions.forEach((tab, index) => {
        const isActive = (tab.id === currentActiveTab) || (!currentActiveTab && index === 0);
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `btn secondary-btn modal-tab-btn ${isActive ? "active" : ""}`;
        safeSetAttr(btn, "data-tab", tab.id);
        btn.id = `ib-tab-${tab.id}`;
        safeSetAttr(btn, "data-ui-kind", "action");
        safeSetAttr(btn, "data-ui-variant", "tab");
        safeSetAttr(btn, "data-ui-size", "sm");
        if (tab.id === "advanced") {
            safeSetAttr(btn, "data-ui", "inboundModal.tabAdvancedBtn");
        }

        const resolvedIcon = resolveTabIconClass(tab.icon, tab.id);
        const iconHtml = resolvedIcon ? `<i class="fa-solid ${escapeHtml(resolvedIcon)}" style="margin-right: 6px;"></i>` : "";
        btn.innerHTML = `${iconHtml}<span>${escapeHtml(tab.title || tab.id)}</span>`;

        btn.addEventListener("click", () => {
            if (typeof onTabClick === "function") {
                onTabClick(tab.id);
            }
        });

        tabsContainer.appendChild(btn);
    });
}

/**
 * Updates tab button states
 */
export function switchActiveSchemaTab(tabsContainer, activeTabId) {
    if (!tabsContainer) return;
    const tabButtons = tabsContainer.querySelectorAll(".modal-tab-btn");
    tabButtons.forEach((btn) => {
        if (btn.getAttribute("data-tab") === activeTabId) {
            btn.classList.add("active");
        } else {
            btn.classList.remove("active");
        }
    });

    const panels = [
        ui.el("inboundModal.formTabsContainer"),
        ui.el("outboundModal.schemaContainer"),
    ]
        .filter(Boolean)
        .flatMap((container) => Array.from(container.querySelectorAll(".tab-panel")));
    panels.forEach((panel) => {
        if (panel.id === `tab-panel-${activeTabId}` || panel.id === `ob-tab-panel-${activeTabId}`) {
            panel.classList.add("active-panel");
            panel.style.display = "block";
        } else {
            panel.classList.remove("active-panel");
            panel.style.display = "none";
        }
    });
}

/**
 * Dynamically renders Inbound schema tabs and panels from sentinel-core TabDefinitions.
 * Static #tab-panel-basic and #tab-panel-advanced stay anchored in HTML while all schema groups/fields
 * (protocol, stream, security, sniffing, basic extras, and future core tabs) are generated dynamically.
 */
export function renderDynamicInboundForm(panelsContainerEl, basicExtraEl, tabsContainerEl, tabDefinitions, currentValues = {}, options = {}) {
    if (!panelsContainerEl || !Array.isArray(tabDefinitions)) return [];

    const {
        activeEngine = "xray-core",
        activeTabId = "basic",
        onFieldChange = null,
        onTabClick = null,
    } = options;

    const visibleTabs = tabDefinitions.filter((tab) => isSupportedByEngine(tab.supportedEngines, activeEngine));
    panelsContainerEl.innerHTML = "";
    if (basicExtraEl) basicExtraEl.innerHTML = "";

    const formRoot = ui.el("inboundModal.formTabsContainer") || panelsContainerEl;
    const refreshVisibility = makeVisibilityRefresher(formRoot, currentValues);

    if (tabsContainerEl) {
        renderDynamicModalTabs(tabsContainerEl, visibleTabs, activeTabId, onTabClick);
    }

    const ctx = {
        mode: "inbound",
        containerEl: formRoot,
        currentValues,
        activeEngine,
        refreshVisibility,
        onFieldChange,
        outboundsList: [],
    };

    visibleTabs.forEach((tab) => {
        if (tab.id === "basic") {
            if (basicExtraEl && Array.isArray(tab.groups)) {
                renderSchemaGroups(basicExtraEl, tab.groups, { ...ctx, skipStaticBasic: true });
                basicExtraEl.style.display = basicExtraEl.children.length > 0 ? "block" : "none";
            }
            return;
        }
        if (tab.id === "advanced") {
            return;
        }

        const panel = document.createElement("div");
        panel.className = `tab-panel ${tab.id === activeTabId ? "active-panel" : ""}`;
        panel.id = `tab-panel-${tab.id}`;
        panel.style.display = tab.id === activeTabId ? "block" : "none";

        renderSchemaGroups(panel, tab.groups || [], { ...ctx, skipStaticBasic: false });
        panelsContainerEl.appendChild(panel);
    });

    refreshVisibility();

    import("../../components/customSelect.js").then((mod) => {
        if (mod && mod.enhanceAllSelects) {
            mod.enhanceAllSelects(formRoot);
        }
    });

    return visibleTabs;
}

/**
 * Dynamically renders the entire Outbound form based on sentinel-core Outbound tabDefinitions
 */
export function renderDynamicOutboundForm(containerEl, tabsContainerEl, tabDefinitions, currentValues = {}, onFieldChange = null, activeEngine = "", outboundsList = []) {
    if (!containerEl || !Array.isArray(tabDefinitions)) return;

    const visibleTabs = tabDefinitions.filter((tab) => isSupportedByEngine(tab.supportedEngines, activeEngine));

    containerEl.innerHTML = "";
    if (tabsContainerEl) {
        tabsContainerEl.innerHTML = "";
    }

    if (tabsContainerEl) {
        visibleTabs.forEach((tab, idx) => {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = `btn secondary-btn modal-tab-btn ${idx === 0 ? "active" : ""}`;
            safeSetAttr(btn, "data-tab", tab.id);
            btn.id = `ob-tab-${tab.id}`;
            safeSetAttr(btn, "data-ui-kind", "action");
            safeSetAttr(btn, "data-ui-variant", "tab");
            safeSetAttr(btn, "data-ui-size", "sm");
            const iconHtml = tab.icon ? `<i class="fa-solid ${escapeHtml(tab.icon)}" style="margin-right: 6px;"></i>` : "";
            btn.innerHTML = `${iconHtml}<span>${escapeHtml(tab.title || tab.id)}</span>`;

            btn.addEventListener("click", () => {
                tabsContainerEl.querySelectorAll(".modal-tab-btn").forEach((b) => {
                    b.classList.toggle("active", b.getAttribute("data-tab") === tab.id);
                });
                containerEl.querySelectorAll(".tab-panel").forEach((p) => {
                    const isCurrent = (p.id === `ob-tab-panel-${tab.id}`);
                    p.classList.toggle("active-panel", isCurrent);
                    p.style.display = isCurrent ? "block" : "none";
                });
            });
            tabsContainerEl.appendChild(btn);
        });
    }

    const refreshVisibility = makeVisibilityRefresher(containerEl, currentValues);
    const ctx = {
        mode: "outbound",
        containerEl,
        currentValues,
        activeEngine,
        refreshVisibility,
        onFieldChange,
        outboundsList,
        skipStaticBasic: false,
    };

    visibleTabs.forEach((tab, tabIdx) => {
        const panel = document.createElement("div");
        panel.className = `tab-panel ${tabIdx === 0 ? "active-panel" : ""}`;
        panel.id = `ob-tab-panel-${tab.id}`;
        panel.style.display = (tabIdx === 0) ? "block" : "none";

        renderSchemaGroups(panel, tab.groups || [], ctx);
        containerEl.appendChild(panel);
    });

    refreshVisibility();

    import("../../components/customSelect.js").then((mod) => {
        if (mod && mod.enhanceAllSelects) {
            mod.enhanceAllSelects(containerEl);
        }
    });
}
