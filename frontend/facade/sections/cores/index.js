import { xrayFacade } from "./xray.js";
import { hysteriaFacade } from "./hysteria.js";
import { singboxFacade } from "./singbox.js";
import { jsonModalFacade } from "./json_modal.js";

export const coresSection = {
    xray: xrayFacade,
    hysteria: hysteriaFacade,
    singbox: singboxFacade,
    jsonModal: jsonModalFacade,
};
