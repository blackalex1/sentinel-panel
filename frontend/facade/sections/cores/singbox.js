import { createCoreFacadeSchema } from "../../primitives.js";

export const singboxFacade = createCoreFacadeSchema({
    coreId: "singbox",
    component: "components/singbox.html",
    renderComponent: "js/modules/singbox/config.js",
});
