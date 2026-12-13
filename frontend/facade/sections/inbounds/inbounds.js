import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const inboundsTabFacade = {
    root: {
        kind: K.TAB,
        section: "inbounds",
        component: "components/inbounds.html",
        description: "Inbounds tab root container",
    },
    addBtn: {
        kind: K.ACTION,
        section: "inbounds",
        component: "components/inbounds.html",
        event: "click",
        variant: B.PRIMARY,
        size: S.MD,
        description: "Open create inbound modal",
    },
    searchInput: {
        kind: K.FIELD,
        section: "inbounds",
        component: "components/inbounds.html",
        valueType: "string",
        control: C.TEXT,
        description: "Filter inbound cards by remark/protocol/port/core",
    },
    sortSelect: {
        kind: K.FIELD,
        section: "inbounds",
        component: "components/inbounds.html",
        valueType: "string",
        control: C.SELECT,
        description: "Sort order for inbound cards",
    },
    list: {
        kind: K.LIST,
        section: "inbounds",
        component: "components/inbounds.html",
        description: "Container for rendered inbound cards",
    },
    cardTemplate: {
        kind: K.TEMPLATE,
        section: "inbounds",
        component: "components/inbounds.html",
        optional: true,
        description: "Optional skin <template> for inbound card items",
    },
};
