import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const clientModalFacade = {
    root: { kind: K.MODAL, section: "inbounds", component: "components/client-modal.html" },
    title: { kind: K.TEXT, section: "inbounds", component: "components/client-modal.html" },
    form: { kind: K.FORM, section: "inbounds", component: "components/client-modal.html", event: "submit" },
    inboundId: { kind: K.FIELD, section: "inbounds", component: "components/client-modal.html", valueType: "string", control: C.HIDDEN },
    email: { kind: K.FIELD, section: "inbounds", component: "components/client-modal.html", valueType: "string", control: C.TEXT },
    genEmailBtn: { kind: K.ACTION, section: "inbounds", component: "components/client-modal.html", event: "click", variant: B.SECONDARY, size: S.SM },
    uuid: { kind: K.FIELD, section: "inbounds", component: "components/client-modal.html", valueType: "string", control: C.TEXT },
    genUuidBtn: { kind: K.ACTION, section: "inbounds", component: "components/client-modal.html", event: "click", variant: B.SECONDARY, size: S.SM },
    limitGb: { kind: K.FIELD, section: "inbounds", component: "components/client-modal.html", valueType: "number", control: C.NUMBER },
    expiryDays: { kind: K.FIELD, section: "inbounds", component: "components/client-modal.html", valueType: "number", control: C.NUMBER },
    limitIp: { kind: K.FIELD, section: "inbounds", component: "components/client-modal.html", valueType: "number", control: C.NUMBER },
    enable: { kind: K.FIELD, section: "inbounds", component: "components/client-modal.html", valueType: "boolean", control: C.SWITCH },
    allowedIps: { kind: K.FIELD, section: "inbounds", component: "components/client-modal.html", valueType: "string", control: C.TEXT },
    flowGroup: { kind: K.CONTAINER, section: "inbounds", component: "components/client-modal.html" },
    flow: { kind: K.FIELD, section: "inbounds", component: "components/client-modal.html", valueType: "string", control: C.SELECT },
    vmessGroup: { kind: K.CONTAINER, section: "inbounds", component: "components/client-modal.html" },
    alterId: { kind: K.FIELD, section: "inbounds", component: "components/client-modal.html", valueType: "number", control: C.NUMBER },
    security: { kind: K.FIELD, section: "inbounds", component: "components/client-modal.html", valueType: "string", control: C.SELECT },
    submitBtn: { kind: K.ACTION, section: "inbounds", component: "components/client-modal.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },
};
