import { apiFetch } from "../../../api.js";
import { escapeHtml, t } from "../../../i18n.js";
import { showToast } from "../../../ui.js";
import { saveXrayConfigToServer } from "./api.js";
import { initEditorModal } from "./editor_modal.js";
import { updateConfigModeBadge } from "../../shared/core_controller.js";
import { renderCoreConfigSummary } from "../../shared/config_renderer.js";
import { ui } from "../../../../facade/index.js";

initEditorModal();

export async function loadXrayConfig() {
    const res = await apiFetch("/api/xray/config");
    if (!res || !res.success) {
        if (res && (res.error || res.msg)) {
            showToast(res.error || res.msg, "error");
        }
        return;
    }

    if (res.error) {
        showToast(res.error, "error");
    }

    window.xrayConfig = res.config || {};
    const config = window.xrayConfig;

    updateConfigModeBadge("xray.configModeBadge", res.use_custom === true);
    ui.setValue("xray.configRawTextarea", JSON.stringify(config, null, 2));

    const parsedContainer = ui.el("xray.configParsedContainer");
    if (!parsedContainer) return;

    if (res.error) {
        parsedContainer.innerHTML = `<div class="glass-card" style="border: 1px solid var(--accent-rose); background: rgba(244, 63, 94, 0.12); color: #fecdd3; padding: 14px 16px; border-radius: 10px; margin-bottom: 14px;"><strong>Xray Config Error:</strong> ${escapeHtml(String(res.error))}</div>`;
        return;
    }

    renderCoreConfigSummary(parsedContainer, res.summary, {
        addInboundBtnId: "xray-config-add-inbound-btn",
        addOutboundBtnId: "xray-config-add-outbound-btn",
        onLogControlChange: async (ctrl, value) => {
            window.xrayConfig.log = window.xrayConfig.log || {};
            window.xrayConfig.log[ctrl.field] = ctrl.blank_as_console && value === "console" ? "" : value;
            await saveXrayConfigToServer();
        },
        onEditJson: (type, idx) => {
            if (type === "xray-log") {
                window.openJsonEditModal(t("config_log_title", "Системные настройки и логирование"), config.log || {}, async (newObj) => {
                    config.log = newObj;
                    await saveXrayConfigToServer();
                });
            } else if (type === "xray-dns") {
                window.openJsonEditModal("DNS", config.dns || {}, async (newObj) => {
                    config.dns = newObj;
                    await saveXrayConfigToServer();
                });
            } else if (type === "xray-inbound" && idx !== null && config.inbounds?.[idx]) {
                const ib = config.inbounds[idx];
                window.openJsonEditModal(`${t("nav_inbounds", "Подключение")}: ${ib.protocol} (:${ib.port || ib.listen || ""})`, ib, async (newObj) => {
                    config.inbounds[idx] = newObj;
                    await saveXrayConfigToServer();
                });
            } else if (type === "xray-outbound" && idx !== null && config.outbounds?.[idx]) {
                const ob = config.outbounds[idx];
                window.openJsonEditModal(`${t("xray_config_outbounds", "Исходящее")}: ${ob.protocol} (${ob.tag || ""})`, ob, async (newObj) => {
                    config.outbounds[idx] = newObj;
                    await saveXrayConfigToServer();
                });
            } else if (type === "xray-routing") {
                window.openJsonEditModal(t("xray_config_rules", "Правила маршрутизации"), config.routing || {}, async (newObj) => {
                    config.routing = newObj;
                    await saveXrayConfigToServer();
                });
            }
        },
        onAddInbound: () => {
            const template = {
                protocol: "vless",
                port: 12345,
                settings: { clients: [] },
                streamSettings: { network: "tcp", security: "none" },
                tag: "vless_custom",
            };
            window.openJsonEditModal(t("config_add_inbound_title", "Добавление Inbound JSON"), template, async (newObj) => {
                if (!config.inbounds) config.inbounds = [];
                config.inbounds.push(newObj);
                await saveXrayConfigToServer();
            });
        },
        onAddOutbound: () => {
            const template = { protocol: "freedom", settings: {}, tag: "direct_custom" };
            window.openJsonEditModal(t("config_add_outbound_title", "Добавление Outbound JSON"), template, async (newObj) => {
                if (!config.outbounds) config.outbounds = [];
                config.outbounds.push(newObj);
                await saveXrayConfigToServer();
            });
        },
    });
}

window.addEventListener("xray-config-saved", () => {
    loadXrayConfig();
});
