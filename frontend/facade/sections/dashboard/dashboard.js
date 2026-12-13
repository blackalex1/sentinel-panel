import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const dashboardTabFacade = {
    root: {
        kind: K.TAB,
        section: "dashboard",
        component: "components/dashboard.html",
        description: "Dashboard tab root container",
    },

    charts: {
        cpuCanvas: { kind: K.CANVAS, section: "dashboard", component: "components/dashboard.html" },
        cpuPercentText: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        cpuDetailText: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        ramCanvas: { kind: K.CANVAS, section: "dashboard", component: "components/dashboard.html" },
        ramPercentText: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        ramDetailText: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        swapCanvas: { kind: K.CANVAS, section: "dashboard", component: "components/dashboard.html" },
        swapPercentText: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        swapDetailText: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        diskCanvas: { kind: K.CANVAS, section: "dashboard", component: "components/dashboard.html" },
        diskPercentText: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        diskDetailText: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        globalTrafficCanvas: { kind: K.CANVAS, section: "dashboard", component: "components/dashboard.html" },
    },

    metrics: {
        netSpeedDown: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        netSpeedUp: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        uptime: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        netUpTotal: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        netDownTotal: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        xrayState: { kind: K.STATE, section: "dashboard", component: "components/dashboard.html", states: ["running", "stopped"] },
        xrayVersion: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        hysteriaState: { kind: K.STATE, section: "dashboard", component: "components/dashboard.html", states: ["running", "stopped"] },
        hysteriaVersion: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        singboxState: { kind: K.STATE, section: "dashboard", component: "components/dashboard.html", states: ["running", "stopped"] },
        singboxVersion: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        serverIp: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html" },
        bbrStatus: { kind: K.STATE, section: "dashboard", component: "components/dashboard.html", states: ["enabled", "disabled"] },
        enableBbrBtn: { kind: K.ACTION, section: "dashboard", component: "components/dashboard.html", event: "click", variant: B.OUTLINE_SUCCESS, size: S.SM },
        openTrafficDetailsBtn: { kind: K.ACTION, section: "dashboard", component: "components/dashboard.html", optional: true, event: "click", variant: B.SECONDARY, size: S.SM },
    },

    clients: {
        filterOnline: { kind: K.FIELD, section: "dashboard", component: "components/dashboard.html", valueType: "boolean", control: C.SWITCH },
        filterBlocked: { kind: K.FIELD, section: "dashboard", component: "components/dashboard.html", valueType: "boolean", control: C.SWITCH },
        searchInput: { kind: K.FIELD, section: "dashboard", component: "components/dashboard.html", valueType: "string", control: C.TEXT },
        refreshBtn: { kind: K.ACTION, section: "dashboard", component: "components/dashboard.html", event: "click", variant: B.ICON, size: S.SM },
        sortHeaders: { kind: K.COLLECTION, section: "dashboard", component: "components/dashboard.html", selector: "th[dash-sort]" },
        tableBody: { kind: K.LIST, section: "dashboard", component: "components/dashboard.html" },
        rowTemplate: { kind: K.TEMPLATE, section: "dashboard", component: "components/dashboard.html", optional: true },
    },

    inboundsSummary: {
        badge: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html", optional: true },
        list: { kind: K.LIST, section: "dashboard", component: "components/dashboard.html", optional: true },
        itemTemplate: { kind: K.TEMPLATE, section: "dashboard", component: "components/dashboard.html", optional: true },
        clientsCount: { kind: K.TEXT, section: "dashboard", component: "components/dashboard.html", optional: true },
    },
};
