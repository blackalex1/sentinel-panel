import { apiFetch } from "../../../api.js";
import { showToast, bindModalBackdropClose } from "../../../ui.js";
import { t, tHtml } from "../../../i18n.js";
import { loadRoutingRules, openRoutingRuleModal } from "./core.js";
import { ui } from "../../../../facade/index.js";

export function setupRoutingRulesListeners() {
    ui.on("routingTab.addRuleBtn", "click", () => openRoutingRuleModal());
    bindModalBackdropClose("routingRuleModal.root");

    ui.on("routingRuleModal.form", "submit", async (e) => {
        e.preventDefault();
        const id = ui.getValue("routingRuleModal.id");
        const remark = (ui.getValue("routingRuleModal.remark") || "").trim();
        const outbound_tag = ui.getValue("routingRuleModal.outbound");

        if (!remark) {
            showToast(t("routing_err_rule_remark", "Укажите название правила"), "warning");
            return;
        }
        if (!outbound_tag) {
            showToast(t("routing_err_rule_outbound", "Выберите назначение правила"), "warning");
            return;
        }
        const enable = ui.getValue("routingRuleModal.enable") ? 1 : 0;

        const protocolsInput = (ui.getValue("routingRuleModal.protocols") || "").trim();
        const protocols = protocolsInput ? protocolsInput.split(",").map(s => s.trim()).filter(Boolean) : [];

        const inboundVal = ui.getValue("routingRuleModal.inboundSelect") || "";
        const inbound_tags = inboundVal ? [inboundVal] : [];

        const clientGroup = ui.el("routingRuleModal.clientSelectGroup");
        const clientVal = clientGroup && clientGroup.style.display !== "none" ? (ui.getValue("routingRuleModal.clientSelect") || "") : "";
        const users = clientVal ? [clientVal] : [];

        const domainsInput = (ui.getValue("routingRuleModal.domains") || "").trim();
        const domains = domainsInput ? domainsInput.split("\n").map(s => s.trim()).filter(Boolean) : [];

        const ipsInput = (ui.getValue("routingRuleModal.ips") || "").trim();
        const ips = ipsInput ? ipsInput.split("\n").map(s => s.trim()).filter(Boolean) : [];

        if (!inbound_tags.length && !users.length && !domains.length && !ips.length && !protocols.length) {
            showToast(t("routing_err_no_conditions", "Укажите хотя бы одно условие маршрутизации"), "warning");
            return;
        }

        const url = id ? `/api/routing/rules/update/${id}` : "/api/routing/rules/create";
        const res = await apiFetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ remark, outbound_tag, inbound_tags, users, domains, ips, protocols, enable })
        });

        if (res && res.success) {
            showToast(id ? t("routing_rule_updated", "Правило маршрутизации успешно обновлено") : t("routing_rule_created", "Правило маршрутизации успешно создано"));
            ui.closeModal("routingRuleModal.root");
            loadRoutingRules();
        } else {
            showToast(res ? res.msg : "Error", "error");
        }
    });

    const btnSaveQuickRules = ui.el("routingTab.saveQuickRulesBtn");
    if (btnSaveQuickRules) {
        btnSaveQuickRules.addEventListener("click", async () => {
            const payload = {};
            const quickGrid = ui.el("routingTab.quickSecurityGrid");
            const checkboxes = quickGrid ? quickGrid.querySelectorAll('input[type="checkbox"]') : [];

            checkboxes.forEach(cb => {
                const presetId = cb.id.replace("quick-block-", "");
                const settingKey = (presetId === "ip_checkers") ? "ip_checkers" : `block_${presetId}`;
                const outSettingKey = (presetId === "ip_checkers") ? "ip_checkers_outbound" : `block_${presetId}_outbound`;

                payload[settingKey] = cb.checked;
                const outSelect = quickGrid ? quickGrid.querySelector(`#quick-outbound-${presetId}`) : null;
                if (outSelect) {
                    payload[outSettingKey] = outSelect.value;
                }
            });

            // Include DNS settings if present in Quick Rules tab
            if (ui.exists("routingTab.dnsPreset")) payload.dns_preset = ui.getValue("routingTab.dnsPreset");
            if (ui.exists("routingTab.dnsRemote")) payload.dns_remote_server = (ui.getValue("routingTab.dnsRemote") || "").trim();
            if (ui.exists("routingTab.dnsDirect")) payload.dns_direct_server = (ui.getValue("routingTab.dnsDirect") || "").trim();
            if (ui.exists("routingTab.dnsStrategy")) payload.dns_strategy = ui.getValue("routingTab.dnsStrategy");
            if (ui.exists("routingTab.dnsCustom")) payload.dns_custom_servers = (ui.getValue("routingTab.dnsCustom") || "").trim();

            btnSaveQuickRules.disabled = true;
            const res = await apiFetch("/api/settings/update", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            btnSaveQuickRules.disabled = false;
            
            if (res && res.success) {
                showToast(t("settings_saved_toast", "Настройки успешно сохранены!"));
                loadRoutingRules();
            } else {
                showToast(res ? res.msg : t("settings_save_error", "Не удалось сохранить настройки"), "error");
            }
        });
    }

    // DNS Presets and dedicated save button in Routing -> Quick Rules
    const DNS_PRESET_MAP = {
        "google": { remote: "https://dns.google/dns-query", direct: "https://8.8.8.8/dns-query", custom: "https://dns.google/dns-query, https://8.8.8.8/dns-query, 8.8.8.8" },
        "cloudflare": { remote: "https://1.1.1.1/dns-query", direct: "https://8.8.8.8/dns-query", custom: "https://1.1.1.1/dns-query, https://8.8.8.8/dns-query, 1.1.1.1" },
        "adguard": { remote: "https://dns.adguard-dns.com/dns-query", direct: "https://8.8.8.8/dns-query", custom: "https://dns.adguard-dns.com/dns-query, https://8.8.8.8/dns-query, 94.140.14.14" },
        "yandex": { remote: "https://77.88.8.8/dns-query", direct: "https://77.88.8.8/dns-query", custom: "https://77.88.8.8/dns-query, 77.88.8.8" }
    };

    ui.on("routingTab.dnsPreset", "change", (e) => {
        const val = e.target.value;
        if (DNS_PRESET_MAP[val]) {
            ui.setValue("routingTab.dnsRemote", DNS_PRESET_MAP[val].remote);
            ui.setValue("routingTab.dnsDirect", DNS_PRESET_MAP[val].direct);
            const currentCustom = ui.getValue("routingTab.dnsCustom");
            if (currentCustom !== undefined && !currentCustom) {
                ui.setValue("routingTab.dnsCustom", DNS_PRESET_MAP[val].custom);
            }
        }
    });

    const btnSaveDns = ui.el("routingTab.saveDnsBtn");
    if (btnSaveDns) {
        btnSaveDns.addEventListener("click", async () => {
            const preset = ui.getValue("routingTab.dnsPreset") || "google";
            const remote = (ui.getValue("routingTab.dnsRemote") || "").trim();
            const direct = (ui.getValue("routingTab.dnsDirect") || "").trim();
            const strategy = ui.getValue("routingTab.dnsStrategy") || "ipv4_only";
            const custom = (ui.getValue("routingTab.dnsCustom") || "").trim();

            btnSaveDns.disabled = true;
            const originalHtml = btnSaveDns.innerHTML;
            btnSaveDns.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> ${tHtml("saving", "Сохранение...")}`;

            const res = await apiFetch("/api/settings/update", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    dns_preset: preset,
                    dns_remote_server: remote,
                    dns_direct_server: direct,
                    dns_strategy: strategy,
                    dns_custom_servers: custom
                })
            });

            btnSaveDns.disabled = false;
            btnSaveDns.innerHTML = originalHtml;

            if (res && res.success) {
                showToast(t("settings_saved_toast", "Настройки DNS успешно сохранены и применены!"));
                loadRoutingRules();
            } else {
                showToast(res ? res.msg : t("settings_save_error", "Не удалось сохранить настройки DNS"), "error");
            }
        });
    }

    const btnResetCustom = ui.el("routingTab.resetCustomConfigBtn");
    if (btnResetCustom) {
        btnResetCustom.addEventListener("click", async () => {
            btnResetCustom.disabled = true;
            await Promise.all([
                apiFetch("/api/singbox/config/reset", { method: "POST" }),
                apiFetch("/api/xray/config/reset", { method: "POST" }),
                apiFetch("/api/hysteria/config/reset", { method: "POST" })
            ]);
            btnResetCustom.disabled = false;
            showToast(t("routing_custom_config_reset_success", "Конфигурация ядер успешно сброшена к авто-режиму панели!"));
            loadRoutingRules();
        });
    }
}
