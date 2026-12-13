import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const settingsNetworkFacade = {
    root: { kind: K.SECTION, section: "settings", component: "components/settings/network.html" },
    sslDomain: { kind: K.FIELD, section: "settings", component: "components/settings/network.html", valueType: "string", control: C.TEXT, bindKey: "ssl_domain" },
    sslEmail: { kind: K.FIELD, section: "settings", component: "components/settings/network.html", valueType: "string", control: C.EMAIL, bindKey: "ssl_email" },
    saveSslBtn: { kind: K.ACTION, section: "settings", component: "components/settings/network.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },
    generateSslBtn: { kind: K.ACTION, section: "settings", component: "components/settings/network.html", event: "click", variant: B.SECONDARY, size: S.BLOCK },

    decoyType: { kind: K.FIELD, section: "settings", component: "components/settings/network.html", valueType: "string", control: C.SELECT, bindKey: "decoy_type" },
    decoyValueGroup: { kind: K.CONTAINER, section: "settings", component: "components/settings/network.html" },
    decoyValueLabel: { kind: K.TEXT, section: "settings", component: "components/settings/network.html" },
    decoyValue: { kind: K.FIELD, section: "settings", component: "components/settings/network.html", valueType: "string", control: C.TEXT, bindKey: "decoy_value" },
    decoyTemplateGroup: { kind: K.CONTAINER, section: "settings", component: "components/settings/network.html" },
    decoyTemplateSelect: { kind: K.FIELD, section: "settings", component: "components/settings/network.html", valueType: "string", control: C.SELECT, bindKey: "decoy_value" },
    decoyValueDesc: { kind: K.TEXT, section: "settings", component: "components/settings/network.html" },
    saveDecoyBtn: { kind: K.ACTION, section: "settings", component: "components/settings/network.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },
    previewDecoyBtn: { kind: K.ACTION, section: "settings", component: "components/settings/network.html", event: "click", variant: B.SECONDARY, size: S.BLOCK },

    muxEnabled: { kind: K.FIELD, section: "settings", component: "components/settings/network.html", valueType: "boolean", control: C.SWITCH, bindKey: "mux_enabled" },
    muxConcurrencyGroup: { kind: K.CONTAINER, section: "settings", component: "components/settings/network.html" },
    muxConcurrency: { kind: K.FIELD, section: "settings", component: "components/settings/network.html", valueType: "number", control: C.NUMBER, bindKey: "mux_concurrency" },
    muxXverGroup: { kind: K.CONTAINER, section: "settings", component: "components/settings/network.html" },
    muxXver: { kind: K.FIELD, section: "settings", component: "components/settings/network.html", valueType: "boolean", control: C.SWITCH, bindKey: "mux_xver" },
    saveMuxBtn: { kind: K.ACTION, section: "settings", component: "components/settings/network.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },

    ipv6Card: { kind: K.CONTAINER, section: "settings", component: "components/settings/network.html" },
    ipv6Badge: { kind: K.STATE, section: "settings", component: "components/settings/network.html", states: ["enabled", "disabled"] },
    disableIpv6Btn: { kind: K.ACTION, section: "settings", component: "components/settings/network.html", event: "click", variant: B.OUTLINE_DANGER, size: S.BLOCK },
    enableIpv6Btn: { kind: K.ACTION, section: "settings", component: "components/settings/network.html", event: "click", variant: B.OUTLINE_SUCCESS, size: S.BLOCK },
};
