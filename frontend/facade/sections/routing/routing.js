import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const routingTabFacade = {
    root: { kind: K.TAB, section: "routing", component: "components/routing.html" },
    sectionsContainer: { kind: K.CONTAINER, section: "routing", component: "components/routing.html" },
    quickSecurityContainer: { kind: K.CONTAINER, section: "routing", component: "components/routing.html" },
    rulesTableContainer: { kind: K.CONTAINER, section: "routing", component: "components/routing.html" },
    outboundsTableContainer: { kind: K.CONTAINER, section: "routing", component: "components/routing.html" },
    modalsContainer: { kind: K.CONTAINER, section: "routing", component: "components/routing.html" },

    // Custom config warning banner & quick security rules
    customConfigBanner: { kind: K.STATE, section: "routing", component: "components/routing/quick-security-rules.html" },
    customConfigBannerTitle: { kind: K.TEXT, section: "routing", component: "components/routing/quick-security-rules.html" },
    customConfigBannerText: { kind: K.TEXT, section: "routing", component: "components/routing/quick-security-rules.html" },
    resetCustomConfigBtn: { kind: K.ACTION, section: "routing", component: "components/routing/quick-security-rules.html", event: "click", variant: B.SECONDARY, size: S.SM },
    quickSecurityCard: { kind: K.CONTAINER, section: "routing", component: "components/routing/quick-security-rules.html" },
    quickSecurityGrid: { kind: K.LIST, section: "routing", component: "components/routing/quick-security-rules.html" },
    saveQuickRulesBtn: { kind: K.ACTION, section: "routing", component: "components/routing/quick-security-rules.html", event: "click", variant: B.PRIMARY, size: S.MD },

    // DNS configuration card
    dnsCard: { kind: K.CONTAINER, section: "routing", component: "components/routing/quick-security-rules.html" },
    dnsPreset: { kind: K.FIELD, section: "routing", component: "components/routing/quick-security-rules.html", valueType: "string", control: C.SELECT, bindKey: "dns_preset" },
    dnsRemote: { kind: K.FIELD, section: "routing", component: "components/routing/quick-security-rules.html", valueType: "string", control: C.TEXT, bindKey: "dns_remote_server" },
    dnsDirect: { kind: K.FIELD, section: "routing", component: "components/routing/quick-security-rules.html", valueType: "string", control: C.TEXT, bindKey: "dns_direct_server" },
    dnsStrategy: { kind: K.FIELD, section: "routing", component: "components/routing/quick-security-rules.html", valueType: "string", control: C.SELECT, bindKey: "dns_strategy" },
    dnsCustomGroup: { kind: K.CONTAINER, section: "routing", component: "components/routing/quick-security-rules.html" },
    dnsCustom: { kind: K.FIELD, section: "routing", component: "components/routing/quick-security-rules.html", valueType: "string", control: C.TEXT, bindKey: "dns_custom" },
    saveDnsBtn: { kind: K.ACTION, section: "routing", component: "components/routing/quick-security-rules.html", event: "click", variant: B.PRIMARY, size: S.MD },

    // Routing rules table
    exportPresetBtn: { kind: K.ACTION, section: "routing", component: "components/routing/routing-rules-table.html", event: "click", variant: B.SECONDARY, size: S.MD },
    importPresetBtn: { kind: K.ACTION, section: "routing", component: "components/routing/routing-rules-table.html", event: "click", variant: B.SECONDARY, size: S.MD },
    addRuleBtn: { kind: K.ACTION, section: "routing", component: "components/routing/routing-rules-table.html", event: "click", variant: B.PRIMARY, size: S.MD },
    rulesTableBody: { kind: K.LIST, section: "routing", component: "components/routing/routing-rules-table.html" },
    ruleRowTemplate: { kind: K.TEMPLATE, section: "routing", component: "components/routing/routing-rules-table.html", optional: true },

    // Outbounds table
    addOutboundBtn: { kind: K.ACTION, section: "routing", component: "components/routing/outbounds-table.html", event: "click", variant: B.PRIMARY, size: S.MD },
    outboundsTableBody: { kind: K.LIST, section: "routing", component: "components/routing/outbounds-table.html" },
    outboundRowTemplate: { kind: K.TEMPLATE, section: "routing", component: "components/routing/outbounds-table.html", optional: true },
};
