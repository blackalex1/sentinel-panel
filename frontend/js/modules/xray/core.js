import { loadXrayConfig } from "./config_ui/render.js";
import { createCoreTabController } from "../shared/core_controller.js";

const xrayController = createCoreTabController({
    prefix: "xray",
    topbarBadgeKey: "topbar.xrayStatusBadge",
    apiBase: "/api/xray",
    storagePrefix: "xray",
    maxLogLines: 500,
    initCustomVersionSelect: true,
    reloadOnRestart: false,
    classifyLogLine: (clean) => {
        if (clean.includes("[Warning]")) return "var(--accent-orange)";
        if (clean.includes("[Error]")) return "var(--accent-rose)";
        if (clean.includes("api:")) return "var(--accent-blue)";
        return "";
    },
    i18n: {
        installed: "xray_installed",
        btnUpdate: "xray_btn_update",
        updated: "xray_updated",
        updating: "core_btn_updating",
        btnStop: "xray_btn_stop",
        btnStart: "xray_btn_start",
        statusActive: "xray_status_active",
        statusStopped: "xray_status_stopped",
        statusActiveFallback: "Xray: Активен",
        statusStoppedFallback: "Xray: Остановлен",
        restarted: "xray_restarted",
        stoppedToast: "xray_stopped_toast",
        startedToast: "xray_started_toast",
        updateStarted: "xray_update_started",
        updateSuccess: "xray_update_success",
        updateError: "xray_update_error",
    },
    onAfterLoad: () => loadXrayConfig(),
});

export const loadCoreInfo = xrayController.loadInfo;
export const loadLogs = xrayController.loadLogs;
export const startLogsStream = xrayController.startLogsStream;
export const stopLogsStream = xrayController.stopLogsStream;
export const setupXrayCoreListeners = xrayController.setupListeners;
