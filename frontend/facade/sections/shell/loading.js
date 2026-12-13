import { UI_ELEMENT_KINDS as K } from "../../runtime.js";

export const loadingFacade = {
    overlay: {
        kind: K.OVERLAY,
        section: "shell",
        component: "index.html",
        description: "Fullscreen startup/transition loading overlay",
    },
    title: {
        kind: K.TEXT,
        section: "shell",
        component: "index.html",
        description: "Primary loading status title",
    },
    subtitle: {
        kind: K.TEXT,
        section: "shell",
        component: "index.html",
        description: "Secondary loading subtitle",
    },
};
