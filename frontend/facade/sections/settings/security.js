import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const settingsSecurityFacade = {
    root: { kind: K.SECTION, section: "settings", component: "components/settings/security.html" },
    apiToken: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "string", control: C.TEXT, bindKey: "api_token" },
    copyApiTokenBtn: { kind: K.ACTION, section: "settings", component: "components/settings/security.html", event: "click", variant: B.ICON, size: S.SM },
    secretPath: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "string", control: C.TEXT, bindKey: "secret_path" },
    copySecretPathBtn: { kind: K.ACTION, section: "settings", component: "components/settings/security.html", event: "click", variant: B.ICON, size: S.SM },
    sessionTimeout: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "number", control: C.NUMBER, bindKey: "session_timeout_days" },
    loginMaxAttempts: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "number", control: C.NUMBER, bindKey: "login_max_attempts" },
    loginAttemptsPeriod: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "number", control: C.NUMBER, bindKey: "login_attempts_period" },
    loginFailDelay: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "number", control: C.NUMBER, bindKey: "login_fail_delay" },
    saveAccessBtn: { kind: K.ACTION, section: "settings", component: "components/settings/security.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },

    credCurrentPwd: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "password", control: C.PASSWORD },
    credNewUser: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "string", control: C.TEXT, bindKey: "admin_username" },
    credNewPwd: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "password", control: C.PASSWORD },
    credConfirmPwd: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "password", control: C.PASSWORD },
    saveCredentialsBtn: { kind: K.ACTION, section: "settings", component: "components/settings/security.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },

    twoFaBadge: { kind: K.STATE, section: "settings", component: "components/settings/security.html", states: ["enabled", "disabled"] },
    twoFaSetupPanel: { kind: K.CONTAINER, section: "settings", component: "components/settings/security.html" },
    twoFaQrCode: { kind: K.CONTAINER, section: "settings", component: "components/settings/security.html" },
    twoFaSecret: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "string", control: C.TEXT },
    copyTwoFaSecretBtn: { kind: K.ACTION, section: "settings", component: "components/settings/security.html", event: "click", variant: B.ICON, size: S.SM },
    twoFaCodeInput: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "string", control: C.TEXT },
    twoFaConfirmBtn: { kind: K.ACTION, section: "settings", component: "components/settings/security.html", event: "click", variant: B.SUCCESS, size: S.BLOCK },
    twoFaDisablePanel: { kind: K.CONTAINER, section: "settings", component: "components/settings/security.html" },
    twoFaDisableCodeInput: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "string", control: C.TEXT },
    twoFaDisableConfirmBtn: { kind: K.ACTION, section: "settings", component: "components/settings/security.html", event: "click", variant: B.DANGER, size: S.BLOCK },
    twoFaActionsPanel: { kind: K.CONTAINER, section: "settings", component: "components/settings/security.html" },
    twoFaSetupTriggerBtn: { kind: K.ACTION, section: "settings", component: "components/settings/security.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },
    twoFaDisableTriggerBtn: { kind: K.ACTION, section: "settings", component: "components/settings/security.html", event: "click", variant: B.DANGER, size: S.BLOCK },
    telegramTwoFaEnable: { kind: K.FIELD, section: "settings", component: "components/settings/security.html", valueType: "boolean", control: C.SWITCH, bindKey: "telegram_2fa_enabled" },
};
