import { apiFetch } from "../../api.js";
import { isPerfLiteEnabled, setPerfLitePreference, showToast } from "../../ui.js";
import { currentLang, t, tHtml, translations } from "../../i18n.js";
import { ui } from "../../../facade/index.js";

let themesCatalog = [];
let savedThemeId = "default";
let activeThemeId = "default";
let selectedThemeId = null;
const boundContainers = new WeakSet();
const boundPerfToggles = new WeakSet();
let perfModeSyncBound = false;

function syncPerfLiteToggle() {
    const toggle = ui.el("settings.appearance.perfLiteToggle");
    if (toggle) {
        toggle.checked = isPerfLiteEnabled();
    }
}

function formatTemplate(str, vars = {}) {
    let out = String(str ?? "");
    for (const [k, v] of Object.entries(vars)) {
        out = out.replaceAll(`{${k}}`, String(v ?? ""));
    }
    return out;
}

function getModeLabel(mode) {
    switch (String(mode || "").toLowerCase()) {
        case "builtin":
            return t("settings_appearance_mode_builtin", "Базовая");
        case "full":
            return t("settings_appearance_mode_full", "Полная тема");
        case "overlay":
        default:
            return t("settings_appearance_mode_overlay", "Частичный скин");
    }
}

function pickLocalizedText(i18nMap, lang, fallbackKey, rawFallback) {
    const shortLang = lang.split(/[-_]/)[0];
    if (i18nMap && typeof i18nMap === "object") {
        if (i18nMap[lang]) return i18nMap[lang];
        if (shortLang && i18nMap[shortLang]) return i18nMap[shortLang];
    }
    if (translations && translations[fallbackKey]) {
        return translations[fallbackKey];
    }
    if (rawFallback) return rawFallback;
    if (i18nMap && typeof i18nMap === "object") {
        return i18nMap.en || i18nMap.ru || Object.values(i18nMap)[0] || "";
    }
    return "";
}

function getLocalizedThemeMeta(theme) {
    if (!theme) return { name: "", description: "—" };
    const id = String(theme.id || "").trim();
    const slug = id.replace(/[^A-Za-z0-9]+/g, "_");
    const lang = String(currentLang || "ru").toLowerCase();

    return {
        name: pickLocalizedText(theme.name_i18n, lang, `ui_theme_${slug}_name`, theme.name) || id,
        description: pickLocalizedText(theme.description_i18n, lang, `ui_theme_${slug}_desc`, theme.description) || "—",
    };
}

function getThemeDisplayName(themeId) {
    const found = themesCatalog.find((item) => item.id === themeId);
    return found ? getLocalizedThemeMeta(found).name : themeId;
}

function ensureDelegation() {
    const container = ui.el("settings.appearance.themesList");
    if (!container || boundContainers.has(container)) return;
    boundContainers.add(container);

    ui.delegate("settings.appearance.themesList", '[data-action="select-theme"]', "click", (_e, target) => {
        const id = target.getAttribute("data-theme-id");
        if (!id) return;
        selectedThemeId = id;
        renderThemesList();
    });
}

function updateControlsState() {
    const activeBadge = ui.el("settings.appearance.activeBadge");
    if (activeBadge) {
        activeBadge.textContent = getThemeDisplayName(savedThemeId);
        activeBadge.className = "badge success-badge";
    }

    const previewNote = ui.el("settings.appearance.previewNote");
    if (previewNote) {
        if (activeThemeId && savedThemeId && activeThemeId !== savedThemeId) {
            const msg = formatTemplate(
                t(
                    "settings_appearance_preview_note",
                    "Сейчас включён временный предпросмотр темы «{active}». В настройках сохранена тема «{saved}»."
                ),
                {
                    active: getThemeDisplayName(activeThemeId),
                    saved: getThemeDisplayName(savedThemeId),
                }
            );
            ui.setText("settings.appearance.previewText", msg);
            ui.show("settings.appearance.previewNote", { display: "flex" });
        } else {
            ui.hide("settings.appearance.previewNote");
        }
    }

    const saveBtn = ui.el("settings.appearance.saveBtn");
    if (saveBtn) {
        const unchanged = !selectedThemeId || (selectedThemeId === savedThemeId && activeThemeId === savedThemeId);
        saveBtn.disabled = unchanged;
    }
}

export function renderThemesList() {
    const container = ui.el("settings.appearance.themesList");
    if (!container) return;
    ensureDelegation();

    if (!selectedThemeId || !themesCatalog.some((item) => item.id === selectedThemeId)) {
        selectedThemeId = themesCatalog.some((item) => item.id === savedThemeId)
            ? savedThemeId
            : (themesCatalog[0]?.id || "default");
    }

    ui.renderList(
        "settings.appearance.themesList",
        themesCatalog,
        (theme, _idx, tplRoot) => {
            const isSelected = theme.id === selectedThemeId;
            const isSaved = theme.id === savedThemeId;
            const statusLabel = isSaved
                ? t("settings_appearance_active_label", "Активна")
                : (isSelected ? t("settings_appearance_selected_label", "Выбрана") : "");

            const modeKey = String(theme.mode || "").toLowerCase();
            const scopeMeta = modeKey === "builtin"
                ? t("settings_appearance_meta_builtin", "Стандартная тема • все разделы панели")
                : (modeKey === "full" || theme.hasCustomIndex)
                    ? t("settings_appearance_meta_full", "Меняет оформление и макет всех разделов панели")
                    : t("settings_appearance_meta_overlay", "Дополняет базовую тему • меняет отдельные разделы");

            const localized = getLocalizedThemeMeta(theme);

            if (tplRoot) {
                ui.fillTemplate(tplRoot, {
                    text: {
                        name: localized.name,
                        id: theme.id,
                        mode: getModeLabel(theme.mode),
                        statusLabel,
                        description: localized.description,
                        meta: scopeMeta,
                    },
                    states: {
                        "select-theme": isSelected ? "active" : "inactive",
                    },
                    attrs: {
                        "select-theme": {
                            "data-theme-id": theme.id,
                            "aria-pressed": isSelected ? "true" : "false",
                        },
                    },
                });
                return tplRoot;
            }
            return null;
        },
        {
            templateKey: "settings.appearance.themeCardTemplate",
            emptyState: () => {
                const empty = document.createElement("div");
                empty.className = "appearance-themes-hint";
                empty.textContent = t("settings_appearance_empty", "В папке themes/ не найдено доступных тем оформления.");
                return empty;
            },
        }
    );

    updateControlsState();
}

export async function loadUiThemes({ savedTheme = null, notifyOnRefresh = false } = {}) {
    bindPerfLiteToggle();
    const refreshIcon = ui.el("settings.appearance.refreshIcon");
    if (refreshIcon) refreshIcon.classList.add("fa-spin");

    try {
        if (typeof savedTheme === "string" && savedTheme.trim()) {
            savedThemeId = savedTheme.trim();
        } else {
            const setRes = await apiFetch("/api/settings");
            if (setRes && setRes.success && setRes.ui_theme) {
                savedThemeId = setRes.ui_theme;
            }
        }

        const res = await apiFetch(`/api/themes?_t=${Date.now()}`);
        if (res && res.success && Array.isArray(res.themes)) {
            themesCatalog = res.themes;
            activeThemeId = res.active_theme || savedThemeId || "default";
            if (!selectedThemeId || !themesCatalog.some((item) => item.id === selectedThemeId)) {
                selectedThemeId = themesCatalog.some((item) => item.id === savedThemeId)
                    ? savedThemeId
                    : (themesCatalog[0]?.id || "default");
            }
            renderThemesList();
            if (notifyOnRefresh) {
                showToast(
                    formatTemplate(
                        t("settings_appearance_refreshed", "Список дизайнов обновлён ({count})"),
                        { count: themesCatalog.length }
                    ),
                    "info"
                );
            }
        }
    } catch (e) {
        console.error("Failed to load UI themes:", e);
    } finally {
        if (refreshIcon) refreshIcon.classList.remove("fa-spin");
    }
}

function bindPerfLiteToggle() {
    syncPerfLiteToggle();

    const perfToggle = ui.el("settings.appearance.perfLiteToggle");
    if (perfToggle && !boundPerfToggles.has(perfToggle)) {
        boundPerfToggles.add(perfToggle);
        perfToggle.addEventListener("change", () => {
            const enabled = setPerfLitePreference(perfToggle.checked);
            showToast(
                enabled
                    ? t("settings_appearance_perf_enabled", "Режим снижения эффектов включён")
                    : t("settings_appearance_perf_disabled", "Стандартные визуальные эффекты включены"),
                "info"
            );
        });
    }

    if (!perfModeSyncBound && typeof window !== "undefined") {
        perfModeSyncBound = true;
        window.addEventListener("sentinel:perf-mode-changed", () => {
            syncPerfLiteToggle();
        });
    }
}

export function setupAppearanceListeners() {
    bindPerfLiteToggle();

    ui.on("settings.appearance.refreshBtn", "click", async () => {
        await loadUiThemes({ notifyOnRefresh: true });
    });

    const saveBtn = ui.el("settings.appearance.saveBtn");
    if (saveBtn) {
        saveBtn.addEventListener("click", async () => {
            const targetTheme = selectedThemeId || savedThemeId || "default";
            const originalHtml = saveBtn.innerHTML;
            saveBtn.disabled = true;
            saveBtn.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> <span>${tHtml("settings_appearance_applying", "Применение...")}</span>`;

            const res = await apiFetch("/api/settings/update", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ ui_theme: targetTheme }),
            });

            if (res && res.success) {
                try {
                    document.cookie = "sentinel_ui_theme=; path=/; max-age=0; SameSite=Lax";
                    for (let i = sessionStorage.length - 1; i >= 0; i--) {
                        const key = sessionStorage.key(i);
                        if (key && key.startsWith("sentinel_comp_bundle")) {
                            sessionStorage.removeItem(key);
                        }
                    }
                } catch (_e) {}

                savedThemeId = targetTheme;
                activeThemeId = targetTheme;
                showToast(
                    formatTemplate(
                        t("settings_appearance_saved_reloading", "Дизайн «{name}» сохранён! Перезагрузка..."),
                        { name: getThemeDisplayName(targetTheme) }
                    )
                );

                setTimeout(() => {
                    const targetUrl = new URL(window.location.href);
                    if (targetUrl.searchParams.has("theme")) {
                        targetUrl.searchParams.delete("theme");
                        window.location.href = targetUrl.toString();
                    } else {
                        window.location.reload();
                    }
                }, 450);
            } else {
                saveBtn.disabled = false;
                saveBtn.innerHTML = originalHtml;
                showToast(res ? res.msg : t("settings_save_error", "Не удалось сохранить настройки"), "error");
            }
        });
    }
}
