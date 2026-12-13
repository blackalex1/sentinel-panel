import { apiFetch } from "../../api.js";
import { showToast } from "../../ui.js";
import { t, tHtml } from "../../i18n.js";
import { ui } from "../../../facade/index.js";

export async function loadGeoInfo() {
    const res = await apiFetch("/api/xray/geo");
    if (!res || !res.success) return;

    const info = res.obj;

    _applyGeoInfoToUI(info);

    // Заполняем поля URL (показываем только если не дефолтный)
    const geoipUrlInput   = ui.el("xray.geoipUrlInput");
    const geositeUrlInput = ui.el("xray.geositeUrlInput");

    if (geoipUrlInput) {
        // Храним дефолт в data-атрибуте для placeholder/сброса
        geoipUrlInput.setAttribute("data-default", info.geoip_url || "");
        geoipUrlInput.placeholder = info.geoip_url || "https://github.com/.../geoip.dat";
        // Показываем кастомный URL только если он отличается от дефолтного
        const savedGeoipUrl = geoipUrlInput.getAttribute("data-saved") || "";
        if (savedGeoipUrl && savedGeoipUrl !== info.geoip_url) {
            geoipUrlInput.value = savedGeoipUrl;
        }
    }
    if (geositeUrlInput) {
        geositeUrlInput.setAttribute("data-default", info.geosite_url || "");
        geositeUrlInput.placeholder = info.geosite_url || "https://github.com/.../geosite.dat";
        const savedGeositeUrl = geositeUrlInput.getAttribute("data-saved") || "";
        if (savedGeositeUrl && savedGeositeUrl !== info.geosite_url) {
            geositeUrlInput.value = savedGeositeUrl;
        }
    }
}

export function setupGeoListeners() {
    // --- Кнопка "Сохранить URL" ---
    ui.on("xray.geoSaveBtn", "click", async () => {
        const geoipUrlEl = ui.el("xray.geoipUrlInput");
        const geositeUrlEl = ui.el("xray.geositeUrlInput");
        const geoipUrl   = (geoipUrlEl ? geoipUrlEl.value : "").trim();
        const geositeUrl = (geositeUrlEl ? geositeUrlEl.value : "").trim();

        // Базовая валидация
        for (const [label, url] of [["geoip_url", geoipUrl], ["geosite_url", geositeUrl]]) {
            if (url && !url.toLowerCase().endsWith(".dat")) {
                showToast(t("geo_err_dat", `${label}: URL должен заканчиваться на .dat`), "warning");
                return;
            }
        }

        const res = await apiFetch("/api/xray/geo/settings", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ geoip_url: geoipUrl, geosite_url: geositeUrl })
        });

        if (res && res.success) {
            // Сохраняем как data-saved для последующей загрузки
            const geoipUrlInput = ui.el("xray.geoipUrlInput");
            const geositeUrlInput = ui.el("xray.geositeUrlInput");
            if (geoipUrlInput) geoipUrlInput.setAttribute("data-saved", geoipUrl);
            if (geositeUrlInput) geositeUrlInput.setAttribute("data-saved", geositeUrl);
            showToast(t("geo_saved", "URL источников geo-файлов сохранены"));
            await loadGeoInfo();
        } else {
            showToast(res ? res.msg : t("geo_save_error", "Ошибка сохранения URL"), "error");
        }
    });

    // --- Кнопка "Сбросить URL к дефолтным" ---
    ui.on("xray.geoResetBtn", "click", async () => {
        ui.setValue("xray.geoipUrlInput", "");
        ui.setValue("xray.geositeUrlInput", "");

        const res = await apiFetch("/api/xray/geo/settings", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ geoip_url: "", geosite_url: "" })
        });

        if (res && res.success) {
            showToast(t("geo_reset", "URLs reset to default (Loyalsoldier)"));
            await loadGeoInfo();
        } else {
            showToast(res ? res.msg : t("geo_err_reset", "Failed to reset URLs"), "error");
        }
    });

    // --- Кнопка "Обновить geo-файлы" ---
    const updateBtn   = ui.el("xray.geoUpdateBtn");
    const statusSpan  = ui.el("xray.geoUpdateStatus");

    if (updateBtn) {
        updateBtn.addEventListener("click", async () => {
            updateBtn.disabled = true;
            const origHtml = updateBtn.innerHTML;
            updateBtn.innerHTML = `<i class="fa-solid fa-spinner fa-spin" style="margin-right:6px;"></i><span>${tHtml("geo_updating", "Downloading...")}</span>`;

            if (statusSpan) {
                ui.setState("xray.geoUpdateStatus", "loading", {
                    text: t("geo_updating_status", "⏳ Downloading files..."),
                });
                ui.show("xray.geoUpdateStatus", { display: "inline" });
            }

            showToast(t("geo_update_started", "Начато скачивание geo-файлов, пожалуйста подождите..."), "info");

            const res = await apiFetch("/api/xray/geo/update", { method: "POST" });

            updateBtn.disabled = false;
            updateBtn.innerHTML = origHtml;

            if (res && (res.success || res.partial)) {
                if (statusSpan) {
                    ui.setState("xray.geoUpdateStatus", "success", { text: `✓ ${res.msg}` });
                    ui.show("xray.geoUpdateStatus", { display: "inline" });
                }
                showToast(
                    res.success
                        ? t("geo_update_success", "Geo-файлы успешно обновлены! Xray перезапущен.")
                        : t("geo_update_partial", `Частично обновлено: ${res.msg}`),
                    res.success ? "success" : "warning"
                );
                // Обновляем статус-карточки с новыми данными
                if (res.info) {
                    _applyGeoInfoToUI(res.info);
                } else {
                    await loadGeoInfo();
                }
            } else {
                if (statusSpan) {
                    ui.setState("xray.geoUpdateStatus", "error", {
                        text: `✗ ${(res && res.msg) || t("geo_err_generic", "Error")}`,
                    });
                    ui.show("xray.geoUpdateStatus", { display: "inline" });
                }
                showToast(res ? res.msg : t("geo_update_error", "Ошибка обновления geo-файлов"), "error");
            }
        });
    }
}

/** Вспомогательная функция: применяет данные geo-файлов к UI без доп. запроса */
function _applyGeoInfoToUI(info) {
    const files = [
        { key: "geoip.dat",   badgeKey: "xray.geoipBadge",   metaKey: "xray.geoipMeta"   },
        { key: "geosite.dat", badgeKey: "xray.geositeBadge", metaKey: "xray.geositeMeta" },
    ];
    for (const { key, badgeKey, metaKey } of files) {
        const badge = ui.el(badgeKey);
        const meta  = ui.el(metaKey);
        if (!badge || !meta) continue;
        const f = info[key];
        if (f && f.exists) {
            ui.setState(badgeKey, "installed", { text: t("geo_installed", "✓ Installed") });
            badge.className = "tag-badge tag-badge-direct";
            meta.textContent = t("geo_meta_info", "{size} KB · Updated: {date}")
                .replace("{size}", f.size_kb)
                .replace("{date}", f.updated_at);
        } else {
            ui.setState(badgeKey, "missing", { text: t("geo_missing", "✗ Missing") });
            badge.className = "tag-badge tag-badge-blocked";
            meta.textContent = t("geo_not_found", "File not found in bin/ directory");
        }
    }
}
