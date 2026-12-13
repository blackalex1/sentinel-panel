/**
 * Unified UI Facade Entry Point for Sentinel Panel
 *
 * Exports:
 *  - `UI_REGISTRY`: hierarchical catalog of every field, button, badge, modal,
 *    list, canvas, and container across the panel.
 *  - `UI_FIELDS`: flattened Map<dotKey, descriptor> of all registered elements.
 *  - `UI_PRIMITIVES` / `UI_PATTERNS`: standardized primitive formats & repeatable patterns.
 *  - `ui`: runtime facade instance resolving elements by semantic `data-ui` contract.
 */

import { createUiFacade, flattenUiRegistry, UI_ELEMENT_KINDS } from "./runtime.js";
import {
    BUTTON_SIZES,
    BUTTON_VARIANTS,
    FIELD_CONTROLS,
    STATE_TONES,
    UI_PATTERNS,
    UI_PRIMITIVES,
    createCoreFacadeSchema,
} from "./primitives.js";
import { shellSection } from "./sections/shell/index.js";
import { dashboardSection } from "./sections/dashboard/index.js";
import { inboundsSection } from "./sections/inbounds/index.js";
import { coresSection } from "./sections/cores/index.js";
import { routingSection } from "./sections/routing/index.js";
import { settingsSection } from "./sections/settings/index.js";

export const UI_SECTIONS = Object.freeze({
    shell: shellSection,
    dashboard: dashboardSection,
    inbounds: inboundsSection,
    cores: coresSection,
    routing: routingSection,
    settings: settingsSection,
});

export const UI_REGISTRY = Object.freeze({
    ...shellSection,
    ...dashboardSection,
    ...inboundsSection,
    ...coresSection,
    ...routingSection,
    ...settingsSection,
});

export const UI_FIELDS = flattenUiRegistry(UI_REGISTRY);

export const ui = createUiFacade(UI_REGISTRY);

export {
    BUTTON_SIZES,
    BUTTON_VARIANTS,
    FIELD_CONTROLS,
    STATE_TONES,
    UI_ELEMENT_KINDS,
    UI_PATTERNS,
    UI_PRIMITIVES,
    createCoreFacadeSchema,
    createUiFacade,
    flattenUiRegistry,
};
