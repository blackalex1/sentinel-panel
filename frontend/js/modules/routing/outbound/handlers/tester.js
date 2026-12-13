import { apiFetch } from "../../../../api.js";
import { showToast } from "../../../../ui.js";
import { t } from "../../../../i18n.js";
import { validateOutboundForm } from "../validation.js";
import { getCurrentOutboundValues } from "../modal_manager.js";
import { buildOutboundPayload } from "../payload_builder.js";
import { ui } from "../../../../../facade/index.js";

export function bindTesterListener() {
    const testObBtn = ui.el("outboundModal.testBtn");
    if (!testObBtn) return;

    testObBtn.addEventListener("click", async () => {
        if (!(await validateOutboundForm())) return;

        const icon = testObBtn.querySelector("i");
        const btnText = testObBtn.querySelector("span");
        const originalClass = icon ? icon.className : "";
        const originalText = btnText ? btnText.innerText : "";

        if (icon) icon.className = "fa-solid fa-spinner fa-spin";
        if (btnText) btnText.innerText = t("routing_testing", "Проверка...");
        testObBtn.disabled = true;

        try {
            const vals = getCurrentOutboundValues() || {};
            const test_type = ui.getValue("outboundModal.testType") || "http";
            const core = ui.getValue("outboundModal.engine") || vals._engine || "auto";

            const { protocol, host, rawPort, flatValues } = buildOutboundPayload(vals);

            if (!["freedom", "direct", "blackhole", "block", "warp"].includes(protocol)) {
                if (!host || (!String(rawPort).includes("-") && !String(rawPort).includes(",") && isNaN(parseInt(rawPort, 10)))) {
                    showToast(t("routing_err_host_port", "Укажите адрес и порт сервера прокси"), "warning");
                    return;
                }
            }

            const res = await apiFetch("/api/routing/outbounds/test", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ protocol, flatValues, test_type, core }),
            });

            if (res && res.success) {
                showToast(t("routing_test_success", "Соединение успешно!") + ` (${res.ping} ms)`);
            } else {
                showToast(res ? res.msg : t("routing_toast_connection_error", "Ошибка соединения"), "error");
            }
        } catch (err) {
            showToast("Error: " + err.message, "error");
        } finally {
            if (icon) icon.className = originalClass;
            if (btnText) btnText.innerText = originalText;
            testObBtn.disabled = false;
        }
    });
}
