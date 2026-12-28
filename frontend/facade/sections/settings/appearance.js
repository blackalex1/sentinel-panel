import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const settingsAppearanceFacade = {
    root: { kind: K.SECTION, section: "settings", component: "components/settings/appearance.html" },
    activeBadge: { kind: K.STATE, section: "settings", component: "components/settings/appearance.html" },
    refreshBtn: { kind: K.ACTION, section: "settings", component: "components/settings/appearance.html", event: "click", variant: B.SECONDARY, size: S.SM },
    refreshIcon: { kind: K.CONTAINER, section: "settings", component: "components/settings/appearance.html" },
    previewNote: { kind: K.CONTAINER, section: "settings", component: "components/settings/appearance.html" },
    previewText: { kind: K.TEXT, section: "settings", component: "components/settings/appearance.html" },
    themesList: { kind: K.LIST, section: "settings", component: "components/settings/appearance.html" },
    themeCardTemplate: { kind: K.TEMPLATE, section: "settings", component: "components/settings/appearance.html" },
    perfLiteToggle: { kind: K.FIELD, section: "settings", component: "components/settings/appearance.html", valueType: "boolean", control: C.SWITCH },
    saveBtn: { kind: K.ACTION, section: "settings", component: "components/settings/appearance.html", event: "click", variant: B.PRIMARY, size: S.MD },
};
