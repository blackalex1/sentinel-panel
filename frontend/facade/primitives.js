/**
 * Unified UI Primitives & Repeatable Macro-Patterns for Sentinel Panel
 *
 * Instead of treating 611 UI elements as unrelated one-offs, every control maps
 * to a small set of standardized primitive formats and repeatable patterns.
 * A theme/skin only needs to style these primitives once.
 */

import { UI_ELEMENT_KINDS as K } from "./runtime.js";

export const BUTTON_VARIANTS = Object.freeze({
    PRIMARY: "primary",
    SECONDARY: "secondary",
    DANGER: "danger",
    SUCCESS: "success",
    OUTLINE_SUCCESS: "outline-success",
    OUTLINE_DANGER: "outline-danger",
    ICON: "icon",
    NAV: "nav",
    TAB: "tab",
});

export const BUTTON_SIZES = Object.freeze({
    SM: "sm",
    MD: "md",
    BLOCK: "block",
});

export const FIELD_CONTROLS = Object.freeze({
    TEXT: "text",
    NUMBER: "number",
    PASSWORD: "password",
    URL: "url",
    EMAIL: "email",
    DATETIME: "datetime",
    SELECT: "select",
    SWITCH: "switch",
    RADIO: "radio",
    CODE: "code",
    TEXTAREA: "textarea",
    FILE: "file",
    HIDDEN: "hidden",
});

export const STATE_TONES = Object.freeze({
    RUNNING: "running",
    STOPPED: "stopped",
    ENABLED: "enabled",
    DISABLED: "disabled",
    AUTO: "auto",
    CUSTOM: "custom",
    INFO: "info",
    WARNING: "warning",
    DANGER: "danger",
    NEUTRAL: "neutral",
});

export const UI_PRIMITIVES = Object.freeze({
    buttonVariants: Object.values(BUTTON_VARIANTS),
    buttonSizes: Object.values(BUTTON_SIZES),
    fieldControls: Object.values(FIELD_CONTROLS),
    stateTones: Object.values(STATE_TONES),
});

export const UI_PATTERNS = Object.freeze({
    coreTab: {
        description: "Unified core management tab (Xray, Hysteria 2, sing-box): version manager, lifecycle controls, live log terminal, parsed/raw config editor.",
        slots: [
            "prereleaseToggle", "currVersion", "latestVersion", "prereleaseBadge",
            "versionSelect", "updateBtn", "restartBtn", "stopBtn",
            "copyLogsBtn", "clearLogsBtn", "logsTerminal",
            "configModeBadge", "configSaveBtn", "configResetBtn",
            "configTabParsedBtn", "configTabRawBtn", "configParsedContainer",
            "configRawContainer", "configCopyBtn", "configRawTextarea",
        ],
    },
    fieldWithAction: {
        description: "Input field paired with an inline generator, copy, or reveal trigger.",
        examples: [
            ["login.password", null],
            ["inboundModal.port", "inboundModal.genPortBtn"],
            ["inboundModal.hysteriaObfsPassword", "inboundModal.hysteriaGenObfsBtn"],
            ["inboundModal.realityPriv", "inboundModal.realityGenKeysBtn"],
            ["inboundModal.realityShortIds", "inboundModal.realityGenShortIdsBtn"],
            ["clientModal.email", "clientModal.genEmailBtn"],
            ["clientModal.uuid", "clientModal.genUuidBtn"],
            ["settings.security.apiToken", "settings.security.copyApiTokenBtn"],
            ["settings.security.secretPath", "settings.security.copySecretPathBtn"],
            ["settings.telegram.token", "settings.telegram.toggleTokenBtn"],
            ["settings.backups.newPassword", "settings.backups.genNewPasswordBtn"],
            ["settings.backups.setupPasswordInput", "settings.backups.setupGenPasswordBtn"],
            ["outboundModal.pinSha256", "outboundModal.fetchCertPinBtn"],
        ],
    },
    tableRowActions: {
        description: "Unified row action roles inside tables & cards.",
        roles: ["toggle", "edit", "delete", "links", "chart", "reset", "test-tcp", "test-http", "move-up", "move-down", "terminate"],
    },
});

/**
 * Build a standardized Core Tab schema entry for xray / hysteria / singbox.
 * Eliminates duplicating 22 identical slot definitions per engine while
 * relying purely on semantic `data-ui` contracts and allowing extensions via `extra`.
 */
export function createCoreFacadeSchema({
    coreId,
    component,
    renderComponent,
    extra = {},
}) {
    return {
        root: { kind: K.TAB, section: "cores", component },
        prereleaseToggle: {
            kind: K.FIELD,
            section: "cores",
            component,
            valueType: "boolean",
            control: FIELD_CONTROLS.SWITCH,
        },
        currVersion: { kind: K.TEXT, section: "cores", component },
        latestVersion: { kind: K.TEXT, section: "cores", component },
        prereleaseBadge: {
            kind: K.STATE,
            section: "cores",
            component,
            states: ["stable", "prerelease"],
        },
        versionSelect: {
            kind: K.FIELD,
            section: "cores",
            component,
            valueType: "string",
            control: FIELD_CONTROLS.SELECT,
        },
        updateBtn: {
            kind: K.ACTION,
            section: "cores",
            component,
            event: "click",
            variant: BUTTON_VARIANTS.PRIMARY,
            size: BUTTON_SIZES.MD,
        },
        restartBtn: {
            kind: K.ACTION,
            section: "cores",
            component,
            event: "click",
            variant: BUTTON_VARIANTS.SECONDARY,
            size: BUTTON_SIZES.MD,
        },
        stopBtn: {
            kind: K.ACTION,
            section: "cores",
            component,
            event: "click",
            variant: BUTTON_VARIANTS.DANGER,
            size: BUTTON_SIZES.MD,
        },

        // Logs terminal
        copyLogsBtn: {
            kind: K.ACTION,
            section: "cores",
            component,
            event: "click",
            variant: BUTTON_VARIANTS.ICON,
            size: BUTTON_SIZES.SM,
        },
        clearLogsBtn: {
            kind: K.ACTION,
            section: "cores",
            component,
            event: "click",
            variant: BUTTON_VARIANTS.ICON,
            size: BUTTON_SIZES.SM,
        },
        logsTerminal: {
            kind: K.TERMINAL,
            section: "cores",
            component,
        },

        // Config viewer & raw JSON editor
        configModeBadge: {
            kind: K.STATE,
            section: "cores",
            component,
            states: ["auto", "custom"],
        },
        configSaveBtn: {
            kind: K.ACTION,
            section: "cores",
            component,
            event: "click",
            variant: BUTTON_VARIANTS.SUCCESS,
            size: BUTTON_SIZES.SM,
        },
        configResetBtn: {
            kind: K.ACTION,
            section: "cores",
            component,
            event: "click",
            variant: BUTTON_VARIANTS.DANGER,
            size: BUTTON_SIZES.SM,
        },
        configTabParsedBtn: {
            kind: K.ACTION,
            section: "cores",
            component,
            event: "click",
            variant: BUTTON_VARIANTS.TAB,
            size: BUTTON_SIZES.SM,
        },
        configTabRawBtn: {
            kind: K.ACTION,
            section: "cores",
            component,
            event: "click",
            variant: BUTTON_VARIANTS.TAB,
            size: BUTTON_SIZES.SM,
        },
        configParsedContainer: { kind: K.CONTAINER, section: "cores", component },
        configRawContainer: { kind: K.CONTAINER, section: "cores", component },
        configCopyBtn: {
            kind: K.ACTION,
            section: "cores",
            component,
            event: "click",
            variant: BUTTON_VARIANTS.ICON,
            size: BUTTON_SIZES.SM,
        },
        configRawTextarea: {
            kind: K.FIELD,
            section: "cores",
            component,
            valueType: "string",
            control: FIELD_CONTROLS.CODE,
        },

        // Dynamic parsed view controls
        loglevelSelect: {
            kind: K.FIELD,
            section: "cores",
            component: renderComponent,
            valueType: "string",
            control: FIELD_CONTROLS.SELECT,
            dynamic: true,
        },
        configEditJsonButtons: {
            kind: K.COLLECTION,
            section: "cores",
            component: renderComponent,
            selector: `[data-ui="${coreId}.configParsedContainer"] .edit-json-btn`,
            dynamic: true,
        },

        ...extra,
    };
}
