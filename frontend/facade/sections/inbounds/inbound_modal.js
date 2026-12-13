import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const inboundModalFacade = {
    root: { kind: K.MODAL, section: "inbounds", component: "components/inbound-modal.html" },
    title: { kind: K.TEXT, section: "inbounds", component: "components/inbound-modal.html" },
    form: { kind: K.FORM, section: "inbounds", component: "components/inbound-modal.html", event: "submit" },
    tabsContainer: { kind: K.CONTAINER, section: "inbounds", component: "components/inbound-modal.html" },
    tabButtons: { kind: K.COLLECTION, section: "inbounds", component: "components/inbound-modal.html", selector: '[data-ui="inboundModal.root"] .modal-tab-btn', variant: B.TAB },
    tabAdvancedBtn: { kind: K.ACTION, section: "inbounds", component: "js/modules/inbounds/schema-renderer.js", event: "click", variant: B.TAB, size: S.SM, dynamic: true },
    formTabsContainer: { kind: K.CONTAINER, section: "inbounds", component: "components/inbound-modal.html" },
    schemaPanels: { kind: K.CONTAINER, section: "inbounds", component: "components/inbound-modal.html" },
    basicExtraContainer: { kind: K.CONTAINER, section: "inbounds", component: "components/inbound-modal.html" },
    submitBtn: { kind: K.ACTION, section: "inbounds", component: "components/inbound-modal.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },

    // Static top-level modal panels
    panelBasic: { kind: K.SECTION, section: "inbounds", component: "components/inbound-modal.html" },
    panelAdvanced: { kind: K.SECTION, section: "inbounds", component: "components/inbound-modal.html" },

    // Static Basic DB fields
    remark: { kind: K.FIELD, section: "inbounds", component: "components/inbound-modal.html", valueType: "string", control: C.TEXT },
    port: { kind: K.FIELD, section: "inbounds", component: "components/inbound-modal.html", valueType: "number", control: C.NUMBER },
    genPortBtn: { kind: K.ACTION, section: "inbounds", component: "components/inbound-modal.html", event: "click", variant: B.SECONDARY, size: S.SM },
    protocol: { kind: K.FIELD, section: "inbounds", component: "components/inbound-modal.html", valueType: "string", control: C.SELECT },
    core: { kind: K.FIELD, section: "inbounds", component: "components/inbound-modal.html", valueType: "string", control: C.SELECT },
    totalLimit: { kind: K.FIELD, section: "inbounds", component: "components/inbound-modal.html", valueType: "number", control: C.NUMBER },
    expiryTime: { kind: K.FIELD, section: "inbounds", component: "components/inbound-modal.html", valueType: "string", control: C.DATETIME },

    // Advanced JSON editor
    jsonEditor: { kind: K.FIELD, section: "inbounds", component: "components/inbound-modal.html", valueType: "string", control: C.CODE },
};
