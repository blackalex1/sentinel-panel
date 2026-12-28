import { getCsrfToken, setCsrfToken, apiFetch } from "./api.js";
import * as uiHelpers from "./ui.js";
import { initI18n, t, tHtml } from "./i18n.js";
import { ui } from "../facade/index.js";

const { showToast } = uiHelpers;

const tg = window.Telegram ? window.Telegram.WebApp : null;
if (tg) {
    tg.ready();
    tg.expand();
}

// Запуск инициализации приложения сразу
(async () => {
    try {
        window.uiFacade = ui;
        uiHelpers.initPerfLiteMode();
        setupLoginListener();
        
        // Parallelize i18n initialization, theme stylesheet boot, and auth check in one wave
        const [_, _theme, isAuth] = await Promise.all([
            initI18n(),
            loadPanelStylesheets(),
            checkSessionAuth()
        ]);
        
        if (isAuth) {
            await startPanel();
        } else {
            ui.closeModal("loading.overlay");
            ui.openModal("login.overlay");
        }
    } catch (e) {
        console.error("Critical app initialization error:", e);
        if (window.onerror) {
            window.onerror(e.message || String(e), "app.js", 0, 0, e);
        }
    }
})();

async function checkSessionAuth() {
    // 1. Telegram WebApp Authorization
    if (tg && tg.initData) {
        ui.setText("loading.title", t("loading_auth_telegram", "Авторизация в Telegram..."));
        const res = await apiFetch("/api/auth/telegram", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ initData: tg.initData })
        });
        
        if (res && res.success) {
            setCsrfToken(res.token);
            showToast(t("tg_auth_success", "Авторизация Telegram успешна!"));
            return true;
        }
        return false;
    }
    
    // 2. Regular Browser Cookie Session Authorization
    const csrfRes = await apiFetch("/csrf-token");
    if (csrfRes && csrfRes.success) {
        setCsrfToken(csrfRes.obj);
        return true;
    }
    return false;
}

const loadedComponents = new Set();
import { translatePage } from "./i18n.js";
import { enhanceAllSelects } from "./components/customSelect.js";

const COMPONENT_MANIFEST = [
    // Base tabs and main modals
    { id: "tab-dashboard", path: "components/dashboard.html", targetKey: "app.contentArea" },
    { id: "tab-inbounds", path: "components/inbounds.html", targetKey: "app.contentArea" },
    { id: "tab-xray", path: "components/xray.html", targetKey: "app.contentArea" },
    { id: "tab-hysteria", path: "components/hysteria.html", targetKey: "app.contentArea" },
    { id: "tab-singbox", path: "components/singbox.html", targetKey: "app.contentArea" },
    { id: "tab-routing", path: "components/routing.html", targetKey: "app.contentArea" },
    { id: "tab-settings", path: "components/settings.html", targetKey: "app.contentArea" },
    { id: "inbound-modal", path: "components/inbound-modal.html", targetKey: "app.modalHost" },
    { id: "clients-modal", path: "components/clients-modal.html", targetKey: "app.modalHost" },
    { id: "client-modal", path: "components/client-modal.html", targetKey: "app.modalHost" },
    { id: "links-modal", path: "components/links-modal.html", targetKey: "app.modalHost" },
    { id: "json-modal", path: "components/json-modal.html", targetKey: "app.modalHost" },
    { id: "global-traffic-modal", path: "components/global-traffic-modal.html", targetKey: "app.modalHost" },

    // Settings sections
    { id: "sec-security", path: "components/settings/security.html", targetKey: "settings.sectionsContent" },
    { id: "sec-network", path: "components/settings/network.html", targetKey: "settings.sectionsContent" },
    { id: "sec-telegram", path: "components/settings/telegram.html", targetKey: "settings.sectionsContent" },
    { id: "sec-system", path: "components/settings/system.html", targetKey: "settings.sectionsContent" },
    { id: "sec-appearance", path: "components/settings/appearance.html", targetKey: "settings.sectionsContent" },
    { id: "sec-backups", path: "components/settings/backups.html", targetKey: "settings.sectionsContent" },
    { id: "sec-logs", path: "components/settings/logs.html", targetKey: "settings.sectionsContent" },
    { id: "sec-update", path: "components/settings/update.html", targetKey: "settings.sectionsContent" },

    // Routing components
    { id: "routing-quick-security", path: "components/routing/quick-security-rules.html", targetKey: "routingTab.quickSecurityContainer" },
    { id: "routing-rules-table", path: "components/routing/routing-rules-table.html", targetKey: "routingTab.rulesTableContainer" },
    { id: "routing-outbounds-table", path: "components/routing/outbounds-table.html", targetKey: "routingTab.outboundsTableContainer" },
    { id: "routing-preset-import-modal-wrapper", path: "components/routing/preset-import-modal.html", targetKey: "app.modalHost" },
    { id: "routing-outbound-modal-wrapper", path: "components/routing/outbound-modal.html", targetKey: "app.modalHost" },
    { id: "routing-rule-modal-wrapper", path: "components/routing/routing-rule-modal.html", targetKey: "app.modalHost" }
];

let activeThemeMeta = {
    id: "default",
    stylesheets: [],
    replaceDefaultStyles: false,
};

function getRequestedThemeParam() {
    try {
        if (!window.location || typeof window.location.search !== "string") return null;
        const params = new URLSearchParams(window.location.search);
        const qTheme = params.get("theme");
        if (qTheme) {
            if (qTheme === "default") {
                document.cookie = "sentinel_ui_theme=; path=/; max-age=0; SameSite=Lax";
            } else if (/^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/.test(qTheme)) {
                document.cookie = `sentinel_ui_theme=${encodeURIComponent(qTheme)}; path=/; max-age=86400; SameSite=Lax`;
            }
            return qTheme;
        }
    } catch (_e) {}
    return null;
}

async function loadAuthorizedComponents() {
    ui.openModal("loading.overlay");
    ui.setText("loading.title", t("loading_components", "Загрузка компонентов..."));

    const themeId = (activeThemeMeta && activeThemeMeta.id) ? activeThemeMeta.id : "default";
    const BUNDLE_STORAGE_KEY = `sentinel_comp_bundle_v75_${themeId}`;
    let bundle = null;

    // Use sessionStorage cache only for built-in default theme so custom skin HTML edits show immediately on reload
    if (themeId === "default") {
        try {
            for (let i = sessionStorage.length - 1; i >= 0; i--) {
                const k = sessionStorage.key(i);
                if (k && k.startsWith("sentinel_comp_bundle") && k !== BUNDLE_STORAGE_KEY) {
                    sessionStorage.removeItem(k);
                }
            }
            const cached = sessionStorage.getItem(BUNDLE_STORAGE_KEY);
            if (cached) {
                bundle = JSON.parse(cached);
            }
        } catch (e) {}
    }

    if (!bundle) {
        try {
            const res = await apiFetch(`/api/components/bundle?theme=${encodeURIComponent(themeId)}&t=${Date.now()}`);
            if (res && res.success && res.components) {
                bundle = res.components;
                if (themeId === "default") {
                    try {
                        sessionStorage.setItem(BUNDLE_STORAGE_KEY, JSON.stringify(bundle));
                    } catch (e) {}
                }
            }
        } catch (e) {
            console.warn("Bundle fetch failed:", e);
        }
    }

    if (bundle) {
        for (const item of COMPONENT_MANIFEST) {
            if (loadedComponents.has(item.id)) continue;
            const html = bundle[item.path];
            if (html) {
                const target = ui.el(item.targetKey);
                if (target) {
                    // nosemgrep: react-unsanitized-method
                    target.insertAdjacentHTML("beforeend", html);
                    loadedComponents.add(item.id);
                }
            }
        }
    }

    try {
        translatePage();
    } catch (e) {}
}

async function loadPanelStylesheets() {
    if (typeof fetch !== "function" || typeof document === "undefined") {
        return activeThemeMeta;
    }

    try {
        const requested = getRequestedThemeParam();
        const url = requested ? `/api/themes?theme=${encodeURIComponent(requested)}` : "/api/themes";
        const res = await apiFetch(url);
        if (res && res.success && res.theme) {
            activeThemeMeta = res.theme;
        }
    } catch (_e) {
        return activeThemeMeta;
    }

    window.sentinelActiveTheme = activeThemeMeta;
    if (document.documentElement && typeof document.documentElement.setAttribute === "function") {
        document.documentElement.setAttribute("data-theme", activeThemeMeta.id || "default");
    }

    const head = document.head || (typeof document.querySelector === "function" ? document.querySelector("head") : null);
    if (!head || typeof document.createElement !== "function") {
        return activeThemeMeta;
    }

    const loadedBaseStyles = new Set();
    if (typeof document.querySelectorAll === "function") {
        document.querySelectorAll('link[data-theme-stylesheet="true"]').forEach(el => el.remove());

        const shouldDisableBase = Boolean(activeThemeMeta.replaceDefaultStyles);
        document.querySelectorAll('link[rel="stylesheet"]').forEach(linkEl => {
            const href = linkEl.getAttribute("href") || "";
            const isBaseStyle = linkEl.hasAttribute("data-base-theme-stylesheet")
                || href.startsWith("css/")
                || href.startsWith("themes/default/css/");
            if (isBaseStyle) {
                linkEl.disabled = shouldDisableBase;
                if (!shouldDisableBase) {
                    loadedBaseStyles.add(href.split("?")[0]);
                }
            } else if (!linkEl.disabled && href) {
                loadedBaseStyles.add(href.split("?")[0]);
            }
        });
    }

    const stylesheets = (Array.isArray(activeThemeMeta.stylesheets) ? activeThemeMeta.stylesheets : [])
        .filter((href) => !loadedBaseStyles.has(String(href).split("?")[0]));
    if (stylesheets.length === 0) {
        return activeThemeMeta;
    }

    await Promise.all(
        stylesheets.map((href) => new Promise((resolve) => {
            const link = document.createElement("link");
            link.rel = "stylesheet";
            link.href = `${href}?v=${Date.now()}`;
            link.setAttribute("data-theme-stylesheet", "true");
            const done = () => resolve();
            link.addEventListener("load", done, { once: true });
            link.addEventListener("error", done, { once: true });
            setTimeout(done, 1500);
            head.appendChild(link);
        }))
    );

    return activeThemeMeta;
}

async function startPanel() {
    try {
        // Load HTML templates and dashboard JS modules in parallel
        const [_, { initPanel }] = await Promise.all([
            loadAuthorizedComponents(),
            import("./panel-main.js")
        ]);
        enhanceAllSelects();
        uiHelpers.bindGlobalModalBackdropClose?.();
        uiHelpers.bindModalBackdropClose?.("outboundModal.root");
        uiHelpers.bindModalBackdropClose?.("routingRuleModal.root");

        // Populate dashboard briefly (max 250ms wait) before dismissing the loading curtain
        await Promise.race([
            initPanel(),
            new Promise(resolve => setTimeout(resolve, 250))
        ]);
    } catch (err) {
        console.error("Error starting panel:", err);
    } finally {
        ui.closeModal("loading.overlay");
        ui.closeModal("login.overlay");
        ui.toggleClass("app.container", "active", true);
    }
}

let tg2faPollInterval = null;

function startTg2faPolling(token) {
    if (tg2faPollInterval) {
        clearInterval(tg2faPollInterval);
        tg2faPollInterval = null;
    }
    const btnBack = ui.el("login.backBtn");

    tg2faPollInterval = setInterval(async () => {
        try {
            const res = await apiFetch(`/api/auth/tg-2fa/poll?token=${token}`);
            if (res) {
                if (res.status === "approved") {
                    clearInterval(tg2faPollInterval);
                    tg2faPollInterval = null;
                    const csrfRes = await apiFetch("/csrf-token");
                    if (csrfRes && csrfRes.success) {
                        setCsrfToken(csrfRes.obj);
                    }
                    await startPanel();
                } else if (res.status === "blocked") {
                    clearInterval(tg2faPollInterval);
                    tg2faPollInterval = null;
                    ui.setText("login.errorText", t("login_ip_blocked", "Этот IP-адрес был заблокирован."));
                    if (btnBack) btnBack.click();
                } else if (res.status === "expired") {
                    clearInterval(tg2faPollInterval);
                    tg2faPollInterval = null;
                    const totpGroup = ui.el("login.totpGroup");
                    if (totpGroup && totpGroup.style.display !== "none") {
                        ui.hide("login.tgTwoFaMessage");
                        ui.hide("login.twoFaDivider");
                        ui.setText("login.errorText", t("login_tg_expired_fallback", "Время подтверждения в Telegram истекло. Используйте код аутентификатора."));
                    } else {
                        ui.setText("login.errorText", t("login_time_expired", "Время подтверждения входа истекло."));
                        if (btnBack) btnBack.click();
                    }
                }
            }
        } catch (e) {
            console.error("Polling error:", e);
        }
    }, 2000);
}

function setupLoginListener() {
    const loginForm = ui.el("login.form");
    const btnBack = ui.el("login.backBtn");
    const totpInput = ui.el("login.totpCode");
    const btnSubmit = ui.el("login.submitBtn");
    
    let is2faState = false;
    let isSubmitting = false;
    let cachedUsername = "";
    let cachedPassword = "";
    let currentTgToken = "";

    if (totpInput) {
        totpInput.addEventListener("input", () => {
            totpInput.value = totpInput.value.replace(/\D/g, "").slice(0, 6);
        });
    }

    function resetSubmitButton() {
        if (btnSubmit) {
            btnSubmit.disabled = false;
            btnSubmit.innerHTML = '<i class="fa-solid fa-right-to-bracket"></i> <span data-i18n="login_btn">' + tHtml("login_btn", "Войти в систему") + '</span>';
        }
    }

    if (btnBack) {
        btnBack.addEventListener("click", () => {
            is2faState = false;
            isSubmitting = false;
            if (tg2faPollInterval) {
                clearInterval(tg2faPollInterval);
                tg2faPollInterval = null;
            }
            currentTgToken = "";
            ui.show("login.credentialsGroup", { display: "block" });
            ui.hide("login.twoFaGroup");
            ui.hide("login.backBtn");
            ui.setValue("login.totpCode", "");
            ui.hide("login.twoFaDivider");
            ui.hide("login.tgTwoFaMessage");
            ui.show("login.totpGroup", { display: "block" });
            ui.show("login.submitBtn", { display: "" });
            resetSubmitButton();
            ui.setText("login.errorText", "");
        });
    }

    if (loginForm) {
        loginForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            if (isSubmitting) return;

            ui.setText("login.errorText", "");
            
            let payload = {};
            
            if (!is2faState) {
                const username = String(ui.getValue("login.username") || "").trim();
                const password = String(ui.getValue("login.password") || "");
                
                if (!username || !password) {
                    ui.setText("login.errorText", t("login_empty_fields", "Введите логин и пароль"));
                    return;
                }
                
                cachedUsername = username;
                cachedPassword = password;
                payload = { username, password };
            } else {
                const code = String(ui.getValue("login.totpCode") || "").trim();
                if (!code || code.length !== 6 || isNaN(code)) {
                    ui.setText("login.errorText", t("login_empty_2fa_code", "Введите 6-значный код"));
                    if (totpInput) totpInput.focus();
                    return;
                }
                payload = { username: cachedUsername, password: cachedPassword, code };
                if (currentTgToken) {
                    payload.token = currentTgToken;
                }
            }
            
            isSubmitting = true;
            if (btnSubmit) {
                btnSubmit.disabled = true;
                btnSubmit.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i>';
            }

            try {
                const res = await apiFetch("/login", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload)
                });
                
                if (res && res.success) {
                    if (res.requires_2fa) {
                        is2faState = true;
                        ui.hide("login.credentialsGroup");
                        ui.show("login.twoFaGroup", { display: "block" });
                        ui.show("login.backBtn", { display: "block" });
                        
                        if (res.type === "tg_2fa") {
                            ui.hide("login.totpGroup");
                            ui.hide("login.twoFaDivider");
                            ui.show("login.tgTwoFaMessage", { display: "block" });
                            ui.hide("login.submitBtn");
                            currentTgToken = res.token;
                            startTg2faPolling(res.token);
                        } else if (res.type === "both") {
                            ui.show("login.totpGroup", { display: "block" });
                            ui.show("login.twoFaDivider", { display: "flex" });
                            ui.show("login.tgTwoFaMessage", { display: "block" });
                            ui.show("login.submitBtn", { display: "" });
                            if (totpInput) {
                                totpInput.value = "";
                                totpInput.focus();
                            }
                            currentTgToken = res.token;
                            startTg2faPolling(res.token);
                        } else {
                            ui.show("login.totpGroup", { display: "block" });
                            ui.hide("login.twoFaDivider");
                            ui.hide("login.tgTwoFaMessage");
                            ui.show("login.submitBtn", { display: "" });
                            if (totpInput) {
                                totpInput.value = "";
                                totpInput.focus();
                            }
                            currentTgToken = "";
                        }
                        resetSubmitButton();
                        isSubmitting = false;
                    } else {
                        if (tg2faPollInterval) {
                            clearInterval(tg2faPollInterval);
                            tg2faPollInterval = null;
                        }
                        const csrfRes = await apiFetch("/csrf-token");
                        if (csrfRes && csrfRes.success) {
                            setCsrfToken(csrfRes.obj);
                        }
                        await startPanel();
                    }
                } else {
                    ui.setText("login.errorText", (res && res.msg) ? res.msg : t("login_failed", "Не удалось авторизоваться"));
                    resetSubmitButton();
                    isSubmitting = false;
                    if (is2faState && totpInput) {
                        totpInput.focus();
                        totpInput.select();
                    }
                }
            } catch (err) {
                console.error("Login submission error:", err);
                ui.setText("login.errorText", t("login_failed", "Не удалось авторизоваться"));
                resetSubmitButton();
                isSubmitting = false;
            }
        });
    }
}
