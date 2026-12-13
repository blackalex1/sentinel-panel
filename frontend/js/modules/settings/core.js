import { apiFetch, getCsrfToken } from "../../api.js";
import { showToast } from "../../ui.js";
import { t } from "../../i18n.js";
import { loadWarpStatus, setupWarpListeners } from "../warp/index.js";
import { loadAuditLogs, setupAuditLogsListeners } from "./audit-logs.js";
import { loadOptimizationStatus, loadIpv6Status } from "./network.js";
import { loadActiveSessions } from "./security.js";
import { loadUiThemes, setupAppearanceListeners } from "./appearance.js";
import { enhanceAllSelects } from "../../components/customSelect.js";
import { ui } from "../../../facade/index.js";

export let originalSecretPath = "";
let discoveredDecoyTemplates = [];

export function setOriginalSecretPath(val) {
    originalSecretPath = val;
}

const SAFE_DECOY_TEMPLATE_RE = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
const RESERVED_DECOY_FOLDERS = new Set([
    "none",
    "drop",
    "proxy",
    "redirect",
    "static",
    "error",
    "errors",
    "error_pages",
    "err",
    "http_error",
    "http_errors",
    "status",
    "assets",
    "shared",
    "common",
]);

function isSafeDecoyTemplateName(val) {
    const trimmed = String(val || "").trim();
    if (!SAFE_DECOY_TEMPLATE_RE.test(trimmed)) return false;
    if (/^\d+$/.test(trimmed)) return false;
    return !RESERVED_DECOY_FOLDERS.has(trimmed.toLowerCase());
}

function normalizeTemplateName(val) {
    const trimmed = String(val || "").trim();
    return isSafeDecoyTemplateName(trimmed) ? trimmed : "";
}

function populateDecoyTemplatesSelect(templates, preferredValue = "") {
    const sel = ui.el("settings.network.decoyTemplateSelect");
    if (!sel) return;

    const cleanList = Array.isArray(templates)
        ? templates.map((item) => String(item || "").trim()).filter(isSafeDecoyTemplateName)
        : [];
    const normalizedPref = normalizeTemplateName(preferredValue);

    sel.replaceChildren();
    if (cleanList.length === 0) {
        const opt = document.createElement("option");
        const fallbackVal = normalizedPref || "company_landing";
        opt.value = fallbackVal;
        opt.textContent = normalizedPref || t("settings_decoy_template_empty", "В папке frontend/decoy/ не найдено папок шаблонов");
        sel.appendChild(opt);
        sel.value = fallbackVal;
    } else {
        for (const tplName of cleanList) {
            const opt = document.createElement("option");
            opt.value = tplName;
            opt.textContent = tplName;
            sel.appendChild(opt);
        }
        if (normalizedPref && cleanList.includes(normalizedPref)) {
            sel.value = normalizedPref;
        } else if (cleanList.includes("company_landing")) {
            sel.value = "company_landing";
        } else {
            sel.value = cleanList[0];
        }
    }

    enhanceAllSelects(sel.parentElement || document);
    sel.dispatchEvent(new Event("change", { bubbles: true }));
}

async function refreshDecoyTemplates(preferredValue = "") {
    try {
        const res = await apiFetch("/api/settings/decoy-templates");
        if (res && res.success && Array.isArray(res.templates)) {
            discoveredDecoyTemplates = res.templates;
            populateDecoyTemplatesSelect(discoveredDecoyTemplates, preferredValue || res.selected || "");
        }
    } catch (_e) {
        // Fallback to cached templates list already received from /api/settings
    }
}

export async function loadSettings() {
    const setRes = await fetch("/api/settings", {
        headers: { "Authorization": `Bearer ${getCsrfToken()}` }
    });
    
    if (setRes.status === 200) {
        const setObj = await setRes.json();
        ui.setValue("settings.security.apiToken", setObj.api_token);
        
        const secretPathInput = ui.el("settings.security.secretPath");
        if (secretPathInput) {
            secretPathInput.value = setObj.secret_path;
            originalSecretPath = setObj.secret_path;
        }
        
        const credNewUserInput = ui.el("settings.security.credNewUser");
        if (credNewUserInput) {
            credNewUserInput.value = setObj.admin_username || "";
        }

        const navUsername = ui.el("nav.usernameDisplay");
        if (navUsername && setObj.admin_username) {
            navUsername.innerText = setObj.admin_username;
        }
        
        const badge2fa = ui.el("settings.security.twoFaBadge");

        if (badge2fa) {
            if (setObj.totp_enabled) {
                ui.setState("settings.security.twoFaBadge", "enabled", {
                    i18nKey: "settings_2fa_enabled",
                    text: t("settings_2fa_enabled", "Включена"),
                });
                badge2fa.className = "badge success-badge";

                ui.hide("settings.security.twoFaSetupTriggerBtn");
                ui.show("settings.security.twoFaDisableTriggerBtn", { display: "block" });
            } else {
                ui.setState("settings.security.twoFaBadge", "disabled", {
                    i18nKey: "settings_2fa_disabled",
                    text: t("settings_2fa_disabled", "Выключена"),
                });
                badge2fa.className = "badge warning-badge";

                ui.show("settings.security.twoFaSetupTriggerBtn", { display: "block" });
                ui.hide("settings.security.twoFaDisableTriggerBtn");
            }
            ui.hide("settings.security.twoFaSetupPanel");
            ui.hide("settings.security.twoFaDisablePanel");
        }
        
        const sessionTimeoutInput = ui.el("settings.security.sessionTimeout");
        if (sessionTimeoutInput) {
            sessionTimeoutInput.value = setObj.session_timeout_days !== undefined ? setObj.session_timeout_days : 7;
        }
        
        const loginMaxAttemptsInput = ui.el("settings.security.loginMaxAttempts");
        if (loginMaxAttemptsInput) {
            loginMaxAttemptsInput.value = setObj.login_max_attempts !== undefined ? setObj.login_max_attempts : 5;
        }
        
        const loginAttemptsPeriodInput = ui.el("settings.security.loginAttemptsPeriod");
        if (loginAttemptsPeriodInput) {
            loginAttemptsPeriodInput.value = setObj.login_attempts_period !== undefined ? setObj.login_attempts_period : 60;
        }
        
        const loginFailDelayInput = ui.el("settings.security.loginFailDelay");
        if (loginFailDelayInput) {
            loginFailDelayInput.value = setObj.login_fail_delay !== undefined ? setObj.login_fail_delay : 1.0;
        }
        
        const decoyType = setObj.decoy_type || "static";
        const decoyTypeSelect = ui.el("settings.network.decoyType");
        if (decoyTypeSelect) {
            decoyTypeSelect.value = decoyType;
        }

        discoveredDecoyTemplates = Array.isArray(setObj.decoy_templates) ? setObj.decoy_templates : [];
        populateDecoyTemplatesSelect(discoveredDecoyTemplates, setObj.decoy_value || "");

        const decoyValueInput = ui.el("settings.network.decoyValue");
        if (decoyValueInput) {
            decoyValueInput.value = (decoyType === "proxy" || decoyType === "redirect") ? (setObj.decoy_value || "") : "";
        }
        
        // Load SSL fields
        const sslDomainInput = ui.el("settings.network.sslDomain");
        if (sslDomainInput) {
            sslDomainInput.value = setObj.ssl_domain || "";
        }
        const sslEmailInput = ui.el("settings.network.sslEmail");
        if (sslEmailInput) {
            sslEmailInput.value = setObj.ssl_email || "";
        }
        const muxEnabledInput = ui.el("settings.network.muxEnabled");
        if (muxEnabledInput) {
            muxEnabledInput.checked = setObj.mux_enabled !== undefined ? setObj.mux_enabled : false;
        }
        const muxConcurrencyInput = ui.el("settings.network.muxConcurrency");
        if (muxConcurrencyInput) {
            muxConcurrencyInput.value = setObj.mux_concurrency !== undefined ? setObj.mux_concurrency : 8;
        }
        const muxXverInput = ui.el("settings.network.muxXver");
        if (muxXverInput) {
            muxXverInput.checked = setObj.mux_xver !== undefined ? setObj.mux_xver : false;
        }
        // Load Telegram fields
        ui.setValue("settings.telegram.token", setObj.telegram_bot_token || "");
        ui.setValue("settings.telegram.adminIds", setObj.telegram_admin_ids || "");
        ui.setValue("settings.security.telegramTwoFaEnable", setObj.telegram_2fa_enabled !== undefined ? setObj.telegram_2fa_enabled : false);
        ui.setValue("settings.telegram.botEnable", setObj.telegram_bot_enabled !== undefined ? setObj.telegram_bot_enabled : true);
        ui.setValue("settings.telegram.clientEventsEnable", setObj.telegram_client_events_enabled !== undefined ? setObj.telegram_client_events_enabled : true);

        ui.setValue("settings.backups.enable", setObj.backup_enable !== undefined ? setObj.backup_enable : false);
        ui.setVisible("settings.backups.rotationGroup", Boolean(setObj.backup_enable));
        ui.setValue("settings.backups.telegram", setObj.backup_telegram !== undefined ? setObj.backup_telegram : false);
        ui.setValue("settings.backups.interval", setObj.backup_interval || "daily");
        ui.setValue("settings.backups.rotation", setObj.backup_rotation !== undefined ? setObj.backup_rotation : 7);

        const backupEncryptInput = ui.el("settings.backups.encrypt");
        if (backupEncryptInput) {
            backupEncryptInput.checked = setObj.backup_encrypt !== undefined ? setObj.backup_encrypt : false;
            backupEncryptInput.dataset.initial = backupEncryptInput.checked;
        }
        ui.setValue("settings.backups.currentPassword", "");
        ui.setValue("settings.backups.newPassword", "");
        ui.setValue("settings.backups.confirmPassword", "");
        ui.setVisible("settings.backups.passwordGroup", Boolean(setObj.backup_encrypt), { display: "block" });
        window.backupPasswordSet = setObj.backup_password_set || false;
        
        updateDecoyUI(decoyType);
        await loadUiThemes({ savedTheme: setObj.ui_theme || "default" });
        await loadWarpStatus();
        await loadAuditLogs();
        await loadOptimizationStatus();
        await loadIpv6Status();
        await loadActiveSessions();
    }
}

export function updateDecoyUI(decoyType) {
    const valGroup = ui.el("settings.network.decoyValueGroup");

    enhanceAllSelects();

    if (!valGroup) return;

    if (decoyType === "none" || decoyType === "drop") {
        ui.hide("settings.network.decoyValueGroup");
    } else {
        ui.show("settings.network.decoyValueGroup", { display: "block" });
        if (decoyType === "proxy") {
            ui.show("settings.network.decoyValue", { display: "block" });
            ui.hide("settings.network.decoyTemplateGroup");
            ui.setText("settings.network.decoyValueLabel", t("settings_decoy_proxy_label", "Адрес внешнего сайта (URL)"));
            ui.setText("settings.network.decoyValueDesc", t("settings_decoy_proxy_desc", "Укажите полный адрес сайта для проксирования, включая протокол (например: https://github.com)."));
        } else if (decoyType === "redirect") {
            ui.show("settings.network.decoyValue", { display: "block" });
            ui.hide("settings.network.decoyTemplateGroup");
            ui.setText("settings.network.decoyValueLabel", t("settings_decoy_redirect_label", "Адрес перенаправления (URL)"));
            ui.setText("settings.network.decoyValueDesc", t("settings_decoy_redirect_desc", "Укажите полный URL-адрес внешнего сайта, на который будут перенаправляться все публичные запросы (например: https://google.com)."));
        } else {
            ui.hide("settings.network.decoyValue");
            ui.show("settings.network.decoyTemplateGroup", { display: "block" });
            populateDecoyTemplatesSelect(discoveredDecoyTemplates, ui.getValue("settings.network.decoyTemplateSelect") || "");
            ui.setText("settings.network.decoyValueLabel", t("settings_decoy_template_label", "Локальный шаблон заглушки"));
            ui.setText("settings.network.decoyValueDesc", t("settings_decoy_template_desc", "Выберите папку сайта-заглушки из frontend/decoy/ (по умолчанию: company_landing)."));
        }
    }
}

export function setupGeneralListeners() {
    ui.on("settings.network.decoyType", "change", (e) => {
        const nextType = e.target.value;
        updateDecoyUI(nextType);
        if (nextType === "static") {
            refreshDecoyTemplates(ui.getValue("settings.network.decoyTemplateSelect") || "");
        }
    });

    // Card 1: Access Credentials Save
    const btnSaveAccess = ui.el("settings.security.saveAccessBtn");
    if (btnSaveAccess) {
        btnSaveAccess.addEventListener("click", async () => {
            const secretPath = (ui.getValue("settings.security.secretPath") || "").trim();
            const sessionTimeoutRaw = ui.getValue("settings.security.sessionTimeout");
            const sessionTimeout = sessionTimeoutRaw !== undefined ? parseInt(sessionTimeoutRaw) : 7;
            const loginMaxAttemptsRaw = ui.getValue("settings.security.loginMaxAttempts");
            const loginMaxAttempts = loginMaxAttemptsRaw !== undefined ? parseInt(loginMaxAttemptsRaw) : 5;
            const loginAttemptsPeriodRaw = ui.getValue("settings.security.loginAttemptsPeriod");
            const loginAttemptsPeriod = loginAttemptsPeriodRaw !== undefined ? parseInt(loginAttemptsPeriodRaw) : 60;
            const loginFailDelayRaw = ui.getValue("settings.security.loginFailDelay");
            const loginFailDelay = loginFailDelayRaw !== undefined ? parseFloat(loginFailDelayRaw) : 1.0;

            if (!secretPath) {
                showToast(t("secret_path_empty", "Секретный путь не может быть пустым"), "error");
                return;
            }
            if (isNaN(sessionTimeout) || sessionTimeout <= 0) {
                showToast(t("settings_session_timeout_invalid", "Срок действия сессии должен быть целым положительным числом"), "error");
                return;
            }
            if (isNaN(loginMaxAttempts) || loginMaxAttempts <= 0) {
                showToast(t("settings_login_max_attempts_invalid", "Максимум попыток входа должен быть целым положительным числом"), "error");
                return;
            }
            if (isNaN(loginAttemptsPeriod) || loginAttemptsPeriod <= 0) {
                showToast(t("settings_login_attempts_period_invalid", "Период блокировки должен быть целым положительным числом секунд"), "error");
                return;
            }
            if (isNaN(loginFailDelay) || loginFailDelay < 0) {
                showToast(t("settings_login_fail_delay_invalid", "Задержка после неверного ввода должна быть неотрицательным числом секунд"), "error");
                return;
            }

            btnSaveAccess.disabled = true;
            const res = await apiFetch("/api/settings/update", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    secret_path: secretPath,
                    session_timeout_days: sessionTimeout,
                    login_max_attempts: loginMaxAttempts,
                    login_attempts_period: loginAttemptsPeriod,
                    login_fail_delay: loginFailDelay
                })
            });
            btnSaveAccess.disabled = false;

            if (res && res.success) {
                if (secretPath !== originalSecretPath) {
                    showToast(t("settings_saved_redirect", "Настройки сохранены! Перенаправление через 3 секунды..."), "info");
                    setTimeout(() => {
                        window.location.href = `/${secretPath}/`;
                    }, 3000);
                } else {
                    showToast(t("settings_saved_toast", "Настройки успешно сохранены!"));
                    loadSettings();
                }
            } else {
                showToast(res ? res.msg : t("settings_save_error", "Не удалось сохранить настройки"), "error");
            }
        });
    }

    // Card 3: Decoy Site Save
    const btnSaveDecoy = ui.el("settings.network.saveDecoyBtn");
    if (btnSaveDecoy) {
        btnSaveDecoy.addEventListener("click", async () => {
            const decoyType = ui.getValue("settings.network.decoyType");
            const decoyValue = decoyType === "static"
                ? (ui.getValue("settings.network.decoyTemplateSelect") || "").trim()
                : (ui.getValue("settings.network.decoyValue") || "").trim();

            btnSaveDecoy.disabled = true;
            const res = await apiFetch("/api/settings/update", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    decoy_type: decoyType,
                    decoy_value: decoyValue
                })
            });
            btnSaveDecoy.disabled = false;

            if (res && res.success) {
                showToast(t("settings_saved_toast", "Настройки успешно сохранены!"));
                loadSettings();
            } else {
                showToast(res ? res.msg : t("settings_save_error", "Не удалось сохранить настройки"), "error");
            }
        });
    }

    // Card 3: Decoy Site Preview
    ui.on("settings.network.previewDecoyBtn", "click", () => {
        window.open(window.location.origin + "/", "_blank");
    });

    // Card 4: SSL Settings Save
    const btnSaveSsl = ui.el("settings.network.saveSslBtn");
    if (btnSaveSsl) {
        btnSaveSsl.addEventListener("click", async () => {
            const sslDomain = (ui.getValue("settings.network.sslDomain") || "").trim();
            const sslEmail = (ui.getValue("settings.network.sslEmail") || "").trim();

            btnSaveSsl.disabled = true;
            const res = await apiFetch("/api/settings/update", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    ssl_domain: sslDomain,
                    ssl_email: sslEmail
                })
            });
            btnSaveSsl.disabled = false;

            if (res && res.success) {
                showToast(t("settings_saved_toast", "Настройки успешно сохранены!"));
                loadSettings();
            } else {
                showToast(res ? res.msg : t("settings_save_error", "Не удалось сохранить настройки"), "error");
            }
        });
    }

    // Card 4.5: Mux Settings Save
    const btnSaveMux = ui.el("settings.network.saveMuxBtn");
    if (btnSaveMux) {
        btnSaveMux.addEventListener("click", async () => {
            const muxEnabled = Boolean(ui.getValue("settings.network.muxEnabled"));
            const muxConcurrencyRaw = ui.getValue("settings.network.muxConcurrency");
            const muxConcurrency = muxConcurrencyRaw !== undefined ? parseInt(muxConcurrencyRaw) : 8;
            const muxXver = Boolean(ui.getValue("settings.network.muxXver"));

            if (isNaN(muxConcurrency) || muxConcurrency <= 0) {
                showToast(t("invalid_mux_concurrency", "Неверный лимит соединений (должно быть целое положительное число)"), "error");
                return;
            }

            btnSaveMux.disabled = true;
            const res = await apiFetch("/api/settings/update", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    mux_enabled: muxEnabled,
                    mux_concurrency: muxConcurrency,
                    mux_xver: muxXver
                })
            });
            btnSaveMux.disabled = false;

            if (res && res.success) {
                showToast(t("settings_saved_toast", "Настройки успешно сохранены!"));
                loadSettings();
            } else {
                showToast(res ? res.msg : t("settings_save_error", "Не удалось сохранить настройки"), "error");
            }
        });
    }

    // Bind sub-modules listeners
    setupWarpListeners();
    setupAuditLogsListeners();
    setupAppearanceListeners();

    // Инициализация переключения суб-вкладок настроек
    const navItems = ui.all("settings.navItems");
    const sections = ui.all("settings.sectionPanels");
    navItems.forEach(item => {
        item.addEventListener("click", () => {
            const targetSection = item.getAttribute("data-settings-section");
            navItems.forEach(ni => ni.classList.remove("active"));
            sections.forEach(sec => sec.classList.remove("active"));
            item.classList.add("active");
            const targetEl = ui.el(`settings.${targetSection}.root`);
            if (targetEl) targetEl.classList.add("active");
            if (targetSection === "appearance") {
                loadUiThemes();
            }
        });
    });
}

window.addEventListener("settings-refresh-requested", () => {
    loadSettings();
});
