import { loadHysteriaConfig, renderSelectedHysteriaConfig } from "./render.js";
import { setupCoreConfigEditor, updateConfigModeBadge } from "../../shared/core_controller.js";
import { ui } from "../../../../facade/index.js";

function getSelectedHysteriaItem() {
    const idxVal = ui.getValue("hysteria.configInboundSelect");
    const selectedIdx = parseInt(idxVal, 10);
    if (Number.isNaN(selectedIdx) || !window.hysteriaConfigs || !window.hysteriaConfigs[selectedIdx]) {
        return null;
    }
    return { selectedIdx, item: window.hysteriaConfigs[selectedIdx] };
}

export function setupHysteriaConfigListeners() {
    setupCoreConfigEditor({
        prefix: "hysteria",
        saveUrl: "/api/hysteria/config",
        resetUrl: "/api/hysteria/config/reset",
        getSaveBody: (parsed) => {
            const sel = getSelectedHysteriaItem();
            return sel ? { inbound_id: sel.item.inbound_id, config: parsed, is_custom: true } : null;
        },
        getResetBody: () => {
            const sel = getSelectedHysteriaItem();
            return sel ? { inbound_id: sel.item.inbound_id } : null;
        },
        onAfterSave: async () => {
            const sel = getSelectedHysteriaItem();
            await loadHysteriaConfig(sel ? sel.selectedIdx : 0);
        },
        onAfterReset: async () => {
            const sel = getSelectedHysteriaItem();
            await loadHysteriaConfig(sel ? sel.selectedIdx : 0);
        },
    });

    ui.on("hysteria.configInboundSelect", "change", (e) => {
        const index = parseInt(e.target.value, 10);
        if (!Number.isNaN(index) && window.hysteriaConfigs && window.hysteriaConfigs[index]) {
            const item = window.hysteriaConfigs[index];
            updateConfigModeBadge("hysteria.configModeBadge", item.use_custom === true);
            renderSelectedHysteriaConfig(item.config, item.summary);
        }
    });
}
