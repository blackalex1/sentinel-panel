import { apiFetch } from "../../../../api.js";
import { showToast } from "../../../../ui.js";
import { t } from "../../../../i18n.js";
import { loadOutbounds } from "../table_render.js";
import { validateOutboundForm } from "../validation.js";
import { getCurrentOutboundValues } from "../modal_manager.js";
import { buildOutboundPayload } from "../payload_builder.js";
import { ui } from "../../../../../facade/index.js";

export function bindSubmitListener() {
    const outboundForm = ui.el("outboundModal.form");
    const submitBtn = ui.el("outboundModal.submitBtn");

    async function handleSave(e) {
        if (e) {
            e.preventDefault();
            e.stopPropagation();
        }

        if (!(await validateOutboundForm())) {
            return;
        }

        const id = ui.getValue("outboundModal.id") || "";
        const vals = getCurrentOutboundValues() || {};
        const { protocol, flatValues } = buildOutboundPayload(vals);

        const remarkEl = ui.el("outboundModal.remark");
        const tagEl = ui.el("outboundModal.tag");
        const enableEl = ui.el("outboundModal.enable");
        const remark = (remarkEl ? remarkEl.value.trim() : vals.remark) || "Outbound";
        const tag = (tagEl ? tagEl.value.trim() : vals.tag) || `${protocol}-${Math.floor(Math.random() * 1000)}`;
        const enable = (enableEl ? enableEl.checked : (vals.enable !== false)) ? 1 : 0;

        const fallbackEl = ui.el("outboundModal.fallbackOutbound");
        const strategyEl = ui.el("outboundModal.fallbackStrategy");
        const healthIntEl = ui.el("outboundModal.healthCheckInterval");
        const fallbackRoute = (fallbackEl ? fallbackEl.value : vals.fallback_outbound) || "";
        const backupListRaw = Array.isArray(vals.backup_outbounds) ? vals.backup_outbounds.filter(Boolean) : [];
        const backupList = backupListRaw.length > 0 ? backupListRaw : (fallbackRoute ? [fallbackRoute] : []);
        const fallbackStrategy = (strategyEl ? strategyEl.value : vals.fallback_strategy) || "priority";
        const healthCheckInt = parseInt(healthIntEl ? healthIntEl.value : vals.health_check_interval) || 30;
        const healthCheckUrl = String(vals.health_check_url || "").trim();

        if (backupList.length > 0) {
            flatValues.backup_outbounds = backupList;
            flatValues.fallback_outbound = backupList[0];
            flatValues.fallback_strategy = fallbackStrategy;
            flatValues.health_check_interval = healthCheckInt;
            if (healthCheckUrl) flatValues.health_check_url = healthCheckUrl;
        } else {
            delete flatValues.backup_outbounds;
            delete flatValues.fallback_outbound;
            delete flatValues.fallback_strategy;
            delete flatValues.health_check_interval;
            delete flatValues.health_check_url;
        }

        const url = id ? `/api/routing/outbounds/update/${id}` : "/api/routing/outbounds/create";
        const res = await apiFetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ remark, protocol, tag, flatValues, enable }),
        });

        if (res && res.success) {
            showToast(id ? t("routing_outbound_updated", "Исходящее подключение обновлено") : t("routing_outbound_created", "Исходящее подключение создано"));
            ui.closeModal("outboundModal.root");
            loadOutbounds();
        } else {
            showToast(res ? res.msg : "Error", "error");
        }
    }

    if (outboundForm) {
        outboundForm.addEventListener("submit", handleSave);
    }
    if (submitBtn) {
        submitBtn.addEventListener("click", handleSave);
    }
}
