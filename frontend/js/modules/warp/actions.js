import { apiFetch } from "../../api.js";
import { showToast, showConfirmDialog } from "../../ui.js";
import { t, tHtml } from "../../i18n.js";
import { loadWarpStatus } from "./status.js";
import { ui } from "../../../facade/index.js";

function toastWarpFailure(res, fallbackMsg) {
    const tone = (res && (res.warning || res.mock_mode || res.agent_unavailable)) ? "warning" : "error";
    showToast((res && res.msg) ? res.msg : fallbackMsg, tone);
}

export function setupWarpListeners() {
    const btnWarpInstall = ui.el("settings.system.warpInstallBtn");
    if (btnWarpInstall) {
        btnWarpInstall.addEventListener("click", async () => {
            btnWarpInstall.disabled = true;
            const originalText = btnWarpInstall.innerHTML;
            btnWarpInstall.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> ${tHtml("settings_warp_installing", "Установка...")}`;
            
            const res = await apiFetch("/api/system/warp/install", { method: "POST" });
            btnWarpInstall.disabled = false;
            btnWarpInstall.innerHTML = originalText;
            
            if (res && res.success) {
                showToast(t("settings_warp_toast_install_success", "Cloudflare WARP успешно установлен!"));
                await loadWarpStatus();
            } else {
                toastWarpFailure(res, t("toast_warp_install_fail", "Не удалось установить WARP"));
            }
        });
    }

    const btnWarpConnect = ui.el("settings.system.warpConnectBtn");
    if (btnWarpConnect) {
        btnWarpConnect.addEventListener("click", async () => {
            btnWarpConnect.disabled = true;
            const originalText = btnWarpConnect.innerHTML;
            btnWarpConnect.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> ${tHtml("settings_warp_connecting", "Подключение...")}`;
            
            const res = await apiFetch("/api/system/warp/connect", { method: "POST" });
            btnWarpConnect.disabled = false;
            btnWarpConnect.innerHTML = originalText;
            
            if (res && res.success) {
                showToast(t("settings_warp_toast_connect_success", "WARP успешно подключен!"));
                await loadWarpStatus();
            } else {
                toastWarpFailure(res, t("toast_warp_connect_fail", "Не удалось подключить WARP"));
            }
        });
    }

    const btnWarpDisconnect = ui.el("settings.system.warpDisconnectBtn");
    if (btnWarpDisconnect) {
        btnWarpDisconnect.addEventListener("click", async () => {
            const rules = window.warpDependentRules || [];
            if (rules.length > 0) {
                const ruleNames = rules.map(r => `• ${r.remark}`).join("\n");
                const warningMsg = t(
                    "settings_warp_warn_disconnect_body",
                    "Внимание! Отключение WARP приведет к временной деактивации следующих правил маршрутизации:\n\n{rules}\n\nДоступ к ресурсам в этих правилах пропадет! Вы уверены, что хотите продолжить?"
                ).replace("{rules}", ruleNames);
                
                const confirmed = await showConfirmDialog({
                    title: t("settings_warp_warn_disconnect_title", "Отключение WARP"),
                    message: warningMsg,
                    type: "warning",
                    okText: t("disconnect", "Отключить")
                });
                if (!confirmed) {
                    return;
                }
            }
            
            btnWarpDisconnect.disabled = true;
            const originalText = btnWarpDisconnect.innerHTML;
            btnWarpDisconnect.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> ${tHtml("settings_warp_disconnecting", "Отключение...")}`;
            
            const res = await apiFetch("/api/system/warp/disconnect", { method: "POST" });
            btnWarpDisconnect.disabled = false;
            btnWarpDisconnect.innerHTML = originalText;
            
            if (res && res.success) {
                showToast(t("settings_warp_toast_disconnect_success", "WARP успешно отключен!"));
                await loadWarpStatus();
            } else {
                toastWarpFailure(res, t("toast_warp_disconnect_fail", "Не удалось отключить WARP"));
            }
        });
    }

    const btnWarpUninstall = ui.el("settings.system.warpUninstallBtn");
    if (btnWarpUninstall) {
        btnWarpUninstall.addEventListener("click", async () => {
            const rules = window.warpDependentRules || [];
            if (rules.length > 0) {
                const ruleNames = rules.map(r => `• ${r.remark}`).join("\n");
                const warningMsg = t(
                    "settings_warp_warn_uninstall_body",
                    "Внимание! Удаление WARP приведет к временной деактивации следующих правил маршрутизации:\n\n{rules}\n\nДоступ к ресурсам в этих правилах пропадет! Вы уверены, что хотите продолжить?"
                ).replace("{rules}", ruleNames);
                
                const confirmedRules = await showConfirmDialog({
                    title: t("settings_warp_warn_uninstall_title", "Удаление WARP"),
                    message: warningMsg,
                    type: "danger",
                    okText: t("confirm_ok_btn", "Продолжить")
                });
                if (!confirmedRules) {
                    return;
                }
            }
            
            const confirmed = await showConfirmDialog({
                title: t("settings_warp_warn_uninstall_title", "Удаление WARP"),
                message: t("confirm_warp_uninstall", "Вы действительно хотите полностью удалить Cloudflare WARP с сервера?"),
                type: "danger",
                okText: t("uninstall", "Удалить")
            });
            if (!confirmed) {
                return;
            }
            
            btnWarpUninstall.disabled = true;
            const originalText = btnWarpUninstall.innerHTML;
            btnWarpUninstall.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> ${tHtml("settings_warp_uninstalling", "Удаление...")}`;
            
            const res = await apiFetch("/api/system/warp/uninstall", { method: "POST" });
            btnWarpUninstall.disabled = false;
            btnWarpUninstall.innerHTML = originalText;
            
            if (res && res.success) {
                showToast(t("settings_warp_toast_uninstall_success", "Cloudflare WARP успешно удален!"));
                await loadWarpStatus();
            } else {
                toastWarpFailure(res, t("toast_warp_uninstall_fail", "Не удалось удалить WARP"));
            }
        });
    }

    const btnWarpApplyKey = ui.el("settings.system.warpApplyKeyBtn");
    if (btnWarpApplyKey) {
        btnWarpApplyKey.addEventListener("click", async () => {
            const key = (ui.getValue("settings.system.warpLicenseInput") || "").trim();
            if (!key) {
                showToast(t("toast_warp_key_required", "Пожалуйста, введите лицензионный ключ WARP+"), "error");
                return;
            }
            
            btnWarpApplyKey.disabled = true;
            const originalText = btnWarpApplyKey.innerHTML;
            btnWarpApplyKey.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> ${tHtml("settings_warp_registering", "Регистрация...")}`;
            
            const res = await apiFetch("/api/system/warp/register", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ license_key: key })
            });
            btnWarpApplyKey.disabled = false;
            btnWarpApplyKey.innerHTML = originalText;
            
            if (res && res.success) {
                showToast(t("settings_warp_toast_register_success", "Лицензионный ключ успешно применен!"));
                await loadWarpStatus();
            } else {
                toastWarpFailure(res, t("toast_warp_key_fail", "Не удалось применить лицензионный ключ"));
            }
        });
    }

    const btnWarpRegisterFree = ui.el("settings.system.warpRegisterFreeBtn");
    if (btnWarpRegisterFree) {
        btnWarpRegisterFree.addEventListener("click", async () => {
            const confirmed = await showConfirmDialog({
                title: t("settings_warp_reset_free_title", "Сброс аккаунта"),
                message: t("confirm_warp_reset_free", "Вы действительно хотите сбросить аккаунт WARP+ на бесплатный?"),
                type: "warning",
                okText: t("confirm_ok_btn", "Сбросить")
            });
            if (!confirmed) {
                return;
            }
            btnWarpRegisterFree.disabled = true;
            const originalText = btnWarpRegisterFree.innerHTML;
            btnWarpRegisterFree.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> ${tHtml("settings_warp_registering", "Сброс...")}`;
            
            const res = await apiFetch("/api/system/warp/register", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ license_key: "" })
            });
            btnWarpRegisterFree.disabled = false;
            btnWarpRegisterFree.innerHTML = originalText;
            
            if (res && res.success) {
                showToast(t("settings_warp_toast_register_success", "Регистрация бесплатного аккаунта выполнена!"));
                await loadWarpStatus();
            } else {
                toastWarpFailure(res, t("toast_warp_free_fail", "Не удалось зарегистрировать бесплатный аккаунт"));
            }
        });
    }
}
