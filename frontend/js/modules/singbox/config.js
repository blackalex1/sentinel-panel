import { apiFetch } from "../../api.js";
import { showToast } from "../../ui.js";
import { t, tHtml } from "../../i18n.js";
import { initEditorModal } from "../xray/config_ui/editor_modal.js";
import { setupCoreConfigEditor, updateConfigModeBadge } from "../shared/core_controller.js";
import { renderCoreConfigSummary } from "../shared/config_renderer.js";
import { ui } from "../../../facade/index.js";

initEditorModal();

let cachedSingboxSummary = null;

export async function loadSingboxConfig() {
    const res = await apiFetch("/api/singbox/config");
    if (!res || !res.success) return;

    window.singboxConfig = res.config;
    cachedSingboxSummary = res.summary || null;

    updateConfigModeBadge("singbox.configModeBadge", res.use_custom === true);
    ui.setValue("singbox.configRawTextarea", JSON.stringify(res.config, null, 2));

    renderSingboxConfig(res.config, cachedSingboxSummary);
}

export function renderSingboxConfig(config, summary = cachedSingboxSummary) {
    const parsedContainer = ui.el("singbox.configParsedContainer");
    if (!parsedContainer) return;

    if (!config) {
        parsedContainer.innerHTML = `<div style="text-align: center; padding: 40px 20px; color: var(--text-muted);">${tHtml("singbox_no_config", "Конфигурация Sing-box пуста или не загружена")}</div>`;
        return;
    }

    renderCoreConfigSummary(parsedContainer, summary, {
        inboundsEditAllTarget: "singbox-inbounds",
        outboundsEditAllTarget: "singbox-outbounds",
        onLogControlChange: async (ctrl, value) => {
            window.singboxConfig.log = window.singboxConfig.log || {};
            window.singboxConfig.log[ctrl.field] = value;
            const res = await apiFetch("/api/singbox/config/save", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ config: window.singboxConfig }),
            });
            if (res && res.success) {
                showToast(t("singbox_loglevel_saved", "Уровень журнала Sing-box сохранен!"));
                await loadSingboxConfig();
            } else {
                showToast(res ? res.msg : t("singbox_loglevel_error", "Ошибка сохранения уровня журнала"), "error");
            }
        },
        onEditJson: (type, idx) => {
            if (type === "singbox-log") {
                window.openJsonEditModal(t("singbox_config_log_title", "Системные настройки и логирование"), config.log || {}, async (newObj) => {
                    config.log = newObj;
                    await saveSingboxConfigDirect(config);
                });
            } else if (type === "singbox-dns") {
                window.openJsonEditModal("DNS", config.dns || {}, async (newObj) => {
                    config.dns = newObj;
                    await saveSingboxConfigDirect(config);
                });
            } else if (type === "singbox-experimental") {
                window.openJsonEditModal("Experimental", config.experimental || {}, async (newObj) => {
                    config.experimental = newObj;
                    await saveSingboxConfigDirect(config);
                });
            } else if (type === "singbox-inbounds") {
                window.openJsonEditModal(t("singbox_config_inbounds", "Входящие подключения (Inbounds)"), config.inbounds || [], async (newObj) => {
                    config.inbounds = newObj;
                    await saveSingboxConfigDirect(config);
                });
            } else if (type === "singbox-inbound" && idx !== null && config.inbounds?.[idx]) {
                const ib = config.inbounds[idx];
                window.openJsonEditModal(`${t("nav_inbounds", "Подключение")}: ${ib.type || "inbound"} (:${ib.listen_port || ib.port || ""})`, ib, async (newObj) => {
                    config.inbounds[idx] = newObj;
                    await saveSingboxConfigDirect(config);
                });
            } else if (type === "singbox-outbounds") {
                window.openJsonEditModal(t("singbox_config_outbounds", "Исходящие подключения (Outbounds)"), config.outbounds || [], async (newObj) => {
                    config.outbounds = newObj;
                    await saveSingboxConfigDirect(config);
                });
            } else if (type === "singbox-outbound" && idx !== null && config.outbounds?.[idx]) {
                const ob = config.outbounds[idx];
                window.openJsonEditModal(`${t("singbox_config_outbounds", "Исходящее")}: ${ob.type || "outbound"} (${ob.tag || ""})`, ob, async (newObj) => {
                    config.outbounds[idx] = newObj;
                    await saveSingboxConfigDirect(config);
                });
            } else if (type === "singbox-endpoints") {
                window.openJsonEditModal("Endpoints", config.endpoints || [], async (newObj) => {
                    config.endpoints = newObj;
                    await saveSingboxConfigDirect(config);
                });
            } else if (type === "singbox-routing") {
                window.openJsonEditModal(t("singbox_config_routing", "Маршрутизация (Routing Rules)"), config.route || {}, async (newObj) => {
                    config.route = newObj;
                    await saveSingboxConfigDirect(config);
                });
            }
        },
    });
}

async function saveSingboxConfigDirect(cfg) {
    const res = await apiFetch("/api/singbox/config/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ config: cfg }),
    });
    if (res && res.success) {
        showToast(t("singbox_config_saved", "Конфигурация Sing-box сохранена"));
        await loadSingboxConfig();
    } else {
        showToast(res ? res.msg : t("singbox_config_save_error", "Ошибка сохранения конфигурации"), "error");
    }
}

export function setupSingboxConfigListeners() {
    setupCoreConfigEditor({
        prefix: "singbox",
        saveUrl: "/api/singbox/config/save",
        resetUrl: "/api/singbox/config/reset",
        invalidJsonKey: "invalid_json",
        invalidJsonFallback: "Некорректный JSON синтаксис",
        savedSuccessKey: "singbox_config_saved",
        savedSuccessFallback: "Конфигурация sing-box сохранена",
        savedErrorKey: "singbox_config_save_error",
        savedErrorFallback: "Ошибка сохранения конфигурации",
        confirmResetKey: "confirm_reset_config",
        confirmResetFallback: "Вы уверены, что хотите сбросить конфигурацию к дефолтной?",
        resetSuccessKey: "singbox_config_reset",
        resetSuccessFallback: "Конфигурация сброшена",
        resetErrorKey: "singbox_config_reset_error",
        resetErrorFallback: "Ошибка сброса конфигурации",
        onAfterSave: () => loadSingboxConfig(),
        onAfterReset: () => loadSingboxConfig(),
    });
}
