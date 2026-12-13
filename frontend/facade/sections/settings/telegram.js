import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const settingsTelegramFacade = {
    root: { kind: K.SECTION, section: "settings", component: "components/settings/telegram.html" },
    botEnable: { kind: K.FIELD, section: "settings", component: "components/settings/telegram.html", valueType: "boolean", control: C.SWITCH, bindKey: "telegram_bot_enabled" },
    clientEventsEnable: { kind: K.FIELD, section: "settings", component: "components/settings/telegram.html", valueType: "boolean", control: C.SWITCH, bindKey: "telegram_client_events" },
    token: { kind: K.FIELD, section: "settings", component: "components/settings/telegram.html", valueType: "password", control: C.PASSWORD, bindKey: "telegram_bot_token" },
    toggleTokenBtn: { kind: K.ACTION, section: "settings", component: "components/settings/telegram.html", event: "click", variant: B.ICON, size: S.SM },
    adminIds: { kind: K.FIELD, section: "settings", component: "components/settings/telegram.html", valueType: "string", control: C.TEXT, bindKey: "telegram_admin_ids" },
    saveBtn: { kind: K.ACTION, section: "settings", component: "components/settings/telegram.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },
    restartBotBtn: { kind: K.ACTION, section: "settings", component: "components/settings/telegram.html", event: "click", variant: B.SECONDARY, size: S.BLOCK },
};
