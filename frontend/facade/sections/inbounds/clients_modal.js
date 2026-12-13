import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B } from "../../primitives.js";

export const clientsModalFacade = {
    root: { kind: K.MODAL, section: "inbounds", component: "components/clients-modal.html" },
    inboundRemark: { kind: K.TEXT, section: "inbounds", component: "components/clients-modal.html" },
    addClientBtn: { kind: K.ACTION, section: "inbounds", component: "components/clients-modal.html", event: "click", variant: B.PRIMARY, size: S.MD },
    resetAllBtn: { kind: K.ACTION, section: "inbounds", component: "components/clients-modal.html", event: "click", variant: B.SECONDARY, size: S.MD },
    sortHeaders: { kind: K.COLLECTION, section: "inbounds", component: "components/clients-modal.html", selector: '[data-ui="clientsModal.root"] th[data-sort]' },
    tableBody: { kind: K.LIST, section: "inbounds", component: "components/clients-modal.html" },
    rowTemplate: { kind: K.TEMPLATE, section: "inbounds", component: "components/clients-modal.html", optional: true },
    trafficChartContainer: { kind: K.CONTAINER, section: "inbounds", component: "components/clients-modal.html" },
    closeTrafficChartBtn: { kind: K.ACTION, section: "inbounds", component: "components/clients-modal.html", event: "click", variant: B.ICON, size: S.SM },
    trafficCanvas: { kind: K.CANVAS, section: "inbounds", component: "components/clients-modal.html" },
};
