import { settingsNavFacade } from "./nav.js";
import { settingsSecurityFacade } from "./security.js";
import { settingsNetworkFacade } from "./network.js";
import { settingsTelegramFacade } from "./telegram.js";
import { settingsSystemFacade } from "./system.js";
import { settingsAppearanceFacade } from "./appearance.js";
import { settingsBackupsFacade } from "./backups.js";
import { settingsLogsFacade } from "./logs.js";
import { settingsUpdateFacade } from "./update.js";

export const settingsSection = {
    settings: {
        ...settingsNavFacade,
        security: settingsSecurityFacade,
        network: settingsNetworkFacade,
        telegram: settingsTelegramFacade,
        system: settingsSystemFacade,
        appearance: settingsAppearanceFacade,
        backups: settingsBackupsFacade,
        logs: settingsLogsFacade,
        update: settingsUpdateFacade,
    },
};
