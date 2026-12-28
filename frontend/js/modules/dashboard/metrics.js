import { apiFetch } from "../../api.js";
import { formatBytes, isPerfLiteEnabled } from "../../ui.js";
import { t } from "../../i18n.js";
import { updateChart } from "./charts.js";
import { SentinelServerMascot } from "./mascot.js";
import { updateCoreStatusBadge } from "../shared/core_controller.js";
import { ui } from "../../../facade/index.js";

let lastNetUp = null;
let lastNetDown = null;
let lastStatsTime = null;
let serverMascotInstance = null;
let perfModeListenerBound = false;

export function initServerMascot() {
    if (!perfModeListenerBound && typeof window !== "undefined") {
        perfModeListenerBound = true;
        window.addEventListener("sentinel:perf-mode-changed", (e) => {
            if (serverMascotInstance) {
                serverMascotInstance.setReducedMotion(Boolean(e?.detail?.enabled));
            }
        });
    }
    const canvas = ui.el("mascot.canvas");
    if (!serverMascotInstance && canvas) {
        serverMascotInstance = new SentinelServerMascot(canvas, ui.el("mascot.wrapper"));
        serverMascotInstance.setReducedMotion(isPerfLiteEnabled());
        serverMascotInstance.setOnClick(() => {
            loadStats();
        });
    }
    return serverMascotInstance;
}

export async function loadStats() {
    const res = await apiFetch("/panel/api/server/status");
    if (!res || !res.success) return;

    const obj = res.obj;

    // Topbar badges + system info card states
    const xrayRunning = Boolean(obj.xray && obj.xray.state === "running");
    updateCoreStatusBadge(
        "topbar.xrayStatusBadge",
        xrayRunning,
        "xray_status_active",
        "xray_status_stopped",
        "Xray: Активен",
        "Xray: Остановлен"
    );
    ui.setState("dashboard.metrics.xrayState", xrayRunning ? "running" : "stopped", {
        i18nKey: xrayRunning ? "xray_state_running" : "xray_state_stopped",
        text: t(xrayRunning ? "xray_state_running" : "xray_state_stopped"),
    });

    const hysteriaRunning = Boolean(obj.hysteria && obj.hysteria.state === "running");
    updateCoreStatusBadge(
        "topbar.hysteriaStatusBadge",
        hysteriaRunning,
        "hysteria_status_active",
        "hysteria_status_stopped",
        "Hysteria: Активен",
        "Hysteria: Остановлен"
    );
    ui.setState("dashboard.metrics.hysteriaState", hysteriaRunning ? "running" : "stopped", {
        i18nKey: hysteriaRunning ? "hysteria_state_running" : "hysteria_state_stopped",
        text: t(hysteriaRunning ? "hysteria_state_running" : "hysteria_state_stopped"),
    });

    const singboxRunning = Boolean(obj.singbox && obj.singbox.state === "running");
    updateCoreStatusBadge(
        "topbar.singboxStatusBadge",
        singboxRunning,
        "singbox_status_active",
        "singbox_status_stopped",
        "sing-box: Активен",
        "sing-box: Остановлен"
    );

    // Metrics values
    ui.setText("dashboard.charts.cpuDetailText", `${obj.cpu.toFixed(1)}%`);

    const memCurrent = obj.mem.current / (1024 ** 3);
    const memTotal = obj.mem.total / (1024 ** 3);
    ui.setText("dashboard.charts.ramDetailText", `${memCurrent.toFixed(1)} / ${memTotal.toFixed(1)} GB`);

    let swapPercent = 0;
    if (obj.swap) {
        const swapCurrent = obj.swap.current / (1024 ** 3);
        const swapTotal = obj.swap.total / (1024 ** 3);
        ui.setText("dashboard.charts.swapDetailText", `${swapCurrent.toFixed(1)} / ${swapTotal.toFixed(1)} GB`);
        swapPercent = obj.swap.percent || 0;
    }

    ui.setText("dashboard.metrics.netUpTotal", formatBytes(obj.netIO.up));
    ui.setText("dashboard.metrics.netDownTotal", formatBytes(obj.netIO.down));

    let speedUp = 0;
    let speedDown = 0;
    const now = Date.now();
    if (lastNetUp !== null && lastNetDown !== null && lastStatsTime !== null) {
        const elapsedSeconds = (now - lastStatsTime) / 1000;
        if (elapsedSeconds > 0) {
            const diffUp = obj.netIO.up - lastNetUp;
            const diffDown = obj.netIO.down - lastNetDown;
            speedUp = diffUp >= 0 ? diffUp / elapsedSeconds : 0;
            speedDown = diffDown >= 0 ? diffDown / elapsedSeconds : 0;

            ui.setText("dashboard.metrics.netSpeedUp", `${formatBytes(speedUp)}/s`);
            ui.setText("dashboard.metrics.netSpeedDown", `${formatBytes(speedDown)}/s`);
        }
    }

    lastNetUp = obj.netIO.up;
    lastNetDown = obj.netIO.down;
    lastStatsTime = now;

    if (obj.disk) {
        const diskCurrent = obj.disk.current / (1024 ** 3);
        const diskTotal = obj.disk.total / (1024 ** 3);
        ui.setText("dashboard.charts.diskDetailText", `${diskCurrent.toFixed(1)} / ${diskTotal.toFixed(1)} GB`);
    }

    // Uptime and versions
    const hours = Math.floor(obj.uptime / 3600);
    const minutes = Math.floor((obj.uptime % 3600) / 60);
    ui.setText(
        "dashboard.metrics.uptime",
        t("uptime_format", "{hours}ч {minutes}м").replace("{hours}", hours).replace("{minutes}", minutes)
    );

    if (obj.xray) ui.setText("dashboard.metrics.xrayVersion", obj.xray.version);
    if (obj.hysteria) ui.setText("dashboard.metrics.hysteriaVersion", obj.hysteria.version);

    if (obj.singbox) {
        ui.setState("dashboard.metrics.singboxState", singboxRunning ? "running" : "stopped", {
            i18nKey: singboxRunning ? "singbox_state_running" : "singbox_state_stopped",
            text: singboxRunning ? t("singbox_state_running") : t("singbox_state_stopped"),
        });
        ui.setText("dashboard.metrics.singboxVersion", obj.singbox.version || "—");
    }

    if (obj.bbr !== undefined) {
        renderBbrStatus(obj.bbr.enabled);
    }

    ui.setText("dashboard.metrics.serverIp", window.location.hostname);

    const isAnyCoreRunning = xrayRunning || hysteriaRunning || singboxRunning;

    // Update Mascot Engine
    const mascot = initServerMascot();
    if (mascot) {
        mascot.setRunningState(isAnyCoreRunning);
        mascot.setMetrics(obj.cpu, (memCurrent / memTotal) * 100, speedUp, speedDown);
    }

    updateChart(obj.cpu, (memCurrent / memTotal) * 100, swapPercent, obj.disk ? obj.disk.percent : 0);
}

export function renderBbrStatus(bbrEnabled) {
    if (!ui.exists("dashboard.metrics.bbrStatus")) return;

    if (bbrEnabled) {
        ui.setState("dashboard.metrics.bbrStatus", "enabled", {
            i18nKey: "bbr_status_active",
            text: t("bbr_status_active"),
        });
        ui.hide("dashboard.metrics.enableBbrBtn");
    } else {
        ui.setState("dashboard.metrics.bbrStatus", "disabled", {
            i18nKey: "bbr_status_disabled",
            text: t("bbr_status_disabled"),
        });
        ui.show("dashboard.metrics.enableBbrBtn", { display: "inline-block" });
    }
}

export async function loadBbrStatus() {
    const bbrRes = await apiFetch("/api/system/bbr");
    if (bbrRes && bbrRes.success) {
        renderBbrStatus(bbrRes.bbr_enabled);
        return Boolean(bbrRes.bbr_enabled);
    }
    ui.setState("dashboard.metrics.bbrStatus", "disabled", {
        i18nKey: "bbr_status_error",
        text: t("bbr_status_error"),
    });
    ui.hide("dashboard.metrics.enableBbrBtn");
    return false;
}
