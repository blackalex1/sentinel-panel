import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import {
    BUTTON_SIZES as S,
    BUTTON_VARIANTS as B,
    FIELD_CONTROLS as C,
    createCoreFacadeSchema,
} from "../../primitives.js";

export const xrayFacade = createCoreFacadeSchema({
    coreId: "xray",
    component: "components/xray.html",
    renderComponent: "js/modules/xray/config_ui/render.js",
    extra: {
        // GeoIP / GeoSite
        geoCard: { kind: K.CONTAINER, section: "cores", component: "components/xray.html" },
        geoStatusGrid: { kind: K.CONTAINER, section: "cores", component: "components/xray.html" },
        geoipStatusCard: { kind: K.CONTAINER, section: "cores", component: "components/xray.html" },
        geoipBadge: { kind: K.STATE, section: "cores", component: "components/xray.html" },
        geoipMeta: { kind: K.TEXT, section: "cores", component: "components/xray.html" },
        geositeStatusCard: { kind: K.CONTAINER, section: "cores", component: "components/xray.html" },
        geositeBadge: { kind: K.STATE, section: "cores", component: "components/xray.html" },
        geositeMeta: { kind: K.TEXT, section: "cores", component: "components/xray.html" },
        geoUrlInputs: { kind: K.CONTAINER, section: "cores", component: "components/xray.html" },
        geoipUrlInput: { kind: K.FIELD, section: "cores", component: "components/xray.html", valueType: "string", control: C.URL },
        geositeUrlInput: { kind: K.FIELD, section: "cores", component: "components/xray.html", valueType: "string", control: C.URL },
        geoSaveBtn: { kind: K.ACTION, section: "cores", component: "components/xray.html", event: "click", variant: B.SECONDARY, size: S.MD },
        geoUpdateBtn: { kind: K.ACTION, section: "cores", component: "components/xray.html", event: "click", variant: B.PRIMARY, size: S.MD },
        geoResetBtn: { kind: K.ACTION, section: "cores", component: "components/xray.html", event: "click", variant: B.ICON, size: S.MD },
        geoUpdateStatus: { kind: K.TEXT, section: "cores", component: "components/xray.html" },

        // Xray-only dynamic parsed view controls
        accessLogSelect: { kind: K.FIELD, section: "cores", component: "js/modules/xray/config_ui/render.js", valueType: "string", control: C.SELECT, dynamic: true },
        errorLogSelect: { kind: K.FIELD, section: "cores", component: "js/modules/xray/config_ui/render.js", valueType: "string", control: C.SELECT, dynamic: true },
        configAddInboundBtn: { kind: K.ACTION, section: "cores", component: "js/modules/xray/config_ui/render.js", event: "click", variant: B.PRIMARY, size: S.SM, dynamic: true },
        configAddOutboundBtn: { kind: K.ACTION, section: "cores", component: "js/modules/xray/config_ui/render.js", event: "click", variant: B.PRIMARY, size: S.SM, dynamic: true },
    },
});
