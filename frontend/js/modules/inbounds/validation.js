import { apiFetch } from "../../api.js";
import { showToast } from "../../ui.js";
import { t } from "../../i18n.js";
import { inboundFormValues, switchInboundModalTab, editInboundId } from "./state.js";
import { ui } from "../../../facade/index.js";

function highlightInvalid(selectorOrKey, msg, tabId = "basic") {
    const formEl = ui.el("inboundModal.form");
    let el = null;
    if (selectorOrKey) {
        if (selectorOrKey.startsWith("inboundModal.")) {
            el = ui.el(selectorOrKey);
        } else if (formEl && typeof formEl.querySelector === "function") {
            el = formEl.querySelector(selectorOrKey);
        }
    }
    if (el && el.classList) {
        el.classList.add("input-invalid");
    }
    if (tabId) {
        switchInboundModalTab(tabId);
    }
    if (msg) {
        showToast(msg, "error");
    }
}

export async function validateInboundForm(payload = inboundFormValues) {
    const formEl = ui.el("inboundModal.form");
    if (formEl && typeof formEl.querySelectorAll === "function") {
        formEl.querySelectorAll("input, select, textarea").forEach((el) => el.classList.remove("input-invalid"));
    }

    const proto = String((payload && payload.protocol) || ui.getValue("inboundModal.protocol") || "vless").toLowerCase();
    const core = String((payload && payload.core) || ui.getValue("inboundModal.core") || "xray").toLowerCase();
    const remark = String(ui.getValue("inboundModal.remark") || (payload && payload.remark) || "").trim();
    const portRaw = ui.getValue("inboundModal.port");
    const portVal = parseInt(portRaw !== undefined && portRaw !== "" ? portRaw : (payload && payload.port), 10);

    try {
        const res = await apiFetch("/api/inbounds/validate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                remark,
                port: Number.isNaN(portVal) ? -1 : portVal,
                protocol: proto,
                core,
                settings: (payload && payload.settings) || {},
                streamSettings: (payload && payload.streamSettings) || {},
                sniffing: (payload && payload.sniffing) || {},
                excludeInboundId: editInboundId || 0,
            }),
        });
        if (res && res.valid) {
            return true;
        }
        highlightInvalid(
            (res && res.field) || "inboundModal.port",
            (res && res.error) || t("validation_inbound_remark_required", "Проверьте настройки подключения"),
            (res && res.tab) || "basic"
        );
        return false;
    } catch (_) {
        if (!remark) {
            highlightInvalid("inboundModal.remark", t("validation_inbound_remark_required", "Название подключения обязательно"), "basic");
            return false;
        }
        return true;
    }
}
