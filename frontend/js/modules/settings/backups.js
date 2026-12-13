import { apiFetch } from "../../api.js";
import { showToast, showConfirmDialog } from "../../ui.js";
import { t, tHtml } from "../../i18n.js";
import { ui } from "../../../facade/index.js";

export function setupBackupsListeners() {
    // Card 6: Backups Settings Save
    const btnSaveBackups = ui.el("settings.backups.saveBtn");
    if (btnSaveBackups) {
        btnSaveBackups.addEventListener("click", async () => {
            const enable = Boolean(ui.getValue("settings.backups.enable"));
            const telegram = Boolean(ui.getValue("settings.backups.telegram"));
            const interval = ui.getValue("settings.backups.interval");
            const rotationRaw = ui.getValue("settings.backups.rotation");
            const rotation = rotationRaw !== undefined ? parseInt(rotationRaw) : 7;
            const encrypt = Boolean(ui.getValue("settings.backups.encrypt"));

            if (isNaN(rotation) || rotation <= 0) {
                showToast(t("settings_backup_rotation_invalid", "Количество бэкапов для ротации должно быть целым положительным числом"), "error");
                return;
            }

            let verifyPassword = "";
            const encryptInput = ui.el("settings.backups.encrypt");
            const initialEncrypt = encryptInput ? encryptInput.dataset.initial === "true" : false;

            if (initialEncrypt && !encrypt && window.backupPasswordSet) {
                const promptMsg = t("settings_backup_pwd_disable_prompt", "Для отключения шифрования бэкапов введите текущий пароль:");
                const pwdInput = prompt(promptMsg);
                if (pwdInput === null) {
                    ui.setValue("settings.backups.encrypt", true);
                    ui.show("settings.backups.passwordGroup", { display: "block" });
                    return;
                }
                if (!pwdInput.trim()) {
                    showToast(t("settings_backup_pwd_disable_required", "Для отключения шифрования необходимо ввести пароль!"), "error");
                    ui.setValue("settings.backups.encrypt", true);
                    ui.show("settings.backups.passwordGroup", { display: "block" });
                    return;
                }
                verifyPassword = pwdInput.trim();
            }

            btnSaveBackups.disabled = true;
            const res = await apiFetch("/api/settings/update", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    backup_enable: enable,
                    backup_telegram: telegram,
                    backup_interval: interval,
                    backup_rotation: rotation,
                    backup_encrypt: encrypt,
                    verify_password: verifyPassword
                })
            });
            btnSaveBackups.disabled = false;

            if (res && res.success) {
                showToast(t("settings_saved_toast", "Настройки успешно сохранены!"));
                ui.setValue("settings.backups.passwordCheck", "");
                window.dispatchEvent(new CustomEvent("settings-refresh-requested"));
            } else {
                showToast(res ? res.msg : t("settings_save_error", "Не удалось сохранить настройки"), "error");
                if (initialEncrypt && !encrypt) {
                    ui.setValue("settings.backups.encrypt", true);
                    ui.show("settings.backups.passwordGroup", { display: "block" });
                }
            }
        });
    }

    // Card 6: Backups Download
    ui.on("settings.backups.downloadBtn", "click", () => {
        window.location.href = "/api/system/backup/download";
    });

    // Card 6: Clear all backups
    const btnClearBackups = ui.el("settings.backups.clearBtn");
    if (btnClearBackups) {
        btnClearBackups.addEventListener("click", async () => {
            const confirmed = await showConfirmDialog(t("confirm_clear_backups", "Вы уверены, что хотите безвозвратно удалить все локальные резервные копии с сервера?"));
            if (!confirmed) {
                return;
            }

            btnClearBackups.disabled = true;
            try {
                const res = await apiFetch("/api/system/backup/clear", { method: "POST" });
                if (res && res.success) {
                    showToast(res.msg || t("toast_backup_cleared", "Локальные бэкапы успешно удалены!"));
                } else {
                    showToast(res ? res.msg : t("toast_backup_clear_fail", "Не удалось удалить локальные бэкапы"), "error");
                }
            } catch (err) {
                showToast(t("toast_backup_clear_error", "Ошибка при удалении бэкапов: ") + err, "error");
            } finally {
                btnClearBackups.disabled = false;
            }
        });
    }

    // Card 6: Backups Upload Triggers
    const btnTriggerUpload = ui.el("settings.backups.triggerUploadBtn");
    const fileInput = ui.el("settings.backups.fileInput");
    if (btnTriggerUpload && fileInput) {
        btnTriggerUpload.addEventListener("click", () => {
            fileInput.click();
        });

        fileInput.addEventListener("change", async (e) => {
            const file = e.target.files[0];
            if (!file) return;

            const confirmed = await showConfirmDialog(t("settings_backup_confirm_restore", "Вы уверены, что хотите восстановить базу данных? Это сотрет все текущие подключения и пользователей и перезапишет их данными из файла бэкапа!"));
            if (!confirmed) {
                fileInput.value = "";
                return;
            }

            const formData = new FormData();
            formData.append("file", file);

            btnTriggerUpload.disabled = true;
            const originalText = btnTriggerUpload.innerHTML;
            btnTriggerUpload.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> ${tHtml("settings_backup_restoring", "Восстановление...")}`;

            try {
                let res = await apiFetch("/api/system/backup/upload", {
                    method: "POST",
                    body: formData
                });

                while (res && !res.success && (res.code === "password_required" || res.code === "invalid_password")) {
                    const promptMsg = res.code === "password_required"
                        ? t("settings_backup_pwd_prompt", "Файл бэкапа зашифрован. Введите пароль для расшифровки:")
                        : t("settings_backup_pwd_invalid_prompt", "Неверный пароль. Пожалуйста, введите корректный пароль для расшифровки:");

                    const password = prompt(promptMsg);
                    if (password === null) {
                        break;
                    }

                    formData.set("password", password);
                    res = await apiFetch("/api/system/backup/upload", {
                        method: "POST",
                        body: formData
                    });
                }

                if (res && res.success) {
                    showToast(res.msg || t("toast_backup_restore_success", "База данных успешно восстановлена!"));
                    setTimeout(() => {
                        window.location.reload();
                    }, 2000);
                } else {
                    showToast(res ? res.msg : t("toast_backup_restore_fail", "Не удалось восстановить бэкап"), "error");
                }
            } catch (err) {
                showToast(t("toast_backup_upload_error", "Ошибка при загрузке бэкапа: ") + err, "error");
            } finally {
                btnTriggerUpload.disabled = false;
                btnTriggerUpload.innerHTML = originalText;
                fileInput.value = "";
            }
        });
    }

    // Helper for random password generation
    function generateRandomPassword(length = 16) {
        const chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*()_+";
        let pwd = "";
        for (let i = 0; i < length; i++) {
            pwd += chars.charAt(Math.floor(Math.random() * chars.length));
        }
        return pwd;
    }

    // Backup Enable input toggle rotation visibility
    ui.on("settings.backups.enable", "change", (e) => {
        ui.setVisible("settings.backups.rotationGroup", e.target.checked);
    });

    // Backup Encryption inputs visibility toggle
    const backupEncryptInput = ui.el("settings.backups.encrypt");
    if (backupEncryptInput) {
        backupEncryptInput.addEventListener("change", (e) => {
            const checked = e.target.checked;
            const initialEncrypt = backupEncryptInput.dataset.initial === "true";

            if (checked) {
                if (!initialEncrypt || !window.backupPasswordSet) {
                    const modal = ui.el("settings.backups.passwordModal");
                    if (modal) {
                        ui.setValue("settings.backups.setupPasswordInput", "");
                        ui.setValue("settings.backups.setupConfirmInput", "");
                        ui.openModal("settings.backups.passwordModal");
                    }
                    e.target.checked = false;
                    ui.hide("settings.backups.passwordGroup");
                } else {
                    ui.show("settings.backups.passwordGroup", { display: "block" });
                }
            } else {
                ui.hide("settings.backups.passwordGroup");
            }
        });
    }

    // Modal buttons for Backup Password Setup
    const modalSetup = ui.el("settings.backups.passwordModal");
    if (modalSetup) {
        const btnGen = ui.el("settings.backups.setupGenPasswordBtn");
        const btnSave = ui.el("settings.backups.passwordModalSaveBtn");
        const btnCancel = ui.el("settings.backups.passwordModalCancelBtn");
        const btnClose = ui.el("settings.backups.passwordModalCloseBtn");
        const inputPwd = ui.el("settings.backups.setupPasswordInput");
        const inputConfirm = ui.el("settings.backups.setupConfirmInput");

        if (btnGen && inputPwd) {
            btnGen.addEventListener("click", () => {
                const generated = generateRandomPassword(16);
                inputPwd.value = generated;
                if (inputConfirm) inputConfirm.value = generated;
            });
        }

        const closeModal = () => {
            ui.closeModal("settings.backups.passwordModal");
            const checkbox = ui.el("settings.backups.encrypt");
            const initialEncrypt = checkbox ? checkbox.dataset.initial === "true" : false;
            if (!initialEncrypt) {
                ui.setValue("settings.backups.encrypt", false);
                ui.hide("settings.backups.passwordGroup");
            }
        };

        if (btnCancel) btnCancel.addEventListener("click", closeModal);
        if (btnClose) btnClose.addEventListener("click", closeModal);

        if (btnSave && inputPwd && inputConfirm) {
            btnSave.addEventListener("click", async () => {
                const password = inputPwd.value.trim();
                const confirmPwd = inputConfirm.value.trim();

                if (!password || !confirmPwd) {
                    showToast(t("settings_backup_fields_required", "Заполните все поля для смены пароля!"), "error");
                    return;
                }
                if (password !== confirmPwd) {
                    showToast(t("settings_backup_passwords_mismatch", "Новые пароли не совпадают!"), "error");
                    return;
                }

                btnSave.disabled = true;
                try {
                    const res = await apiFetch("/api/settings/backup/password", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            current_password: "",
                            new_password: password
                        })
                    });

                    if (res && res.success) {
                        showToast(res.msg || t("settings_backup_pwd_changed", "Пароль шифрования бэкапов успешно изменен!"));
                        window.backupPasswordSet = true;
                        ui.closeModal("settings.backups.passwordModal");

                        const checkbox = ui.el("settings.backups.encrypt");
                        if (checkbox) {
                            checkbox.checked = true;
                            ui.show("settings.backups.passwordGroup", { display: "block" });

                            const btnSaveBackupsClick = ui.el("settings.backups.saveBtn");
                            if (btnSaveBackupsClick) btnSaveBackupsClick.click();
                        }
                    } else {
                        showToast(res ? res.msg : t("toast_backup_pwd_save_fail", "Не удалось сохранить пароль"), "error");
                    }
                } catch (err) {
                    showToast(t("toast_backup_pwd_save_error", "Ошибка при сохранении пароля: ") + err, "error");
                } finally {
                    btnSave.disabled = false;
                }
            });
        }
    }

    // Change Backup Password
    const btnChangeBackupPassword = ui.el("settings.backups.changePasswordBtn");
    if (btnChangeBackupPassword) {
        btnChangeBackupPassword.addEventListener("click", async () => {
            const currentPassword = ui.getValue("settings.backups.currentPassword") || "";
            const newPassword = ui.getValue("settings.backups.newPassword") || "";
            const confirmPassword = ui.getValue("settings.backups.confirmPassword") || "";

            if (!currentPassword) {
                showToast(t("settings_backup_current_password_required", "Для смены пароля введите текущий пароль!"), "error");
                return;
            }
            if (!newPassword || !confirmPassword) {
                showToast(t("settings_backup_fields_required", "Заполните все поля для смены пароля!"), "error");
                return;
            }
            if (newPassword !== confirmPassword) {
                showToast(t("settings_backup_passwords_mismatch", "Новые пароли не совпадают!"), "error");
                return;
            }

            btnChangeBackupPassword.disabled = true;
            try {
                const res = await apiFetch("/api/settings/backup/password", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        current_password: currentPassword,
                        new_password: newPassword
                    })
                });

                if (res && res.success) {
                    showToast(res.msg || t("settings_backup_pwd_changed", "Пароль шифрования бэкапов успешно изменен!"));
                    ui.setValue("settings.backups.currentPassword", "");
                    ui.setValue("settings.backups.newPassword", "");
                    ui.setValue("settings.backups.confirmPassword", "");
                } else {
                    showToast(res ? res.msg : t("toast_backup_pwd_change_fail", "Не удалось изменить пароль"), "error");
                }
            } catch (err) {
                showToast(t("toast_backup_pwd_change_error", "Ошибка при смене пароля: ") + err, "error");
            } finally {
                btnChangeBackupPassword.disabled = false;
            }
        });
    }

    // Auto-generator button in Change Password section
    const btnChangeGen = ui.el("settings.backups.genNewPasswordBtn");
    const newPwdInput = ui.el("settings.backups.newPassword");
    const confirmPwdInput = ui.el("settings.backups.confirmPassword");
    if (btnChangeGen && newPwdInput) {
        btnChangeGen.addEventListener("click", () => {
            const generated = generateRandomPassword(16);
            newPwdInput.value = generated;
            if (confirmPwdInput) confirmPwdInput.value = generated;
        });
    }
}
