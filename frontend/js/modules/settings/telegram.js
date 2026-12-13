import { apiFetch } from "../../api.js";
import { showToast } from "../../ui.js";
import { t, tHtml } from "../../i18n.js";
import { ui } from "../../../facade/index.js";

export function setupTelegramListeners() {
    const telegram2faEnableInput = ui.el("settings.security.telegramTwoFaEnable");
    if (telegram2faEnableInput) {
        telegram2faEnableInput.addEventListener("change", async (e) => {
            const isChecked = e.target.checked;
            telegram2faEnableInput.disabled = true;

            if (isChecked) {
                const tokenVal = (ui.getValue("settings.telegram.token") || "").trim();
                const adminIdsVal = (ui.getValue("settings.telegram.adminIds") || "").trim();
                const hasToken = Boolean(tokenVal && tokenVal !== "••••••••");
                const hasAdminIds = Boolean(adminIdsVal);
                
                if (!hasToken || !hasAdminIds) {
                    showToast(t("telegram_2fa_config_warning", "Внимание: Убедитесь, что настроили токен бота и ID администраторов в блоке интеграции ниже!"), "info");
                }
            }

            const res = await apiFetch("/api/settings/update", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    telegram_2fa_enabled: isChecked
                })
            });
            telegram2faEnableInput.disabled = false;
            
            if (res && res.success) {
                showToast(t("settings_saved_toast", "Настройки успешно сохранены!"));
            } else {
                showToast(res ? res.msg : t("settings_save_error", "Не удалось сохранить настройки"), "error");
                e.target.checked = !isChecked;
            }
        });
    }

    // Card 2: Telegram Settings Save
    const btnSaveTelegram = ui.el("settings.telegram.saveBtn");
    if (btnSaveTelegram) {
        btnSaveTelegram.addEventListener("click", async () => {
            const telegramToken = (ui.getValue("settings.telegram.token") || "").trim();
            const telegramAdminIds = (ui.getValue("settings.telegram.adminIds") || "").trim();
            const telegram2faEnable = Boolean(ui.getValue("settings.security.telegramTwoFaEnable"));
            const botEl = ui.el("settings.telegram.botEnable");
            const telegramBotEnable = botEl ? botEl.checked : true;
            const eventsEl = ui.el("settings.telegram.clientEventsEnable");
            const telegramClientEventsEnable = eventsEl ? eventsEl.checked : true;

            btnSaveTelegram.disabled = true;
            const res = await apiFetch("/api/settings/update", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    telegram_bot_token: telegramToken,
                    telegram_admin_ids: telegramAdminIds,
                    telegram_2fa_enabled: telegram2faEnable,
                    telegram_bot_enabled: telegramBotEnable,
                    telegram_client_events_enabled: telegramClientEventsEnable
                })
            });
            btnSaveTelegram.disabled = false;

            if (res && res.success) {
                showToast(t("settings_saved_toast", "Настройки успешно сохранены!"));
                window.dispatchEvent(new CustomEvent("settings-refresh-requested"));
            } else {
                showToast(res ? res.msg : t("settings_save_error", "Не удалось сохранить настройки"), "error");
            }
        });
    }

    // Card 2: Telegram Bot Restart
    const btnRestartTelegramBot = ui.el("settings.telegram.restartBotBtn");
    if (btnRestartTelegramBot) {
        btnRestartTelegramBot.addEventListener("click", async () => {
            btnRestartTelegramBot.disabled = true;
            const originalText = btnRestartTelegramBot.innerHTML;
            btnRestartTelegramBot.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> ${tHtml("loading", "Ожидание...")}`;
            
            const res = await apiFetch("/api/system/telegram/restart", { method: "POST" });
            btnRestartTelegramBot.disabled = false;
            btnRestartTelegramBot.innerHTML = originalText;
            
            if (res && res.success) {
                showToast(res.msg || t("toast_telegram_restarted", "Telegram-бот успешно перезапущен!"));
            } else {
                showToast(res ? res.msg : t("toast_telegram_restart_fail", "Не удалось перезапустить бота"), "error");
            }
        });
    }

    // Telegram Bot Token visibility toggle & dynamic fetching
    const btnToggleTelegramToken = ui.el("settings.telegram.toggleTokenBtn");
    if (btnToggleTelegramToken) {
        btnToggleTelegramToken.addEventListener("click", async () => {
            const tokenInput = ui.el("settings.telegram.token");
            if (!tokenInput) return;
            
            const isPassword = tokenInput.type === "password";
            if (isPassword) {
                if (tokenInput.value === "••••••••") {
                    btnToggleTelegramToken.disabled = true;
                    try {
                        const res = await apiFetch("/api/settings/telegram/token");
                        if (res && res.success) {
                            tokenInput.value = res.token || "";
                        }
                    } catch (err) {
                        showToast(t("toast_telegram_token_error", "Ошибка получения токена: ") + err, "error");
                    } finally {
                        btnToggleTelegramToken.disabled = false;
                    }
                }
                tokenInput.type = "text";
                btnToggleTelegramToken.innerHTML = '<i class="fa-regular fa-eye-slash"></i>';
            } else {
                tokenInput.type = "password";
                btnToggleTelegramToken.innerHTML = '<i class="fa-regular fa-eye"></i>';
            }
        });
    }
}
