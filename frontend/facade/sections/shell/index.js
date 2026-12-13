import { loadingFacade } from "./loading.js";
import { loginFacade } from "./login.js";
import {
    appFacade,
    mascotFacade,
    navFacade,
    sharedShellFacade,
    topbarFacade,
} from "./navigation.js";

export const shellSection = {
    loading: loadingFacade,
    login: loginFacade,
    app: appFacade,
    nav: navFacade,
    mascot: mascotFacade,
    topbar: topbarFacade,
    shared: sharedShellFacade,
};
