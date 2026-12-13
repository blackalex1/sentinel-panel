import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const linksModalFacade = {
    root: { kind: K.MODAL, section: "inbounds", component: "components/links-modal.html" },
    importLinkInput: { kind: K.FIELD, section: "inbounds", component: "components/links-modal.html", valueType: "string", control: C.TEXT },
    copyImportLinkBtn: { kind: K.ACTION, section: "inbounds", component: "components/links-modal.html", event: "click", variant: B.ICON, size: S.SM },
    mihomoContainer: { kind: K.CONTAINER, section: "inbounds", component: "components/links-modal.html" },
    mihomoLinkInput: { kind: K.FIELD, section: "inbounds", component: "components/links-modal.html", valueType: "string", control: C.CODE },
    copyMihomoLinkBtn: { kind: K.ACTION, section: "inbounds", component: "components/links-modal.html", event: "click", variant: B.ICON, size: S.SM },
    qrcodeContainer: { kind: K.CONTAINER, section: "inbounds", component: "components/links-modal.html" },
};
