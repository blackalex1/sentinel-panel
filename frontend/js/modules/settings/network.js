import { apiFetch } from "../../api.js";
import { showToast } from "../../ui.js";
import { t, tHtml } from "../../i18n.js";
import { loadBbrStatus } from "../../dashboard.js";
import { ui } from "../../../facade/index.js";

function toastFailure(res, fallbackMsg) {
    const tone = (res && (res.warning || res.mock_mode || res.agent_unavailable)) ? "warning" : "error";
    showToast((res && res.msg) ? res.msg : fallbackMsg, tone);
}

export async function loadOptimizationStatus() {
    const badge = ui.el("settings.system.optimizationBadge");

    const res = await apiFetch("/api/system/optimization/status");
    if (res && res.success) {
        if (badge) {
            if (res.optimized) {
                ui.setState("settings.system.optimizationBadge", "applied", { text: t("settings_sys_opt_active") });
                badge.className = "badge success-badge";
            } else {
                ui.setState("settings.system.optimizationBadge", "pending", { text: t("settings_sys_opt_inactive") });
                badge.className = "badge warning-badge";
            }
        }
        return Boolean(res.optimized);
    }
    if (badge) {
        ui.setState("settings.system.optimizationBadge", "error", { text: "Error" });
        badge.className = "badge danger-badge";
    }
    return false;
}

export async function loadIpv6Status() {
    const badge = ui.el("settings.network.ipv6Badge");
    if (!badge) return;

    const res = await apiFetch("/api/system/ipv6/status");
    if (res && res.success) {
        if (res.ipv6_disabled) {
            ui.setState("settings.network.ipv6Badge", "disabled", { text: t("settings_ipv6_disabled", "Отключен") });
            badge.className = "badge danger-badge";
        } else {
            ui.setState("settings.network.ipv6Badge", "enabled", { text: t("settings_ipv6_enabled", "Включен") });
            badge.className = "badge success-badge";
        }
    } else {
        ui.setState("settings.network.ipv6Badge", "warning", { text: "Error" });
        badge.className = "badge warning-badge";
    }
}

export function setupNetworkListeners() {
    const enableBbrBtn = ui.el("dashboard.metrics.enableBbrBtn");
    if (enableBbrBtn) {
        enableBbrBtn.addEventListener("click", async () => {
            enableBbrBtn.disabled = true;
            enableBbrBtn.innerText = t("dashboard_enabling_bbr");
            const res = await apiFetch("/api/system/bbr/enable", { method: "POST" });
            enableBbrBtn.disabled = false;
            enableBbrBtn.innerText = t("dashboard_enable_bbr");
            if (res && res.success) {
                const isBbrActive = await loadBbrStatus();
                if (isBbrActive) {
                    showToast(t("bbr_enabled"));
                } else {
                    toastFailure(res, t("bbr_enable_error"));
                }
            } else {
                toastFailure(res, t("bbr_enable_error"));
            }
        });
    }

    const btnApplyOptimizations = ui.el("settings.system.applyOptimizationsBtn");
    if (btnApplyOptimizations) {
        btnApplyOptimizations.addEventListener("click", async () => {
            btnApplyOptimizations.disabled = true;
            const originalText = btnApplyOptimizations.innerHTML;
            btnApplyOptimizations.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> ${tHtml("settings_sys_opt_applying")}`;

            const res = await apiFetch("/api/system/optimization/apply", { method: "POST" });
            btnApplyOptimizations.disabled = false;
            btnApplyOptimizations.innerHTML = originalText;

            if (res && res.success) {
                const isOptActive = await loadOptimizationStatus();
                await loadBbrStatus();
                if (isOptActive) {
                    showToast(t("settings_sys_opt_success"));
                } else {
                    toastFailure(res, t("settings_sys_opt_error"));
                }
            } else {
                toastFailure(res, t("settings_sys_opt_error"));
            }
        });
    }

    const btnDisableIpv6 = ui.el("settings.network.disableIpv6Btn");
    if (btnDisableIpv6) {
        btnDisableIpv6.addEventListener("click", async () => {
            btnDisableIpv6.disabled = true;
            const originalHtml = btnDisableIpv6.innerHTML;
            btnDisableIpv6.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> ${tHtml("settings_ipv6_disabling", "Отключение...")}`;

            const res = await apiFetch("/api/system/ipv6/set", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ disable: true })
            });
            btnDisableIpv6.disabled = false;
            btnDisableIpv6.innerHTML = originalHtml;

            if (res && res.success) {
                showToast(res.msg || t("settings_ipv6_disabled_success", "IPv6 успешно отключен!"));
                await loadIpv6Status();
            } else {
                toastFailure(res, t("settings_ipv6_error", "Ошибка настройки IPv6"));
            }
        });
    }

    const btnEnableIpv6 = ui.el("settings.network.enableIpv6Btn");
    if (btnEnableIpv6) {
        btnEnableIpv6.addEventListener("click", async () => {
            btnEnableIpv6.disabled = true;
            const originalHtml = btnEnableIpv6.innerHTML;
            btnEnableIpv6.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> ${tHtml("settings_ipv6_enabling", "Включение...")}`;
            
            const res = await apiFetch("/api/system/ipv6/set", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ disable: false })
            });
            btnEnableIpv6.disabled = false;
            btnEnableIpv6.innerHTML = originalHtml;

            if (res && res.success) {
                showToast(res.msg || t("settings_ipv6_enabled_success", "IPv6 успешно включен!"));
                await loadIpv6Status();
            } else {
                toastFailure(res, t("settings_ipv6_error", "Ошибка настройки IPv6"));
            }
        });
    }
}
