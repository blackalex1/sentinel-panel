import { apiFetch } from "../../api.js";
import { showToast, showConfirmDialog } from "../../ui.js";
import { t, tHtml } from "../../i18n.js";
import { ui } from "../../../facade/index.js";

export async function loadActiveSessions() {
    const tbody = ui.el("settings.logs.activeSessionsTableBody");
    if (!tbody) return;
    
    tbody.innerHTML = `<tr><td colspan="5" style="text-align: center;"><i class="fa-solid fa-spinner fa-spin"></i> ${tHtml("sessions_loading", "Loading sessions...")}</td></tr>`;
    
    const res = await apiFetch("/api/security/sessions");
    if (res && res.success) {
        if (!res.sessions || res.sessions.length === 0) {
            tbody.innerHTML = `<tr><td colspan="5" style="text-align: center;">${tHtml("sessions_not_found", "No active sessions found")}</td></tr>`;
            return;
        }
        
        tbody.innerHTML = "";
        res.sessions.forEach(s => {
            const tr = document.createElement("tr");
            
            const created = new Date(s.created_at * 1000).toLocaleString();
            const expires = new Date(s.expires_at * 1000).toLocaleString();
            
            let deviceText = s.user_agent;
            // Simple parsing to make User Agent user-friendly
            if (s.user_agent.includes("Windows")) {
                deviceText = "Windows / ";
            } else if (s.user_agent.includes("Macintosh")) {
                deviceText = "macOS / ";
            } else if (s.user_agent.includes("Linux")) {
                deviceText = "Linux / ";
            } else if (s.user_agent.includes("iPhone")) {
                deviceText = "iPhone / ";
            } else if (s.user_agent.includes("Android")) {
                deviceText = "Android / ";
            } else {
                deviceText = "";
            }
            
            if (s.user_agent.includes("Chrome")) {
                deviceText += "Chrome";
            } else if (s.user_agent.includes("Firefox")) {
                deviceText += "Firefox";
            } else if (s.user_agent.includes("Safari")) {
                deviceText += "Safari";
            } else if (s.user_agent.includes("Edge")) {
                deviceText += "Edge";
            } else if (s.user_agent.includes("Opera")) {
                deviceText += "Opera";
            } else {
                deviceText += s.user_agent.split(" ")[0] || "Unknown Client";
            }
            
            // Highlight current device
            const currentBadge = s.is_current ? ` <span class="badge success-badge" style="font-size: 10px; background: rgba(46, 213, 115, 0.15); color: #2ed573; padding: 2px 6px; margin-left: 6px;">${tHtml("sessions_this_device", "This device")}</span>` : '';
            
            // Terminate button
            const actionHtml = s.is_current 
                ? `<span style="color: var(--text-secondary); font-size: 13px;">${tHtml("sessions_current_session", "Current session")}</span>` 
                : `<button class="btn danger-btn btn-terminate-session" data-ui-kind="action" data-ui-variant="danger" data-ui-size="sm" data-id="${s.session_id}" style="padding: 4px 8px; font-size: 12px; height: auto;"><i class="fa-solid fa-right-from-bracket"></i> ${tHtml("sessions_btn_terminate", "Terminate")}</button>`;
            
            tr.innerHTML = `
                <td style="white-space: nowrap;"><strong>${s.ip_address}</strong>${currentBadge}</td>
                <td style="max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${s.user_agent}">${deviceText}</td>
                <td style="white-space: nowrap;">${created}</td>
                <td style="white-space: nowrap;">${expires}</td>
                <td style="text-align: right; white-space: nowrap;">${actionHtml}</td>
            `;
            tbody.appendChild(tr);
        });
        
        // Add click listener for terminate buttons
        ui.all("settings.logs.terminateSessionButtons", tbody).forEach(btn => {
            btn.addEventListener("click", async (e) => {
                const sid = e.currentTarget.getAttribute("data-id");
                const confirmed = await showConfirmDialog(t("sessions_confirm_terminate", "Are you sure you want to terminate this session?"));
                if (!confirmed) return;
                
                const deleteRes = await apiFetch("/api/security/sessions/terminate", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ session_id: sid })
                });
                
                if (deleteRes && deleteRes.success) {
                    showToast(t("sessions_terminated_success", "Session terminated successfully!"));
                    loadActiveSessions();
                } else {
                    showToast(deleteRes ? deleteRes.msg : t("sessions_terminate_error", "Failed to terminate session"), "error");
                }
            });
        });
    } else {
        tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--danger-color);">${tHtml("sessions_load_error", "Failed to load active sessions")}</td></tr>`;
    }
}

export function setupSecurityListeners() {
    // Смена логина и пароля
    const btnSaveCredentials = ui.el("settings.security.saveCredentialsBtn");
    if (btnSaveCredentials) {
        btnSaveCredentials.addEventListener("click", async () => {
            const currentPassword = ui.getValue("settings.security.credCurrentPwd") || "";
            const newUsername = (ui.getValue("settings.security.credNewUser") || "").trim();
            const newPassword = ui.getValue("settings.security.credNewPwd") || "";
            const confirmPassword = ui.getValue("settings.security.credConfirmPwd") || "";

            if (!currentPassword) {
                showToast(t("settings_current_password_required", "Введите текущий пароль"), "error");
                return;
            }
            if (!newUsername) {
                showToast(t("settings_new_username_required", "Введите новый логин"), "error");
                return;
            }
            if (newPassword && newPassword !== confirmPassword) {
                showToast(t("settings_passwords_mismatch", "Новые пароли не совпадают"), "error");
                return;
            }

            btnSaveCredentials.disabled = true;
            const res = await apiFetch("/api/settings/credentials", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    current_password: currentPassword,
                    new_username: newUsername,
                    new_password: newPassword || null
                })
            });
            btnSaveCredentials.disabled = false;

            if (res && res.success) {
                showToast(res.msg || t("settings_saved_toast", "Настройки успешно сохранены!"));
                ui.setValue("settings.security.credCurrentPwd", "");
                ui.setValue("settings.security.credNewPwd", "");
                ui.setValue("settings.security.credConfirmPwd", "");

                setTimeout(async () => {
                    await apiFetch("/api/logout", { method: "POST" });
                    window.location.reload();
                }, 2000);
            } else {
                showToast(res ? res.msg : t("settings_save_error", "Не удалось сохранить настройки"), "error");
            }
        });
    }

    // 2FA Setup Panel Trigger
    const btn2faSetupTrigger = ui.el("settings.security.twoFaSetupTriggerBtn");
    if (btn2faSetupTrigger) {
        btn2faSetupTrigger.addEventListener("click", async () => {
            const setupPanel = ui.el("settings.security.twoFaSetupPanel");
            if (!setupPanel) return;

            ui.show("settings.security.twoFaSetupPanel", { display: "flex" });
            ui.hide("settings.security.twoFaDisablePanel");

            const res = await apiFetch("/api/settings/2fa/setup");
            if (res && res.success) {
                ui.setValue("settings.security.twoFaSecret", res.secret);
                const qrContainer = ui.el("settings.security.twoFaQrCode");
                if (qrContainer) {
                    qrContainer.innerHTML = "";
                    new QRCode(qrContainer, {
                        text: res.qr_uri,
                        width: 160,
                        height: 160,
                        correctLevel: QRCode.CorrectLevel.M
                    });
                }
            } else {
                showToast(res ? res.msg : t("settings_2fa_setup_error", "Не удалось настроить 2FA"), "error");
                ui.hide("settings.security.twoFaSetupPanel");
            }
        });
    }

    // 2FA Enable Confirmation
    const btn2faConfirm = ui.el("settings.security.twoFaConfirmBtn");
    if (btn2faConfirm) {
        btn2faConfirm.addEventListener("click", async () => {
            const code = (ui.getValue("settings.security.twoFaCodeInput") || "").trim();

            if (!code || code.length !== 6 || isNaN(code)) {
                showToast(t("settings_2fa_code_invalid", "Введите корректный 6-значный код"), "error");
                return;
            }

            btn2faConfirm.disabled = true;
            const res = await apiFetch("/api/settings/2fa/enable", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ code })
            });
            btn2faConfirm.disabled = false;

            if (res && res.success) {
                showToast(res.msg || t("settings_2fa_enabled", "2FA успешно включена!"));
                ui.setValue("settings.security.twoFaCodeInput", "");
                window.dispatchEvent(new CustomEvent("settings-refresh-requested"));
            } else {
                showToast(res ? res.msg : t("settings_2fa_enable_error", "Ошибка при включении 2FA"), "error");
            }
        });
    }

    // 2FA Disable Trigger
    ui.on("settings.security.twoFaDisableTriggerBtn", "click", () => {
        ui.show("settings.security.twoFaDisablePanel", { display: "flex" });
        ui.hide("settings.security.twoFaSetupPanel");
    });

    // 2FA Disable Confirmation
    const btn2faDisableConfirm = ui.el("settings.security.twoFaDisableConfirmBtn");
    if (btn2faDisableConfirm) {
        btn2faDisableConfirm.addEventListener("click", async () => {
            const code = (ui.getValue("settings.security.twoFaDisableCodeInput") || "").trim();

            if (!code || code.length !== 6 || isNaN(code)) {
                showToast(t("settings_2fa_code_invalid", "Введите корректный 6-значный код"), "error");
                return;
            }

            btn2faDisableConfirm.disabled = true;
            const res = await apiFetch("/api/settings/2fa/disable", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ code })
            });
            btn2faDisableConfirm.disabled = false;

            if (res && res.success) {
                showToast(res.msg || t("settings_2fa_disabled_toast", "2FA успешно отключена!"));
                ui.setValue("settings.security.twoFaDisableCodeInput", "");
                window.dispatchEvent(new CustomEvent("settings-refresh-requested"));
            } else {
                showToast(res ? res.msg : t("settings_2fa_disable_error", "Ошибка при отключении 2FA"), "error");
            }
        });
    }
}
