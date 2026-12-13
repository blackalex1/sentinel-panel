import { apiFetch } from "../../../api.js";
import { formatBytes, escapeHtml } from "../../../ui.js";
import { t, tHtml } from "../../../i18n.js";
import { ui } from "../../../../facade/index.js";

export let outboundsCache = [];
const boundOutboundTables = new WeakSet();

export function setOutboundsCache(val) {
    outboundsCache = val;
}

function ensureOutboundTableDelegation() {
    const tbody = ui.el("routingTab.outboundsTableBody");
    if (!tbody || boundOutboundTables.has(tbody)) return;
    boundOutboundTables.add(tbody);

    ui.delegate("routingTab.outboundsTableBody", '[data-action="toggle-outbound"]', "change", (_e, target) => {
        const id = Number(target.getAttribute("data-id"));
        if (!Number.isNaN(id) && window.toggleOutbound) window.toggleOutbound(id, target.checked);
    });
    ui.delegate("routingTab.outboundsTableBody", '[data-action="test-outbound"]', "click", (_e, target) => {
        const id = Number(target.getAttribute("data-id"));
        const testType = target.getAttribute("data-test-type") || "tcp";
        if (!Number.isNaN(id) && window.testOutbound) window.testOutbound(id, testType, target);
    });
    ui.delegate("routingTab.outboundsTableBody", '[data-action="edit-outbound"]', "click", (_e, target) => {
        const id = Number(target.getAttribute("data-id"));
        if (!Number.isNaN(id) && window.openOutboundModal) window.openOutboundModal(id);
    });
    ui.delegate("routingTab.outboundsTableBody", '[data-action="delete-outbound"]', "click", (_e, target) => {
        const id = Number(target.getAttribute("data-id"));
        if (!Number.isNaN(id) && window.deleteOutbound) window.deleteOutbound(id);
    });
}

export async function loadOutbounds() {
    const res = await apiFetch("/api/routing/outbounds");
    if (!res || !res.success) return;

    outboundsCache = res.obj;
    const tbody = ui.el("routingTab.outboundsTableBody");
    if (!tbody) return;
    ensureOutboundTableDelegation();

    ui.renderList("routingTab.outboundsTableBody", res.obj || [], (ob, _idx, tplRoot) => {
        let settingsText = "";
        let backupBadge = "";
        let backupTags = "";
        try {
            const settingsObj = JSON.parse(ob.settings || "{}");
            if (Array.isArray(settingsObj.backup_outbounds) && settingsObj.backup_outbounds.length > 0) {
                backupTags = settingsObj.backup_outbounds.join(", ");
                backupBadge = `<div style="font-size: 11px; color: var(--accent-green); margin-top: 2px;"><i class="fa-solid fa-shield-halved" style="margin-right: 3px;"></i><span data-i18n="routing_backup_badge_label">${t("routing_backup_badge_label")}</span>: ${escapeHtml(backupTags)}</div>`;
            }
            if (ob.protocol === "socks" || ob.protocol === "http" || ob.protocol === "shadowsocks") {
                const server = settingsObj.servers ? settingsObj.servers[0] : null;
                if (server) {
                    settingsText = `${server.address}:${server.port}`;
                }
            } else if (ob.protocol === "vless") {
                const server = settingsObj.vnext ? settingsObj.vnext[0] : null;
                if (server) {
                    settingsText = `${server.address}:${server.port}`;
                }
            } else if (ob.protocol === "hysteria" || ob.protocol === "hysteria2") {
                if (settingsObj.address && settingsObj.port) {
                    settingsText = `${settingsObj.address}:${settingsObj.port}`;
                }
            } else {
                settingsText = "-";
            }
        } catch (e) {
            settingsText = "Error";
        }

        let badgeClass = "tag-badge";
        const protoLower = ob.protocol.toLowerCase();
        const tagLower = ob.tag.toLowerCase();
        if (protoLower === "freedom" || tagLower === "direct") {
            badgeClass += " tag-badge-direct";
        } else if (protoLower === "blackhole" || tagLower === "blocked") {
            badgeClass += " tag-badge-blocked";
        } else if (tagLower === "warp") {
            badgeClass += " tag-badge-warp";
        } else {
            badgeClass += " tag-badge-proxy";
        }

        const downFormatted = formatBytes(ob.down || 0);
        const upFormatted = formatBytes(ob.up || 0);

        if (tplRoot) {
            ui.fillTemplate(tplRoot, {
                text: {
                    remark: ob.remark,
                    protocol: ob.protocol,
                    tag: ob.tag,
                    address: settingsText,
                    backupTags: backupTags,
                    up: upFormatted,
                    down: downFormatted,
                },
                html: {
                    backupBadge,
                },
                values: {
                    "toggle-outbound": ob.enable === 1,
                },
                attrs: {
                    "toggle-outbound": { "data-id": ob.id },
                    "test-outbound": { "data-id": ob.id },
                    "edit-outbound": { "data-id": ob.id },
                    "delete-outbound": { "data-id": ob.id, disabled: ob.is_system === 1 },
                },
            });
            return tplRoot;
        }

        const tr = document.createElement("tr");
        tr.style.borderBottom = "1px solid var(--border-color)";

        const deleteBtn = ob.is_system === 1
            ? `<button class="table-action-btn delete-btn" disabled><i class="fa-regular fa-trash-can"></i></button>`
            : `<button class="table-action-btn delete-btn" data-action="delete-outbound" data-id="${ob.id}" title="${tHtml("routing_btn_delete")}"><i class="fa-regular fa-trash-can"></i></button>`;

        const trafficText = `<span style="color: var(--accent-blue);"><i class="fa-solid fa-arrow-down" style="margin-right: 4px; font-size: 11px;"></i>${downFormatted}</span> <span style="color: var(--text-secondary); margin: 0 4px;">/</span> <span style="color: var(--accent-purple);"><i class="fa-solid fa-arrow-up" style="margin-right: 4px; font-size: 11px;"></i>${upFormatted}</span>`;

        const tcpTestBtn = `<button class="table-action-btn test-btn" data-action="test-outbound" data-test-type="tcp" data-id="${ob.id}" title="${tHtml("routing_btn_tcp_test")}"><i class="fa-solid fa-plug"></i></button>`;
        const httpTestBtn = `<button class="table-action-btn test-btn test-btn-http" data-action="test-outbound" data-test-type="http" data-id="${ob.id}" title="${tHtml("routing_btn_http_test")}"><i class="fa-solid fa-globe"></i></button>`;

        tr.innerHTML = `
            <td style="padding: 12px 15px; font-weight: 500;">${escapeHtml(ob.remark)}</td>
            <td style="padding: 12px 15px;"><span class="${badgeClass}">${escapeHtml(ob.protocol)}</span></td>
            <td style="padding: 12px 15px; color: var(--accent-blue); font-family: monospace;">${escapeHtml(ob.tag)}</td>
            <td style="padding: 12px 15px; color: var(--text-secondary);">
                <div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap;">
                    <span class="ob-settings-addr">${escapeHtml(settingsText)}</span>
                    <span class="ob-ping-result"></span>
                </div>
                ${backupBadge}
            </td>
            <td style="padding: 12px 15px; font-size: 13px; white-space: nowrap;">${trafficText}</td>
            <td style="padding: 12px 15px;">
                <label class="switch-toggle">
                    <input type="checkbox" ${ob.enable === 1 ? 'checked' : ''} data-action="toggle-outbound" data-id="${ob.id}">
                    <span class="switch-slider"></span>
                </label>
            </td>
            <td style="padding: 12px 15px;">
                <div style="display: flex; gap: 8px;">
                    ${tcpTestBtn}
                    ${httpTestBtn}
                    <button class="table-action-btn edit-btn" data-action="edit-outbound" data-id="${ob.id}" title="${tHtml("routing_btn_edit")}"><i class="fa-regular fa-pen-to-square"></i></button>
                    ${deleteBtn}
                </div>
            </td>
        `;
        return tr;
    }, { templateKey: "routingTab.outboundRowTemplate" });

    populateOutboundDropdowns();
}

export async function populateOutboundDropdowns(showApi = false, targetVal = null) {
    const select = ui.el("routingRuleModal.outbound");
    if (!select) return;

    const valToSet = targetVal !== null ? targetVal : select.value;

    if (!outboundsCache || outboundsCache.length === 0) {
        const res = await apiFetch("/api/routing/outbounds");
        if (res && res.success) {
            outboundsCache = res.obj;
        }
    }

    select.innerHTML = "";
    
    if (showApi) {
        // Add default system API outbound tag for internal API routing rules
        const optionApi = document.createElement("option");
        optionApi.value = "api";
        optionApi.innerText = "api (Internal API traffic)";
        select.appendChild(optionApi);
    }
    
    (outboundsCache || []).forEach(ob => {
        if (ob.enable === 1) {
            const option = document.createElement("option");
            option.value = ob.tag;
            option.innerText = `${ob.tag} (${ob.protocol} - ${ob.remark})`;
            select.appendChild(option);
        }
    });

    if (valToSet) {
        select.value = valToSet;
    }
}
