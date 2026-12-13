import { loadStats, loadGlobalTrafficChart, loadDashboardClients } from "../dashboard.js";
import {
    ensureInboundsReady,
    ensureXrayReady,
    ensureHysteriaReady,
    ensureSingboxReady,
    ensureRoutingReady,
    ensureSettingsReady,
    getLoadedTabModule,
} from "./tab_loaders.js";
import { t } from "../i18n.js";
import { ui } from "../../facade/index.js";

export let currentTab = "dashboard";
let logsInterval = null;
let statsInterval = null;

const TAB_ROOT_KEYS = {
    dashboard: "dashboard.root",
    inbounds: "inbounds.root",
    xray: "xray.root",
    hysteria: "hysteria.root",
    singbox: "singbox.root",
    routing: "routingTab.root",
    settings: "settings.root",
};

const NAV_BTN_KEYS = {
    dashboard: "nav.dashboardBtn",
    inbounds: "nav.inboundsBtn",
    xray: "nav.xrayBtn",
    hysteria: "nav.hysteriaBtn",
    singbox: "nav.singboxBtn",
    routing: "nav.routingBtn",
    settings: "nav.settingsBtn",
};

export function updateCurrentTabTitle() {
    const titleEl = ui.el("topbar.tabTitle");
    if (!titleEl) return;

    switch (currentTab) {
        case "dashboard":
            titleEl.innerText = t("dashboard_title", "Мониторинг ресурсов");
            break;
        case "inbounds":
            titleEl.innerText = t("inbounds_title", "Входящие подключения (Inbounds)");
            break;
        case "xray":
            titleEl.innerText = t("xray_title", "Логи и управление ядром");
            break;
        case "xray-config":
            titleEl.innerText = t("xray_config_title", "Конфигурация Xray");
            break;
        case "hysteria":
            titleEl.innerText = t("hysteria_title", "Hysteria 2 - Управление");
            break;
        case "hysteria-config":
            titleEl.innerText = t("hysteria_config_title", "Конфигурация Hysteria 2");
            break;
        case "singbox":
            titleEl.innerText = t("singbox_title", "sing-box - Управление");
            break;
        case "singbox-config":
            titleEl.innerText = t("singbox_config_title", "Конфигурация sing-box");
            break;
        case "routing":
            titleEl.innerText = t("routing_title", "Маршрутизация");
            break;
        case "settings":
            titleEl.innerText = t("settings_title", "Настройки панели");
            break;
        case "audit-logs":
            titleEl.innerText = t("audit_logs_title", "Журнал аудита");
            break;
        default:
            break;
    }
}

export function switchTab(tabId) {
    currentTab = tabId;

    const targetNavBtn = NAV_BTN_KEYS[tabId] ? ui.el(NAV_BTN_KEYS[tabId]) : null;
    ui.all("nav.items").forEach(btn => {
        const isActive = btn === targetNavBtn || btn.getAttribute("data-tab") === tabId;
        btn.classList.toggle("active", isActive);
        if (typeof btn.setAttribute === "function") {
            btn.setAttribute("data-state", isActive ? "active" : "inactive");
        }
    });

    const targetPanel = TAB_ROOT_KEYS[tabId] ? ui.el(TAB_ROOT_KEYS[tabId]) : null;
    ui.all("nav.tabPanels").forEach(content => {
        const isActive = content === targetPanel || content.id === `tab-${tabId}`;
        content.classList.toggle("active", isActive);
        if (typeof content.setAttribute === "function") {
            content.setAttribute("data-state", isActive ? "active" : "inactive");
        }
    });
    
    // Stop any active real-time log streams only for modules already loaded
    getLoadedTabModule("xray")?.stopLogsStream();
    getLoadedTabModule("hysteria")?.stopHysteriaLogsStream();
    getLoadedTabModule("singbox")?.core?.stopSingboxLogsStream();

    if (logsInterval) {
        clearInterval(logsInterval);
        logsInterval = null;
    }
    
    if (statsInterval) {
        clearInterval(statsInterval);
        statsInterval = null;
    }

    updateCurrentTabTitle();
    
    if (tabId === "dashboard") {
        const p = Promise.all([
            loadStats(),
            loadGlobalTrafficChart(),
            loadDashboardClients()
        ]);
        statsInterval = setInterval(loadStats, 5000);
        return p;
    } else if (tabId === "inbounds") {
        return ensureInboundsReady().then(m => {
            if (currentTab !== tabId) return;
            return m.loadInbounds();
        });
    } else if (tabId === "xray") {
        return ensureXrayReady().then(m => {
            if (currentTab !== tabId) return;
            m.startLogsStream();
            return Promise.all([m.loadCoreInfo(), m.loadGeoInfo()]);
        });
    } else if (tabId === "xray-config") {
        return ensureXrayReady().then(m => {
            if (currentTab !== tabId) return;
            return m.loadXrayConfig();
        });
    } else if (tabId === "hysteria") {
        return ensureHysteriaReady().then(m => {
            if (currentTab !== tabId) return;
            m.startHysteriaLogsStream();
            return m.loadHysteriaCoreInfo();
        });
    } else if (tabId === "hysteria-config") {
        return ensureHysteriaReady().then(m => {
            if (currentTab !== tabId) return;
            return m.loadHysteriaConfig();
        });
    } else if (tabId === "singbox") {
        return ensureSingboxReady().then(({ core }) => {
            if (currentTab !== tabId) return;
            core.startSingboxLogsStream();
            return core.loadSingboxCoreInfo();
        });
    } else if (tabId === "singbox-config") {
        return ensureSingboxReady().then(({ config }) => {
            if (currentTab !== tabId) return;
            return config.loadSingboxConfig();
        });
    } else if (tabId === "routing") {
        return ensureRoutingReady().then(m => {
            if (currentTab !== tabId) return;
            return Promise.all([m.loadOutbounds(), m.loadRoutingRules()]);
        });
    } else if (tabId === "settings") {
        return ensureSettingsReady().then(({ settings }) => {
            if (currentTab !== tabId) return;
            return Promise.all([
                settings.loadSettings(),
                settings.loadOptimizationStatus(),
                settings.loadIpv6Status(),
            ]);
        });
    } else if (tabId === "audit-logs") {
        return ensureSettingsReady().then(({ auditLogs }) => {
            if (currentTab !== tabId) return;
            return auditLogs.loadAuditLogs();
        });
    }
}

window.addEventListener("page-translated", () => {
    updateCurrentTabTitle();
});

window.addEventListener("language-changed", async () => {
    try {
        if (currentTab === "xray") {
            const m = await ensureXrayReady();
            m.loadCoreInfo();
        } else if (currentTab === "hysteria") {
            const m = await ensureHysteriaReady();
            m.loadHysteriaCoreInfo();
        } else if (currentTab === "singbox") {
            const { core } = await ensureSingboxReady();
            core.loadSingboxCoreInfo();
        } else if (currentTab === "dashboard") {
            loadStats();
        } else if (currentTab === "routing") {
            const m = await ensureRoutingReady();
            m.loadOutbounds();
            m.loadRoutingRules();
        } else if (currentTab === "settings") {
            const { warp, appearance } = await ensureSettingsReady();
            warp.loadWarpStatus();
            appearance.loadUiThemes();
        }
    } catch (e) {
        console.error("[router] Error refreshing current view on language change:", e);
    }
});
