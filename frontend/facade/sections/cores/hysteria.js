import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import {
    BUTTON_SIZES as S,
    BUTTON_VARIANTS as B,
    FIELD_CONTROLS as C,
    createCoreFacadeSchema,
} from "../../primitives.js";

export const hysteriaFacade = createCoreFacadeSchema({
    coreId: "hysteria",
    component: "components/hysteria.html",
    renderComponent: "js/modules/hysteria/config_ui/render.js",
    extra: {
        // Hysteria TLS certificate management
        certCard: { kind: K.CONTAINER, section: "cores", component: "components/hysteria.html" },
        certStatusBadge: { kind: K.STATE, section: "cores", component: "components/hysteria.html", states: ["checking", "valid", "needs_reissue", "error"] },
        reissueCertBtn: { kind: K.ACTION, section: "cores", component: "components/hysteria.html", event: "click", variant: B.SECONDARY, size: S.MD },
        certAlertBox: { kind: K.CONTAINER, section: "cores", component: "components/hysteria.html" },
        certAlertList: { kind: K.LIST, section: "cores", component: "components/hysteria.html" },
        certFingerprint: { kind: K.TEXT, section: "cores", component: "components/hysteria.html" },
        copyFpBtn: { kind: K.ACTION, section: "cores", component: "components/hysteria.html", event: "click", variant: B.ICON, size: S.SM },
        certCn: { kind: K.TEXT, section: "cores", component: "components/hysteria.html" },
        certSans: { kind: K.TEXT, section: "cores", component: "components/hysteria.html" },
        certExpiry: { kind: K.TEXT, section: "cores", component: "components/hysteria.html" },

        // Hysteria multi-inbound config selector
        inboundSelectWrapper: { kind: K.CONTAINER, section: "cores", component: "components/hysteria.html" },
        configInboundSelect: { kind: K.FIELD, section: "cores", component: "components/hysteria.html", valueType: "string", control: C.SELECT },
    },
});
