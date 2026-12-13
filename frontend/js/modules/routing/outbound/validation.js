import { apiFetch } from "../../../api.js";
import { showToast } from "../../../ui.js";
import { t } from "../../../i18n.js";
import { getCurrentOutboundValues } from "./modal_manager.js";
import { buildOutboundPayload } from "./payload_builder.js";
import { ui } from "../../../../facade/index.js";

export async function validateOutboundForm() {
    const formEl = ui.el("outboundModal.form");
    const inputs = formEl ? formEl.querySelectorAll("input, select, textarea") : [];
    inputs.forEach((el) => el.classList.remove("input-invalid"));

    const vals = getCurrentOutboundValues() || {};
    const { protocol, flatValues } = buildOutboundPayload(vals);
    const remarkEl = ui.el("outboundModal.remark");
    const tagEl = ui.el("outboundModal.tag");
    const remark = (remarkEl ? remarkEl.value.trim() : vals.remark) || "";
    const tag = (tagEl ? tagEl.value.trim() : vals.tag) || "";
    const engine = String(ui.getValue("outboundModal.engine") || vals._engine || "xray-core").toLowerCase();

    try {
        const res = await apiFetch("/api/routing/outbounds/validate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                remark,
                tag,
                protocol,
                engine,
                flatValues,
                strictForm: true,
            }),
        });
        if (res && res.valid) {
            return true;
        }
        if (res && res.field) {
            const el = ui.el(res.field);
            if (el && el.classList) el.classList.add("input-invalid");
        }
        showToast((res && res.error) || t("validation_outbound_remark_required", "Проверьте поля исходящего подключения"), "warning");
        return false;
    } catch (_) {
        if (!remark) {
            if (remarkEl) remarkEl.classList.add("input-invalid");
            showToast(t("validation_outbound_remark_required", "Описание исходящего подключения обязательно"), "warning");
            return false;
        }
        if (!tag) {
            if (tagEl) tagEl.classList.add("input-invalid");
            showToast(t("validation_outbound_tag_required", "Тег исходящего подключения обязателен"), "warning");
            return false;
        }
        return true;
    }
}
