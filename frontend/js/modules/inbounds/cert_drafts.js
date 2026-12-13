import { apiFetch, getCsrfToken } from "../../api.js";
import {
    registerPendingCertDrafts,
    unregisterPendingCertDrafts,
    getPendingCertDrafts,
    hasPendingCertDraft,
    clearPendingCertDrafts,
} from "./state.js";

export {
    registerPendingCertDrafts,
    unregisterPendingCertDrafts,
    getPendingCertDrafts,
    hasPendingCertDraft,
    clearPendingCertDrafts,
};

export function isManagedInboundCertPath(pathStr) {
    const normalized = String(pathStr || "").replace(/\\/g, "/");
    return normalized.includes("/certs/inbounds/");
}

export async function discardCertDraftPaths(paths = [], keepalive = false) {
    const clean = (Array.isArray(paths) ? paths : [])
        .map((p) => String(p || "").trim())
        .filter(Boolean);
    if (clean.length === 0) return;

    unregisterPendingCertDrafts(...clean);
    const bodyStr = JSON.stringify({ paths: clean });

    if (keepalive && typeof fetch === "function") {
        const headers = { "Content-Type": "application/json" };
        const csrf = getCsrfToken();
        if (csrf) headers["X-CSRF-Token"] = csrf;
        try {
            fetch("/api/inbounds/certs/discard-drafts", {
                method: "POST",
                headers,
                body: bodyStr,
                keepalive: true,
            }).catch(() => {});
        } catch (_err) {
            // Ignore unload transport failures; backend TTL GC sweeps remaining drafts
        }
        return;
    }

    await apiFetch("/api/inbounds/certs/discard-drafts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: bodyStr,
    });
}

export async function discardPendingInboundCertDrafts(keepalive = false) {
    const paths = getPendingCertDrafts();
    if (paths.length === 0) return;
    clearPendingCertDrafts();
    await discardCertDraftPaths(paths, keepalive);
}

let _unloadListenerRegistered = false;
if (!_unloadListenerRegistered && typeof window !== "undefined" && typeof window.addEventListener === "function") {
    _unloadListenerRegistered = true;
    const _onPageLeave = () => {
        if (getPendingCertDrafts().length > 0) {
            discardPendingInboundCertDrafts(true);
        }
    };
    window.addEventListener("pagehide", _onPageLeave);
    window.addEventListener("beforeunload", _onPageLeave);
}
