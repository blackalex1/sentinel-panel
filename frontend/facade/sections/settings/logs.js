import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const settingsLogsFacade = {
    root: { kind: K.SECTION, section: "settings", component: "components/settings/logs.html" },
    activeSessionsTableBody: { kind: K.LIST, section: "settings", component: "components/settings/logs.html" },
    terminateSessionButtons: { kind: K.COLLECTION, section: "settings", component: "js/modules/settings/security.js", selector: ".btn-terminate-session", variant: B.DANGER, size: S.SM, dynamic: true },
    searchInput: { kind: K.FIELD, section: "settings", component: "components/settings/logs.html", valueType: "string", control: C.TEXT },
    categorySelect: { kind: K.FIELD, section: "settings", component: "components/settings/logs.html", valueType: "string", control: C.SELECT },
    clearConnectionsBtn: { kind: K.ACTION, section: "settings", component: "components/settings/logs.html", event: "click", variant: B.DANGER, size: S.MD },
    auditLogsTableBody: { kind: K.LIST, section: "settings", component: "components/settings/logs.html" },
    totalText: { kind: K.TEXT, section: "settings", component: "components/settings/logs.html" },
    prevPageBtn: { kind: K.ACTION, section: "settings", component: "components/settings/logs.html", event: "click", variant: B.ICON, size: S.SM },
    pageNumberText: { kind: K.TEXT, section: "settings", component: "components/settings/logs.html" },
    nextPageBtn: { kind: K.ACTION, section: "settings", component: "components/settings/logs.html", event: "click", variant: B.ICON, size: S.SM },
};
