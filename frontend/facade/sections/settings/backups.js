import { UI_ELEMENT_KINDS as K } from "../../runtime.js";
import { BUTTON_SIZES as S, BUTTON_VARIANTS as B, FIELD_CONTROLS as C } from "../../primitives.js";

export const settingsBackupsFacade = {
    root: { kind: K.SECTION, section: "settings", component: "components/settings/backups.html" },
    enable: { kind: K.FIELD, section: "settings", component: "components/settings/backups.html", valueType: "boolean", control: C.SWITCH, bindKey: "backup_enabled" },
    telegram: { kind: K.FIELD, section: "settings", component: "components/settings/backups.html", valueType: "boolean", control: C.SWITCH, bindKey: "backup_telegram" },
    encrypt: { kind: K.FIELD, section: "settings", component: "components/settings/backups.html", valueType: "boolean", control: C.SWITCH, bindKey: "backup_encrypt" },
    passwordGroup: { kind: K.CONTAINER, section: "settings", component: "components/settings/backups.html" },
    passwordCheck: { kind: K.FIELD, section: "settings", component: "components/settings/backups.html", valueType: "boolean", control: C.SWITCH, optional: true },
    currentPassword: { kind: K.FIELD, section: "settings", component: "components/settings/backups.html", valueType: "password", control: C.PASSWORD },
    newPassword: { kind: K.FIELD, section: "settings", component: "components/settings/backups.html", valueType: "string", control: C.TEXT },
    genNewPasswordBtn: { kind: K.ACTION, section: "settings", component: "components/settings/backups.html", event: "click", variant: B.SECONDARY, size: S.SM },
    confirmPassword: { kind: K.FIELD, section: "settings", component: "components/settings/backups.html", valueType: "password", control: C.PASSWORD },
    changePasswordBtn: { kind: K.ACTION, section: "settings", component: "components/settings/backups.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },
    passwordWarning: { kind: K.CONTAINER, section: "settings", component: "components/settings/backups.html" },
    interval: { kind: K.FIELD, section: "settings", component: "components/settings/backups.html", valueType: "string", control: C.SELECT, bindKey: "backup_interval" },
    rotationGroup: { kind: K.CONTAINER, section: "settings", component: "components/settings/backups.html" },
    rotation: { kind: K.FIELD, section: "settings", component: "components/settings/backups.html", valueType: "number", control: C.NUMBER, bindKey: "backup_rotation" },
    saveBtn: { kind: K.ACTION, section: "settings", component: "components/settings/backups.html", event: "click", variant: B.PRIMARY, size: S.BLOCK },
    downloadBtn: { kind: K.ACTION, section: "settings", component: "components/settings/backups.html", event: "click", variant: B.SECONDARY, size: S.BLOCK },
    triggerUploadBtn: { kind: K.ACTION, section: "settings", component: "components/settings/backups.html", event: "click", variant: B.SECONDARY, size: S.BLOCK },
    clearBtn: { kind: K.ACTION, section: "settings", component: "components/settings/backups.html", event: "click", variant: B.DANGER, size: S.BLOCK },
    fileInput: { kind: K.FIELD, section: "settings", component: "components/settings/backups.html", valueType: "file", control: C.FILE },

    // Backup password setup modal
    passwordModal: { kind: K.MODAL, section: "settings", component: "components/settings/backups.html" },
    passwordModalCloseBtn: { kind: K.ACTION, section: "settings", component: "components/settings/backups.html", event: "click", variant: B.ICON, size: S.SM },
    setupPasswordInput: { kind: K.FIELD, section: "settings", component: "components/settings/backups.html", valueType: "string", control: C.TEXT },
    setupGenPasswordBtn: { kind: K.ACTION, section: "settings", component: "components/settings/backups.html", event: "click", variant: B.SECONDARY, size: S.SM },
    setupConfirmInput: { kind: K.FIELD, section: "settings", component: "components/settings/backups.html", valueType: "password", control: C.PASSWORD },
    passwordModalCancelBtn: { kind: K.ACTION, section: "settings", component: "components/settings/backups.html", event: "click", variant: B.SECONDARY, size: S.MD },
    passwordModalSaveBtn: { kind: K.ACTION, section: "settings", component: "components/settings/backups.html", event: "click", variant: B.PRIMARY, size: S.MD },
};
