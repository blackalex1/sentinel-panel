import { loadInbounds as coreLoadInbounds, toggleInbound as coreToggleInbound, deleteInbound as coreDeleteInbound, renderInboundsList } from "./modules/inbounds/list.js";
import {
    editInboundId,
    setEditInboundId as formSetEditInboundId,
    handleInboundFormSubmit as formHandleInboundFormSubmit,
    openEditInboundModal as formOpenEditInboundModal,
    generateRandomPassword,
    switchInboundModalTab,
    originalClients,
} from "./modules/inbounds/core.js";
import {
    updateFormToggles as formUpdateFormToggles,
    handleProtocolChange as formHandleProtocolChange,
    populateInboundProtocolOptions,
    renderInboundSchemaForm,
} from "./modules/inbounds/toggles.js";
import { t } from "./i18n.js";
import { apiFetch } from "./api.js";
import { showToast } from "./ui.js";
import { ui } from "../facade/index.js";
import { discardPendingInboundCertDrafts } from "./modules/inbounds/cert_drafts.js";

export { editInboundId };
export function setEditInboundId(val) { return formSetEditInboundId(val); }
export function updateFormToggles() { return formUpdateFormToggles(); }
export function handleProtocolChange(proto) { return formHandleProtocolChange(proto); }
export async function handleInboundFormSubmit(e, loadInboundsCallback) { return await formHandleInboundFormSubmit(e, loadInboundsCallback); }
export async function openEditInboundModal(id) { return await formOpenEditInboundModal(id); }
export async function loadInbounds() { return await coreLoadInbounds(); }
export async function toggleInbound(id, state) { return await coreToggleInbound(id, state); }
export async function deleteInbound(id) { return await coreDeleteInbound(id); }

window.deleteInbound = deleteInbound;
window.toggleInbound = toggleInbound;
window.openEditInboundModal = openEditInboundModal;

export function setupInboundListeners(loadInboundsCallback) {
    ui.bindActions({
        "inboundModal.genPortBtn": async (e) => {
            const btn = e.currentTarget;
            btn.disabled = true;
            const res = await apiFetch("/api/system/free-port");
            btn.disabled = false;
            if (res && res.success) {
                ui.setValue("inboundModal.port", res.port);
            } else {
                showToast(res ? res.msg : t("toast_inbound_port_fail", "Не удалось подобрать свободный порт"), "error");
            }
        },
        "inboundModal.tabButtons": (e) => {
            const tabName = e.currentTarget.getAttribute("data-tab");
            switchInboundModalTab(tabName);
        },
        "inbounds.addBtn": async () => {
            await discardPendingInboundCertDrafts();
            setEditInboundId(null);
            originalClients.length = 0;

            ui.setDisabled("inboundModal.protocol", false);
            const form = ui.el("inboundModal.form");
            if (form) form.reset();

            await populateInboundProtocolOptions();

            ui.setText("inboundModal.title", t("inbounds_add_btn", "Создание подключения"));
            ui.setText("inboundModal.submitBtn", t("inbounds_add_btn", "Создать"));
            ui.setValue("inboundModal.jsonEditor", "");

            ui.setValue("inboundModal.protocol", "vless");
            await formHandleProtocolChange("vless");
            switchInboundModalTab("basic");

            ui.openModal("inboundModal.root");
        },
        "inboundModal.form": (e) => {
            handleInboundFormSubmit(e, loadInboundsCallback);
        },
    });

    ui.on("inboundModal.protocol", "change", (e) => formHandleProtocolChange(e.target.value));
    ui.on("inboundModal.core", "change", (e) => {
        const proto = String(ui.getValue("inboundModal.protocol") || "vless");
        return renderInboundSchemaForm(proto, {
            coreOverride: e.target.value,
            resetInvalidSelects: true,
        });
    });

    const inboundForm = ui.el("inboundModal.form");
    if (inboundForm) {
        inboundForm.addEventListener("input", (e) => {
            if (e.target && e.target.classList) e.target.classList.remove("input-invalid");
        });
        inboundForm.addEventListener("change", (e) => {
            if (e.target && e.target.classList) e.target.classList.remove("input-invalid");
        });
    }

    const inboundModalRoot = ui.el("inboundModal.root");
    if (inboundModalRoot && typeof MutationObserver === "function") {
        let wasActive = Boolean(inboundModalRoot.classList && inboundModalRoot.classList.contains("active"));
        const closeObserver = new MutationObserver(() => {
            const isActive = Boolean(inboundModalRoot.classList && inboundModalRoot.classList.contains("active"));
            if (wasActive && !isActive) {
                discardPendingInboundCertDrafts();
            }
            wasActive = isActive;
        });
        closeObserver.observe(inboundModalRoot, { attributes: true, attributeFilter: ["class"] });
    }

    ui.on("inbounds.sortSelect", "change", () => {
        renderInboundsList();
    });

    ui.on("inbounds.searchInput", "input", (e) => {
        const term = e.target.value.toLowerCase();
        const listRoot = ui.el("inbounds.list") || document;
        listRoot.querySelectorAll(".inbound-card").forEach((card) => {
            const text = card.innerText.toLowerCase();
            card.style.display = text.includes(term) ? "flex" : "none";
        });
    });
}
