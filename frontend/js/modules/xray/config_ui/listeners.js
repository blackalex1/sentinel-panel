import { loadXrayConfig } from "./render.js";
import { setupCoreConfigEditor } from "../../shared/core_controller.js";

export function setupXrayConfigListeners() {
    setupCoreConfigEditor({
        prefix: "xray",
        saveUrl: "/api/xray/config",
        resetUrl: "/api/xray/config/reset",
        onAfterSave: () => loadXrayConfig(),
        onAfterReset: () => loadXrayConfig(),
    });
}
