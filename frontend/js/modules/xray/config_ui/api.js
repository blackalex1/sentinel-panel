import { apiFetch } from "../../../api.js";
import { showToast } from "../../../ui.js";
import { t } from "../../../i18n.js";

export async function saveXrayConfigToServer() {
    const res = await apiFetch("/api/xray/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ config: window.xrayConfig })
    });
    if (res && res.success) {
        showToast(t("config_saved_success", "Конфигурация успешно сохранена и ядро перезапущено!"));
        window.dispatchEvent(new CustomEvent("xray-config-saved"));
    } else {
        const msg = (res && (res.error || res.msg)) || t("config_save_error", "Ошибка при сохранении конфигурации");
        showToast(msg, "error");
        throw new Error(msg);
    }
}
