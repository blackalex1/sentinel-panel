import { openOutboundModal } from "./modal_manager.js";
import { updateOutboundFormFields } from "./fields.js";
import { bindLinkImporterListener } from "./handlers/link_importer.js";
import { bindTesterListener } from "./handlers/tester.js";
import { bindSubmitListener } from "./handlers/submit.js";
import { bindModalBackdropClose } from "../../../ui.js";
import { ui } from "../../../../facade/index.js";

export function setupOutboundFormListeners() {
    ui.bindActions({
        "routingTab.addOutboundBtn": () => openOutboundModal(),
        "outboundModal.protocol": updateOutboundFormFields,
        "outboundModal.security": updateOutboundFormFields,
        "outboundModal.hysteriaObfs": updateOutboundFormFields,
    });

    bindModalBackdropClose("outboundModal.root");
    bindLinkImporterListener();
    bindTesterListener();
    bindSubmitListener();
}
