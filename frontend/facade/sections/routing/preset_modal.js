import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const routingPresetModalFacade = {
    root: { kind: K.MODAL, section: "routing", component: "components/routing/preset-import-modal.html" },
    form: { kind: K.FORM, section: "routing", component: "components/routing/preset-import-modal.html", event: "submit" },
    templateSelect: { kind: K.FIELD, section: "routing", component: "components/routing/preset-import-modal.html", valueType: "string", control: C.SELECT },
    fileGroup: { kind: K.CONTAINER, section: "routing", component: "components/routing/preset-import-modal.html" },
    jsonFile: { kind: K.FIELD, section: "routing", component: "components/routing/preset-import-modal.html", valueType: "file", control: C.FILE },
    modeSelect: { kind: K.FIELD, section: "routing", component: "components/routing/preset-import-modal.html", valueType: "string", control: C.SELECT },
    submitBtn: { kind: K.ACTION, section: "routing", component: "components/routing/preset-import-modal.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },
};
