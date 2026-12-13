import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const globalTrafficModalFacade = {
    root: { kind: K.MODAL, section: "dashboard", component: "components/global-traffic-modal.html" },
    dateTitle: { kind: K.TEXT, section: "dashboard", component: "components/global-traffic-modal.html" },
    closeBtn: { kind: K.ACTION, section: "dashboard", component: "components/global-traffic-modal.html", event: "click", variant: B.ICON, size: S.SM },
    totalBytes: { kind: K.TEXT, section: "dashboard", component: "components/global-traffic-modal.html" },
    downBytes: { kind: K.TEXT, section: "dashboard", component: "components/global-traffic-modal.html" },
    upBytes: { kind: K.TEXT, section: "dashboard", component: "components/global-traffic-modal.html" },
    clientCount: { kind: K.TEXT, section: "dashboard", component: "components/global-traffic-modal.html" },
    searchInput: { kind: K.FIELD, section: "dashboard", component: "components/global-traffic-modal.html", valueType: "string", control: C.TEXT },
    tableBody: { kind: K.LIST, section: "dashboard", component: "components/global-traffic-modal.html" },
};
