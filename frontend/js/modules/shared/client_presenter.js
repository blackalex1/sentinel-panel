/**
 * Unified Client Presentation Helpers
 *
 * Shared formatters for client status badges, traffic/IP limits, expiry labels,
 * online matching, and safe element ID derivation across Dashboard & Clients modals.
 */

import { escapeHtml } from "../../ui.js";
import { t, tHtml } from "../../i18n.js";

export function sanitizeEmailId(email) {
    return String(email || "").replace(/[^a-zA-Z0-9_-]/g, "_");
}

export function isClientOnline(client, onlines = []) {
    const list = Array.isArray(onlines) ? onlines : [];
    const onlinesLower = list.map((o) => String(o).toLowerCase());
    const email = String(client?.email || "");
    const rawId = client?.id ? String(client.id) : (client?.rawClient?.id ? String(client.rawClient.id) : "");

    return (
        list.includes(email) ||
        (rawId && list.includes(rawId)) ||
        onlinesLower.includes(email.toLowerCase()) ||
        (rawId && onlinesLower.includes(rawId.toLowerCase()))
    );
}

export function formatClientStatusHtml(enable, isOnline, blockReason = "") {
    if (!enable) {
        const safeReasonStr = escapeHtml(blockReason || t("client_status_blocked", "Заблокирован"));
        return `<span class="badge inactive" data-ui-state="disabled" title="${tHtml("client_block_reason_title", "Причина")}: ${safeReasonStr}" style="cursor: help;"><i class="fa-solid fa-ban" style="margin-right: 5px; font-size: 11px;"></i>${tHtml("client_status_blocked", "Бан")}</span>`;
    }
    if (isOnline) {
        return `<span class="badge" data-ui-state="online" style="background: rgba(16, 185, 129, 0.15); color: #10b981; border: 1px solid rgba(16, 185, 129, 0.3); box-shadow: 0 0 10px rgba(16, 185, 129, 0.2);"><span style="display: inline-block; width: 7px; height: 7px; background: #10b981; border-radius: 50%; margin-right: 6px; vertical-align: middle; box-shadow: 0 0 6px #10b981;"></span>${tHtml("client_status_online", "Онлайн")}</span>`;
    }
    return `<span class="badge" data-ui-state="offline" style="background: rgba(255, 255, 255, 0.04); color: var(--text-secondary); border: 1px solid rgba(255, 255, 255, 0.08);"><span style="display: inline-block; width: 6px; height: 6px; background: var(--text-muted); border-radius: 50%; margin-right: 6px; vertical-align: middle; opacity: 0.5;"></span>${tHtml("client_status_offline", "Офлайн")}</span>`;
}

export function formatClientLimitsHtml(totalGB, limitIp) {
    const trafficLimit = totalGB > 0 ? `${totalGB} GB` : t("client_status_unlimited", "Безлимит");
    const ipLimitVal = limitIp > 0
        ? String(limitIp)
        : `<i class="fa-solid fa-infinity" style="color: var(--accent-cyan, #38bdf8); font-size: 11px;" aria-label="unlimited"></i>`;
    return `
        <div class="client-limits-stack" style="display: flex; flex-direction: column; font-size: 12.5px; gap: 3px;">
            <span style="display: inline-flex; align-items: center; gap: 6px;">
                <i class="fa-solid fa-database" style="color: var(--accent-indigo-muted, #8a92e6); width: 13px; text-align: center; font-size: 11.5px;"></i>
                <span>${trafficLimit}</span>
            </span>
            <span style="display: inline-flex; align-items: center; gap: 6px; color: var(--text-secondary);">
                <i class="fa-solid fa-desktop" style="color: var(--text-subtle, #6b7080); width: 13px; text-align: center; font-size: 11.5px;"></i>
                <span>IP: ${ipLimitVal}</span>
            </span>
        </div>
    `;
}

export function formatClientExpiry(expiryTime) {
    return expiryTime > 0
        ? new Date(expiryTime * 1000).toLocaleDateString()
        : t("client_status_never_expires", "Бессрочно");
}
