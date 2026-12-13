import { apiFetch } from "../../api.js";
import { showToast, formatBytes, showConfirmDialog, escapeHtml } from "../../ui.js";
import { t, tHtml } from "../../i18n.js";
import { showClientTrafficChart } from "./chart.js";
import { openEditClientModal } from "./form.js";
import { ui } from "../../../facade/index.js";
import {
    sanitizeEmailId,
    isClientOnline,
    formatClientStatusHtml,
    formatClientLimitsHtml,
    formatClientExpiry,
} from "../shared/client_presenter.js";

import {
    activeInboundId,
    activeInboundProtocol,
    editModeClientEmail,
    loadInboundsCallbackGlobal,
    setEditModeEmail,
    setLoadInboundsCallback,
    setActiveInboundProtocol,
    setActiveInboundId
} from "./state.js";

export {
    activeInboundId,
    activeInboundProtocol,
    editModeClientEmail,
    loadInboundsCallbackGlobal,
    setEditModeEmail,
    setLoadInboundsCallback,
    setActiveInboundProtocol,
    setActiveInboundId
};

let currentClientsSortCol = "email";
let currentClientsSortDir = "asc";
let currentModalInboundId = null;
let currentModalClientsData = [];
let isClientsHeaderSortInit = false;

function renderClientsModalTable() {
    const tableBody = ui.el("clientsModal.tableBody");
    if (!tableBody) return;
    tableBody.innerHTML = "";
    const inboundId = currentModalInboundId;
    
    // Sort
    const sorted = [...currentModalClientsData].sort((itemA, itemB) => {
        const cA = itemA.c;
        const cB = itemB.c;
        const statsA = itemA.stats;
        const statsB = itemB.stats;
        let res = 0;
        
        switch (currentClientsSortCol) {
            case "status": {
                const getStatusWeight = (item) => {
                    if (!item.c.enable) return 0;
                    return item.isOnline ? 2 : 1;
                };
                res = getStatusWeight(itemA) - getStatusWeight(itemB);
                break;
            }
            case "used": {
                const usedA = (statsA.up || 0) + (statsA.down || 0);
                const usedB = (statsB.up || 0) + (statsB.down || 0);
                res = usedA - usedB;
                break;
            }
            case "limit": {
                res = (cA.totalGB || 0) - (cB.totalGB || 0);
                break;
            }
            case "expiry": {
                res = (cA.expiryTime || 0) - (cB.expiryTime || 0);
                break;
            }
            case "email":
            default: {
                res = (cA.email || "").localeCompare(cB.email || "");
                break;
            }
        }
        
        return currentClientsSortDir === "desc" ? -res : res;
    });
    
    // Update headers UI
    const modalHeaders = ui.all("clientsModal.sortHeaders");
    modalHeaders.forEach(th => {
        const col = th.getAttribute("data-sort");
        const iconSpan = th.querySelector(".sort-icon");
        const isActive = col === currentClientsSortCol;
        if (typeof th.setAttribute === "function") {
            th.setAttribute("data-sort-active", isActive ? "true" : "false");
        }
        if (iconSpan) iconSpan.innerText = isActive ? (currentClientsSortDir === "asc" ? "▲" : "▼") : "↕";
    });
    
    if (!isClientsHeaderSortInit) {
        modalHeaders.forEach(th => {
            th.addEventListener("click", () => {
                const col = th.getAttribute("data-sort");
                if (currentClientsSortCol === col) {
                    currentClientsSortDir = currentClientsSortDir === "asc" ? "desc" : "asc";
                } else {
                    currentClientsSortCol = col;
                    currentClientsSortDir = "asc";
                }
                renderClientsModalTable();
            });
        });
        isClientsHeaderSortInit = true;
    }
    
    ui.renderList("clientsModal.tableBody", sorted, ({ c, stats, isOnline }, _idx, tplRoot) => {
        const safeEmailHtml = escapeHtml(c.email);
        const safeEmailId = sanitizeEmailId(c.email);
        const blockReason = stats.blockReason || c.blockReason || "";
        const statusHtml = formatClientStatusHtml(c.enable, isOnline, blockReason);
        const limitText = formatClientLimitsHtml(c.totalGB, c.limitIp);
        const expiryDate = formatClientExpiry(c.expiryTime);

        let tr = null;
        if (tplRoot) {
            ui.fillTemplate(tplRoot, {
                text: {
                    email: c.email,
                    blockReason,
                    up: formatBytes(stats.up),
                    down: formatBytes(stats.down),
                    expiry: expiryDate,
                },
                html: {
                    status: statusHtml,
                    limits: limitText,
                },
                values: {
                    toggle: Boolean(c.enable),
                },
                states: {
                    status: !c.enable ? "disabled" : (isOnline ? "online" : "offline"),
                },
            });
            tr = tplRoot;
        } else {
            let statusCol = `
                <div style="display: flex; flex-direction: column; gap: 4px;">
                    <div style="display: flex; align-items: center; gap: 8px;">
                        <label class="switch-toggle mini-switch" style="transform: scale(0.8); transform-origin: left center; width: 46px; height: 24px; margin-bottom: 0;">
                            <input type="checkbox" data-action="toggle" id="toggle-client-${inboundId}-${safeEmailId}" ${c.enable ? 'checked' : ''}>
                            <span class="switch-slider"></span>
                        </label>
                        ${statusHtml}
                    </div>
            `;
            if (!c.enable && blockReason) {
                const safeBlockReason = escapeHtml(blockReason);
                statusCol += `<span style="font-size: 11px; color: var(--accent-rose); opacity: 0.9; max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${safeBlockReason}">${safeBlockReason}</span>`;
            }
            statusCol += `</div>`;

            tr = document.createElement("tr");
            tr.innerHTML = `
                <td class="client-email-cell" title="${safeEmailHtml}"><strong>${safeEmailHtml}</strong></td>
                <td>${statusCol}</td>
                <td><span style="display: inline-flex; align-items: center; gap: 6px; white-space: nowrap;"><i class="fa-solid fa-arrow-up" style="color: var(--accent-purple, #8a92e6); font-size: 11px;"></i> ${formatBytes(stats.up)} <span style="opacity: 0.4;">|</span> <i class="fa-solid fa-arrow-down" style="color: var(--accent-green, #38b266); font-size: 11px;"></i> ${formatBytes(stats.down)}</span></td>
                <td>${limitText}</td>
                <td>${expiryDate}</td>
                <td>
                    <div class="actions-group">
                        <button class="table-action-btn chart-btn" data-action="chart" id="btn-chart-${inboundId}-${safeEmailId}" title="${tHtml("clients_traffic_chart_btn", "График")}"><i class="fa-solid fa-chart-line"></i></button>
                        <button class="table-action-btn reset-btn" data-action="reset" id="btn-reset-${inboundId}-${safeEmailId}" title="${tHtml("clients_reset_traffic_btn", "Сбросить трафик")}"><i class="fa-solid fa-rotate-right"></i></button>
                        <button class="table-action-btn links-btn" data-action="links" id="btn-links-${inboundId}-${safeEmailId}" title="${tHtml("links_modal_title", "Ссылки подключения")}"><i class="fa-solid fa-qrcode"></i></button>
                        <button class="table-action-btn edit-btn" data-action="edit" id="btn-edit-${inboundId}-${safeEmailId}" title="${tHtml("inbound_btn_edit", "Редактировать")}"><i class="fa-regular fa-pen-to-square"></i></button>
                        <button class="table-action-btn delete-btn" data-action="delete" id="btn-del-${inboundId}-${safeEmailId}" title="${tHtml("inbound_btn_delete", "Удалить")}"><i class="fa-regular fa-trash-can"></i></button>
                    </div>
                </td>
            `;
        }

        // Register row event listeners cleanly for both custom <template> skins and default rows
        const chartBtn = tr.querySelector('[data-action="chart"], .chart-btn');
        if (chartBtn) chartBtn.addEventListener("click", () => showClientTrafficChart(c.email));
        const resetBtn = tr.querySelector('[data-action="reset"], .reset-btn');
        if (resetBtn) resetBtn.addEventListener("click", () => resetClientTraffic(inboundId, c.email));
        const linksBtn = tr.querySelector('[data-action="links"], .links-btn');
        if (linksBtn) linksBtn.addEventListener("click", () => openLinksModal(inboundId, c.email));
        const editBtn = tr.querySelector('[data-action="edit"], .edit-btn');
        if (editBtn) editBtn.addEventListener("click", () => openEditClientModal(inboundId, c));
        const delBtn = tr.querySelector('[data-action="delete"], .delete-btn');
        if (delBtn) delBtn.addEventListener("click", () => deleteClient(inboundId, c.id || c.password || c.client_uuid_or_pwd, loadInboundsCallbackGlobal));
        const toggleInput = tr.querySelector(`[data-action="toggle"], #toggle-client-${inboundId}-${safeEmailId}`);
        if (toggleInput) {
            toggleInput.addEventListener("change", (e) => {
                toggleClientActiveStatus(inboundId, c, e.target.checked);
            });
        }
        return tr;
    }, { templateKey: "clientsModal.rowTemplate" });
}

export async function openClientsModal(inboundId) {
    setActiveInboundId(inboundId);
    currentModalInboundId = inboundId;
    setEditModeEmail(null); // Reset edit mode on modal open
    
    ui.hide("clientsModal.trafficChartContainer");
    
    const inboundsRes = await apiFetch("/panel/api/inbounds/list");
    if (!inboundsRes || !inboundsRes.success) return;
    
    const ib = inboundsRes.obj.find(x => x.id === inboundId);
    if (!ib) return;
    
    setActiveInboundProtocol(ib.protocol);
    ui.setText("clientsModal.inboundRemark", ib.remark);
    
    // Query online clients
    const onlinesRes = await apiFetch("/panel/api/clients/onlines", { method: "POST" });
    const onlines = (onlinesRes ? onlinesRes.obj : []) || [];
    
    // Parse settings and clients stats
    const settings = JSON.parse(ib.settings);
    const clients = settings.clients || [];

    currentModalClientsData = clients.map(c => {
        const stats = ib.clientStats.find(s => s.email === c.email) || { up: 0, down: 0, total: 0, enable: true, limitIp: 0, blockReason: "" };
        const isOnline = isClientOnline(c, onlines);
        c.allowedIps = c.allowedIps || c.allowed_ips || stats.allowedIps || stats.allowed_ips || "";
        return { c, stats, isOnline };
    });
    
    renderClientsModalTable();

    const resetAllBtn = ui.el("clientsModal.resetAllBtn");
    if (resetAllBtn) {
        resetAllBtn.onclick = () => resetAllClientsTrafficForInbound(inboundId);
    }
    
    ui.openModal("clientsModal.root");
}

export async function resetClientTraffic(inboundId, email) {
    const confirmMsg = t("confirm_reset_client_traffic_msg", "Вы уверены, что хотите сбросить трафик для клиента {email}?").replace("{email}", email);
    const confirmed = await showConfirmDialog(
        confirmMsg,
        t("confirm_reset_client_traffic_title", "Сброс трафика"),
        t("btn_reset", "Сбросить"),
        t("btn_cancel", "Отмена")
    );
    if (!confirmed) return;

    try {
        const res = await apiFetch(`/panel/api/inbounds/resetClientTraffic/${inboundId}/${encodeURIComponent(email)}`, {
            method: "POST"
        });
        if (res && res.success) {
            showToast(t("traffic_reset_success", "Трафик успешно сброшен!"));
            if (currentModalInboundId) {
                await openClientsModal(currentModalInboundId);
            }
            if (loadInboundsCallbackGlobal) {
                await loadInboundsCallbackGlobal();
            }
        } else {
            showToast(res ? res.msg : t("generic_error", "Ошибка сброса трафика"), "error");
        }
    } catch (e) {
        showToast(e.message, "error");
    }
}

export async function resetAllClientsTrafficForInbound(inboundId) {
    const confirmed = await showConfirmDialog(
        t("confirm_reset_all_clients_traffic_msg", "Вы уверены, что хотите сбросить трафик для всех клиентов этого подключения?"),
        t("confirm_reset_all_clients_traffic_title", "Сброс трафика всех клиентов"),
        t("btn_reset", "Сбросить"),
        t("btn_cancel", "Отмена")
    );
    if (!confirmed) return;

    try {
        const res = await apiFetch(`/panel/api/inbounds/resetAllClientTraffics/${inboundId}`, {
            method: "POST"
        });
        if (res && res.success) {
            showToast(t("traffic_reset_success", "Трафик успешно сброшен!"));
            if (currentModalInboundId) {
                await openClientsModal(currentModalInboundId);
            }
            if (loadInboundsCallbackGlobal) {
                await loadInboundsCallbackGlobal();
            }
        } else {
            showToast(res ? res.msg : t("generic_error", "Ошибка сброса трафика"), "error");
        }
    } catch (e) {
        showToast(e.message, "error");
    }
}

export async function toggleClientActiveStatus(inboundId, clientData, enabled) {
    const email = clientData.email;
    
    const settingsPayload = {
        clients: [{
            id: clientData.id || clientData.password || clientData.client_uuid_or_pwd,
            email: email,
            enable: enabled,
            limitIp: clientData.limitIp || 0,
            totalGB: clientData.totalGB || 0,
            expiryTime: clientData.expiryTime || 0,
            flow: clientData.flow || "",
            alterId: clientData.alterId || 0,
            security: clientData.security || "auto"
        }]
    };
    
    const res = await apiFetch(`/panel/api/inbounds/updateClient/${email}`, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({
            id: inboundId,
            settings: JSON.stringify(settingsPayload)
        })
    });
    
    if (res && res.success) {
        showToast(enabled ? t("client_unblocked_toast", "Клиент успешно разблокирован!") : t("client_blocked_toast", "Клиент успешно заблокирован!"));
        const clientsModal = ui.el("clientsModal.root");
        if (clientsModal && clientsModal.classList.contains("active")) {
            openClientsModal(inboundId);
        }
        if (loadInboundsCallbackGlobal) loadInboundsCallbackGlobal();
    } else {
        showToast(res ? res.msg : t("client_status_error_toast", "Не удалось изменить статус клиента"), "error");
        const clientsModal = ui.el("clientsModal.root");
        if (clientsModal && clientsModal.classList.contains("active")) {
            openClientsModal(inboundId); // Reload to reset switch
        }
    }
}

export async function deleteClient(inboundId, clientId, loadInboundsCallback) {
    const confirmed = await showConfirmDialog(t("confirm_delete_client", "Вы уверены, что хотите удалить этого клиента?"));
    if (!confirmed) return;
    
    const res = await apiFetch(`/panel/api/inbounds/${inboundId}/delClient/${clientId}`, { method: "POST" });
    if (res && res.success) {
        showToast(t("client_deleted_toast", "Клиент успешно удален"));
        const clientsModal = ui.el("clientsModal.root");
        if (clientsModal && clientsModal.classList.contains("active")) {
            openClientsModal(inboundId);
        }
        if (loadInboundsCallback) loadInboundsCallback();
    }
}

export async function openLinksModal(inboundId, email) {
    const res = await apiFetch(`/panel/api/inbounds/getClientLinks/${inboundId}/${email}`);
    if (!res || !res.success || !res.obj.length) {
        showToast(t("links_generation_error_toast", "Ошибка генерации ссылок"), "error");
        return;
    }
    
    const link = res.obj[0];
    ui.setValue("linksModal.importLinkInput", link);

    if (ui.el("linksModal.mihomoContainer") && ui.el("linksModal.mihomoLinkInput")) {
        if (res.mihomo) {
            ui.setValue("linksModal.mihomoLinkInput", res.mihomo);
            ui.show("linksModal.mihomoContainer", { display: "block" });
        } else {
            ui.setValue("linksModal.mihomoLinkInput", "");
            ui.hide("linksModal.mihomoContainer");
        }
    }

    // Render QR-code
    const qrContainer = ui.el("linksModal.qrcodeContainer");
    if (qrContainer && window.QRCode) {
        qrContainer.innerHTML = "";
        
        new window.QRCode(qrContainer, {
            text: link,
            width: 200,
            height: 200,
            colorDark : "#020617",
            colorLight : "#ffffff",
            correctLevel : window.QRCode.CorrectLevel.L
        });
    }
    
    ui.openModal("linksModal.root");
}


window.addEventListener("clients-refresh-requested", (e) => {
    if (e.detail && e.detail.inboundId !== undefined) {
        openClientsModal(e.detail.inboundId);
    }
});
