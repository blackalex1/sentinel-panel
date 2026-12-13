import { loadSingboxConfig, setupSingboxConfigListeners } from "./config.js";
import { createCoreTabController } from "../shared/core_controller.js";

export { loadSingboxConfig };

const singboxController = createCoreTabController({
    prefix: "singbox",
    topbarBadgeKey: "topbar.singboxStatusBadge",
    apiBase: "/api/singbox",
    storagePrefix: "singbox",
    maxLogLines: 300,
    initCustomVersionSelect: false,
    reloadOnRestart: false,
    classifyLogLine: (clean) => {
        if (clean.includes("[WARN]") || clean.includes("warning")) return "var(--accent-orange)";
        if (clean.includes("[ERROR]") || clean.includes("error")) return "var(--accent-rose)";
        if (clean.includes("[INFO]") || clean.includes("info")) return "var(--accent-blue)";
        return "";
    },
    i18n: {
        installed: "singbox_installed",
        btnUpdate: "singbox_btn_update",
        updated: "singbox_updated",
        updating: "core_btn_updating",
        btnStop: "singbox_btn_stop",
        btnStart: "singbox_btn_start",
        statusActive: "singbox_status_active",
        statusStopped: "singbox_status_stopped",
        statusActiveFallback: "sing-box: Активен",
        statusStoppedFallback: "sing-box: Остановлен",
        restarted: "singbox_restarted",
        stoppedToast: "singbox_stopped_toast",
        startedToast: "singbox_started_toast",
        updateStarted: "singbox_update_started",
        updateSuccess: "singbox_update_success",
        updateError: "singbox_update_error",
    },
    onAfterLoad: () => loadSingboxConfig(),
});

export const loadSingboxCoreInfo = singboxController.loadInfo;
export const loadSingboxLogs = singboxController.loadLogs;
export const startSingboxLogsStream = singboxController.startLogsStream;
export const stopSingboxLogsStream = singboxController.stopLogsStream;

export function setupSingboxCoreListeners() {
    singboxController.setupListeners();
    setupSingboxConfigListeners();
}
