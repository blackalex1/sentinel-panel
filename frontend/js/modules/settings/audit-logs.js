import { apiFetch } from "../../api.js";
import { t, tHtml } from "../../i18n.js";
import { showToast, showConfirmDialog } from "../../ui.js";
import { ui } from "../../../facade/index.js";

export let auditPage = 1;
export const auditLimit = 10;
export let auditSearch = "";

export function setAuditPage(val) {
    auditPage = val;
}

export function setAuditSearch(val) {
    auditSearch = val;
}

export async function loadAuditLogs() {
    const tbody = ui.el("settings.logs.auditLogsTableBody");
    if (!tbody) return;

    const res = await apiFetch(`/api/audit-logs?page=${auditPage}&limit=${auditLimit}&search=${encodeURIComponent(auditSearch)}`);
    if (!res || !res.success) {
        tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; padding: 15px; color: var(--text-secondary);">${tHtml("audit_logs_no_records", "Записи не найдены")}</td></tr>`;
        return;
    }

    tbody.innerHTML = "";
    if (res.obj.logs.length === 0) {
        tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; padding: 15px; color: var(--text-secondary);">${tHtml("audit_logs_no_records", "Записи не найдены")}</td></tr>`;
        ui.setText("settings.logs.totalText", `${t("audit_logs_total_text", "Всего записей")}: 0`);
        return;
    }

    res.obj.logs.forEach(log => {
        const date = new Date(log.timestamp * 1000).toLocaleString();
        const tr = document.createElement("tr");
        tr.innerHTML = `
            <td style="white-space: nowrap; color: var(--text-secondary);">${date}</td>
            <td style="white-space: nowrap; font-weight: 500; color: var(--text-primary);">${log.username}</td>
            <td style="white-space: nowrap;"><span class="badge secondary-badge" style="font-size: 12px;">${tHtml("audit_action_" + log.action, log.action)}</span></td>
            <td style="white-space: nowrap; color: var(--accent-blue);">${log.target || "-"}</td>
            <td style="color: var(--text-secondary); font-size: 13px; max-width: 250px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${log.details || ''}">${log.details || "-"}</td>
        `;
        tbody.appendChild(tr);
    });

    ui.setText("settings.logs.pageNumberText", res.obj.page);
    ui.setText("settings.logs.totalText", `${t("audit_logs_total_text", "Всего записей")}: ${res.obj.total}`);
    ui.setDisabled("settings.logs.prevPageBtn", res.obj.page <= 1);
    ui.setDisabled("settings.logs.nextPageBtn", res.obj.page * res.obj.limit >= res.obj.total);
}

export function setupAuditLogsListeners() {
    ui.on("settings.logs.searchInput", "input", (e) => {
        setAuditSearch(e.target.value);
        setAuditPage(1);
        loadAuditLogs();
    });

    ui.on("settings.logs.categorySelect", "change", (e) => {
        const val = e.target.value;
        setAuditSearch(val);
        ui.setValue("settings.logs.searchInput", val);
        setAuditPage(1);
        loadAuditLogs();
    });

    ui.on("settings.logs.clearConnectionsBtn", "click", async () => {
        const confirmed = await showConfirmDialog(t("confirm_clear_connections", "Вы действительно хотите полностью очистить всю историю подключений? Это удалит все логи входов/выходов из журнала."));
        if (!confirmed) {
            return;
        }

        try {
            const res = await apiFetch("/api/security/audit-logs/clear-connections", {
                method: "POST"
            });

            if (res && res.success) {
                showToast(res.msg || t("connections_cleared_success", "История подключений успешно очищена!"), "success");
                setAuditPage(1);
                loadAuditLogs();
            } else {
                showToast(res ? res.msg : t("connections_clear_failed", "Не удалось очистить историю подключений."), "error");
            }
        } catch (err) {
            showToast(t("connections_clear_error", "Ошибка при очистке истории подключений."), "error");
        }
    });

    ui.on("settings.logs.prevPageBtn", "click", () => {
        if (auditPage > 1) {
            setAuditPage(auditPage - 1);
            loadAuditLogs();
        }
    });

    ui.on("settings.logs.nextPageBtn", "click", () => {
        setAuditPage(auditPage + 1);
        loadAuditLogs();
    });
}
