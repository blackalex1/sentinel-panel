/**
 * Universal Core Config Summary Renderer (Xray, Sing-box, Hysteria 2)
 *
 * Renders normalized `summary` payloads produced by backend/cores/config_summary/
 * so all three core tabs share consistent styling, escaping, dropdowns, tables,
 * and section JSON editing without duplicating parser logic in JS.
 */
import { escapeHtml } from "../../ui.js";
import { t, translatePage } from "../../i18n.js";
import { initCustomSelect } from "../../components/customSelect.js";
import { ui } from "../../../facade/index.js";

const LOG_CONTROL_FACADE_KEYS = {
    "xray-loglevel-select": "xray.loglevelSelect",
    "xray-access-select": "xray.accessLogSelect",
    "xray-error-select": "xray.errorLogSelect",
    "hysteria-loglevel-select": "hysteria.loglevelSelect",
    "singbox-loglevel-select": "singbox.loglevelSelect",
};

const ADD_BUTTON_FACADE_KEYS = {
    "xray-config-add-inbound-btn": "xray.configAddInboundBtn",
    "xray-config-add-outbound-btn": "xray.configAddOutboundBtn",
};

function badgeClass(variant) {
    switch (String(variant || "").toLowerCase()) {
        case "direct":
            return "tag-badge-direct";
        case "blocked":
            return "tag-badge-blocked";
        case "warp":
            return "tag-badge-warp";
        case "api":
            return "tag-badge-api";
        case "proxy":
        default:
            return "tag-badge-proxy";
    }
}

function accentColor(accent) {
    switch (String(accent || "").toLowerCase()) {
        case "orange":
            return "var(--accent-orange)";
        case "purple":
            return "var(--accent-purple)";
        case "rose":
            return "var(--accent-rose)";
        case "green":
            return "var(--accent-green)";
        case "blue":
        default:
            return "var(--accent-blue)";
    }
}

function jsonButtonHtml(target, index = null) {
    if (!target) return "";
    const idxAttr = index !== null && index !== undefined ? ` data-index="${escapeHtml(index)}"` : "";
    return `<button type="button" class="btn secondary-btn edit-json-btn" data-ui-kind="action" data-ui-variant="secondary" data-ui-size="sm" data-type="${escapeHtml(target)}"${idxAttr} style="padding: 4px 8px; font-size: 11px; display: inline-flex; align-items: center; gap: 4px; height: auto;"><i class="fa-regular fa-pen-to-square"></i> JSON</button>`;
}

function renderDetailRowHtml(item) {
    const label = item?.label ? `${escapeHtml(item.label)}: ` : "";
    const rawVal = escapeHtml(item?.value ?? "—");
    const i18nAttr = item?.i18n ? ` data-i18n="${escapeHtml(item.i18n)}"` : "";

    let formattedVal = rawVal;
    if (item?.code) {
        const highlightStyle = item.highlight ? ' style="color: #18dcff;"' : "";
        formattedVal = `<code${highlightStyle}${i18nAttr}>${rawVal}</code>`;
    } else if (item?.strong) {
        formattedVal = `<strong style="color: var(--text-primary); font-family: monospace;"${i18nAttr}>${rawVal}</strong>`;
    } else if (item?.tone === "green") {
        formattedVal = `<span style="color: var(--accent-green);"${i18nAttr}>${rawVal}</span>`;
    } else if (item?.tone === "rose") {
        formattedVal = `<span style="color: var(--accent-rose);"${i18nAttr}>${rawVal}</span>`;
    } else if (i18nAttr) {
        formattedVal = `<span${i18nAttr}>${rawVal}</span>`;
    }

    return `<div>${label}${formattedVal}</div>`;
}

function renderLoggingSection(loggingSec) {
    const controls = Array.isArray(loggingSec?.controls) ? loggingSec.controls : [];
    const meta = Array.isArray(loggingSec?.meta) ? loggingSec.meta : [];
    if (controls.length === 0 && meta.length === 0) return "";

    const controlsHtml = controls.map((ctrl) => {
        const optsHtml = (ctrl.options || []).map((opt) => {
            const selected = String(opt.value) === String(ctrl.value) ? " selected" : "";
            return `<option value="${escapeHtml(opt.value)}"${selected}>${escapeHtml(opt.label)}</option>`;
        }).join("");
        return `<div style="display: flex; align-items: center; gap: 8px;">
            <span style="font-weight: 500;">${escapeHtml(ctrl.label)}:</span>
            <select id="${escapeHtml(ctrl.id)}" class="inline-select">${optsHtml}</select>
        </div>`;
    }).join("");

    const metaHtml = meta.map((m) => (
        `<div style="font-size: 12px;">${escapeHtml(m.label)}: <code>${escapeHtml(m.value)}</code></div>`
    )).join("");

    return `<div style="margin-bottom: 25px;">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; gap: 10px;">
            <h4 style="margin: 0; font-size: 15px; font-weight: 600; color: var(--accent-orange); display: flex; align-items: center; gap: 8px;">
                <i class="fa-solid fa-file-invoice"></i>
                <span data-i18n="config_log_title">${escapeHtml(t("config_log_title", "Системные настройки и логирование"))}</span>
            </h4>
            ${jsonButtonHtml(loggingSec?.json_target)}
        </div>
        <div class="glass-card" style="padding: 15px; border-radius: 10px; background: rgba(255,255,255,0.015); border: 1px solid var(--border-color);">
            <div style="font-size: 13px; line-height: 1.6; color: var(--text-secondary); display: flex; flex-direction: row; flex-wrap: wrap; align-items: center; gap: 20px;">
                ${controlsHtml}
                ${metaHtml}
            </div>
        </div>
    </div>`;
}

function renderSystemCardsSection(cards) {
    if (!Array.isArray(cards) || cards.length === 0) return "";
    const cardsHtml = cards.map((card) => {
        const rowsHtml = (card.rows || []).map(renderDetailRowHtml).join("");
        return `<div class="glass-card" style="padding: 15px; border-radius: 10px; background: rgba(255,255,255,0.02); border: 1px solid var(--border-color);">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; gap: 8px;">
                <h5 style="margin: 0; font-size: 14px; font-weight: 600; color: ${accentColor(card.accent)}; display: flex; align-items: center; gap: 8px;">
                    <i class="${escapeHtml(card.icon || "fa-solid fa-gears")}"></i>
                    <span>${escapeHtml(card.title || "Settings")}</span>
                </h5>
                ${jsonButtonHtml(card.json_target)}
            </div>
            <div style="font-size: 13px; line-height: 1.6; color: var(--text-secondary); word-break: break-word;">
                ${rowsHtml}
            </div>
        </div>`;
    }).join("");

    return `<div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 16px; margin-bottom: 25px;">${cardsHtml}</div>`;
}

function renderUsersTableHtml(users) {
    if (!Array.isArray(users) || users.length === 0) return "";
    const rowsHtml = users.map((u) => `<tr>
        <td style="padding: 8px 12px;"><strong>${escapeHtml(u.name || "—")}</strong></td>
        <td style="padding: 8px 12px; font-family: monospace; user-select: text;">${escapeHtml(u.secret || "—")}</td>
        <td style="padding: 8px 12px;"><code>${escapeHtml(u.extra || "—")}</code></td>
    </tr>`).join("");

    return `<div class="table-container" style="margin-top: 10px;">
        <table class="glass-table" style="font-size: 12px; background: rgba(0,0,0,0.15); border-radius: 8px;">
            <thead>
                <tr>
                    <th style="padding: 8px 12px;" data-i18n="xray_config_th_email">${escapeHtml(t("xray_config_th_email", "Email"))}</th>
                    <th style="padding: 8px 12px;" data-i18n="xray_config_th_uuid">${escapeHtml(t("xray_config_th_uuid", "UUID / Password"))}</th>
                    <th style="padding: 8px 12px;" data-i18n="xray_config_th_flow">${escapeHtml(t("xray_config_th_flow", "Flow / AlterId"))}</th>
                </tr>
            </thead>
            <tbody>${rowsHtml}</tbody>
        </table>
    </div>`;
}

function renderInboundsSection(inboundsSec, { addButtonId = null, editAllTarget = null } = {}) {
    if (!inboundsSec || !inboundsSec.visible) return "";
    const items = Array.isArray(inboundsSec.items) ? inboundsSec.items : [];

    const headerActions = [];
    if (inboundsSec.can_add && addButtonId) {
        headerActions.push(
            `<button type="button" class="btn primary-btn" id="${escapeHtml(addButtonId)}" style="padding: 4px 10px; font-size: 11px; display: inline-flex; align-items: center; gap: 4px; height: auto;"><i class="fa-solid fa-plus"></i> <span data-i18n="config_add_inbound">${escapeHtml(t("config_add_inbound", "Добавить Inbound"))}</span></button>`
        );
    }
    if (inboundsSec.can_edit_all && editAllTarget) {
        headerActions.push(jsonButtonHtml(editAllTarget));
    }

    let bodyHtml = "";
    if (items.length === 0) {
        bodyHtml = `<div class="glass-card" style="padding: 20px; text-align: center; color: var(--text-muted);" data-i18n="config_no_inbounds">${escapeHtml(t("config_no_inbounds", "Входящие подключения отсутствуют"))}</div>`;
    } else {
        bodyHtml = items.map((ib) => {
            const detailsHtml = (ib.details || []).map(renderDetailRowHtml).join("");
            let usersBlock = "";
            if (Array.isArray(ib.users) && ib.users.length > 0) {
                usersBlock = renderUsersTableHtml(ib.users);
            } else if (ib.users_note) {
                const i18nAttr = ib.users_note_i18n ? ` data-i18n="${escapeHtml(ib.users_note_i18n)}"` : "";
                usersBlock = `<div style="font-size: 12px; color: var(--text-secondary); margin-top: 8px; font-style: italic;"${i18nAttr}>${escapeHtml(ib.users_note)}</div>`;
            } else {
                usersBlock = `<div style="font-size: 12px; color: var(--text-muted); margin-top: 8px; font-style: italic;" data-i18n="config_no_clients">${escapeHtml(t("config_no_clients", "Нет клиентов"))}</div>`;
            }

            return `<div class="glass-card" style="padding: 16px; margin-bottom: 14px; border-radius: 12px; background: rgba(255,255,255,0.015); border: 1px solid var(--border-color);">
                <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border-color); padding-bottom: 8px; margin-bottom: 10px; gap: 10px; flex-wrap: wrap;">
                    <div>
                        <span class="tag-badge tag-badge-warp" style="text-transform: uppercase; font-size: 11px;">${escapeHtml(ib.protocol || "inbound")}</span>
                        <strong style="font-size: 14px; color: var(--text-primary); margin-left: 8px;">:${escapeHtml(ib.port ?? "—")}</strong>
                        <span style="font-size: 12px; color: var(--text-muted); font-family: monospace; margin-left: 10px;">(Tag: ${escapeHtml(ib.tag || "—")})</span>
                    </div>
                    <div style="display: flex; align-items: center; gap: 8px;">
                        ${jsonButtonHtml(ib.json_target, ib.index)}
                        <span class="tag-badge ${badgeClass(ib.security_badge)}">${escapeHtml(ib.security || "None")}</span>
                    </div>
                </div>
                ${detailsHtml ? `<div style="font-size: 13px; color: var(--text-secondary); line-height: 1.6; display: flex; flex-wrap: wrap; gap: 6px 18px;">${detailsHtml}</div>` : ""}
                ${usersBlock}
            </div>`;
        }).join("");
    }

    return `<div style="margin-bottom: 25px;">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; flex-wrap: wrap; gap: 10px;">
            <h4 style="margin: 0; font-size: 15px; font-weight: 600; color: var(--accent-blue); display: flex; align-items: center; gap: 8px;">
                <i class="fa-solid fa-arrow-right-to-bracket"></i>
                <span data-i18n="xray_config_inbounds">${escapeHtml(t("xray_config_inbounds", "Входящие подключения (Inbounds)"))}</span>
            </h4>
            <div style="display: flex; align-items: center; gap: 8px;">${headerActions.join("")}</div>
        </div>
        ${bodyHtml}
    </div>`;
}

function renderAuthUsersSection(authSec) {
    if (!authSec || !authSec.visible) return "";
    const items = Array.isArray(authSec.items) ? authSec.items : [];
    const rowsHtml = items.length > 0
        ? items.map((u) => `<tr>
            <td style="font-weight: 600; color: var(--text-primary);">${escapeHtml(u.name || "—")}</td>
            <td style="font-family: monospace; font-size: 12px; user-select: text;">${escapeHtml(u.secret || "—")}</td>
        </tr>`).join("")
        : `<tr><td colspan="2" style="text-align: center; color: var(--text-muted);" data-i18n="config_no_users">${escapeHtml(t("config_no_users", "Пользователи отсутствуют"))}</td></tr>`;

    return `<div style="margin-bottom: 25px;">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
            <h4 style="margin: 0; font-size: 15px; font-weight: 600; color: var(--accent-blue); display: flex; align-items: center; gap: 8px;">
                <i class="fa-solid fa-users"></i>
                <span data-i18n="hysteria_config_users">${escapeHtml(t("hysteria_config_users", "Авторизованные пользователи (Auth Users)"))}</span>
            </h4>
            ${jsonButtonHtml(authSec.json_target)}
        </div>
        <div class="table-container">
            <table class="glass-table">
                <thead>
                    <tr>
                        <th data-i18n="hysteria_config_th_email">${escapeHtml(t("hysteria_config_th_email", "Идентификатор (Email)"))}</th>
                        <th data-i18n="hysteria_config_th_password">${escapeHtml(t("hysteria_config_th_password", "Пароль / UUID"))}</th>
                    </tr>
                </thead>
                <tbody>${rowsHtml}</tbody>
            </table>
        </div>
    </div>`;
}

function renderOutboundsSection(outboundsSec, { addButtonId = null, editAllTarget = null } = {}) {
    if (!outboundsSec || !outboundsSec.visible) return "";
    const items = Array.isArray(outboundsSec.items) ? outboundsSec.items : [];

    const headerActions = [];
    if (outboundsSec.can_add && addButtonId) {
        headerActions.push(
            `<button type="button" class="btn primary-btn" id="${escapeHtml(addButtonId)}" style="padding: 4px 10px; font-size: 11px; display: inline-flex; align-items: center; gap: 4px; height: auto;"><i class="fa-solid fa-plus"></i> <span data-i18n="config_add_outbound">${escapeHtml(t("config_add_outbound", "Добавить Outbound"))}</span></button>`
        );
    }
    if (outboundsSec.can_edit_all && editAllTarget) {
        headerActions.push(jsonButtonHtml(editAllTarget));
    }

    let bodyHtml = "";
    if (items.length === 0) {
        bodyHtml = `<div class="glass-card" style="padding: 20px; text-align: center; color: var(--text-muted);" data-i18n="config_no_outbounds">${escapeHtml(t("config_no_outbounds", "Исходящие подключения отсутствуют"))}</div>`;
    } else {
        bodyHtml = items.map((ob) => {
            const detailsHtml = (ob.details || []).map(renderDetailRowHtml).join("");
            const idxVal = ob.index !== undefined && ob.index !== null && ob.index >= 0 ? ob.index : null;
            return `<div class="glass-card" style="padding: 14px 16px; margin-bottom: 10px; border-radius: 10px; background: rgba(255,255,255,0.015); border: 1px solid var(--border-color);">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: ${detailsHtml ? "8px" : "0"}; padding-bottom: ${detailsHtml ? "6px" : "0"}; border-bottom: ${detailsHtml ? "1px solid rgba(255,255,255,0.05)" : "none"}; gap: 10px;">
                    <div>
                        <span class="tag-badge ${badgeClass(ob.badge)}" style="text-transform: uppercase; font-size: 11px;">${escapeHtml(ob.protocol || "outbound")}</span>
                        <strong style="font-family: monospace; font-size: 13px; margin-left: 8px; color: var(--text-primary);">${escapeHtml(ob.tag || "—")}</strong>
                    </div>
                    <div>${jsonButtonHtml(ob.json_target, idxVal)}</div>
                </div>
                ${detailsHtml ? `<div style="font-size: 13px; color: var(--text-secondary); line-height: 1.6; display: flex; flex-wrap: wrap; gap: 4px 18px;">${detailsHtml}</div>` : ""}
            </div>`;
        }).join("");
    }

    return `<div style="margin-bottom: 25px;">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; flex-wrap: wrap; gap: 10px;">
            <h4 style="margin: 0; font-size: 15px; font-weight: 600; color: var(--accent-green); display: flex; align-items: center; gap: 8px;">
                <i class="fa-solid fa-arrow-right-from-bracket"></i>
                <span data-i18n="xray_config_outbounds">${escapeHtml(t("xray_config_outbounds", "Исходящие подключения (Outbounds)"))}</span>
            </h4>
            <div style="display: flex; align-items: center; gap: 8px;">${headerActions.join("")}</div>
        </div>
        ${bodyHtml}
    </div>`;
}

function renderRoutingSection(routingSec) {
    if (!routingSec || !routingSec.visible) return "";
    const meta = Array.isArray(routingSec.meta) ? routingSec.meta : [];
    const rules = Array.isArray(routingSec.rules) ? routingSec.rules : [];

    const metaHtml = meta.length > 0
        ? `<div style="display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px;">${meta.map((m) => (
            `<span class="badge secondary-badge" style="font-family: monospace; font-size: 11.5px;">${escapeHtml(m.label)}: ${escapeHtml(m.value)}</span>`
        )).join("")}</div>`
        : "";

    const rowsHtml = rules.length > 0
        ? rules.map((r) => {
            const conds = (r.conditions || []).map((c) => (
                c.label
                    ? `${escapeHtml(c.label)}: <code>${escapeHtml(c.value)}</code>`
                    : `<span style="color: var(--text-muted); font-style: italic;">${escapeHtml(c.value)}</span>`
            )).join(" | ");
            return `<tr>
                <td style="font-size: 12.5px; line-height: 1.5; color: var(--text-secondary);">${conds}</td>
                <td><span class="tag-badge ${badgeClass(r.target_badge)}">${escapeHtml(r.target || "—")}</span></td>
            </tr>`;
        }).join("")
        : `<tr><td colspan="2" style="text-align: center; color: var(--text-muted);" data-i18n="config_no_rules">${escapeHtml(t("config_no_rules", "Правила маршрутизации отсутствуют"))}</td></tr>`;

    return `<div>
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
            <h4 style="margin: 0; font-size: 15px; font-weight: 600; color: var(--accent-purple); display: flex; align-items: center; gap: 8px;">
                <i class="fa-solid fa-route"></i>
                <span data-i18n="xray_config_rules">${escapeHtml(t("xray_config_rules", "Правила маршрутизации (Routing Rules)"))}</span>
            </h4>
            ${jsonButtonHtml(routingSec.json_target)}
        </div>
        ${metaHtml}
        <div class="table-container">
            <table class="glass-table">
                <thead>
                    <tr>
                        <th data-i18n="xray_config_th_rules_details">${escapeHtml(t("xray_config_th_rules_details", "Правило / Фильтр (Rule Match)"))}</th>
                        <th data-i18n="xray_config_th_outbound">${escapeHtml(t("xray_config_th_outbound", "Назначение (Target Outbound)"))}</th>
                    </tr>
                </thead>
                <tbody>${rowsHtml}</tbody>
            </table>
        </div>
    </div>`;
}

/**
 * Render unified CoreConfigSummary inside `container` and bind log selects + JSON edit handlers.
 */
export function renderCoreConfigSummary(
    container,
    summary,
    {
        addInboundBtnId = null,
        addOutboundBtnId = null,
        inboundsEditAllTarget = null,
        outboundsEditAllTarget = null,
        onLogControlChange = null,
        onEditJson = null,
        onAddInbound = null,
        onAddOutbound = null,
    } = {}
) {
    if (!container) return;
    if (!summary || typeof summary !== "object") {
        container.innerHTML = `<div class="glass-card" style="padding: 20px; text-align: center; color: var(--text-muted);">${escapeHtml(t("config_render_error", "Конфигурация пуста или не загружена"))}</div>`;
        return;
    }

    const html = [
        renderLoggingSection(summary.logging),
        renderSystemCardsSection(summary.system_cards),
        renderInboundsSection(summary.inbounds, { addButtonId: addInboundBtnId, editAllTarget: inboundsEditAllTarget }),
        renderAuthUsersSection(summary.auth_users),
        renderOutboundsSection(summary.outbounds, { addButtonId: addOutboundBtnId, editAllTarget: outboundsEditAllTarget }),
        renderRoutingSection(summary.routing),
    ].join("");

    container.innerHTML = html;

    // Bind dynamic log controls
    const logControls = Array.isArray(summary.logging?.controls) ? summary.logging.controls : [];
    for (const ctrl of logControls) {
        const selectEl = container.querySelector(`#${ctrl.id}`);
        if (!selectEl) continue;
        const facadeKey = LOG_CONTROL_FACADE_KEYS[ctrl.id];
        if (facadeKey) ui.applyContract(selectEl, facadeKey);
        initCustomSelect(selectEl);
        if (typeof onLogControlChange === "function") {
            selectEl.addEventListener("change", (e) => {
                onLogControlChange(ctrl, e.target.value);
            });
        }
    }

    // Bind section JSON edit buttons
    if (typeof onEditJson === "function") {
        container.querySelectorAll(".edit-json-btn").forEach((btn) => {
            btn.addEventListener("click", () => {
                const targetType = btn.getAttribute("data-type");
                const rawIdx = btn.getAttribute("data-index");
                const idx = rawIdx !== null ? parseInt(rawIdx, 10) : null;
                onEditJson(targetType, Number.isNaN(idx) ? null : idx);
            });
        });
    }

    // Bind optional add buttons
    if (addInboundBtnId) {
        const addIbBtn = container.querySelector(`#${addInboundBtnId}`);
        if (addIbBtn) {
            if (ADD_BUTTON_FACADE_KEYS[addInboundBtnId]) {
                ui.applyContract(addIbBtn, ADD_BUTTON_FACADE_KEYS[addInboundBtnId]);
            }
            if (typeof onAddInbound === "function") addIbBtn.addEventListener("click", onAddInbound);
        }
    }
    if (addOutboundBtnId) {
        const addObBtn = container.querySelector(`#${addOutboundBtnId}`);
        if (addObBtn) {
            if (ADD_BUTTON_FACADE_KEYS[addOutboundBtnId]) {
                ui.applyContract(addObBtn, ADD_BUTTON_FACADE_KEYS[addOutboundBtnId]);
            }
            if (typeof onAddOutbound === "function") addObBtn.addEventListener("click", onAddOutbound);
        }
    }

    translatePage(container);
}
