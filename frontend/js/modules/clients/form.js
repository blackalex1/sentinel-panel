import { apiFetch } from "../../api.js";
import { showToast } from "../../ui.js";
import { t } from "../../i18n.js";
import {
    activeInboundProtocol,
    editModeClientEmail,
    setEditModeEmail,
} from "./state.js";
import { ui } from "../../../facade/index.js";

export function openEditClientModal(inboundId, clientData) {
    setEditModeEmail(clientData.email);
    ui.setValue("clientModal.inboundId", inboundId);
    ui.setValue("clientModal.email", clientData.email);
    ui.setDisabled("clientModal.email", false);

    ui.setValue("clientModal.uuid", clientData.id || clientData.password || clientData.client_uuid_or_pwd || "");
    ui.setValue("clientModal.limitGb", clientData.totalGB || 0);

    let daysRemaining = 0;
    if (clientData.expiryTime > 0) {
        const nowSec = Math.floor(Date.now() / 1000);
        const diffSec = clientData.expiryTime - nowSec;
        daysRemaining = Math.max(0, Math.ceil(diffSec / 86400));
    }
    ui.setValue("clientModal.expiryDays", daysRemaining);
    ui.setValue("clientModal.limitIp", clientData.limitIp || 0);
    ui.setValue("clientModal.allowedIps", clientData.allowedIps || clientData.allowed_ips || "");
    ui.setValue("clientModal.enable", clientData.enable);

    const isVless = activeInboundProtocol === "vless";
    const isVmess = activeInboundProtocol === "vmess";
    ui.setVisible("clientModal.flowGroup", isVless, { display: "flex" });
    ui.setVisible("clientModal.vmessGroup", isVmess, { display: "block" });

    if (isVless) {
        ui.setValue("clientModal.flow", clientData.flow || "");
    }
    if (isVmess) {
        ui.setValue("clientModal.alterId", clientData.alterId || 0);
        ui.setValue("clientModal.security", clientData.security || "auto");
    }

    ui.setText("clientModal.title", t("client_edit_title", "Редактирование клиента"));
    ui.openModal("clientModal.root");
}

export async function handleClientFormSubmit(e, loadInboundsCallback) {
    e.preventDefault();
    const ibId = parseInt(ui.getValue("clientModal.inboundId"), 10);
    const email = String(ui.getValue("clientModal.email") || "");
    const uuid = String(ui.getValue("clientModal.uuid") || "");

    if (!email.trim()) {
        showToast(t("client_err_email_required", "Имя или Email обязательны"), "error");
        return;
    }
    if (!uuid.trim()) {
        showToast(t("client_err_uuid_required", "UUID или Пароль обязательны"), "error");
        return;
    }

    const limitGb = parseInt(ui.getValue("clientModal.limitGb"), 10) || 0;
    const expiryDays = parseInt(ui.getValue("clientModal.expiryDays"), 10) || 0;
    const limitIp = parseInt(ui.getValue("clientModal.limitIp"), 10) || 0;
    const allowedIps = String(ui.getValue("clientModal.allowedIps") || "").trim();
    const enable = Boolean(ui.getValue("clientModal.enable"));

    const expiryTime = expiryDays > 0 ? Math.floor(Date.now() / 1000) + (expiryDays * 86400) : 0;

    const flow = String(ui.getValue("clientModal.flow") || "");
    const alterId = parseInt(ui.getValue("clientModal.alterId"), 10) || 0;
    const security = String(ui.getValue("clientModal.security") || "auto");

    const settingsPayload = {
        clients: [{
            id: uuid,
            email: email,
            enable: enable,
            limitIp: limitIp,
            allowedIps: allowedIps,
            totalGB: limitGb,
            expiryTime: expiryTime,
            ...(activeInboundProtocol === "vless" ? { flow: flow } : {}),
            alterId: alterId,
            security: security,
        }],
    };

    let url = "/panel/api/inbounds/addClient";
    if (editModeClientEmail) {
        url = `/panel/api/inbounds/updateClient/${editModeClientEmail}`;
    }

    const res = await apiFetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({
            id: ibId,
            settings: JSON.stringify(settingsPayload),
        }),
    });

    if (res && res.success) {
        ui.closeModal("clientModal.root");
        showToast(editModeClientEmail ? t("client_updated_toast", "Клиент успешно обновлен!") : t("client_added_toast", "Клиент успешно добавлен!"));
        window.dispatchEvent(new CustomEvent("clients-refresh-requested", { detail: { inboundId: ibId } }));
        if (loadInboundsCallback) loadInboundsCallback();
    } else {
        showToast(res ? res.msg : t("client_save_error_toast", "Ошибка сохранения клиента"), "error");
    }
}
