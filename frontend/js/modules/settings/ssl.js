import { apiFetch } from "../../api.js";
import { showToast } from "../../ui.js";
import { t, tHtml } from "../../i18n.js";
import { ui } from "../../../facade/index.js";

export function setupSslListeners() {
    const btnGenerateSsl = ui.el("settings.network.generateSslBtn");
    if (btnGenerateSsl) {
        btnGenerateSsl.addEventListener("click", async () => {
            const domain = (ui.getValue("settings.network.sslDomain") || "").trim();
            const email = (ui.getValue("settings.network.sslEmail") || "").trim();
            
            if (!domain) {
                showToast(t("ssl_fill_fields", "Пожалуйста, укажите домен для выпуска сертификата"), "warning");
                return;
            }
            
            btnGenerateSsl.disabled = true;
            btnGenerateSsl.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> ${tHtml("ssl_btn_issuing", "Выпускается...")}`;
            showToast(t("ssl_issue_started", "Запущен процесс автоматического выпуска SSL. Это может занять до 1 минуты."), "info");
            
            const res = await apiFetch("/api/ssl/generate", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ domain, email })
            });
            
            btnGenerateSsl.disabled = false;
            btnGenerateSsl.innerHTML = `<i class="fa-solid fa-shield-halved"></i> ${tHtml("ssl_btn_issue", "Выпустить сертификат")}`;
            
            if (res && res.success) {
                showToast(t("ssl_issue_success", "SSL-сертификат успешно выпущен и установлен!"));
            } else {
                showToast(res ? res.msg : t("ssl_issue_error", "Не удалось выпустить сертификат"), "error");
            }
        });
    }
}
