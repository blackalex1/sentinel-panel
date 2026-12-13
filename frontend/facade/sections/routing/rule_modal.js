import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const routingRuleModalFacade = {
    root: { kind: K.MODAL, section: "routing", component: "components/routing/routing-rule-modal.html" },
    title: { kind: K.TEXT, section: "routing", component: "components/routing/routing-rule-modal.html" },
    form: { kind: K.FORM, section: "routing", component: "components/routing/routing-rule-modal.html", event: "submit" },
    id: { kind: K.FIELD, section: "routing", component: "components/routing/routing-rule-modal.html", valueType: "string", control: C.HIDDEN },
    remark: { kind: K.FIELD, section: "routing", component: "components/routing/routing-rule-modal.html", valueType: "string", control: C.TEXT },
    outbound: { kind: K.FIELD, section: "routing", component: "components/routing/routing-rule-modal.html", valueType: "string", control: C.SELECT },
    protocols: { kind: K.FIELD, section: "routing", component: "components/routing/routing-rule-modal.html", valueType: "string", control: C.TEXT },
    inboundSelect: { kind: K.FIELD, section: "routing", component: "components/routing/routing-rule-modal.html", valueType: "string", control: C.SELECT },
    clientSelectGroup: { kind: K.CONTAINER, section: "routing", component: "components/routing/routing-rule-modal.html" },
    clientSelect: { kind: K.FIELD, section: "routing", component: "components/routing/routing-rule-modal.html", valueType: "string", control: C.SELECT },
    domains: { kind: K.FIELD, section: "routing", component: "components/routing/routing-rule-modal.html", valueType: "string", control: C.TEXTAREA },
    ips: { kind: K.FIELD, section: "routing", component: "components/routing/routing-rule-modal.html", valueType: "string", control: C.TEXTAREA },
    enable: { kind: K.FIELD, section: "routing", component: "components/routing/routing-rule-modal.html", valueType: "boolean", control: C.SWITCH },
    submitBtn: { kind: K.ACTION, section: "routing", component: "components/routing/routing-rule-modal.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },
};
