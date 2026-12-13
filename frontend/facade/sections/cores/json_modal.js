import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const jsonModalFacade = {
    root: { kind: K.MODAL, section: "cores", component: "components/json-modal.html" },
    title: { kind: K.TEXT, section: "cores", component: "components/json-modal.html" },
    closeBtn: { kind: K.ACTION, section: "cores", component: "components/json-modal.html", event: "click", variant: B.ICON, size: S.SM },
    label: { kind: K.TEXT, section: "cores", component: "components/json-modal.html" },
    textarea: { kind: K.FIELD, section: "cores", component: "components/json-modal.html", valueType: "string", control: C.CODE },
    cancelBtn: { kind: K.ACTION, section: "cores", component: "components/json-modal.html", event: "click", variant: B.SECONDARY, size: S.MD },
    saveBtn: { kind: K.ACTION, section: "cores", component: "components/json-modal.html", event: "click", variant: B.PRIMARY, size: S.MD },
};
