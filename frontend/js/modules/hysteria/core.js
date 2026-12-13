import { apiFetch } from "../../api.js";
import { showToast, showConfirmDialog } from "../../ui.js";
import { t } from "../../i18n.js";
import { loadHysteriaConfig } from "./config_ui/render.js";
import { createCoreTabController } from "../shared/core_controller.js";
import { ui } from "../../../facade/index.js";

const hysteriaController = createCoreTabController({
    prefix: "hysteria",
    topbarBadgeKey: "topbar.hysteriaStatusBadge",
    apiBase: "/api/hysteria",
    storagePrefix: "hysteria",
    maxLogLines: 300,
    initCustomVersionSelect: false,
    reloadOnRestart: true,
    classifyLogLine: (clean) => {
        const lower = clean.toLowerCase();
        if (lower.includes("warn") || clean.includes("[Warning]")) return "var(--accent-orange)";
        if (lower.includes("err") || clean.includes("[Error]")) return "var(--accent-rose)";
        if (clean.includes("connected") || clean.includes("authenticate")) return "var(--accent-blue)";
        return "";
    },
    i18n: {
        installed: "hysteria_installed",
        btnUpdate: "hysteria_btn_update",
        updated: "hysteria_updated",
        updating: "hysteria_updating",
        btnStop: "hysteria_btn_stop",
        btnStart: "hysteria_btn_start",
        statusActive: "hysteria_status_active",
        statusStopped: "hysteria_status_stopped",
        statusActiveFallback: "Hysteria: Активен",
        statusStoppedFallback: "Hysteria: Остановлен",
        restarted: "hysteria_restarted",
        stoppedToast: "hysteria_stopped_toast",
        startedToast: "hysteria_started_toast",
        updateStarted: "hysteria_update_started",
        updateSuccess: "hysteria_update_success",
        updateError: "hysteria_update_error",
    },
    onBeforeLoad: () => loadHysteriaCertStatus(),
    onAfterLoad: () => loadHysteriaConfig(),
});

export const loadHysteriaCoreInfo = hysteriaController.loadInfo;
export const loadHysteriaLogs = hysteriaController.loadLogs;
export const startHysteriaLogsStream = hysteriaController.startLogsStream;
export const stopHysteriaLogsStream = hysteriaController.stopLogsStream;

export function setupHysteriaCoreListeners() {
    hysteriaController.setupListeners();

    ui.bindActions({
        "hysteria.reissueCertBtn": async (e) => {
            const reissueBtn = e.currentTarget;
            const confirmed = await showConfirmDialog({
                title: t("hysteria_cert_alert_title"),
                message: t("hysteria_cert_reissue_confirm"),
                type: "danger",
                okText: t("reissue_cert"),
            });
            if (!confirmed) return;

            reissueBtn.disabled = true;
            showToast(t("hysteria_cert_reissuing_toast"), "info");

            const res = await apiFetch("/api/hysteria/certificate/regenerate", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ force: true }),
            });

            reissueBtn.disabled = false;
            if (res && res.success) {
                showToast(t("hysteria_cert_reissue_success"));
                loadHysteriaCertStatus();
                loadHysteriaCoreInfo();
            } else {
                showToast(res && res.msg ? res.msg : t("hysteria_cert_reissue_error"), "error");
            }
        },
        "hysteria.copyFpBtn": () => {
            const fpEl = ui.el("hysteria.certFingerprint");
            if (fpEl && fpEl.innerText && fpEl.innerText !== "—") {
                navigator.clipboard.writeText(fpEl.innerText).then(() => {
                    showToast(t("hysteria_cert_fp_copied"));
                }).catch(() => {
                    showToast(t("hysteria_cert_fp_copy_error"), "error");
                });
            }
        },
    });
}

export async function loadHysteriaCertStatus() {
    const res = await apiFetch("/api/hysteria/certificate/status");
    const badgeEl = ui.el("hysteria.certStatusBadge");
    if (!res || !res.success || !res.obj) {
        if (badgeEl) {
            ui.setState("hysteria.certStatusBadge", "error", {
                i18nKey: "hysteria_cert_status_error",
                text: t("hysteria_cert_status_error", "Ошибка"),
            });
        }
        return;
    }
    const cert = res.obj;

    const alertList = ui.el("hysteria.certAlertList");
    const expiryEl = ui.el("hysteria.certExpiry");

    ui.setText("hysteria.certFingerprint", cert.fingerprint_sha256 || "—");
    ui.setText("hysteria.certCn", cert.common_name || "—");
    ui.setText("hysteria.certSans", cert.sans && cert.sans.length > 0 ? cert.sans.join(", ") : "—");

    if (expiryEl) {
        if (cert.expires_at) {
            const daysText = t("hysteria_cert_days_left").replace("{days}", cert.days_left);
            ui.setState("hysteria.certExpiry", cert.days_left > 30 ? "ok" : "expiring", {
                text: `${cert.expires_at} (${daysText})`,
            });
        } else {
            ui.setState("hysteria.certExpiry", null, { text: "—" });
        }
    }

    if (cert.needs_reissue || !cert.valid) {
        if (badgeEl) {
            ui.setState("hysteria.certStatusBadge", "needs_reissue", {
                i18nKey: "hysteria_cert_status_needs_reissue",
                text: t("hysteria_cert_status_needs_reissue"),
            });
        }
        ui.show("hysteria.certAlertBox", { display: "block" });
        if (alertList) {
            alertList.replaceChildren();
            (cert.reissue_reasons || [t("hysteria_cert_status_needs_reissue")]).forEach((reason) => {
                const li = document.createElement("li");
                li.textContent = reason;
                alertList.appendChild(li);
            });
        }
    } else {
        if (badgeEl) {
            ui.setState("hysteria.certStatusBadge", "valid", {
                i18nKey: "hysteria_cert_status_valid",
                text: t("hysteria_cert_status_valid"),
            });
        }
        ui.hide("hysteria.certAlertBox");
    }
}
