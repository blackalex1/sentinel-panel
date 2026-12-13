/**
 * Unified Core Management Controller (Xray, Hysteria 2, sing-box)
 *
 * Replaces duplicated version loading, lifecycle buttons, WebSocket/SSE log
 * streaming, and Parsed/Raw config editors across core modules while talking
 * to the DOM exclusively through the UI facade (`facade/index.js`).
 */

import { apiFetch, getCsrfToken } from "../../api.js";
import { showToast, showConfirmDialog } from "../../ui.js";
import { escapeHtml, t, tHtml } from "../../i18n.js";
import { initCustomSelect } from "../../components/customSelect.js";
import { ui } from "../../../facade/index.js";

const ANSI_RE = /[\u001b\u009b][[()#;?]*(?:[0-9]{1,4}(?:;[0-9]{0,4})*)?[0-9A-ORZcf-nqry=><]/g;

export function updateConfigModeBadge(facadeKey, isCustom) {
    const modeBadge = ui.el(facadeKey);
    if (!modeBadge) return;
    if (isCustom) {
        modeBadge.className = "tag-badge tag-badge-blocked";
        ui.setState(facadeKey, "custom", {
            i18nKey: "config_mode_custom",
            text: t("config_mode_custom", "КАСТОМ"),
        });
    } else {
        modeBadge.className = "tag-badge tag-badge-direct";
        ui.setState(facadeKey, "auto", {
            i18nKey: "config_mode_auto",
            text: t("config_mode_auto", "АВТО"),
        });
    }
}

export function updateCoreStatusBadge(badgeKey, isRunning, activeI18nKey, stoppedI18nKey, activeFallback, stoppedFallback) {
    const badge = ui.el(badgeKey);
    const statusText = badge ? badge.querySelector(".status-text") : null;
    if (!badge || !statusText) return;

    if (isRunning) {
        badge.className = "status-badge running";
        ui.setState(badgeKey, "running");
        statusText.innerHTML = `<span data-i18n="${activeI18nKey}">${tHtml(activeI18nKey, activeFallback)}</span>`;
    } else {
        badge.className = "status-badge stopped";
        ui.setState(badgeKey, "stopped");
        statusText.innerHTML = `<span data-i18n="${stoppedI18nKey}">${tHtml(stoppedI18nKey, stoppedFallback)}</span>`;
    }
}

export function setupCoreConfigEditor({
    prefix,
    saveUrl,
    resetUrl,
    getSaveBody = null,
    getResetBody = null,
    confirmResetKey = "config_confirm_reset",
    confirmResetFallback = "Вы уверены, что хотите сбросить конфигурацию на автоматическую генерацию из БД?",
    invalidJsonKey = "config_invalid_json",
    invalidJsonFallback = "Некорректный формат JSON",
    savedSuccessKey = "config_saved_success",
    savedSuccessFallback = "Конфигурация успешно сохранена и ядро перезапущено!",
    savedErrorKey = "config_save_error",
    savedErrorFallback = "Ошибка при сохранении конфигурации",
    resetSuccessKey = "config_reset_success",
    resetSuccessFallback = "Сброшено на автогенерацию из БД!",
    resetErrorKey = "config_reset_error",
    resetErrorFallback = "Ошибка при сбросе конфигурации",
    onAfterSave = null,
    onAfterReset = null,
}) {
    const tabParsedKey = `${prefix}.configTabParsedBtn`;
    const tabRawKey = `${prefix}.configTabRawBtn`;
    const parsedContKey = `${prefix}.configParsedContainer`;
    const rawContKey = `${prefix}.configRawContainer`;
    const saveBtnKey = `${prefix}.configSaveBtn`;
    const resetBtnKey = `${prefix}.configResetBtn`;
    const rawTextareaKey = `${prefix}.configRawTextarea`;

    const tabParsed = ui.el(tabParsedKey);
    const tabRaw = ui.el(tabRawKey);
    const containerParsed = ui.el(parsedContKey);
    const containerRaw = ui.el(rawContKey);
    const saveBtn = ui.el(saveBtnKey);
    const resetBtn = ui.el(resetBtnKey);

    if (tabParsed && tabRaw && containerParsed && containerRaw) {
        tabParsed.addEventListener("click", () => {
            tabParsed.classList.add("active");
            tabRaw.classList.remove("active");
            ui.show(parsedContKey, { display: "block" });
            ui.hide(rawContKey);
            ui.hide(saveBtnKey);
            ui.hide(resetBtnKey);
        });

        tabRaw.addEventListener("click", () => {
            tabRaw.classList.add("active");
            tabParsed.classList.remove("active");
            ui.show(rawContKey, { display: "block" });
            ui.hide(parsedContKey);
            ui.show(saveBtnKey, { display: "inline-flex" });
            ui.show(resetBtnKey, { display: "inline-flex" });
        });
    }

    if (saveBtn) {
        saveBtn.addEventListener("click", async () => {
            const rawVal = ui.getValue(rawTextareaKey);
            if (rawVal === undefined) return;

            let parsed;
            try {
                parsed = JSON.parse(rawVal);
            } catch (_err) {
                showToast(t(invalidJsonKey, invalidJsonFallback), "error");
                return;
            }

            const bodyPayload = getSaveBody ? getSaveBody(parsed) : { config: parsed, is_custom: true };
            if (!bodyPayload) return;

            saveBtn.disabled = true;
            const res = await apiFetch(saveUrl, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(bodyPayload),
            });
            saveBtn.disabled = false;

            if (res && res.success) {
                showToast(t(savedSuccessKey, savedSuccessFallback));
                if (typeof onAfterSave === "function") await onAfterSave();
            } else {
                showToast(res ? res.msg : t(savedErrorKey, savedErrorFallback), "error");
            }
        });
    }

    if (resetBtn) {
        resetBtn.addEventListener("click", async () => {
            const resetBody = getResetBody ? getResetBody() : undefined;
            if (getResetBody && !resetBody) return;

            const confirmed = await showConfirmDialog(t(confirmResetKey, confirmResetFallback));
            if (!confirmed) return;

            resetBtn.disabled = true;
            const fetchOpts = { method: "POST" };
            if (resetBody !== undefined) {
                fetchOpts.headers = { "Content-Type": "application/json" };
                fetchOpts.body = JSON.stringify(resetBody);
            }
            const res = await apiFetch(resetUrl, fetchOpts);
            resetBtn.disabled = false;

            if (res && res.success) {
                showToast(t(resetSuccessKey, resetSuccessFallback));
                if (typeof onAfterReset === "function") await onAfterReset();
            } else {
                showToast(res ? res.msg : t(resetErrorKey, resetErrorFallback), "error");
            }
        });
    }
}

export function createCoreTabController({
    prefix,
    topbarBadgeKey,
    apiBase,
    storagePrefix,
    maxLogLines = 300,
    initCustomVersionSelect = false,
    reloadOnRestart = false,
    classifyLogLine,
    i18n,
    onBeforeLoad = null,
    onAfterLoad = null,
}) {
    const normVer = (v) => (v || "").toString().trim().replace(/^v/i, "");

    let socket = null;
    let eventSource = null;
    let reconnectTimer = null;
    let reconnectDelay = 1000;
    let streamGeneration = 0;
    let isPageUnloading = false;

    if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
        const handleUnload = () => {
            isPageUnloading = true;
            stopLogsStream();
        };
        window.addEventListener("pagehide", handleUnload);
        window.addEventListener("beforeunload", handleUnload);
    }

    function makeLogDiv(rawLine) {
        const div = document.createElement("div");
        const clean = (rawLine || "").replace(ANSI_RE, "");
        div.innerText = clean;
        const color = typeof classifyLogLine === "function" ? classifyLogLine(clean) : "";
        if (color) div.style.color = color;
        return div;
    }

    function appendLines(terminal, lines) {
        const atBottom = terminal.scrollTop + terminal.clientHeight >= terminal.scrollHeight - 50;
        const frag = document.createDocumentFragment();
        lines.forEach((line) => frag.appendChild(makeLogDiv(line)));
        terminal.appendChild(frag);
        while (terminal.childElementCount > maxLogLines) {
            terminal.removeChild(terminal.firstChild);
        }
        if (atBottom) terminal.scrollTop = terminal.scrollHeight;
    }

    async function loadInfo() {
        if (typeof onBeforeLoad === "function") {
            onBeforeLoad();
        }

        const currEl = ui.el(`${prefix}.currVersion`);
        const latestEl = ui.el(`${prefix}.latestVersion`);

        const cachedCurr = localStorage.getItem(`${storagePrefix}_cached_curr_ver`);
        const cachedLatest = localStorage.getItem(`${storagePrefix}_cached_latest_ver`);
        if (currEl && cachedCurr && currEl.innerText === "...") currEl.innerText = cachedCurr;
        if (latestEl && cachedLatest && latestEl.innerText === "...") latestEl.innerText = cachedLatest;

        const prereleaseToggle = ui.el(`${prefix}.prereleaseToggle`);
        let includePrerelease = false;
        if (prereleaseToggle) {
            const savedState = localStorage.getItem(`${storagePrefix}_include_prerelease`);
            if (savedState !== null) {
                prereleaseToggle.checked = savedState === "true";
            }
            includePrerelease = prereleaseToggle.checked;
        }

        const versionUrl = includePrerelease
            ? `${apiBase}/version?include_prerelease=true`
            : `${apiBase}/version`;
        const res = await apiFetch(versionUrl);
        if (!res || !res.success) return;

        if (currEl && res.current) {
            currEl.innerText = res.current;
            localStorage.setItem(`${storagePrefix}_cached_curr_ver`, res.current);
        }
        if (latestEl && res.latest) {
            latestEl.innerText = res.latest;
            localStorage.setItem(`${storagePrefix}_cached_latest_ver`, res.latest);
        }

        const prereleaseBadge = ui.el(`${prefix}.prereleaseBadge`);
        const versionSelect = ui.el(`${prefix}.versionSelect`);
        const updateBtn = ui.el(`${prefix}.updateBtn`);

        if (res.versions && res.versions.length > 0 && versionSelect) {
            versionSelect.innerHTML = "";
            res.versions.forEach((item) => {
                const opt = document.createElement("option");
                opt.value = item.download_url;
                opt.setAttribute("data-version", item.version);
                opt.setAttribute("data-prerelease", item.is_prerelease ? "true" : "false");
                const tag = item.is_prerelease ? t("tag_prerelease") : t("tag_stable");
                opt.innerText = `${item.version} (${tag})`;
                if (normVer(item.version) === normVer(res.current)) {
                    opt.innerText += ` — [${t("core_installed_tag")}]`;
                }
                versionSelect.appendChild(opt);
            });

            if (initCustomVersionSelect && !versionSelect.dataset.customSelectInit) {
                initCustomSelect(versionSelect);
            }

            const customContainer = versionSelect.closest(".custom-select-container");
            if (customContainer) {
                customContainer.style.display = "block";
            } else if (!initCustomVersionSelect) {
                versionSelect.style.display = "none";
            }

            const updateSelectedState = () => {
                const selectedOpt = versionSelect.options[versionSelect.selectedIndex];
                if (!selectedOpt) return;
                const selUrl = selectedOpt.value;
                const selVer = selectedOpt.getAttribute("data-version");
                const isPre = selectedOpt.getAttribute("data-prerelease") === "true";

                if (prereleaseBadge) {
                    ui.setState(
                        `${prefix}.prereleaseBadge`,
                        isPre ? "prerelease" : "stable",
                        { text: t(isPre ? "tag_prerelease" : "tag_stable") }
                    );
                    ui.show(`${prefix}.prereleaseBadge`, { display: "inline-block" });
                }

                if (updateBtn) {
                    if (normVer(selVer) === normVer(res.current)) {
                        updateBtn.disabled = true;
                        updateBtn.innerHTML = `<i class="fa-solid fa-check"></i> <span data-i18n="${i18n.installed}">${tHtml(i18n.installed)}</span>`;
                    } else {
                        updateBtn.disabled = false;
                        updateBtn.setAttribute("data-url", selUrl);
                        updateBtn.innerHTML = `<i class="fa-solid fa-download"></i> <span>${escapeHtml(t("core_btn_install_version").replace("{version}", selVer))}</span>`;
                    }
                }
            };

            versionSelect.onchange = updateSelectedState;
            updateSelectedState();
        } else {
            const customContainer = versionSelect?.closest(".custom-select-container");
            if (initCustomVersionSelect && customContainer) {
                customContainer.style.display = "none";
            }
            if (prereleaseBadge) {
                prereleaseBadge.style.display = res.is_prerelease ? "inline-block" : "none";
            }
            if (updateBtn) {
                if (normVer(res.current) !== normVer(res.latest) && res.latest !== "Unknown" && res.download_url) {
                    updateBtn.disabled = false;
                    updateBtn.setAttribute("data-url", res.download_url);
                    updateBtn.innerHTML = `<i class="fa-solid fa-download"></i> <span data-i18n="${i18n.btnUpdate}">${tHtml(i18n.btnUpdate)}</span>`;
                } else {
                    updateBtn.disabled = true;
                    updateBtn.innerHTML = `<i class="fa-solid fa-check"></i> <span data-i18n="${i18n.updated}">${tHtml(i18n.updated)}</span>`;
                }
            }
        }

        const statusRes = await apiFetch(`${apiBase}/status`);
        if (statusRes) {
            const stopBtn = ui.el(`${prefix}.stopBtn`);
            if (stopBtn) {
                if (statusRes.running) {
                    stopBtn.className = "btn danger-btn";
                    stopBtn.innerHTML = `<i class="fa-solid fa-stop"></i> <span data-i18n="${i18n.btnStop}">${tHtml(i18n.btnStop)}</span>`;
                    stopBtn.setAttribute("data-action", "stop");
                    stopBtn.setAttribute("data-ui-variant", "danger");
                } else {
                    stopBtn.className = "btn success-btn";
                    stopBtn.innerHTML = `<i class="fa-solid fa-play"></i> <span data-i18n="${i18n.btnStart}">${tHtml(i18n.btnStart)}</span>`;
                    stopBtn.setAttribute("data-action", "start");
                    stopBtn.setAttribute("data-ui-variant", "success");
                }
            }

            updateCoreStatusBadge(
                topbarBadgeKey,
                Boolean(statusRes.running),
                i18n.statusActive,
                i18n.statusStopped,
                i18n.statusActiveFallback,
                i18n.statusStoppedFallback
            );
        }

        if (typeof onAfterLoad === "function") {
            await onAfterLoad();
        }
    }

    async function loadLogs() {
        const terminal = ui.el(`${prefix}.logsTerminal`);
        if (!terminal) return;
        try {
            const res = await apiFetch(`${apiBase}/logs`);
            if (res && res.success && Array.isArray(res.logs) && res.logs.length > 0) {
                terminal.innerHTML = "";
                appendLines(terminal, res.logs);
            }
        } catch (_) {}
    }

    function detachSocketHandlers(ws) {
        if (!ws) return;
        ws.onopen = null;
        ws.onmessage = null;
        ws.onerror = null;
        ws.onclose = null;
    }

    function closeSocketSafely(ws) {
        if (!ws) return;
        detachSocketHandlers(ws);
        const connectingState = typeof WebSocket !== "undefined" ? WebSocket.CONNECTING : 0;
        const openState = typeof WebSocket !== "undefined" ? WebSocket.OPEN : 1;
        if (ws.readyState === connectingState) {
            // Defer close until handshake finishes so Firefox does not log CONNECTING aborts
            ws.onopen = () => {
                detachSocketHandlers(ws);
                try { ws.close(1000, "tab_switched"); } catch (_) {}
            };
        } else if (ws.readyState === openState) {
            try { ws.close(1000, "tab_switched"); } catch (_) {}
        }
    }

    function stopLogsStream() {
        streamGeneration += 1;
        if (reconnectTimer) { clearTimeout(reconnectTimer); reconnectTimer = null; }
        if (socket) {
            const prevSocket = socket;
            socket = null;
            closeSocketSafely(prevSocket);
        }
        if (eventSource) {
            eventSource.onerror = null;
            eventSource.close();
            eventSource = null;
        }
        reconnectDelay = 1000;
    }

    function startLogsStream() {
        stopLogsStream();
        isPageUnloading = false;
        const gen = streamGeneration;
        const terminal = ui.el(`${prefix}.logsTerminal`);
        if (!terminal) return;

        loadLogs();

        function connectSSE() {
            if (gen !== streamGeneration || isPageUnloading || eventSource) return;
            const es = new EventSource(`${apiBase}/logs/stream`);
            eventSource = es;

            es.addEventListener("history", (e) => {
                if (gen !== streamGeneration || isPageUnloading) return;
                try {
                    const lines = JSON.parse(e.data);
                    if (Array.isArray(lines) && lines.length > 0) {
                        terminal.innerHTML = "";
                        appendLines(terminal, lines);
                    }
                    reconnectDelay = 1000;
                } catch (_) {}
            });

            es.addEventListener("line", (e) => {
                if (gen !== streamGeneration || isPageUnloading) return;
                try {
                    appendLines(terminal, [JSON.parse(e.data)]);
                } catch (_) {}
            });

            es.onerror = () => {
                es.close();
                if (eventSource === es) eventSource = null;
                if (gen !== streamGeneration || isPageUnloading) return;
                reconnectDelay = Math.min(reconnectDelay * 2, 30000);
                reconnectTimer = setTimeout(connect, reconnectDelay);
            };
        }

        function connect() {
            if (gen !== streamGeneration || isPageUnloading) return;
            const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
            const csrf = getCsrfToken();
            const wsUrl = `${proto}//${window.location.host}${apiBase}/logs/ws${csrf ? `?token=${encodeURIComponent(csrf)}` : ""}`;

            try {
                const ws = new WebSocket(wsUrl);
                socket = ws;

                ws.onopen = () => {
                    if (gen !== streamGeneration || isPageUnloading) {
                        if (socket === ws) socket = null;
                        closeSocketSafely(ws);
                        return;
                    }
                    reconnectDelay = 1000;
                };

                ws.onmessage = (e) => {
                    if (gen !== streamGeneration || isPageUnloading) return;
                    try {
                        const msg = JSON.parse(e.data);
                        if (msg.event === "history" && Array.isArray(msg.data)) {
                            terminal.innerHTML = "";
                            appendLines(terminal, msg.data);
                        } else if (msg.event === "line" && msg.data) {
                            appendLines(terminal, [msg.data]);
                        }
                    } catch (_) {}
                };

                ws.onerror = () => {
                    if (gen !== streamGeneration || isPageUnloading) return;
                    const openState = typeof WebSocket !== "undefined" ? WebSocket.OPEN : 1;
                    if (ws.readyState === openState) {
                        try { ws.close(); } catch (_) {}
                    }
                };

                ws.onclose = (e) => {
                    if (socket === ws) socket = null;
                    if (gen !== streamGeneration || isPageUnloading) return;
                    if (e.code === 4401 || e.code === 1008) return;
                    if (!eventSource) {
                        connectSSE();
                    }
                };
            } catch (_) {
                connectSSE();
            }
        }

        connect();
    }

    function setupListeners() {
        ui.bindActions({
            [`${prefix}.prereleaseToggle`]: (e) => {
                localStorage.setItem(`${storagePrefix}_include_prerelease`, e.target.checked);
                loadInfo();
            },
            [`${prefix}.restartBtn`]: async () => {
                const res = await apiFetch(`${apiBase}/action`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ action: "restart" }),
                });
                if (res && res.success) {
                    showToast(t(i18n.restarted));
                    if (reloadOnRestart) loadInfo();
                } else {
                    showToast((res && (res.msg || res.error)) || t("core_action_error", "Ошибка при перезапуске ядра"), "error");
                    loadInfo();
                }
            },
            [`${prefix}.stopBtn`]: async (e) => {
                const btn = e.currentTarget;
                const action = btn.getAttribute("data-action") || "stop";
                const res = await apiFetch(`${apiBase}/action`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ action }),
                });
                if (res && res.success) {
                    if (action === "stop") {
                        showToast(t(i18n.stoppedToast), "info");
                    } else {
                        showToast(t(i18n.startedToast));
                    }
                    loadInfo();
                } else {
                    showToast((res && (res.msg || res.error)) || t("core_action_error", "Ошибка управления ядром"), "error");
                    loadInfo();
                }
            },
            [`${prefix}.updateBtn`]: async (e) => {
                const updateBtn = e.currentTarget;
                const url = updateBtn.getAttribute("data-url");
                if (!url) return;

                updateBtn.disabled = true;
                updateBtn.innerText = t(i18n.updating || "core_btn_updating");
                showToast(t(i18n.updateStarted), "info");

                const res = await apiFetch(`${apiBase}/update`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ download_url: url }),
                });
                if (res && res.success) {
                    showToast(t(i18n.updateSuccess).replace("{version}", res.version));
                } else {
                    showToast(res ? res.msg : t(i18n.updateError), "error");
                }
                loadInfo();
            },
            [`${prefix}.clearLogsBtn`]: async () => {
                const res = await apiFetch(`${apiBase}/logs/clear`, { method: "POST" });
                if (res && res.success) {
                    const terminal = ui.el(`${prefix}.logsTerminal`);
                    if (terminal) terminal.innerHTML = "";
                    showToast(t("logs_cleared"));
                } else {
                    showToast(t("logs_clear_error"), "error");
                }
            },
            [`${prefix}.copyLogsBtn`]: () => {
                const terminal = ui.el(`${prefix}.logsTerminal`);
                if (!terminal) return;
                const p = navigator.clipboard && navigator.clipboard.writeText
                    ? navigator.clipboard.writeText(terminal.innerText)
                    : Promise.reject(new Error("Clipboard unavailable"));
                p.then(() => {
                    showToast(t("logs_copied"));
                }).catch(() => {
                    showToast(t("logs_copy_error"), "error");
                });
            },
        });
    }

    return {
        loadInfo,
        loadLogs,
        startLogsStream,
        stopLogsStream,
        setupListeners,
    };
}
