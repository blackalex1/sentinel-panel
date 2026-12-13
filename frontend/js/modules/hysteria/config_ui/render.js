import { apiFetch } from "../../../api.js";
import { showToast } from "../../../ui.js";
import { t, tHtml, translatePage } from "../../../i18n.js";
import "../../xray/config_ui/editor_modal.js";
import { saveHysteriaConfigToServer } from "./api.js";
import { updateConfigModeBadge } from "../../shared/core_controller.js";
import { renderCoreConfigSummary } from "../../shared/config_renderer.js";
import { ui } from "../../../../facade/index.js";

export async function loadHysteriaConfig(preferredIndex = 0) {
    const res = await apiFetch("/api/hysteria/config");
    if (!res || !res.success) return;

    window.hysteriaConfigs = res.configs || [];

    const selectWrapper = ui.el("hysteria.inboundSelectWrapper");
    const select = ui.el("hysteria.configInboundSelect");
    const parsedContainer = ui.el("hysteria.configParsedContainer");
    const rawPre = ui.el("hysteria.configRawTextarea");

    if (window.hysteriaConfigs.length === 0) {
        if (selectWrapper) selectWrapper.style.display = "none";
        if (parsedContainer) {
            parsedContainer.innerHTML = `<div style="text-align: center; color: var(--text-muted); padding: 20px;" data-i18n="config_no_active_inbounds">${tHtml("config_no_active_inbounds", "No active Hysteria 2 connections")}</div>`;
            translatePage(parsedContainer);
        }
        if (rawPre) rawPre.value = "";
        return;
    }

    if (select) {
        select.innerHTML = "";
        window.hysteriaConfigs.forEach((c, idx) => {
            const opt = document.createElement("option");
            opt.value = idx;
            opt.text = `${c.remark || "Hysteria"} (Port: ${c.port})`;
            select.appendChild(opt);
        });

        if (selectWrapper) {
            selectWrapper.style.display = window.hysteriaConfigs.length > 1 ? "flex" : "none";
        }
        select.value = (preferredIndex >= 0 && preferredIndex < window.hysteriaConfigs.length) ? preferredIndex : 0;
    }

    const selectedIdx = select ? parseInt(select.value, 10) : 0;
    const selectedItem = window.hysteriaConfigs[selectedIdx] || {};

    updateConfigModeBadge("hysteria.configModeBadge", selectedItem.use_custom === true);
    renderSelectedHysteriaConfig(selectedItem.config, selectedItem.summary);
}

export function renderSelectedHysteriaConfig(config, summary = null) {
    config = config || {};

    const rawPre = ui.el("hysteria.configRawTextarea");
    if (rawPre) {
        rawPre.value = JSON.stringify(config, null, 2);
    }

    const parsedContainer = ui.el("hysteria.configParsedContainer");
    if (!parsedContainer) return;

    renderCoreConfigSummary(parsedContainer, summary, {
        outboundsEditAllTarget: "hysteria-outbounds",
        onLogControlChange: async (ctrl, value) => {
            const select = ui.el("hysteria.configInboundSelect");
            const selectedIdx = select ? parseInt(select.value, 10) : 0;
            const item = window.hysteriaConfigs?.[selectedIdx];
            if (!item) return;

            item.config.log = item.config.log || {};
            item.config.log[ctrl.field] = value;

            const res = await apiFetch("/api/hysteria/config", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ inbound_id: item.inbound_id, config: item.config }),
            });

            if (res && res.success) {
                showToast(t("hysteria_loglevel_saved", "Уровень журнала Hysteria 2 сохранен!"));
                await loadHysteriaConfig(selectedIdx);
            } else {
                const errorMsg = (res && (res.msg || res.detail)) ? (res.msg || res.detail) : t("hysteria_loglevel_error", "Ошибка сохранения уровня журнала");
                showToast(errorMsg, "error");
            }
        },
        onEditJson: (type) => {
            const select = ui.el("hysteria.configInboundSelect");
            if (!select || !window.hysteriaConfigs || window.hysteriaConfigs.length === 0) return;

            const selectedIdx = parseInt(select.value, 10);
            if (Number.isNaN(selectedIdx) || !window.hysteriaConfigs[selectedIdx]) return;

            const item = window.hysteriaConfigs[selectedIdx];
            const inboundId = item.inbound_id;
            const fullConfig = item.config;

            if (type === "hysteria-log") {
                window.openJsonEditModal(t("config_log_title", "Системные настройки и логирование"), fullConfig.log || {}, async (newLog) => {
                    fullConfig.log = newLog;
                    await saveHysteriaConfigToServer(inboundId, fullConfig, selectedIdx, loadHysteriaConfig);
                });
            } else if (type === "hysteria-general") {
                const generalSnippet = {
                    listen: fullConfig.listen,
                    obfs: fullConfig.obfs,
                    tls: fullConfig.tls,
                    masquerade: fullConfig.masquerade,
                    bandwidth: fullConfig.bandwidth,
                    quic: fullConfig.quic,
                };
                window.openJsonEditModal(t("config_general_title", "Основные параметры Hysteria 2"), generalSnippet, async (newSnippet) => {
                    fullConfig.listen = newSnippet.listen;
                    fullConfig.obfs = newSnippet.obfs;
                    fullConfig.tls = newSnippet.tls;
                    fullConfig.masquerade = newSnippet.masquerade;
                    fullConfig.bandwidth = newSnippet.bandwidth;
                    if (newSnippet.quic !== undefined) fullConfig.quic = newSnippet.quic;
                    await saveHysteriaConfigToServer(inboundId, fullConfig, selectedIdx, loadHysteriaConfig);
                });
            } else if (type === "hysteria-resolver") {
                window.openJsonEditModal("DNS Resolver", fullConfig.resolver || {}, async (newResolver) => {
                    fullConfig.resolver = newResolver;
                    await saveHysteriaConfigToServer(inboundId, fullConfig, selectedIdx, loadHysteriaConfig);
                });
            } else if (type === "hysteria-auth") {
                window.openJsonEditModal(t("config_auth_title", "Авторизованные пользователи Hysteria 2"), fullConfig.auth || {}, async (newAuth) => {
                    fullConfig.auth = newAuth;
                    await saveHysteriaConfigToServer(inboundId, fullConfig, selectedIdx, loadHysteriaConfig);
                });
            } else if (type === "hysteria-outbounds") {
                window.openJsonEditModal(t("config_outbounds_title", "Исходящие подключения Hysteria 2"), fullConfig.outbounds || [], async (newOutbounds) => {
                    fullConfig.outbounds = newOutbounds;
                    await saveHysteriaConfigToServer(inboundId, fullConfig, selectedIdx, loadHysteriaConfig);
                });
            } else if (type === "hysteria-routing") {
                window.openJsonEditModal(t("hysteria_config_routing", "Маршрутизация (ACL)"), fullConfig.acl || {}, async (newAcl) => {
                    fullConfig.acl = newAcl;
                    await saveHysteriaConfigToServer(inboundId, fullConfig, selectedIdx, loadHysteriaConfig);
                });
            }
        },
    });
}
