import { apiFetch } from "../../api.js";
import { escapeHtml, formatBytes } from "../../ui.js";
import { t, tHtml } from "../../i18n.js";
import { ensureClientsReady } from "../tab_loaders.js";
import { ui } from "../../../facade/index.js";
import {
    sanitizeEmailId,
    isClientOnline,
    formatClientStatusHtml,
    formatClientLimitsHtml,
    formatClientExpiry,
} from "../shared/client_presenter.js";

export let dashboardClients = [];
export let lastOnlines = [];

let dashClientsSortCol = "email";
let dashClientsSortDir = "asc";
let isDashHeaderSortInit = false;
let isDashboardSearchInitialized = false;
const boundSummaryLists = new WeakSet();

function renderDashboardInboundsSummary(inbounds, clients) {
    const listEl = ui.el("dashboard.inboundsSummary.list");
    if (!listEl) return;

    const totalInbounds = inbounds.length;
    const activeInbounds = inbounds.filter(ib => Boolean(ib.enable)).length;
    ui.setText(
        "dashboard.inboundsSummary.badge",
        t("dash_inbounds_summary_badge", { total: totalInbounds, active: activeInbounds })
    );

    const onlineClients = clients.filter(c => isClientOnline(c, lastOnlines)).length;
    const blockedClients = clients.filter(c => !c.enable || Boolean(c.blockReason)).length;
    ui.setText(
        "dashboard.inboundsSummary.clientsCount",
        t("dash_clients_summary_count", { online: onlineClients, total: clients.length, blocked: blockedClients })
    );

    ui.renderList("dashboard.inboundsSummary.list", inbounds, (ib, _idx, tplRoot) => {
        let parsed = {};
        try {
            parsed = JSON.parse(ib.settings || "{}");
        } catch (_e) {}
        const clientsCnt = Array.isArray(parsed.clients) ? parsed.clients.length : 0;
        const isOn = Boolean(ib.enable);
        const target = tplRoot || document.createElement("div");

        ui.fillTemplate(target, {
            text: {
                protocol: String(ib.protocol || "").toUpperCase(),
                remark: `${ib.remark || `#${ib.id}`} (:${ib.port || "?"})`,
                clients: t("dash_clients_short_count", { count: clientsCnt }),
                stateText: isOn ? "ON" : "OFF",
            },
            attrs: {
                "open-inbound-summary": { "data-id": ib.id },
            },
            states: {
                stateBadge: isOn ? "enabled" : "disabled",
            },
        });
        return target;
    }, {
        templateKey: "dashboard.inboundsSummary.itemTemplate",
        emptyState: () => {
            const empty = document.createElement("div");
            empty.className = "block-item";
            empty.innerHTML = `<span class="text-muted">${escapeHtml(t("no_inbounds", "Нет подключений"))}</span>`;
            return empty;
        },
    });
}

export async function loadDashboardClients() {
    try {
        const [inboundsRes, onlinesRes] = await Promise.all([
            apiFetch("/panel/api/inbounds/list"),
            apiFetch("/panel/api/clients/onlines", { method: "POST" }),
        ]);
        if (!inboundsRes || !inboundsRes.success || !onlinesRes || !onlinesRes.success) return;

        lastOnlines = onlinesRes.obj || [];
        const tempClients = [];

        inboundsRes.obj.forEach(ib => {
            let settings = {};
            try {
                settings = JSON.parse(ib.settings);
            } catch (e) {
                console.error("Error parsing settings for inbound", ib.id, e);
            }
            const clients = settings.clients || [];
            clients.forEach(c => {
                const stats = ib.clientStats.find(s => s.email === c.email) || { up: 0, down: 0, blockReason: "" };
                const allowedIps = c.allowedIps || c.allowed_ips || stats.allowedIps || stats.allowed_ips || "";
                c.allowedIps = allowedIps;
                tempClients.push({
                    email: c.email,
                    enable: c.enable,
                    limitIp: c.limitIp,
                    allowedIps: allowedIps,
                    totalGB: c.totalGB,
                    expiryTime: c.expiryTime,
                    up: stats.up,
                    down: stats.down,
                    blockReason: stats.blockReason || c.blockReason || "",
                    inboundId: ib.id,
                    inboundRemark: ib.remark,
                    inboundProtocol: ib.protocol,
                    rawClient: c
                });
            });
        });

        // Stable sort alphabetically by email
        tempClients.sort((a, b) => a.email.localeCompare(b.email));
        dashboardClients = tempClients;

        renderDashboardInboundsSummary(inboundsRes.obj || [], tempClients);
        filterAndRenderClients();
        setupDashboardClientsListeners();
    } catch (err) {
        console.error("Error loading dashboard clients:", err);
    }
}

export function filterAndRenderClients() {
    const tableBody = ui.el("dashboard.clients.tableBody");
    if (!tableBody) return;

    const searchQuery = String(ui.getValue("dashboard.clients.searchInput") || "").toLowerCase().trim();
    const showOnlyOnline = Boolean(ui.getValue("dashboard.clients.filterOnline"));
    const showOnlyBlocked = Boolean(ui.getValue("dashboard.clients.filterBlocked"));

    const checkIsOnline = (c) => isClientOnline(c, lastOnlines);

    // Filter
    const filtered = dashboardClients.filter(c => {
        const isOnline = checkIsOnline(c);
        const matchesSearch = c.email.toLowerCase().includes(searchQuery) || 
                              c.inboundRemark.toLowerCase().includes(searchQuery) ||
                              c.inboundProtocol.toLowerCase().includes(searchQuery);

        if (!matchesSearch) return false;
        if (showOnlyOnline && !isOnline) return false;
        if (showOnlyBlocked && c.enable) return false;

        return true;
    });

    // Sort
    filtered.sort((itemA, itemB) => {
        let res = 0;
        switch (dashClientsSortCol) {
            case "status": {
                const getStatusWeight = (item) => {
                    if (!item.enable) return 0;
                    return checkIsOnline(item) ? 2 : 1;
                };
                res = getStatusWeight(itemA) - getStatusWeight(itemB);
                break;
            }
            case "inbound": {
                res = (itemA.inboundRemark || "").localeCompare(itemB.inboundRemark || "");
                break;
            }
            case "used": {
                const usedA = (itemA.up || 0) + (itemA.down || 0);
                const usedB = (itemB.up || 0) + (itemB.down || 0);
                res = usedA - usedB;
                break;
            }
            case "limit": {
                res = (itemA.totalGB || 0) - (itemB.totalGB || 0);
                break;
            }
            case "expiry": {
                res = (itemA.expiryTime || 0) - (itemB.expiryTime || 0);
                break;
            }
            case "email":
            default: {
                res = (itemA.email || "").localeCompare(itemB.email || "");
                break;
            }
        }
        return dashClientsSortDir === "desc" ? -res : res;
    });

    // Update header icons
    ui.all("dashboard.clients.sortHeaders").forEach(th => {
        const col = th.getAttribute("dash-sort");
        const iconSpan = th.querySelector(".sort-icon");
        const isActive = col === dashClientsSortCol;
        if (typeof th.setAttribute === "function") {
            th.setAttribute("data-sort-active", isActive ? "true" : "false");
        }
        if (iconSpan) iconSpan.innerText = isActive ? (dashClientsSortDir === "asc" ? "▲" : "▼") : "↕";
    });

    // Render
    ui.renderList("dashboard.clients.tableBody", filtered, (c, _idx, tplRoot) => {
        const isOnline = checkIsOnline(c);

        const safeEmailHtml = escapeHtml(c.email);
        const safeRemarkHtml = escapeHtml(c.inboundRemark);
        const safeProtoHtml = escapeHtml(String(c.inboundProtocol || "").toUpperCase());

        const statusHtml = formatClientStatusHtml(c.enable, isOnline, c.blockReason);
        const limitText = formatClientLimitsHtml(c.totalGB, c.limitIp);
        const expiryDate = formatClientExpiry(c.expiryTime);
        const emailSafe = sanitizeEmailId(c.email);

        let tr = null;
        if (tplRoot) {
            ui.fillTemplate(tplRoot, {
                text: {
                    email: c.email,
                    inbound: `${String(c.inboundProtocol || "").toUpperCase()} (${c.inboundRemark})`,
                    up: formatBytes(c.up),
                    down: formatBytes(c.down),
                    expiry: expiryDate,
                },
                html: {
                    status: statusHtml,
                    limits: limitText,
                },
                states: {
                    status: !c.enable ? "disabled" : (isOnline ? "online" : "offline"),
                },
            });
            tr = tplRoot;
        } else {
            tr = document.createElement("tr");
            tr.innerHTML = `
                <td class="client-email-cell" title="${safeEmailHtml}"><strong>${safeEmailHtml}</strong></td>
                <td>${statusHtml}</td>
                <td>
                    <a href="#" class="inbound-link" data-action="open-inbound" id="db-link-inbound-${c.inboundId}-${emailSafe}" style="color: var(--primary-color, #a855f7); text-decoration: none; font-weight: 500; transition: color 0.2s;">
                        ${safeProtoHtml} (${safeRemarkHtml})
                    </a>
                </td>
                <td><span style="display: inline-flex; align-items: center; gap: 6px; white-space: nowrap;"><i class="fa-solid fa-arrow-up" style="color: var(--accent-purple, #8a92e6); font-size: 11px;"></i> ${formatBytes(c.up)} <span style="opacity: 0.4;">|</span> <i class="fa-solid fa-arrow-down" style="color: var(--accent-green, #38b266); font-size: 11px;"></i> ${formatBytes(c.down)}</span></td>
                <td>${limitText}</td>
                <td>${expiryDate}</td>
                <td>
                    <div class="actions-group">
                        <button class="table-action-btn links-btn" data-action="links" id="db-btn-links-${c.inboundId}-${emailSafe}" title="${tHtml("links_modal_title", "Ссылки подключения")}"><i class="fa-solid fa-qrcode"></i></button>
                        <button class="table-action-btn edit-btn" data-action="edit" id="db-btn-edit-${c.inboundId}-${emailSafe}" title="${tHtml("inbound_btn_edit", "Редактировать")}"><i class="fa-regular fa-pen-to-square"></i></button>
                        <button class="table-action-btn delete-btn" data-action="delete" id="db-btn-del-${c.inboundId}-${emailSafe}" title="${tHtml("inbound_btn_delete", "Удалить")}"><i class="fa-regular fa-trash-can"></i></button>
                    </div>
                </td>
            `;
        }

        // Bind row actions cleanly for both custom <template> skins and default rows
        const inboundLink = tr.querySelector('[data-action="open-inbound"], .inbound-link');
        if (inboundLink) {
            inboundLink.addEventListener("click", (e) => {
                e.preventDefault();
                if (window.openClientsModal) {
                    window.openClientsModal(c.inboundId);
                }
            });
        }

        const linksBtn = tr.querySelector('[data-action="links"], .links-btn');
        if (linksBtn) {
            linksBtn.addEventListener("click", async () => {
                const { openLinksModal } = await ensureClientsReady();
                return openLinksModal(c.inboundId, c.email);
            });
        }

        const editBtn = tr.querySelector('[data-action="edit"], .edit-btn');
        if (editBtn) {
            editBtn.addEventListener("click", async () => {
                const { openEditClientModal } = await ensureClientsReady();
                return openEditClientModal(c.inboundId, c.rawClient);
            });
        }

        const delBtn = tr.querySelector('[data-action="delete"], .delete-btn');
        if (delBtn) {
            delBtn.addEventListener("click", async () => {
                const { deleteClient } = await ensureClientsReady();
                return deleteClient(
                    c.inboundId,
                    c.rawClient.id || c.rawClient.password || c.rawClient.client_uuid_or_pwd,
                    async () => {
                        await loadDashboardClients();
                    }
                );
            });
        }

        return tr;
    }, {
        templateKey: "dashboard.clients.rowTemplate",
        emptyState: () => {
            const emptyTr = document.createElement("tr");
            emptyTr.innerHTML = `
                <td colspan="7" style="text-align: center; color: var(--text-muted); padding: 30px;">
                    ${tHtml("no_matching_clients", "Клиенты не найдены")}
                </td>
            `;
            return emptyTr;
        },
    });
}

export function setupDashboardClientsListeners() {
    if (!isDashHeaderSortInit) {
        ui.on("dashboard.clients.sortHeaders", "click", (e) => {
            const col = e.currentTarget.getAttribute("dash-sort");
            if (dashClientsSortCol === col) {
                dashClientsSortDir = dashClientsSortDir === "asc" ? "desc" : "asc";
            } else {
                dashClientsSortCol = col;
                dashClientsSortDir = "asc";
            }
            filterAndRenderClients();
        });
        isDashHeaderSortInit = true;
    }

    if (isDashboardSearchInitialized) return;

    const summaryEl = ui.el("dashboard.inboundsSummary.list");
    if (summaryEl && !boundSummaryLists.has(summaryEl)) {
        boundSummaryLists.add(summaryEl);
        ui.delegate("dashboard.inboundsSummary.list", '[data-action="open-inbound-summary"]', "click", (_e, matchedEl) => {
            const id = Number(matchedEl.getAttribute("data-id"));
            if (!Number.isNaN(id)) openClientsModal(id);
        });
    }

    ui.on("dashboard.clients.searchInput", "input", () => filterAndRenderClients());
    ui.on("dashboard.clients.filterOnline", "change", () => filterAndRenderClients());
    ui.on("dashboard.clients.filterBlocked", "change", () => filterAndRenderClients());
    ui.on("dashboard.clients.refreshBtn", "click", async (e) => {
        const refreshBtn = e.currentTarget;
        const spinIcon = refreshBtn.querySelector("i");
        if (spinIcon) spinIcon.classList.add("fa-spin");
        await loadDashboardClients();
        if (spinIcon) spinIcon.classList.remove("fa-spin");
    });

    isDashboardSearchInitialized = true;
}
