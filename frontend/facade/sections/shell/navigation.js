import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const appFacade = {
    container: {
        kind: K.CONTAINER,
        section: "shell",
        component: "index.html",
        description: "Main authenticated application shell",
    },
    sidebar: {
        kind: K.CONTAINER,
        section: "shell",
        component: "index.html",
        description: "Primary navigation container",
    },
    contentArea: {
        kind: K.CONTAINER,
        section: "shell",
        component: "index.html",
        description: "Main tab content mount container",
    },
    modalHost: {
        kind: K.CONTAINER,
        section: "shell",
        component: "index.html",
        description: "Root host container for top-level modals",
    },
};

export const navFacade = {
    items: {
        kind: K.COLLECTION,
        section: "shell",
        component: "index.html",
        selector: ".nav-item",
        variant: B.NAV,
        description: "All top-level navigation buttons (with data-tab)",
    },
    tabPanels: {
        kind: K.COLLECTION,
        section: "shell",
        component: "index.html",
        selector: ".tab-content",
        description: "All main tab view containers",
    },
    dashboardBtn: {
        kind: K.ACTION,
        section: "shell",
        component: "index.html",
        event: "click",
        variant: B.NAV,
        size: S.MD,
        description: "Navigate to Dashboard tab",
    },
    inboundsBtn: {
        kind: K.ACTION,
        section: "shell",
        component: "index.html",
        event: "click",
        variant: B.NAV,
        size: S.MD,
        description: "Navigate to Inbounds tab",
    },
    xrayBtn: {
        kind: K.ACTION,
        section: "shell",
        component: "index.html",
        event: "click",
        variant: B.NAV,
        size: S.MD,
        description: "Navigate to Xray tab",
    },
    hysteriaBtn: {
        kind: K.ACTION,
        section: "shell",
        component: "index.html",
        event: "click",
        variant: B.NAV,
        size: S.MD,
        description: "Navigate to Hysteria 2 tab",
    },
    singboxBtn: {
        kind: K.ACTION,
        section: "shell",
        component: "index.html",
        event: "click",
        variant: B.NAV,
        size: S.MD,
        description: "Navigate to sing-box tab",
    },
    routingBtn: {
        kind: K.ACTION,
        section: "shell",
        component: "index.html",
        event: "click",
        variant: B.NAV,
        size: S.MD,
        description: "Navigate to Routing tab",
    },
    settingsBtn: {
        kind: K.ACTION,
        section: "shell",
        component: "index.html",
        event: "click",
        variant: B.NAV,
        size: S.MD,
        description: "Navigate to Settings tab",
    },
    settingsUpdateBadge: {
        kind: K.STATE,
        section: "shell",
        component: "index.html",
        states: ["hidden", "available"],
        description: "Update notification indicator on Settings nav item",
    },
    usernameDisplay: {
        kind: K.TEXT,
        section: "shell",
        component: "index.html",
        description: "Signed-in admin username display",
    },
    logoutBtn: {
        kind: K.ACTION,
        section: "shell",
        component: "index.html",
        event: "click",
        variant: B.ICON,
        size: S.MD,
        description: "Sign out of panel session",
    },
};

export const mascotFacade = {
    wrapper: {
        kind: K.CONTAINER,
        section: "shell",
        component: "index.html",
        description: "Interactive Sentinel Guardian mascot container",
    },
    canvas: {
        kind: K.CANVAS,
        section: "shell",
        component: "index.html",
        description: "Mascot animated canvas element",
    },
};

export const topbarFacade = {
    tabTitle: {
        kind: K.TEXT,
        section: "shell",
        component: "index.html",
        description: "Active page heading in top bar",
    },
    langSelect: {
        kind: K.FIELD,
        section: "shell",
        component: "index.html",
        valueType: "string",
        control: C.SELECT,
        description: "Interface language selector",
    },
    xrayStatusBadge: {
        kind: K.STATE,
        section: "shell",
        component: "index.html",
        states: ["running", "stopped"],
        description: "Topbar Xray engine live status badge",
    },
    hysteriaStatusBadge: {
        kind: K.STATE,
        section: "shell",
        component: "index.html",
        states: ["running", "stopped"],
        description: "Topbar Hysteria engine live status badge",
    },
    singboxStatusBadge: {
        kind: K.STATE,
        section: "shell",
        component: "index.html",
        states: ["running", "stopped"],
        description: "Topbar sing-box engine live status badge",
    },
};

export const sharedShellFacade = {
    toastContainer: {
        kind: K.CONTAINER,
        section: "shell",
        component: "index.html",
        description: "Toast notification stack container",
    },
    confirmModal: {
        kind: K.MODAL,
        section: "shell",
        component: "js/ui.js",
        dynamic: true,
        description: "Dynamic confirmation dialog created by showConfirmDialog",
    },
    closeModalButtons: {
        kind: K.COLLECTION,
        section: "shell",
        component: "components/*.html",
        selector: ".close-modal-btn",
        variant: B.ICON,
        description: "Generic modal close buttons",
    },
    copyButtons: {
        kind: K.COLLECTION,
        section: "shell",
        component: "components/*.html",
        selector: ".copy-btn",
        variant: B.ICON,
        description: "Generic clipboard copy buttons using data-target",
    },
};
