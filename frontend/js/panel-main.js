import { apiFetch } from "./api.js";
import { showToast } from "./ui.js";
import { t } from "./i18n.js";
import { ui } from "../facade/index.js";
import { switchTab } from "./modules/router.js";
import { ensureInboundsReady, ensureClientsReady } from "./modules/tab_loaders.js";
import { openGlobalTrafficDetailsModal } from "./modules/dashboard/traffic_modal.js";
import { initServerMascot } from "./modules/dashboard/metrics.js";

export async function initPanel() {
    // Expose lazy-backed handlers on window scope for HTML templates and row callbacks
    window.openClientsModal = async (inboundId) => {
        const mod = await ensureClientsReady();
        return mod.openClientsModal(inboundId);
    };
    window.deleteInbound = async (id) => {
        const mod = await ensureInboundsReady();
        return mod.deleteInbound(id);
    };
    window.toggleInbound = async (id, state) => {
        const mod = await ensureInboundsReady();
        return mod.toggleInbound(id, state);
    };
    window.openEditInboundModal = async (id) => {
        const mod = await ensureInboundsReady();
        return mod.openEditInboundModal(id);
    };
    window.openGlobalTrafficDetailsModal = openGlobalTrafficDetailsModal;

    setupAuthorizedEventListeners();
    initServerMascot();

    const initialDataPromise = switchTab("dashboard");

    // Загружаем имя администратора для отображения в сайдбаре
    const settingsPromise = (async () => {
        try {
            const res = await apiFetch("/api/settings");
            if (res && res.admin_username) {
                ui.setText("nav.usernameDisplay", res.admin_username);
            }
        } catch (e) {
            console.error("Failed to load admin username", e);
        }
    })();

    await Promise.all([initialDataPromise, settingsPromise]);
}

function setupAuthorizedEventListeners() {
    ui.on("nav.items", "click", (e) => {
        const item = e.currentTarget;
        switchTab(item.getAttribute("data-tab"));
    });

    ui.on("nav.logoutBtn", "click", async () => {
        await apiFetch("/api/logout", { method: "POST" });
        location.reload();
    });
    
    document.addEventListener("click", (e) => {
        const btn = e.target.closest(".copy-btn");
        if (!btn) return;
        
        e.preventDefault();
        const targetId = btn.getAttribute("data-target");
        const element = document.getElementById(targetId);
        if (!element) return;
        
        let textToCopy = "";
        if (element.tagName === "INPUT" || element.tagName === "TEXTAREA") {
            element.select();
            textToCopy = element.value;
        } else {
            textToCopy = element.innerText || element.textContent;
        }
        
        if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(textToCopy);
        } else {
            document.execCommand("copy");
        }
        showToast(t("copied_to_clipboard"));
    });
    
    document.addEventListener("click", (e) => {
        const closeBtn = e.target.closest ? e.target.closest(".close-modal-btn") : null;
        if (closeBtn) {
            const modal = closeBtn.closest(".modal");
            if (modal) ui.closeModalElement(modal);
        }

        const detailsBtn = e.target.closest ? e.target.closest("#btn-open-traffic-details, .open-traffic-details-btn") : null;
        if (detailsBtn) {
            openGlobalTrafficDetailsModal();
        }
    });

    // Check panel & core update badges lazily after dashboard interactive boot completes
    setTimeout(() => {
        import("./modules/settings/update.js")
            .then(({ checkPanelUpdates, checkCoreUpdates }) => {
                checkPanelUpdates();
                checkCoreUpdates();
            })
            .catch(() => {});
    }, 1500);
}

