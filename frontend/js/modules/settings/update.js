import { apiFetch } from "../../api.js";
import { showToast, showConfirmDialog } from "../../ui.js";
import { t, tHtml } from "../../i18n.js";
import { ui } from "../../../facade/index.js";

let latestUpdateData = null;
let latestCoreData = null;
let currentUpdateChannel = "stable";
let coreProgressPollInterval = null;
let isApplyingPanelUpdate = false;
let panelUpdatePollTimer = null;
let panelUpdateBaselineVersion = "";

export function formatVersionDisplay(ver) {
    if (!ver) return "";
    const trimmed = String(ver).trim();
    if (!trimmed) return "";
    const isTextOnly = /^(не|not|установлен|installed|unknown|latest)/i.test(trimmed);
    if (isTextOnly || trimmed.includes("dev")) {
        return trimmed;
    }
    const stripped = trimmed.replace(/^v+/i, "");
    return stripped ? `v${stripped}` : "";
}

function setAlertBannerContent(alertEl, iconClass, text) {
    if (!alertEl) return;
    alertEl.textContent = "";
    const icon = document.createElement("i");
    icon.className = iconClass;
    icon.style.fontSize = "16px";
    icon.style.marginRight = "8px";
    const span = document.createElement("span");
    span.textContent = text;
    alertEl.appendChild(icon);
    alertEl.appendChild(span);
}

function applyChannelUI(channel) {
    const norm = String(channel || "").trim().toLowerCase() === "beta" ? "beta" : "stable";
    currentUpdateChannel = norm;

    const radioStable = ui.el("settings.update.channelStableRadio");
    const radioBeta = ui.el("settings.update.channelBetaRadio");
    const cardStable = ui.el("settings.update.channelStableCard");
    const cardBeta = ui.el("settings.update.channelBetaCard");
    const badge = ui.el("settings.update.channelBadge");

    if (radioStable) radioStable.checked = norm === "stable";
    if (radioBeta) radioBeta.checked = norm === "beta";

    ui.setState("settings.update.channelStableCard", norm === "stable" ? "active" : "inactive");
    ui.setState("settings.update.channelBetaCard", norm === "beta" ? "active" : "inactive");
    ui.setState(
        "settings.update.channelBadge",
        norm === "beta" ? "prerelease" : "stable",
        { text: norm === "beta" ? t("update_channel_badge_beta") : t("update_channel_badge_stable") }
    );
}

export async function loadUpdateChannel() {
    try {
        const res = await apiFetch("/api/system/settings/update/channel");
        if (res && res.success && res.channel) {
            applyChannelUI(res.channel);
            return res.channel;
        }
    } catch (e) {
        console.debug("Failed to load update channel:", e);
    }
    return currentUpdateChannel;
}

function renderCoreProgress(prog) {
    if (!prog) return;

    const fillEl = ui.el("settings.update.coreProgressBarFill");
    const pctEl = ui.el("settings.update.coreProgressPct");
    const stageEl = ui.el("settings.update.coreProgressStageText");
    const bytesEl = ui.el("settings.update.coreProgressBytesVal");
    const speedEl = ui.el("settings.update.coreProgressSpeedVal");
    const etaEl = ui.el("settings.update.coreProgressEtaVal");

    const pct = Math.max(0, Math.min(100, Math.round(prog.percent || 0)));
    if (fillEl) fillEl.style.width = `${pct}%`;
    if (pctEl) pctEl.innerText = `${pct}%`;
    if (stageEl && prog.stage) stageEl.innerText = prog.stage;

    if (bytesEl) {
        if (prog.total_bytes && prog.total_bytes > 0) {
            const dlMb = ((prog.downloaded_bytes || 0) / (1024 * 1024)).toFixed(1);
            const totMb = (prog.total_bytes / (1024 * 1024)).toFixed(1);
            bytesEl.innerText = `${dlMb} / ${totMb} MB`;
        } else if (prog.downloaded_bytes > 0) {
            const dlMb = (prog.downloaded_bytes / (1024 * 1024)).toFixed(1);
            bytesEl.innerText = `${dlMb} MB`;
        }
    }

    if (speedEl && prog.speed) speedEl.innerText = prog.speed;
    if (etaEl && prog.eta) etaEl.innerText = prog.eta;
}

function startCoreProgressPolling() {
    if (coreProgressPollInterval) clearInterval(coreProgressPollInterval);
    coreProgressPollInterval = setInterval(async () => {
        try {
            const prog = await apiFetch("/api/system/settings/update/core/progress");
            if (prog && prog.active) {
                renderCoreProgress(prog);
            }
        } catch (e) {
            // ignore
        }
    }, 250);
}

function stopCoreProgressPolling() {
    if (coreProgressPollInterval) {
        clearInterval(coreProgressPollInterval);
        coreProgressPollInterval = null;
    }
}

async function checkActiveCoreProgress() {
    try {
        const prog = await apiFetch("/api/system/settings/update/core/progress");
        if (prog && prog.active) {
            const feedbackEl = ui.el("settings.update.coreInstallFeedback");
            const alertEl = ui.el("settings.update.coreInstallAlert");
            const progressBox = ui.el("settings.update.coreInstallProgressContainer");
            const btnApply = ui.el("settings.update.applyCoreUpdateBtn");
            const btnReinstall = ui.el("settings.update.reinstallCoreBtn");

            if (btnApply) btnApply.disabled = true;
            if (btnReinstall) btnReinstall.disabled = true;
            if (feedbackEl) feedbackEl.style.display = "block";
            if (alertEl) alertEl.style.display = "none";
            if (progressBox) progressBox.style.display = "block";
            renderCoreProgress(prog);
            startCoreProgressPolling();
        }
    } catch (e) {
        // ignore
    }
}

function updateUnifiedBadges() {
    const hasAnyUpdate = Boolean(
        latestUpdateData?.has_update || latestCoreData?.has_update || latestCoreData?.restart_required
    );
    const badgeState = hasAnyUpdate ? "available" : "hidden";

    ui.setState("nav.settingsUpdateBadge", badgeState);
    ui.setVisible("nav.settingsUpdateBadge", hasAnyUpdate, { display: "inline-flex" });
    ui.setState("settings.navUpdateBadge", badgeState);
    ui.setVisible("settings.navUpdateBadge", hasAnyUpdate, { display: "inline-flex" });
}

// ============================================================================
// PANEL UPDATE
// ============================================================================

export async function checkPanelUpdates(force = false) {
    try {
        const icon = ui.el("settings.update.checkPanelUpdateIcon");
        if (icon) icon.classList.add("fa-spin");

        const res = await apiFetch(`/api/system/settings/update/check?force=${force}`);
        if (icon) icon.classList.remove("fa-spin");

        if (res) {
            latestUpdateData = res;
            renderUpdateUI(res);
            updateUnifiedBadges();
            return res;
        }
    } catch (e) {
        console.error("Failed to check panel updates:", e);
    }
    return null;
}

function renderUpdateUI(data) {
    if (data.channel) {
        applyChannelUI(data.channel);
    }

    const statusBadge = ui.el("settings.update.panelStatusBadge");
    const currentVerEl = ui.el("settings.update.panelCurrentVersion");
    const latestVerEl = ui.el("settings.update.panelLatestVersion");
    const alertBox = ui.el("settings.update.panelAlertBox");
    const alertTitle = ui.el("settings.update.panelAlertTitle");
    const alertDesc = ui.el("settings.update.panelAlertDesc");
    const releaseNotesBox = ui.el("settings.update.panelReleaseNotesContainer");
    const releaseNotesContent = ui.el("settings.update.panelReleaseNotesContent");
    const btnApply = ui.el("settings.update.applyPanelUpdateBtn");
    const btnApplyText = ui.el("settings.update.applyPanelUpdateText");
    const githubLink = ui.el("settings.update.openGithubReleaseBtn");

    if (currentVerEl && data.current_version) {
        currentVerEl.innerText = formatVersionDisplay(data.current_version);
    }
    if (latestVerEl && data.latest_version) {
        latestVerEl.innerText = formatVersionDisplay(data.latest_version);
    }

    if (githubLink && data.release_url) {
        githubLink.href = data.release_url;
    }

    if (data.has_update) {
        const isPre = Boolean(data.is_prerelease);
        const latestVerText = formatVersionDisplay(data.latest_version);
        ui.setState(
            "settings.update.panelStatusBadge",
            isPre ? "update_beta" : "update_available",
            {
                text: isPre
                    ? t("update_panel_badge_beta", { ver: latestVerText })
                    : t("update_panel_badge_avail", { ver: latestVerText }),
            }
        );

        ui.setState("settings.update.panelAlertBox", isPre ? "beta" : "danger");
        ui.show("settings.update.panelAlertBox", { display: "block" });
        ui.setState("settings.update.panelAlertTitle", isPre ? "beta" : "danger", {
            text: isPre
                ? t("update_panel_alert_beta", { ver: latestVerText })
                : t("update_panel_alert_avail", { ver: latestVerText }),
        });
        if (alertDesc) {
            alertDesc.innerText = isPre
                ? t("update_panel_desc_beta")
                : t("update_panel_desc_avail");
        }

        if (data.release_notes && releaseNotesBox && releaseNotesContent) {
            releaseNotesContent.innerText = data.release_notes;
            ui.show("settings.update.panelReleaseNotesContainer", { display: "block" });
        } else if (releaseNotesBox) {
            ui.hide("settings.update.panelReleaseNotesContainer");
        }

        if (btnApply) {
            ui.show("settings.update.applyPanelUpdateBtn", { display: "inline-flex" });
            if (data.update_in_progress) {
                isApplyingPanelUpdate = true;
                startPanelUpdatePolling(btnApply, data.latest_version || "");
            } else {
                btnApply.disabled = false;
                if (btnApplyText) btnApplyText.innerText = t("update_panel_btn_apply", { ver: latestVerText });
            }
        }
    } else {
        ui.setState("settings.update.panelStatusBadge", "up_to_date", {
            text: t("update_panel_badge_uptodate"),
        });

        ui.hide("settings.update.panelAlertBox");
        ui.hide("settings.update.panelReleaseNotesContainer");
        ui.hide("settings.update.applyPanelUpdateBtn");
    }
}

function setPanelApplyButtonBusy(btnApply) {
    if (!btnApply) return;
    btnApply.disabled = true;
    btnApply.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> <span>${tHtml("update_panel_in_progress")}</span>`;
}

function startPanelUpdatePolling(btnApply, targetVer) {
    if (!panelUpdateBaselineVersion && latestUpdateData?.current_version) {
        panelUpdateBaselineVersion = String(latestUpdateData.current_version);
    }
    setPanelApplyButtonBusy(btnApply);
    if (panelUpdatePollTimer) return;

    let attempts = 0;
    const maxAttempts = 150;
    panelUpdatePollTimer = setInterval(async () => {
        attempts++;
        try {
            const check = await fetch(`/api/system/settings/update/check?force=true&t=${Date.now()}`);
            if (check.ok) {
                const checkData = await check.json();
                const inProgress = Boolean(checkData?.update_in_progress);
                const versionChanged = Boolean(
                    panelUpdateBaselineVersion &&
                    checkData?.current_version &&
                    checkData.current_version !== panelUpdateBaselineVersion
                );
                const targetReached = Boolean(
                    !inProgress &&
                    checkData &&
                    (checkData.current_version === targetVer || versionChanged || !checkData.has_update)
                );
                if (targetReached) {
                    clearInterval(panelUpdatePollTimer);
                    panelUpdatePollTimer = null;
                    isApplyingPanelUpdate = false;
                    showToast(t("update_panel_done_reload", { ver: formatVersionDisplay(checkData.current_version) }), "success");
                    setTimeout(() => window.location.reload(), 1500);
                    return;
                }
            }
        } catch (e) {
            // Container may be restarting
        }
        if (attempts >= maxAttempts) {
            clearInterval(panelUpdatePollTimer);
            panelUpdatePollTimer = null;
            isApplyingPanelUpdate = false;
            showToast(t("update_panel_still_running_toast"), "info");
        }
    }, 2500);
}

// ============================================================================
// SENTINEL-CORE ENGINE UPDATE & REINSTALL
// ============================================================================

export async function checkCoreUpdates(force = false) {
    try {
        const icon = ui.el("settings.update.checkCoreUpdateIcon");
        if (icon) icon.classList.add("fa-spin");

        const res = await apiFetch(`/api/system/settings/update/core/check?force=${force}`);
        if (icon) icon.classList.remove("fa-spin");

        if (res) {
            latestCoreData = res;
            renderCoreUI(res);
            updateUnifiedBadges();
            await checkActiveCoreProgress();
            return res;
        }
    } catch (e) {
        console.error("Failed to check Sentinel core updates:", e);
    }
    return null;
}

function renderCoreUI(data) {
    if (data.channel) {
        applyChannelUI(data.channel);
    }

    const statusBadge = ui.el("settings.update.coreStatusBadge");
    const currentVerEl = ui.el("settings.update.coreCurrentVersion");
    const loadedNoteEl = ui.el("settings.update.coreLoadedVersionNote");
    const restartBox = ui.el("settings.update.coreRestartRequiredBox");
    const restartDesc = ui.el("settings.update.coreRestartRequiredDesc");
    const latestVerEl = ui.el("settings.update.coreLatestVersion");
    const alertBox = ui.el("settings.update.coreAlertBox");
    const alertTitle = ui.el("settings.update.coreAlertTitle");
    const alertDesc = ui.el("settings.update.coreAlertDesc");
    // Targets "sentinel-core-version-select" via the unified facade descriptor
    const selectEl = ui.el("settings.update.coreVersionSelect");
    const btnApply = ui.el("settings.update.applyCoreUpdateBtn");
    const btnApplyText = ui.el("settings.update.applyCoreUpdateText");
    const githubLink = ui.el("settings.update.openCoreGithubBtn");

    if (currentVerEl && data.current_version) {
        currentVerEl.innerText = formatVersionDisplay(data.current_version);
    }
    if (loadedNoteEl) {
        if (data.loaded_version) {
            ui.setState("settings.update.coreLoadedVersionNote", data.restart_required ? "warning" : "muted", {
                text: t("update_core_ram_loaded", { ver: formatVersionDisplay(data.loaded_version) }),
            });
            ui.show("settings.update.coreLoadedVersionNote", { display: "block" });
        } else if (data.is_installed) {
            ui.setState("settings.update.coreLoadedVersionNote", "muted", {
                text: t("update_core_ram_unloaded"),
            });
            ui.show("settings.update.coreLoadedVersionNote", { display: "block" });
        } else {
            ui.hide("settings.update.coreLoadedVersionNote");
        }
    }

    if (restartBox) {
        if (data.restart_required) {
            restartBox.style.display = "block";
            if (restartDesc) {
                restartDesc.innerText = t("update_core_restart_desc", {
                    diskVer: formatVersionDisplay(data.current_version),
                    ramVer: formatVersionDisplay(data.loaded_version || t("update_core_prev_version")),
                });
            }
        } else {
            restartBox.style.display = "none";
        }
    }

    if (latestVerEl && data.latest_version) {
        latestVerEl.innerText = formatVersionDisplay(data.latest_version);
    }

    if (githubLink && data.release_url) {
        githubLink.href = data.release_url;
    }

    // Populate dropdown with releases filtered by active channel
    if (selectEl) {
        const currentSelected = selectEl.value;
        const rels = Array.isArray(data.releases) ? data.releases : [];
        selectEl.innerHTML = "";

        if (rels.length > 0) {
            const optDefault = document.createElement("option");
            optDefault.value = "";
            if (data.channel === "beta" && data.latest_is_prerelease) {
                optDefault.text = t("update_core_select_latest_beta", { ver: data.latest_version });
            } else {
                optDefault.text = t("update_core_select_latest_stable", { ver: data.stable_version || data.latest_version });
            }
            selectEl.appendChild(optDefault);

            rels.forEach(r => {
                const opt = document.createElement("option");
                opt.value = r.tag;
                const preLabel = r.prerelease ? " [Beta / Pre-release]" : "";
                opt.text = `${r.tag}${preLabel} — ${r.name || r.tag}`;
                selectEl.appendChild(opt);
            });

            const stillAvailable = rels.some(r => r.tag === currentSelected);
            selectEl.value = stillAvailable ? currentSelected : "";
        } else {
            const optEmpty = document.createElement("option");
            optEmpty.value = "";
            optEmpty.text = data.channel === "beta"
                ? t("update_core_releases_not_found")
                : t("update_core_no_stable_releases");
            selectEl.appendChild(optEmpty);
        }
    }

    if (data.has_update) {
        const isPre = Boolean(data.latest_is_prerelease);
        const latestCoreText = formatVersionDisplay(data.latest_version);
        ui.setState(
            "settings.update.coreStatusBadge",
            isPre ? "update_beta" : "update_available",
            {
                text: isPre
                    ? t("update_core_badge_beta", { ver: latestCoreText })
                    : t("update_core_badge_avail", { ver: latestCoreText }),
            }
        );

        ui.setState("settings.update.coreAlertBox", isPre ? "beta" : "danger");
        ui.show("settings.update.coreAlertBox", { display: "block" });
        ui.setState("settings.update.coreAlertTitle", isPre ? "beta" : "danger", {
            text: isPre
                ? t("update_core_alert_beta", { ver: latestCoreText })
                : t("update_core_alert_avail", { ver: latestCoreText }),
        });
        if (alertDesc) {
            alertDesc.innerText = isPre
                ? t("update_core_desc_beta")
                : t("update_core_desc_avail");
        }

        if (btnApply) {
            ui.show("settings.update.applyCoreUpdateBtn", { display: "inline-flex" });
            if (btnApplyText) btnApplyText.innerText = t("update_core_btn_apply", { ver: latestCoreText });
        }
    } else {
        ui.setState("settings.update.coreStatusBadge", "up_to_date", { text: t("update_core_badge_uptodate") });
        ui.hide("settings.update.coreAlertBox");
        ui.hide("settings.update.applyCoreUpdateBtn");
    }

    updateSelectedReleaseNotes();
}

function updateSelectedReleaseNotes() {
    const selectEl = ui.el("settings.update.coreVersionSelect");
    const notesBox = ui.el("settings.update.coreReleaseNotesContainer");
    const notesContent = ui.el("settings.update.coreReleaseNotesContent");
    const tagInfo = ui.el("settings.update.coreSelectedTagInfo");

    if (!selectEl || !notesBox || !notesContent || !latestCoreData) return;

    const selectedTag = selectEl.value;
    const release = latestCoreData.releases?.find(r => r.tag === selectedTag)
        || latestCoreData.releases?.[0];

    if (release && release.body) {
        notesContent.innerText = release.body;
        notesBox.style.display = "block";
    } else {
        notesBox.style.display = "none";
    }

    if (tagInfo) {
        tagInfo.innerText = release ? t("update_core_published_at", { date: new Date(release.published_at).toLocaleDateString() }) : "";
    }
}

async function waitForPanelRestartAndReloadCore() {
    const feedbackEl = ui.el("settings.update.coreInstallFeedback");
    const alertEl = ui.el("settings.update.coreInstallAlert");
    const progressBox = ui.el("settings.update.coreInstallProgressContainer");
    const btnRestart = ui.el("settings.update.restartPanelAfterCoreBtn");
    const btnApply = ui.el("settings.update.applyCoreUpdateBtn");
    const btnReinstall = ui.el("settings.update.reinstallCoreBtn");

    if (btnRestart) btnRestart.disabled = true;
    if (btnApply) btnApply.disabled = true;
    if (btnReinstall) btnReinstall.disabled = true;

    if (feedbackEl) ui.show("settings.update.coreInstallFeedback", { display: "block" });
    if (progressBox) ui.hide("settings.update.coreInstallProgressContainer");
    if (alertEl) {
        ui.setState("settings.update.coreInstallAlert", "info");
        ui.show("settings.update.coreInstallAlert", { display: "flex" });
        setAlertBannerContent(
            alertEl,
            "fa-solid fa-spinner fa-spin",
            t("update_panel_restarting_ram")
        );
    }

    await new Promise(r => setTimeout(r, 2200));

    let recovered = false;
    for (let attempt = 0; attempt < 30; attempt++) {
        try {
            const resp = await fetch(`/api/system/settings/update/core/check?force=true&t=${Date.now()}`, {
                credentials: "same-origin",
                cache: "no-store",
            });
            if (resp.ok) {
                const checkData = await resp.json();
                if (checkData && checkData.success) {
                    recovered = true;
                    latestCoreData = checkData;
                    renderCoreUI(checkData);
                    updateUnifiedBadges();

                    const loadedTxt = checkData.loaded_version || checkData.current_version || "";
                    if (alertEl) {
                        if (checkData.restart_required) {
                            ui.setState("settings.update.coreInstallAlert", "warning");
                            setAlertBannerContent(
                                alertEl,
                                "fa-solid fa-triangle-exclamation",
                                t("update_panel_restarted_old_ram")
                            );
                        } else {
                            ui.setState("settings.update.coreInstallAlert", "success");
                            setAlertBannerContent(
                                alertEl,
                                "fa-solid fa-circle-check",
                                t("update_panel_restarted_new_ram", { ver: loadedTxt })
                            );
                            showToast(t("update_core_active_toast", { ver: loadedTxt }), "success");
                        }
                    }
                    await checkPanelUpdates(true);
                    break;
                }
            }
        } catch (e) {
            // Panel process is restarting; continue polling
        }
        await new Promise(r => setTimeout(r, 1500));
    }

    if (!recovered) {
        if (alertEl) {
            ui.setState("settings.update.coreInstallAlert", "warning");
            setAlertBannerContent(
                alertEl,
                "fa-solid fa-rotate",
                t("update_restart_taking_longer")
            );
        }
        setTimeout(() => window.location.reload(), 1500);
    }

    if (btnRestart) btnRestart.disabled = false;
    if (btnApply) btnApply.disabled = false;
    if (btnReinstall) btnReinstall.disabled = false;
}

async function executeCoreInstallation(targetVersion, force = false) {
    const feedbackEl = ui.el("settings.update.coreInstallFeedback");
    const alertEl = ui.el("settings.update.coreInstallAlert");
    const progressBox = ui.el("settings.update.coreInstallProgressContainer");
    const titleEl = ui.el("settings.update.coreProgressTitle");
    const btnApply = ui.el("settings.update.applyCoreUpdateBtn");
    const btnReinstall = ui.el("settings.update.reinstallCoreBtn");

    if (btnApply) btnApply.disabled = true;
    if (btnReinstall) btnReinstall.disabled = true;

    if (feedbackEl) feedbackEl.style.display = "block";
    if (alertEl) alertEl.style.display = "none";
    if (progressBox) {
        progressBox.style.display = "block";
        if (titleEl) {
            titleEl.innerText = force
                ? t("update_core_progress_reinstall")
                : t("update_core_progress_update");
        }
        renderCoreProgress({
            percent: 0,
            stage: t("update_stage_preparing"),
            downloaded_bytes: 0,
            total_bytes: 0,
            speed: "0.0 KB/s",
            eta: "--",
        });
    }

    startCoreProgressPolling();

    let waitForRestart = false;
    try {
        const res = await apiFetch("/api/system/settings/update/core/apply", {
            method: "POST",
            body: JSON.stringify({
                version: targetVersion,
                force: force,
                channel: currentUpdateChannel
            })
        });

        stopCoreProgressPolling();

        if (res && res.success) {
            renderCoreProgress({
                percent: 100,
                stage: t("update_stage_finished"),
            });
            await new Promise(r => setTimeout(r, 600));

            showToast(res.msg || t(force ? "update_core_reinstalled_toast" : "update_core_updated_toast"), "success");
            if (res.restarting) {
                waitForRestart = true;
                await waitForPanelRestartAndReloadCore();
            } else {
                if (progressBox) ui.hide("settings.update.coreInstallProgressContainer");
                if (alertEl) {
                    ui.setState("settings.update.coreInstallAlert", "success");
                    ui.show("settings.update.coreInstallAlert", { display: "flex" });
                    setAlertBannerContent(
                        alertEl,
                        "fa-solid fa-circle-check",
                        res.msg || t("update_core_installed_fallback")
                    );
                }
                await checkCoreUpdates(true);
            }
        } else {
            showToast(res?.msg || t("update_core_install_fail_toast"), "error");
            if (progressBox) ui.hide("settings.update.coreInstallProgressContainer");
            if (alertEl) {
                ui.setState("settings.update.coreInstallAlert", "error");
                ui.show("settings.update.coreInstallAlert", { display: "flex" });
                setAlertBannerContent(
                    alertEl,
                    "fa-solid fa-triangle-exclamation",
                    res?.msg || t("update_core_install_fail_banner")
                );
            }
        }
    } catch (err) {
        stopCoreProgressPolling();
        console.error("Execute core installation error:", err);
        showToast(t("update_core_net_error_toast"), "error");
        if (progressBox) ui.hide("settings.update.coreInstallProgressContainer");
        if (alertEl) {
            ui.setState("settings.update.coreInstallAlert", "error");
            ui.show("settings.update.coreInstallAlert", { display: "flex" });
            setAlertBannerContent(
                alertEl,
                "fa-solid fa-triangle-exclamation",
                t("update_error_prefix", { error: err.message || err })
            );
        }
    } finally {
        if (!waitForRestart) {
            if (btnApply) btnApply.disabled = false;
            if (btnReinstall) btnReinstall.disabled = false;
        }
    }
}

// ============================================================================
// LISTENERS SETUP
// ============================================================================

export function setupUpdateListeners() {
    // 0. Update Channel Switcher
    loadUpdateChannel();
    ui.on("settings.update.channelRadios", "change", async (ev) => {
        const newChannel = ev.target.value === "beta" ? "beta" : "stable";
        const prevChannel = currentUpdateChannel;
        applyChannelUI(newChannel);

        try {
            const res = await apiFetch("/api/system/settings/update/channel", {
                method: "POST",
                body: JSON.stringify({ channel: newChannel })
            });
            if (res && res.success) {
                ui.setValue("settings.update.coreVersionSelect", "");
                showToast(res.msg || t("update_channel_updated_toast"), "success");
                await Promise.all([checkPanelUpdates(true), checkCoreUpdates(true)]);
            } else {
                applyChannelUI(prevChannel);
                showToast(res?.msg || t("update_channel_change_fail_toast"), "error");
            }
        } catch (e) {
            applyChannelUI(prevChannel);
            showToast(t("update_channel_save_error_toast"), "error");
        }
    });

    // Manual Panel Restart button when new core sits on disk
    const btnRestartAfterCore = ui.el("settings.update.restartPanelAfterCoreBtn");
    if (btnRestartAfterCore) {
        btnRestartAfterCore.addEventListener("click", async () => {
            const confirmed = await showConfirmDialog({
                title: t("update_restart_modal_title"),
                message: t("update_restart_modal_msg"),
                type: "warning",
                icon: "fa-solid fa-power-off",
                okText: t("update_restart_modal_ok"),
                cancelText: t("btn_cancel")
            });
            if (!confirmed) return;

            btnRestartAfterCore.disabled = true;
            try {
                const res = await apiFetch("/api/system/settings/panel/restart", { method: "POST" });
                if (res && res.success) {
                    showToast(res.msg || t("update_restarting_toast"), "info");
                    if (res.restarting) {
                        await waitForPanelRestartAndReloadCore();
                    } else {
                        await checkCoreUpdates(true);
                    }
                } else {
                    showToast(res?.msg || t("update_restart_init_fail"), "error");
                }
            } catch (e) {
                showToast(t("update_restart_send_fail"), "error");
            } finally {
                btnRestartAfterCore.disabled = false;
            }
        });
    }

    // 1. Panel Check
    ui.on("settings.update.checkPanelUpdateBtn", "click", async () => {
        showToast(t("update_panel_checking_toast"), "info");
        const res = await checkPanelUpdates(true);
        if (res && res.has_update) {
            showToast(t("update_panel_new_ver_toast", { ver: formatVersionDisplay(res.latest_version) }), "success");
        } else if (res && res.success) {
            showToast(t("update_panel_latest_toast"), "success");
        } else {
            showToast(t("update_github_info_fail"), "error");
        }
    });

    // 2. Panel Apply
    const btnApply = ui.el("settings.update.applyPanelUpdateBtn");
    if (btnApply) {
        btnApply.addEventListener("click", async () => {
            if (isApplyingPanelUpdate || btnApply.disabled) return;
            const rawTargetVer = latestUpdateData?.latest_version || "";
            const targetVer = formatVersionDisplay(rawTargetVer) || rawTargetVer;
            const confirmed = await showConfirmDialog({
                title: t("update_panel_modal_title"),
                message: t("update_panel_modal_msg", { ver: targetVer }),
                type: "warning",
                icon: "fa-solid fa-cloud-arrow-down",
                okText: t("update_panel_btn_apply", { ver: targetVer }),
                cancelText: t("btn_cancel")
            });

            if (!confirmed || isApplyingPanelUpdate) return;

            isApplyingPanelUpdate = true;
            panelUpdateBaselineVersion = String(latestUpdateData?.current_version || "");
            setPanelApplyButtonBusy(btnApply);
            showToast(t("update_panel_started_toast"), "info");

            try {
                const res = await apiFetch("/api/system/settings/update/apply", {
                    method: "POST"
                });

                if (res && res.success) {
                    if (res.already_running) {
                        showToast(res.msg || t("update_panel_already_running_toast"), "info");
                    } else {
                        showToast(res.msg || t("update_initiated_toast"), "success");
                    }
                    setTimeout(() => startPanelUpdatePolling(btnApply, rawTargetVer), 4000);
                } else {
                    isApplyingPanelUpdate = false;
                    showToast(res?.msg || t("update_start_fail"), "error");
                    btnApply.disabled = false;
                    btnApply.innerHTML = `<i class="fa-solid fa-bolt"></i> <span>${tHtml("update_panel_btn_apply", { ver: targetVer })}</span>`;
                }
            } catch (err) {
                isApplyingPanelUpdate = false;
                console.error("Apply update error:", err);
                showToast(t("update_send_cmd_error"), "error");
                btnApply.disabled = false;
                btnApply.innerHTML = `<i class="fa-solid fa-bolt"></i> <span>${tHtml("update_panel_btn_apply", { ver: targetVer })}</span>`;
            }
        });
    }

    // 3. Core Check
    ui.on("settings.update.checkCoreUpdateBtn", "click", async () => {
        showToast(t("update_core_checking_toast"), "info");
        const res = await checkCoreUpdates(true);
        if (res && res.has_update) {
            showToast(t("update_core_new_ver_toast", { ver: formatVersionDisplay(res.latest_version) }), "success");
        } else if (res && res.success) {
            showToast(t("update_core_latest_toast"), "success");
        } else {
            showToast(t("update_core_check_fail"), "error");
        }
    });

    // 4. Core Version Selector
    ui.on("settings.update.coreVersionSelect", "change", () => {
        updateSelectedReleaseNotes();
    });

    // 5. Core Apply (Update)
    ui.on("settings.update.applyCoreUpdateBtn", "click", async () => {
        const selectedVer = ui.getValue("settings.update.coreVersionSelect") || latestCoreData?.latest_version || "";
        const rawDisplayVer = selectedVer || latestCoreData?.latest_version || "latest";
        const displayVer = formatVersionDisplay(rawDisplayVer) || rawDisplayVer;

        const confirmed = await showConfirmDialog({
            title: t("update_core_modal_title"),
            message: t("update_core_modal_msg", { ver: displayVer }),
            type: "info",
            icon: "fa-solid fa-microchip",
            okText: t("update_core_btn_apply", { ver: displayVer }),
            cancelText: t("btn_cancel")
        });

        if (!confirmed) return;
        await executeCoreInstallation(selectedVer, false);
    });

    // 6. Core Reinstall
    ui.on("settings.update.reinstallCoreBtn", "click", async () => {
        const currVer = latestCoreData?.current_version || "";
        const isValidCurrSemver = /^v?\d+\.\d+/.test(currVer.trim());
        const selectedVer = ui.getValue("settings.update.coreVersionSelect") || (isValidCurrSemver ? currVer : "") || latestCoreData?.latest_version || "";
        const cleanTarget = /^v?\d+\.\d+/.test(selectedVer.trim()) ? selectedVer.trim() : "";
        const displayVer = cleanTarget ? formatVersionDisplay(cleanTarget) : t("update_core_latest_genitive");

        const confirmed = await showConfirmDialog({
            title: t("update_core_reinstall_modal_title"),
            message: t("update_core_reinstall_modal_msg", { ver: displayVer }),
            type: "warning",
            icon: "fa-solid fa-rotate-right",
            okText: t("update_core_reinstall_ok", { ver: displayVer }),
            cancelText: t("btn_cancel")
        });

        if (!confirmed) return;
        await executeCoreInstallation(cleanTarget, true);
    });
}
