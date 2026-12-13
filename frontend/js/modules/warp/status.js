import { apiFetch } from "../../api.js";
import { t } from "../../i18n.js";
import { ui } from "../../../facade/index.js";

export async function loadWarpStatus() {
    const installedBadge = ui.el("settings.system.warpInstalledBadge");
    const statusBadge = ui.el("settings.system.warpStatusBadge");
    const accountBadge = ui.el("settings.system.warpAccountBadge");
    const quotaBadge = ui.el("settings.system.warpQuotaBadge");

    if (!installedBadge) return;

    const res = await apiFetch("/api/system/warp/status");
    if (res) {
        if (res.mock_mode || res.agent_unavailable) {
            const badgeText = res.mock_mode
                ? t("settings_warp_badge_mock", "Mock-режим (нет службы)")
                : (res.msg || t("settings_warp_badge_not_installed", "Не установлен"));
            ui.setState("settings.system.warpInstalledBadge", "warning", { text: badgeText });
            installedBadge.className = "badge warning-badge";
            ui.show("settings.system.warpInstallBtn", { display: "block" });
            ui.hide("settings.system.warpConfigPanel");
            ui.hide("settings.system.warpStatusRow");
            ui.hide("settings.system.warpAccountRow");
            ui.hide("settings.system.warpQuotaRow");
            window.warpDependentRules = [];
            return res;
        }
        if (res.installed) {
            ui.setState("settings.system.warpInstalledBadge", "installed", { text: t("settings_warp_badge_installed", "Установлен") });
            installedBadge.className = "badge success-badge";

            ui.hide("settings.system.warpInstallBtn");
            ui.show("settings.system.warpConfigPanel", { display: "flex" });
            ui.show("settings.system.warpStatusRow", { display: "flex" });
            ui.show("settings.system.warpAccountRow", { display: "flex" });

            if (res.connected) {
                if (statusBadge) {
                    ui.setState("settings.system.warpStatusBadge", "connected", { text: t("settings_warp_badge_connected", "Подключен") });
                    statusBadge.className = "badge success-badge";
                }

                ui.hide("settings.system.warpConnectBtn");
                ui.show("settings.system.warpDisconnectBtn", { display: "block" });
            } else {
                if (statusBadge) {
                    ui.setState("settings.system.warpStatusBadge", "disconnected", { text: t("settings_warp_badge_disconnected", "Отключен") });
                    statusBadge.className = "badge warning-badge";
                }

                ui.show("settings.system.warpConnectBtn", { display: "block" });
                ui.hide("settings.system.warpDisconnectBtn");
            }

            const isPlus = res.type === "plus";
            if (accountBadge) {
                ui.setState("settings.system.warpAccountBadge", isPlus ? "plus" : "free", { text: isPlus ? "WARP+" : "Free" });
                accountBadge.className = isPlus ? "badge success-badge" : "badge secondary-badge";
            }

            // Handle quota display
            if (isPlus) {
                ui.show("settings.system.warpQuotaRow", { display: "flex" });
                if (quotaBadge) {
                    const quotaTxt = res.quota > 0
                        ? `${Math.max(0, (res.quota - res.usage) / (1024 * 1024 * 1024)).toFixed(1)} GB / ${(res.quota / (1024 * 1024 * 1024)).toFixed(1)} GB`
                        : t("settings_warp_quota_unlimited", "Безлимитно");
                    ui.setState("settings.system.warpQuotaBadge", "plus", { text: quotaTxt });
                    quotaBadge.className = "badge success-badge";
                }
            } else {
                ui.hide("settings.system.warpQuotaRow");
            }

            ui.setVisible("settings.system.warpRegisterFreeBtn", isPlus, { display: "block" });
            ui.setValue("settings.system.warpLicenseInput", res.license || "");

            window.warpDependentRules = res.dependent_rules || [];
        } else {
            ui.setState("settings.system.warpInstalledBadge", "not_installed", { text: t("settings_warp_badge_not_installed", "Не установлен") });
            installedBadge.className = "badge warning-badge";

            ui.show("settings.system.warpInstallBtn", { display: "block" });
            ui.hide("settings.system.warpConfigPanel");
            ui.hide("settings.system.warpStatusRow");
            ui.hide("settings.system.warpAccountRow");
            ui.hide("settings.system.warpQuotaRow");

            window.warpDependentRules = [];
        }
    }
}
