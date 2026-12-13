import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const settingsSystemFacade = {
    root: { kind: K.SECTION, section: "settings", component: "components/settings/system.html" },
    optimizationBadge: { kind: K.STATE, section: "settings", component: "components/settings/system.html", states: ["applied", "pending"] },
    applyOptimizationsBtn: { kind: K.ACTION, section: "settings", component: "components/settings/system.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },

    warpCard: { kind: K.CONTAINER, section: "settings", component: "components/settings/system.html" },
    warpInstalledBadge: { kind: K.STATE, section: "settings", component: "components/settings/system.html" },
    warpStatusRow: { kind: K.CONTAINER, section: "settings", component: "components/settings/system.html" },
    warpStatusBadge: { kind: K.STATE, section: "settings", component: "components/settings/system.html" },
    warpAccountRow: { kind: K.CONTAINER, section: "settings", component: "components/settings/system.html" },
    warpAccountBadge: { kind: K.STATE, section: "settings", component: "components/settings/system.html" },
    warpQuotaRow: { kind: K.CONTAINER, section: "settings", component: "components/settings/system.html" },
    warpQuotaBadge: { kind: K.STATE, section: "settings", component: "components/settings/system.html" },
    warpInstallBtn: { kind: K.ACTION, section: "settings", component: "components/settings/system.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },
    warpConfigPanel: { kind: K.CONTAINER, section: "settings", component: "components/settings/system.html" },
    warpLicenseInput: { kind: K.FIELD, section: "settings", component: "components/settings/system.html", valueType: "string", control: C.TEXT },
    warpApplyKeyBtn: { kind: K.ACTION, section: "settings", component: "components/settings/system.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },
    warpRegisterFreeBtn: { kind: K.ACTION, section: "settings", component: "components/settings/system.html", event: "click", variant: B.SECONDARY, size: S.BLOCK },
    warpConnectBtn: { kind: K.ACTION, section: "settings", component: "components/settings/system.html", event: "click", variant: B.OUTLINE_SUCCESS, size: S.BLOCK },
    warpDisconnectBtn: { kind: K.ACTION, section: "settings", component: "components/settings/system.html", event: "click", variant: B.OUTLINE_DANGER, size: S.BLOCK },
    warpUninstallBtn: { kind: K.ACTION, section: "settings", component: "components/settings/system.html", event: "click", variant: B.SECONDARY, size: S.BLOCK },
};
