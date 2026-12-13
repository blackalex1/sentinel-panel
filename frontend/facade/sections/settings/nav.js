import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_VARIANTS as B } from "../../primitives.js";

export const settingsNavFacade = {
    root: { kind: K.TAB, section: "settings", component: "components/settings.html" },
    navItems: { kind: K.COLLECTION, section: "settings", component: "components/settings.html", selector: ".settings-nav-item", variant: B.NAV },
    sectionPanels: { kind: K.COLLECTION, section: "settings", component: "components/settings.html", selector: ".settings-section-panel" },
    sectionsContent: { kind: K.CONTAINER, section: "settings", component: "components/settings.html" },
    navUpdateBadge: { kind: K.STATE, section: "settings", component: "components/settings.html", states: ["hidden", "available"] },
};
