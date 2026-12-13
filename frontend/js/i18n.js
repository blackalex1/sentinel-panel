import { apiFetch } from "./api.js";
import { ui } from "../facade/index.js";

function safeGetLang() {
    try {
        return localStorage.getItem("panel_lang") || "ru";
    } catch (e) {
        console.warn("Failed to get language from localStorage:", e);
        return "ru";
    }
}

function safeSetLang(langCode) {
    try {
        localStorage.setItem("panel_lang", langCode);
    } catch (e) {
        console.warn("Failed to save language to localStorage:", e);
    }
}

export let currentLang = safeGetLang();
export let translations = {};

/**
 * Инициализирует мультиязычность:
 * 1. Получает список доступных языков с бэкенда.
 * 2. Рендерит селектор выбора языка.
 * 3. Загружает словарь для текущего языка и переводит страницу.
 */
export async function initI18n() {
    try {
        const [langRes] = await Promise.all([
            apiFetch("/api/locales"),
            loadLanguage(currentLang),
        ]);
        if (langRes && langRes.success) {
            renderLanguageSelector(langRes.obj);
        }
    } catch (e) {
        console.error("[i18n] Initialization failed:", e);
    }
}

/**
 * Динамически рендерит опции выбора языка
 */
function renderLanguageSelector(languages) {
    const select = ui.el("topbar.langSelect");
    if (!select) return;
    
    select.innerHTML = "";
    languages.forEach(lang => {
        const option = document.createElement("option");
        option.value = lang.code;
        option.text = lang.name;
        if (lang.code === currentLang) {
            option.selected = true;
        }
        select.appendChild(option);
    });
    
    // Снимаем старый листенер и вешаем новый
    select.onchange = async (e) => {
        const newLang = e.target.value;
        await changeLanguage(newLang);
    };
}

/**
 * Переключает текущий язык, сохраняет его в localStorage и переводит UI
 */
export async function changeLanguage(langCode) {
    currentLang = langCode;
    safeSetLang(langCode);
    
    // Загружаем перевод и переводим страницу
    const success = await loadLanguage(langCode);
    if (success) {
        window.dispatchEvent(new CustomEvent("show-toast", {
            detail: {
                text: t("lang_changed", "Language updated")
            }
        }));

        // Dispatch custom language-changed event for reactive components
        window.dispatchEvent(new CustomEvent("language-changed", {
            detail: { lang: langCode }
        }));
        
        // Также синхронизируем выбор языка с настройками профиля на бэкенде
        // Передаём только language, чтобы не запускать лишний рестарт ядер через decoy_*
        try {
            await apiFetch("/api/settings/update", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ language: langCode })
            });
        } catch (e) {
            console.error("[i18n] Failed to sync language setting to backend:", e);
        }
    }
}

function resolveThemeQueryHint() {
    try {
        if (typeof window !== "undefined") {
            if (window.location && typeof window.location.search === "string") {
                const params = new URLSearchParams(window.location.search);
                const qTheme = params.get("theme");
                if (qTheme && /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/.test(qTheme)) {
                    return qTheme;
                }
            }
            if (window.sentinelActiveTheme && typeof window.sentinelActiveTheme.id === "string") {
                return window.sentinelActiveTheme.id;
            }
        }
    } catch (_e) {}
    return "";
}

/**
 * Скачивает с сервера JSON словарь перевода и вызывает транслятор страницы
 */
async function loadLanguage(langCode) {
    try {
        const safeLang = encodeURIComponent(langCode);
        const themeHint = resolveThemeQueryHint();
        const url = themeHint
            ? `/api/locales/${safeLang}?theme=${encodeURIComponent(themeHint)}`
            : `/api/locales/${safeLang}`;
        const res = await apiFetch(url);
        if (res && res.success) {
            translations = res.obj;
            translatePage();
            return true;
        }
    } catch (e) {
        console.error('[i18n] Failed to load language', langCode, e);
    }
    return false;
}

/**
 * Экранирует HTML-спецсимволы для безопасной вставки строк в HTML-шаблоны.
 */
export function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

/**
 * Переводчик по ключу. Если ключ отсутствует, возвращает fallback или сам ключ
 */
export function t(key, fallback = "", params = null) {
    let resolvedFallback = fallback;
    let resolvedParams = params;
    if (fallback && typeof fallback === "object") {
        resolvedParams = fallback;
        resolvedFallback = "";
    }
    let text = (translations && translations[key]) ? translations[key] : (resolvedFallback || key);
    if (resolvedParams && typeof resolvedParams === "object") {
        for (const [k, v] of Object.entries(resolvedParams)) {
            text = text.replaceAll(`{${k}}`, String(v ?? ""));
        }
    }
    return text;
}

/**
 * HTML-экранированный переводчик для шаблонов, передаваемых в innerHTML / insertAdjacentHTML.
 */
export function tHtml(key, fallback = "", params = null) {
    return escapeHtml(t(key, fallback, params));
}

/**
 * Переводит все элементы текущей страницы с data-i18n, data-i18n-placeholder и data-i18n-title
 */
export function translatePage(root = document) {
    if (!root) root = document;

    // 1. Текстовое содержимое (textContent)
    root.querySelectorAll("[data-i18n]").forEach(el => {
        const key = el.getAttribute("data-i18n");
        if (translations[key]) {
            // Если внутри элемента есть иконки (<i> или <svg>), сохраняем их и меняем только текст
            const icon = el.querySelector("i, svg");
            if (icon) {
                // Очищаем текстовые ноды, оставляя иконку
                el.childNodes.forEach(node => {
                    if (node.nodeType === 3) {
                        node.textContent = "";
                    }
                });
                // Добавляем переведенный текст после иконки
                el.appendChild(document.createTextNode(" " + translations[key]));
            } else {
                el.textContent = translations[key];
            }
        }
    });

    // 2. Плейсхолдеры полей ввода (placeholder)
    root.querySelectorAll("[data-i18n-placeholder]").forEach(el => {
        const key = el.getAttribute("data-i18n-placeholder");
        if (translations[key]) {
            el.placeholder = translations[key];
        }
    });

    // 3. Всплывающие подсказки кнопок (title)
    root.querySelectorAll("[data-i18n-title]").forEach(el => {
        const key = el.getAttribute("data-i18n-title");
        if (translations[key]) {
            el.title = translations[key];
        }
    });

    // 4. Актуализация заголовка текущей активной вкладки
    if (root === document) {
        window.dispatchEvent(new CustomEvent("page-translated"));
    }
}
