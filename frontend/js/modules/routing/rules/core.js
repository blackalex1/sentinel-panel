import { apiFetch, getCsrfToken } from "../../../api.js";
import { showToast, showConfirmDialog, escapeHtml } from "../../../ui.js";
import { t, tHtml } from "../../../i18n.js";
import { populateOutboundDropdowns } from "../outbound/table_render.js";
import { enhanceAllSelects } from "../../../components/customSelect.js";
import { ui } from "../../../../facade/index.js";

const boundRuleTables = new WeakSet();

function ensureRulesTableDelegation() {
    const tbody = ui.el("routingTab.rulesTableBody");
    if (!tbody || boundRuleTables.has(tbody)) return;
    boundRuleTables.add(tbody);

    ui.delegate("routingTab.rulesTableBody", '[data-action="move-rule"]', "click", (_e, target) => {
        const id = Number(target.getAttribute("data-id"));
        const dir = target.getAttribute("data-dir");
        if (!Number.isNaN(id) && dir && window.moveRule) window.moveRule(id, dir);
    });
    ui.delegate("routingTab.rulesTableBody", '[data-action="edit-rule"]', "click", (_e, target) => {
        const id = Number(target.getAttribute("data-id"));
        if (!Number.isNaN(id)) openRoutingRuleModal(id);
    });
    ui.delegate("routingTab.rulesTableBody", '[data-action="delete-rule"]', "click", (_e, target) => {
        const id = Number(target.getAttribute("data-id"));
        if (!Number.isNaN(id)) deleteRoutingRule(id);
    });
    ui.delegate("routingTab.rulesTableBody", '[data-action="toggle-rule"]', "change", (_e, target) => {
        const id = Number(target.getAttribute("data-id"));
        if (!Number.isNaN(id)) toggleRoutingRule(id, target.checked);
    });
}

export async function loadRoutingRules() {
    loadQuickSecurityRules();
    const res = await apiFetch("/api/routing/rules");
    if (!res || !res.success) return;

    const tbody = ui.el("routingTab.rulesTableBody");
    if (!tbody) return;
    ensureRulesTableDelegation();

    const rules = res.obj || [];
    ui.renderList("routingTab.rulesTableBody", rules, (rule, idx, tplRoot) => {
        let conditions = [];
        const fmtArr = (arr) => Array.isArray(arr) ? arr.join(", ") : String(arr || "");
        if (rule.inbound_tags && (Array.isArray(rule.inbound_tags) ? rule.inbound_tags.length > 0 : rule.inbound_tags)) {
            conditions.push(`<span style="color:var(--accent-orange); font-size:12px; margin-right:4px;">Inbounds:</span>${escapeHtml(fmtArr(rule.inbound_tags))}`);
        }
        if (rule.users && (Array.isArray(rule.users) ? rule.users.length > 0 : rule.users)) {
            conditions.push(`<span style="color:#eccc68; font-size:12px; margin-right:4px;">Users:</span>${escapeHtml(fmtArr(rule.users))}`);
        }
        if (rule.domains && (Array.isArray(rule.domains) ? rule.domains.length > 0 : rule.domains)) {
            const dCount = Array.isArray(rule.domains) ? rule.domains.length : 1;
            conditions.push(`<span style="color:var(--accent-blue); font-size:12px; margin-right:4px;">Domains:</span>${dCount} ${tHtml("routing_count_pcs", "шт.")}`);
        }
        if (rule.ips && (Array.isArray(rule.ips) ? rule.ips.length > 0 : rule.ips)) {
            conditions.push(`<span style="color:var(--accent-purple); font-size:12px; margin-right:4px;">IPs:</span>${escapeHtml(fmtArr(rule.ips))}`);
        }
        if (rule.protocols && (Array.isArray(rule.protocols) ? rule.protocols.length > 0 : rule.protocols)) {
            conditions.push(`<span style="color:#2ed573; font-size:12px; margin-right:4px;">Protos:</span>${escapeHtml(fmtArr(rule.protocols))}`);
        }
        if (rule.ports && (Array.isArray(rule.ports) ? rule.ports.length > 0 : rule.ports)) {
            conditions.push(`<span style="color:#70a1ff; font-size:12px; margin-right:4px;">Ports:</span>${escapeHtml(fmtArr(rule.ports))}`);
        }

        const conditionsHtml = conditions.length > 0
            ? conditions.map(c => `<div style="margin-bottom: 4px; font-size: 13px;">${c}</div>`).join("")
            : `<span style="color: var(--text-secondary); font-size:13px;">${tHtml("routing_condition_any", "Any (Всегда)")}</span>`;

        let badgeClass = "tag-badge";
        const destLower = rule.outbound_tag.toLowerCase();
        if (destLower === "direct") {
            badgeClass += " tag-badge-direct";
        } else if (destLower === "blocked") {
            badgeClass += " tag-badge-blocked";
        } else if (destLower === "warp") {
            badgeClass += " tag-badge-warp";
        } else if (destLower === "api") {
            badgeClass += " tag-badge-api";
        } else {
            badgeClass += " tag-badge-proxy";
        }

        const isFirst = idx === 0;
        const isLast = idx === rules.length - 1;
        const isApiSystemRule = rule.inbound_tags && rule.inbound_tags.includes("api") && rule.outbound_tag === "api";

        let tr = null;
        if (tplRoot) {
            ui.fillTemplate(tplRoot, {
                text: {
                    order: idx + 1,
                    remark: rule.remark || "-",
                    outbound: rule.outbound_tag,
                },
                html: {
                    conditions: conditionsHtml,
                },
                values: {
                    "toggle-rule": rule.enable === 1,
                },
                attrs: {
                    "move-rule-up": { "data-action": "move-rule", "data-id": rule.id, "data-dir": "up", disabled: isFirst },
                    "move-rule-down": { "data-action": "move-rule", "data-id": rule.id, "data-dir": "down", disabled: isLast },
                    "edit-rule": { "data-id": rule.id },
                    "delete-rule": { "data-id": rule.id, disabled: isApiSystemRule },
                    "toggle-rule": { "data-id": rule.id },
                },
                states: {
                    outbound: destLower,
                },
            });
            tr = tplRoot.firstElementChild || tplRoot;
        } else {
            tr = document.createElement("tr");
            tr.style.borderBottom = "1px solid var(--border-color)";

            const upBtn = `<button class="table-action-btn move-btn" ${isFirst ? 'disabled' : ''} data-action="move-rule" data-dir="up" data-id="${rule.id}" title="${tHtml("routing_btn_move_up", "Вверх")}"><i class="fa-solid fa-arrow-up"></i></button>`;
            const downBtn = `<button class="table-action-btn move-btn" ${isLast ? 'disabled' : ''} data-action="move-rule" data-dir="down" data-id="${rule.id}" title="${tHtml("routing_btn_move_down", "Вниз")}"><i class="fa-solid fa-arrow-down"></i></button>`;
            const deleteBtn = isApiSystemRule
                ? `<button class="table-action-btn delete-btn" disabled><i class="fa-regular fa-trash-can"></i></button>`
                : `<button class="table-action-btn delete-btn" data-action="delete-rule" data-id="${rule.id}" title="${tHtml("routing_btn_delete", "Удалить")}"><i class="fa-regular fa-trash-can"></i></button>`;

            const dragHandle = `<i class="fa-solid fa-grip-lines drag-handle" style="color: var(--text-secondary); cursor: grab; margin-right: 8px;"></i>`;

            tr.innerHTML = `
                <td style="padding: 12px 15px; text-align: center;">${dragHandle}</td>
                <td style="padding: 12px 15px; text-align: center; font-weight: 600; color: var(--text-secondary);">${idx + 1}</td>
                <td style="padding: 12px 15px; font-weight: 500;">${escapeHtml(rule.remark || "-")}</td>
                <td style="padding: 12px 15px;">${conditionsHtml}</td>
                <td style="padding: 12px 15px;"><span class="${badgeClass}">${escapeHtml(rule.outbound_tag)}</span></td>
                <td style="padding: 12px 15px;">
                    <label class="switch-toggle">
                        <input type="checkbox" ${rule.enable === 1 ? 'checked' : ''} data-action="toggle-rule" data-id="${rule.id}">
                        <span class="switch-slider"></span>
                    </label>
                </td>
                <td style="padding: 12px 15px;">
                    <div style="display: flex; gap: 8px; align-items: center;">
                        ${upBtn}
                        ${downBtn}
                        <button class="table-action-btn edit-btn" data-action="edit-rule" data-id="${rule.id}" title="${tHtml("routing_btn_edit", "Редактировать")}"><i class="fa-regular fa-pen-to-square"></i></button>
                        ${deleteBtn}
                    </div>
                </td>
            `;
        }

        if (tr && typeof tr.setAttribute === "function") {
            tr.setAttribute("data-rule-id", rule.id);
        }

        if (tr && typeof tr.addEventListener === "function") {
            tr.addEventListener("mousedown", (e) => {
                if (e.target && e.target.closest && e.target.closest(".drag-handle")) {
                    tr.setAttribute("draggable", "true");
                } else {
                    tr.removeAttribute("draggable");
                }
            });

            // Drag and drop event listeners
            tr.addEventListener("dragstart", (e) => {
                tr.classList.add("dragging");
                e.dataTransfer.setData("text/plain", String(rule.id));
                e.dataTransfer.effectAllowed = "move";
            });
            tr.addEventListener("dragend", () => {
                tr.removeAttribute("draggable");
                tr.classList.remove("dragging");
                tbody.querySelectorAll("tr").forEach(r => r.classList.remove("drag-over"));
            });
            tr.addEventListener("dragover", (e) => {
                e.preventDefault();
                e.dataTransfer.dropEffect = "move";
                tr.classList.add("drag-over");
            });
            tr.addEventListener("dragleave", () => {
                tr.classList.remove("drag-over");
            });
            tr.addEventListener("drop", async (e) => {
                e.preventDefault();
                tr.classList.remove("drag-over");
                const draggedId = e.dataTransfer.getData("text/plain");
                const draggingRow = tbody.querySelector(`tr[data-rule-id="${draggedId}"]`);
                if (draggingRow && draggingRow !== tr) {
                    const allRows = Array.from(tbody.children);
                    const draggedIdx = allRows.indexOf(draggingRow);
                    const targetIdx = allRows.indexOf(tr);
                    if (draggedIdx < targetIdx) {
                        tbody.insertBefore(draggingRow, tr.nextSibling);
                    } else {
                        tbody.insertBefore(draggingRow, tr);
                    }
                    // Save new priority order
                    const newRuleIds = Array.from(tbody.children).map(r => r.getAttribute("data-rule-id")).filter(Boolean);
                    const sortRes = await apiFetch("/api/routing/rules/sort", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ rule_ids: newRuleIds })
                    });
                    if (sortRes && sortRes.success) {
                        showToast(t("routing_priority_updated", "Порядок правил обновлен"));
                        loadRoutingRules();
                    }
                }
            });
        }

        return tplRoot || tr;
    }, { templateKey: "routingTab.ruleRowTemplate" });

    // Setup Export / Import preset button handlers
    const exportBtn = ui.el("routingTab.exportPresetBtn");
    if (exportBtn) {
        exportBtn.onclick = async () => {
            const res = await apiFetch("/api/routing/rules/export");
            if (res && res.success) {
                const jsonStr = JSON.stringify(res.preset, null, 2);
                const blob = new Blob([jsonStr], { type: "application/json" });
                const url = URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                a.download = `sentinel-routing-preset-${new Date().toISOString().slice(0, 10)}.json`;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                URL.revokeObjectURL(url);
                showToast(t("routing_preset_exported", "Пресет правил успешно экспортирован"));
            }
        };
    }

    const importBtn = ui.el("routingTab.importPresetBtn");
    const importModal = ui.el("routingPresetModal.root");
    if (importBtn && importModal) {
        importBtn.onclick = async () => {
            const templateSelect = ui.el("routingPresetModal.templateSelect");
            const fileGroup = ui.el("routingPresetModal.fileGroup");

            function updateFileGroupVisibility() {
                ui.setVisible("routingPresetModal.fileGroup", templateSelect && templateSelect.value === "custom", { display: "block" });
            }

            if (templateSelect) {
                try {
                    const presetsRes = await apiFetch("/api/v1/routing/presets");
                    const presets = (presetsRes && presetsRes.success && Array.isArray(presetsRes.obj)) ? presetsRes.obj : [];
                    templateSelect.innerHTML = `<option data-i18n="routing_preset_opt_custom" value="custom">${tHtml("routing_preset_opt_custom", "Загрузить свой JSON файл")}</option>`;
                    presets.forEach(p => {
                        const opt = document.createElement("option");
                        opt.value = p.id;
                        opt.textContent = `${p.name} (${p.description || p.defaultTarget})`;
                        templateSelect.appendChild(opt);
                    });
                } catch (e) {
                    console.warn("Failed to load presets for modal:", e);
                }

                templateSelect.onchange = updateFileGroupVisibility;
                updateFileGroupVisibility();
                enhanceAllSelects(importModal);
            }
            ui.openModal("routingPresetModal.root");
        };
    }

    const importForm = ui.el("routingPresetModal.form");
    if (importForm) {
        importForm.onsubmit = async (e) => {
            e.preventDefault();
            const templateVal = ui.getValue("routingPresetModal.templateSelect");
            const mode = ui.getValue("routingPresetModal.modeSelect");

            let presetObj = null;

            if (templateVal === "custom") {
                const fileInput = ui.el("routingPresetModal.jsonFile");
                if (!fileInput || !fileInput.files || fileInput.files.length === 0) {
                    showToast(t("routing_select_file", "Пожалуйста, выберите JSON файл"), "error");
                    return;
                }
                try {
                    const text = await fileInput.files[0].text();
                    presetObj = JSON.parse(text);
                } catch (err) {
                    showToast(t("routing_invalid_json", "Ошибка парсинга JSON файла"), "error");
                    return;
                }
            } else {
                // Fetch dynamic preset directly from sentinel-core
                const presetDetailsRes = await apiFetch(`/api/v1/routing/presets/${templateVal}`);
                if (presetDetailsRes && presetDetailsRes.success && presetDetailsRes.obj) {
                    presetObj = presetDetailsRes.obj;
                } else {
                    showToast(t("routing_preset_load_error", "Не удалось загрузить пресет из ядра"), "error");
                    return;
                }
            }

            if (!presetObj) return;

            const res = await apiFetch("/api/routing/rules/import", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ mode: mode, preset: presetObj })
            });

            if (res && res.success) {
                showToast(res.msg || t("routing_preset_imported", "Пресет успешно импортирован"));
                ui.closeModal("routingPresetModal.root");
                loadRoutingRules();
            } else {
                showToast(res ? res.msg : "Error", "error");
            }
        };
    }
}

export async function loadQuickSecurityRules() {
    // Load Quick Security Rules settings & outbound selections dynamically from sentinel-core presets
    try {
        const [setObj, outboundsRes, presetsRes] = await Promise.all([
            apiFetch("/api/settings"),
            apiFetch("/api/routing/outbounds"),
            apiFetch("/api/v1/routing/presets")
        ]);

        if (setObj && setObj.success) {
            const outbounds = (outboundsRes && outboundsRes.success) ? outboundsRes.obj : [];
            const presets = (presetsRes && presetsRes.success && Array.isArray(presetsRes.obj)) ? presetsRes.obj : [];
            const quickPresets = presets.filter(p => p.type === "quick_rule" || p.type !== "template");
            const gridContainer = ui.el("routingTab.quickSecurityGrid");

            if (gridContainer) {
                gridContainer.innerHTML = "";

                quickPresets.forEach(p => {
                    const presetId = p.id;
                    const settingKey = (presetId === "ip_checkers") ? "ip_checkers" : `block_${presetId}`;
                    const outSettingKey = (presetId === "ip_checkers") ? "ip_checkers_outbound" : `block_${presetId}_outbound`;
                    
                    const isChecked = Boolean(setObj[settingKey]);
                    const selectedOutbound = setObj[outSettingKey] || (p.defaultTarget === "block" ? "blocked" : (p.defaultTarget || "direct"));

                    const card = document.createElement("div");
                    card.id = `quick-rule-card-${presetId}`;
                    card.style.cssText = "background: var(--bg-input); border: 1px solid var(--border-color); border-radius: 12px; padding: 15px 20px; display: flex; flex-direction: column; gap: 10px;";

                    // Options HTML
                    let optionsHtml = `
                        <option value="blocked" ${selectedOutbound === "blocked" ? "selected" : ""}>BLOCKED</option>
                        <option value="direct" ${selectedOutbound === "direct" ? "selected" : ""}>DIRECT</option>
                    `;
                    outbounds.forEach(ob => {
                        if (ob.tag !== "blocked" && ob.tag !== "direct") {
                            const sel = selectedOutbound === ob.tag ? "selected" : "";
                            const label = ob.remark ? `${ob.remark} (${ob.tag})` : ob.tag;
                            optionsHtml += `<option value="${ob.tag}" ${sel}>${label}</option>`;
                        }
                    });

                    card.innerHTML = `
                        <label for="quick-block-${presetId}" style="display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; cursor: pointer; user-select: none; margin: 0;">
                            <div style="display: flex; flex-direction: column; gap: 4px; min-width: 0; flex: 1;">
                                <span style="font-weight: 600; font-size: 14px; line-height: 1.3;">${p.name}</span>
                                <span style="font-size: 11px; color: var(--text-secondary); line-height: 1.4; word-break: break-word;">${p.description || ""}</span>
                            </div>
                            <span class="switch-toggle" style="flex-shrink: 0; min-width: 48px; max-width: 48px; width: 48px; height: 26px; margin-top: 2px;">
                                <input id="quick-block-${presetId}" type="checkbox" ${isChecked ? "checked" : ""}/>
                                <span class="switch-slider"></span>
                            </span>
                        </label>
                        <div style="display: flex; align-items: center; justify-content: space-between; gap: 10px; border-top: 1px dashed var(--border-color); padding-top: 8px;">
                            <span data-i18n="routing_outbound_label" style="font-size: 12px; color: var(--text-secondary);">${tHtml("routing_outbound_label", "Маршрут")}</span>
                            <select class="select-input quick-outbound-select" id="quick-outbound-${presetId}" style="padding: 4px 8px; font-size: 12px; height: 30px; min-width: 130px;">
                                ${optionsHtml}
                            </select>
                        </div>
                    `;
                    gridContainer.appendChild(card);
                });

                // Initialize custom selects on newly created quick rule cards
                enhanceAllSelects(gridContainer);
            }

            // Populate DNS Settings Card if present in the DOM
            ui.setValue("routingTab.dnsPreset", setObj.dns_preset || "google");
            ui.setValue("routingTab.dnsRemote", setObj.dns_remote_server || "https://dns.google/dns-query");
            ui.setValue("routingTab.dnsDirect", setObj.dns_direct_server || "https://8.8.8.8/dns-query");
            ui.setValue("routingTab.dnsStrategy", setObj.dns_strategy || "ipv4_only");
            ui.setValue("routingTab.dnsCustom", setObj.dns_custom_servers || "");

            const dnsCard = ui.el("routingTab.dnsCard");
            if (dnsCard) {
                enhanceAllSelects(dnsCard);
            }

            // Custom Config Warning Banner
            const banner = ui.el("routingTab.customConfigBanner");
            if (banner) {
                const isCustomSingbox = setObj.use_custom_singbox_config === "true";
                const isCustomXray = setObj.use_custom_xray_config === "true";
                const isCustomHysteria = setObj.use_custom_hysteria_config === "true";

                if (isCustomSingbox || isCustomXray || isCustomHysteria) {
                    ui.show("routingTab.customConfigBanner", { display: "flex" });
                    const cores = [];
                    if (isCustomSingbox) cores.push("Sing-box");
                    if (isCustomXray) cores.push("Xray");
                    if (isCustomHysteria) cores.push("Hysteria 2");
                    const coresText = cores.join(", ");
                    ui.setText("routingTab.customConfigBannerTitle", t("routing_custom_config_banner_title_dynamic", "⚠️ Внимание: Активен ручной (кастомный) конфиг для {cores}!").replace("{cores}", coresText));
                    ui.setText("routingTab.customConfigBannerText", t("routing_custom_config_banner_text_dynamic", "Для {cores} включено ручное редактирование файла. Правила маршрутизации панели не применяются движком.").replace("{cores}", coresText));
                } else {
                    ui.hide("routingTab.customConfigBanner");
                }
            }
        }
    } catch (err) {
        console.error("Failed to load quick security rules:", err);
    }
}

export async function openRoutingRuleModal(id = null) {
    const modal = ui.el("routingRuleModal.root");
    if (!modal) return;

    const form = ui.el("routingRuleModal.form");
    if (form) form.reset();

    // Show modal immediately so UI response feels instant
    ui.openModal("routingRuleModal.root");

    ui.hide("routingRuleModal.clientSelectGroup");

    // Populate outbound dropdowns asynchronously
    await populateOutboundDropdowns(false);

    // Fetch inbounds and rules in parallel if editing
    const [inboundsRes, rulesRes] = await Promise.all([
        apiFetch("/panel/api/inbounds/list"),
        id ? apiFetch("/api/routing/rules") : Promise.resolve(null)
    ]);

    const inbounds = (inboundsRes && inboundsRes.success) ? inboundsRes.obj : [];

    const inboundSelect = ui.el("routingRuleModal.inboundSelect");
    if (inboundSelect) {
        inboundSelect.innerHTML = `<option value="">${tHtml("routing_rule_modal_all_inbounds", "Все подключения (Any)")}</option>`;

        const apiOpt = document.createElement("option");
        apiOpt.value = "api";
        apiOpt.innerText = "api (Internal API traffic)";
        inboundSelect.appendChild(apiOpt);

        inbounds.forEach(ib => {
            if (ib.protocol === "hysteria2") {
                const streamSettings = JSON.parse(ib.streamSettings || "{}");
                const hysteria = streamSettings.hysteria || {};
                if (hysteria.routingViaXray) {
                    const opt = document.createElement("option");
                    opt.value = `inbound-${ib.id}-socks`;
                    opt.innerText = `Hysteria 2 - ${ib.remark} (${t("routing_via_xray", "через Xray")})`;
                    inboundSelect.appendChild(opt);
                }
            } else {
                const opt = document.createElement("option");
                opt.value = `inbound-${ib.id}`;
                opt.innerText = `${ib.protocol.toUpperCase()} - ${ib.remark}`;
                inboundSelect.appendChild(opt);
            }
        });

        inboundSelect.onchange = function() {
            const selectedVal = inboundSelect.value;
            const clientSelect = ui.el("routingRuleModal.clientSelect");

            if (!selectedVal || selectedVal === "api" || selectedVal.endsWith("-socks")) {
                ui.hide("routingRuleModal.clientSelectGroup");
                if (clientSelect) {
                    clientSelect.innerHTML = `<option value="">${tHtml("routing_rule_modal_all_clients", "Все клиенты (All)")}</option>`;
                    clientSelect.value = "";
                }
                return;
            }

            const parts = selectedVal.split("-");
            const ibId = parseInt(parts[1]);
            const selectedIb = inbounds.find(x => x.id === ibId);

            if (selectedIb && selectedIb.protocol !== "hysteria2" && selectedIb.clientStats && selectedIb.clientStats.length > 0) {
                if (clientSelect) {
                    clientSelect.innerHTML = `<option value="">${tHtml("routing_rule_modal_all_clients", "Все клиенты (All)")}</option>`;
                    selectedIb.clientStats.forEach(c => {
                        const opt = document.createElement("option");
                        opt.value = c.email;
                        opt.innerText = c.email;
                        clientSelect.appendChild(opt);
                    });
                }
                ui.show("routingRuleModal.clientSelectGroup", { display: "block" });
            } else {
                ui.hide("routingRuleModal.clientSelectGroup");
                if (clientSelect) clientSelect.innerHTML = `<option value="">${tHtml("routing_rule_modal_all_clients", "Все клиенты (All)")}</option>`;
            }
        };
    }

    if (id && rulesRes && rulesRes.success) {
        ui.setText("routingRuleModal.title", t("routing_rule_modal_edit", "Редактирование правила маршрутизации"));
        const rule = rulesRes.obj.find(x => String(x.id) === String(id));
        if (rule) {
            const isApiRule = rule.inbound_tags && rule.inbound_tags.includes("api") && rule.outbound_tag === "api";
            await populateOutboundDropdowns(isApiRule, rule.outbound_tag);
            ui.setValue("routingRuleModal.id", rule.id);
            ui.setValue("routingRuleModal.remark", rule.remark || "");
            ui.setValue("routingRuleModal.outbound", rule.outbound_tag);
            ui.setValue("routingRuleModal.protocols", rule.protocols ? rule.protocols.join(", ") : "");

            const inboundTag = rule.inbound_tags && rule.inbound_tags.length > 0 ? rule.inbound_tags[0] : "";
            if (inboundSelect) {
                inboundSelect.value = inboundTag;
                if (typeof inboundSelect.onchange === "function") {
                    inboundSelect.onchange();
                }
            }

            const ruleUser = rule.users && rule.users.length > 0 ? rule.users[0] : "";
            if (ruleUser) {
                ui.setValue("routingRuleModal.clientSelect", ruleUser);
            }

            ui.setValue("routingRuleModal.domains", rule.domains ? rule.domains.join("\n") : "");
            ui.setValue("routingRuleModal.ips", rule.ips ? rule.ips.join("\n") : "");
            ui.setValue("routingRuleModal.enable", rule.enable === 1);
        }
    } else if (!id) {
        ui.setText("routingRuleModal.title", t("routing_rule_modal_create", "Создание правила маршрутизации"));
        ui.setValue("routingRuleModal.id", "");
        ui.setValue("routingRuleModal.enable", true);
    }
}

export async function toggleRoutingRule(id, checked) {
    const listRes = await apiFetch("/api/routing/rules");
    if (!listRes || !listRes.success) return;
    const rule = listRes.obj.find(x => x.id === id);
    if (!rule) return;
    
    const res = await apiFetch(`/api/routing/rules/update/${id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            remark: rule.remark,
            outbound_tag: rule.outbound_tag,
            inbound_tags: rule.inbound_tags,
            users: rule.users || [],
            domains: rule.domains,
            ips: rule.ips,
            ports: rule.ports || [],
            protocols: rule.protocols,
            enable: checked ? 1 : 0,
            sort_order: rule.sort_order
        })
    });
    
    if (res && res.success) {
        showToast(checked ? t("routing_rule_enabled", "Правило маршрутизации включено") : t("routing_rule_disabled", "Правило маршрутизации выключено"));
        loadRoutingRules();
    }
}

export async function deleteRoutingRule(id) {
    const confirmed = await showConfirmDialog(t("routing_confirm_delete_rule", "Вы уверены, что хотите удалить это правило маршрутизации?"));
    if (!confirmed) return;
    
    const res = await apiFetch(`/api/routing/rules/delete/${id}`, { method: "POST" });
    if (res && res.success) {
        showToast(t("routing_rule_deleted", "Правило успешно удалено"));
        loadRoutingRules();
    } else {
        showToast(res ? res.msg : "Error", "error");
    }
}

window.openRoutingRuleModal = openRoutingRuleModal;
window.toggleRoutingRule = toggleRoutingRule;
window.deleteRoutingRule = deleteRoutingRule;

