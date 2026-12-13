import { apiFetch } from "../../api.js";
import { showToast, formatBytes, showConfirmDialog, escapeHtml } from "../../ui.js";
import { t, tHtml } from "../../i18n.js";
import { ui } from "../../../facade/index.js";

let currentInbounds = [];
const boundListContainers = new WeakSet();

function ensureInboundsDelegation() {
    const container = ui.el("inbounds.list");
    if (!container || boundListContainers.has(container)) return;
    boundListContainers.add(container);

    ui.delegate("inbounds.list", '[data-action="toggle-inbound"]', "change", (_e, target) => {
        const id = Number(target.getAttribute("data-id"));
        if (!Number.isNaN(id)) toggleInbound(id, target.checked);
    });
    ui.delegate("inbounds.list", '[data-action="open-clients"]', "click", (_e, target) => {
        const id = Number(target.getAttribute("data-id"));
        if (!Number.isNaN(id) && window.openClientsModal) window.openClientsModal(id);
    });
    ui.delegate("inbounds.list", '[data-action="edit-inbound"]', "click", (_e, target) => {
        const id = Number(target.getAttribute("data-id"));
        if (!Number.isNaN(id) && window.openEditInboundModal) window.openEditInboundModal(id);
    });
    ui.delegate("inbounds.list", '[data-action="delete-inbound"]', "click", (_e, target) => {
        const id = Number(target.getAttribute("data-id"));
        if (!Number.isNaN(id)) deleteInbound(id);
    });
}

export function renderInboundsList() {
    const container = ui.el("inbounds.list");
    if (!container) return;
    ensureInboundsDelegation();

    const sortVal = String(ui.getValue("inbounds.sortSelect") || "id_asc");

    const sorted = [...currentInbounds].sort((a, b) => {
        switch (sortVal) {
            case "remark_asc":
                return (a.remark || "").localeCompare(b.remark || "");
            case "remark_desc":
                return (b.remark || "").localeCompare(a.remark || "");
            case "port_asc":
                return (a.port || 0) - (b.port || 0);
            case "port_desc":
                return (b.port || 0) - (a.port || 0);
            case "traffic_desc":
                return ((b.up || 0) + (b.down || 0)) - ((a.up || 0) + (a.down || 0));
            case "protocol_asc":
                return (a.protocol || "").localeCompare(b.protocol || "");
            case "id_asc":
            default:
                return (a.id || 0) - (b.id || 0);
        }
    });

    const term = String(ui.getValue("inbounds.searchInput") || "").toLowerCase().trim();

    ui.renderList("inbounds.list", sorted, (ib, _idx, tplRoot) => {
        const settings = JSON.parse(ib.settings || "{}");
        const clientsCount = settings.clients ? settings.clients.length : 0;
        const text = `${ib.remark} ${ib.protocol} ${ib.port} ${ib.core}`.toLowerCase();
        const isMatch = !term || text.includes(term);

        const protoLower = (ib.protocol || "").toLowerCase();
        let protoStyle = "background: rgba(56, 189, 248, 0.15); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.3);";
        if (protoLower === "vless") {
            protoStyle = "background: rgba(6, 182, 212, 0.15); color: #06b6d4; border: 1px solid rgba(6, 182, 212, 0.3);";
        } else if (protoLower === "vmess") {
            protoStyle = "background: rgba(124, 58, 237, 0.15); color: #a78bfa; border: 1px solid rgba(124, 58, 237, 0.3);";
        } else if (protoLower === "trojan") {
            protoStyle = "background: rgba(244, 63, 94, 0.15); color: #fb7185; border: 1px solid rgba(244, 63, 94, 0.3);";
        } else if (protoLower === "shadowsocks" || protoLower === "ss") {
            protoStyle = "background: rgba(245, 158, 11, 0.15); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.3);";
        } else if (protoLower.includes("hysteria")) {
            protoStyle = "background: rgba(16, 185, 129, 0.15); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.3);";
        }

    const SINGBOX_DEFAULT_PROTOCOLS = new Set([
    "tuic",
    "shadowtls",
    "anytls",
    "mixed",
    "naive",
    "direct",
    "redirect",
    "tproxy",
    "hysteria1",
]);

function resolveInboundCore(ib) {
    if (ib && ib.core) return ib.core;
    const p = String((ib && ib.protocol) || "").toLowerCase();
    if (p === "hysteria2") return "hysteria";
    if (SINGBOX_DEFAULT_PROTOCOLS.has(p)) return "singbox";
    return "xray";
}

    const coreName = resolveInboundCore({ core: ib.core, protocol: protoLower });

        if (tplRoot) {
            ui.fillTemplate(tplRoot, {
                text: {
                    remark: ib.remark,
                    protocol: ib.protocol,
                    core: coreName,
                    port: ib.port,
                    clientsCount: `${clientsCount} ${t("inbound_clients_count_label", "клиентов")}`,
                    up: formatBytes(ib.up),
                    down: formatBytes(ib.down),
                },
                values: {
                    "toggle-inbound": Boolean(ib.enable),
                },
                attrs: {
                    "toggle-inbound": { "data-id": ib.id },
                    "open-clients": { "data-id": ib.id },
                    "edit-inbound": { "data-id": ib.id },
                    "delete-inbound": { "data-id": ib.id },
                },
                states: {
                    protocol: protoLower,
                    status: ib.enable ? "enabled" : "disabled",
                },
            });
            const rootNode = tplRoot.firstElementChild || tplRoot;
            if (rootNode && rootNode.style && !isMatch) {
                rootNode.style.display = "none";
                if (typeof rootNode.setAttribute === "function") rootNode.setAttribute("data-visible", "false");
            }
            return tplRoot;
        }

        const card = document.createElement("div");
        card.className = "glass-card inbound-card";
        card.setAttribute("data-inbound-id", String(ib.id));
        if (!isMatch) {
            card.style.display = "none";
            card.setAttribute("data-visible", "false");
        }

        const safeRemark = escapeHtml(ib.remark);
        const safeProto = escapeHtml(ib.protocol);
        const safeCore = escapeHtml(coreName);
        const safePort = escapeHtml(ib.port);

        card.innerHTML = `
            <div class="inbound-header" style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 16px;">
                <div class="inbound-title-wrap">
                    <h4 style="margin: 0 0 8px 0; font-size: 17px; font-weight: 700; color: var(--text-primary); line-height: 1.3;">${safeRemark}</h4>
                    <div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap;">
                        <span class="inbound-proto-badge" data-proto="${escapeHtml(protoLower)}" style="${protoStyle} font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 6px; text-transform: uppercase;">${safeProto}</span>
                        <span class="inbound-proto-badge" style="background: rgba(255, 255, 255, 0.05); color: var(--text-secondary); border: 1px solid rgba(255, 255, 255, 0.1); font-size: 10px; font-weight: 600; padding: 2px 7px; border-radius: 6px;">${safeCore}</span>
                    </div>
                </div>
                <label class="switch-toggle">
                    <input type="checkbox" ${ib.enable ? 'checked' : ''} data-action="toggle-inbound" data-id="${ib.id}">
                    <span class="switch-slider"></span>
                </label>
            </div>
            
            <div class="inbound-details" style="display: flex; flex-direction: column; gap: 10px; margin-bottom: 20px; font-size: 13px; background: rgba(255, 255, 255, 0.015); padding: 12px; border-radius: 10px; border: 1px solid rgba(255, 255, 255, 0.03);">
                <div class="inbound-detail-row" style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="color: var(--text-secondary); font-size: 12px; display: flex; align-items: center; gap: 6px;"><i class="fa-solid fa-plug" style="color: var(--accent-cyan); font-size: 11px;"></i> ${tHtml("inbound_port", "Порт")}:</span>
                    <span class="val" style="font-family: monospace; font-size: 13px; font-weight: 700; color: var(--accent-cyan); background: rgba(6, 182, 212, 0.1); padding: 2px 8px; border-radius: 6px; border: 1px solid rgba(6, 182, 212, 0.2);">${safePort}</span>
                </div>
                <div class="inbound-detail-row" style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="color: var(--text-secondary); font-size: 12px; display: flex; align-items: center; gap: 6px;"><i class="fa-solid fa-users" style="color: var(--accent-purple); font-size: 11px;"></i> ${tHtml("inbound_users", "Пользователи")}:</span>
                    <span class="val" style="font-weight: 700; color: var(--text-primary); cursor: pointer;" data-action="open-clients" data-id="${ib.id}">${clientsCount} ${tHtml("inbound_clients_count_label", "клиентов")}</span>
                </div>
                <div class="inbound-detail-row" style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="color: var(--text-secondary); font-size: 12px; display: flex; align-items: center; gap: 6px;"><i class="fa-solid fa-chart-line" style="color: var(--accent-green); font-size: 11px;"></i> ${tHtml("inbound_traffic", "Расход трафика")}:</span>
                    <span class="val" style="font-size: 12px; font-weight: 600;">
                        <span style="color: var(--accent-purple);"><i class="fa-solid fa-arrow-up" style="font-size: 10px;"></i> ${formatBytes(ib.up)}</span>
                        <span style="color: var(--text-muted); margin: 0 3px;">/</span>
                        <span style="color: var(--accent-green);"><i class="fa-solid fa-arrow-down" style="font-size: 10px;"></i> ${formatBytes(ib.down)}</span>
                    </span>
                </div>
            </div>
            
            <div class="inbound-footer" style="display: flex; gap: 8px; margin-top: auto;">
                <button class="btn secondary-btn" style="flex: 1; padding: 8px 12px; font-size: 12px; border-radius: 8px; font-weight: 600; display: inline-flex; align-items: center; justify-content: center; gap: 6px;" data-action="open-clients" data-id="${ib.id}"><i class="fa-solid fa-users"></i> ${tHtml("inbound_btn_clients", "Клиенты")}</button>
                <button class="table-action-btn edit-btn" style="width: 36px; height: 36px; border-radius: 8px; font-size: 13px; display: inline-flex; align-items: center; justify-content: center;" data-action="edit-inbound" data-id="${ib.id}" title="${tHtml("inbound_btn_edit", "Редактировать")}"><i class="fa-regular fa-pen-to-square"></i></button>
                <button class="table-action-btn delete-btn" style="width: 36px; height: 36px; border-radius: 8px; font-size: 13px; display: inline-flex; align-items: center; justify-content: center;" data-action="delete-inbound" data-id="${ib.id}" title="${tHtml("inbound_btn_delete", "Удалить")}"><i class="fa-regular fa-trash-can"></i></button>
            </div>
        `;
        return card;
    }, { templateKey: "inbounds.cardTemplate" });
}

export async function loadInbounds() {
    const res = await apiFetch("/panel/api/inbounds/list");
    if (!res || !res.success) return;
    
    currentInbounds = res.obj || [];
    renderInboundsList();
}

export async function toggleInbound(id, state) {
    const listRes = await apiFetch("/panel/api/inbounds/list");
    if (!listRes || !listRes.success) return;
    const target = listRes.obj.find(x => x.id === id);
    if (!target) return;
    
    const res = await apiFetch(`/panel/api/inbounds/update/${id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            remark: target.remark,
            port: target.port,
            protocol: target.protocol,
            core: resolveInboundCore(target),
            settings: JSON.parse(target.settings),
            streamSettings: JSON.parse(target.streamSettings),
            sniffing: JSON.parse(target.sniffing),
            enable: state ? 1 : 0
        })
    });
    
    if (res && res.success) {
        showToast(state ? t("inbound_enabled", "Подключение включено") : t("inbound_disabled", "Подключение выключено"));
        loadInbounds();
    }
}

export async function deleteInbound(id) {
    const confirmed = await showConfirmDialog(t("confirm_delete_inbound", "Вы уверены, что хотите удалить это подключение? Все связанные клиенты будут также удалены."));
    if (!confirmed) return;
    
    const res = await apiFetch(`/api/inbounds/delete/${id}`, { method: "POST" });
    if (res && res.success) {
        showToast(t("inbound_deleted", "Подключение успешно удалено"));
        loadInbounds();
    }
}
