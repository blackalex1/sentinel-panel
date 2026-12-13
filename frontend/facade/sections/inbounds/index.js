import { inboundsTabFacade } from "./inbounds.js";
import { inboundModalFacade } from "./inbound_modal.js";
import { clientsModalFacade } from "./clients_modal.js";
import { clientModalFacade } from "./client_modal.js";
import { linksModalFacade } from "./links_modal.js";

export const inboundsSection = {
    inbounds: inboundsTabFacade,
    inboundModal: inboundModalFacade,
    clientsModal: clientsModalFacade,
    clientModal: clientModalFacade,
    linksModal: linksModalFacade,
};
