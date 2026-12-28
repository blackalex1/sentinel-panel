/**
 * Sentinel Panel UI Facade Runtime
 *
 * Resolves UI elements strictly by semantic `data-ui` contract attributes
 * (with explicit `selector` support only for multi-element `collection` queries).
 */

export const UI_ELEMENT_KINDS = Object.freeze({
    OVERLAY: "overlay",
    MODAL: "modal",
    TAB: "tab",
    SECTION: "section",
    FORM: "form",
    ACTION: "action",
    FIELD: "field",
    TEXT: "text",
    STATE: "state",
    LIST: "list",
    COLLECTION: "collection",
    CANVAS: "canvas",
    CONTAINER: "container",
    TERMINAL: "terminal",
    PROGRESS: "progress",
    TEMPLATE: "template",
});

function isDescriptor(node) {
    return Boolean(node && typeof node === "object" && typeof node.kind === "string");
}

/**
 * Flatten a nested UI registry tree into a flat Map<dotKey, descriptor>.
 */
export function flattenUiRegistry(registry, prefix = "", out = new Map()) {
    if (!registry || typeof registry !== "object") return out;

    for (const [k, value] of Object.entries(registry)) {
        if (!value || typeof value !== "object") continue;
        const fullKey = prefix ? `${prefix}.${k}` : k;

        if (isDescriptor(value)) {
            const normalized = Object.freeze({
                ...value,
                key: fullKey,
                dataUi: value.dataUi || fullKey,
            });
            out.set(fullKey, normalized);
        } else {
            flattenUiRegistry(value, fullKey, out);
        }
    }
    return out;
}

function buildDataUiSelector(dataUi) {
    return `[data-ui="${String(dataUi).replace(/"/g, '\\"')}"]`;
}

function queryFirst(root, selector) {
    if (!root || !selector) return null;
    if (typeof root.querySelector !== "function") return null;
    try {
        return root.querySelector(selector);
    } catch (_e) {
        return null;
    }
}

function queryAll(root, selector) {
    if (!root || !selector) return [];
    if (typeof root.querySelectorAll !== "function") return [];
    try {
        return Array.from(root.querySelectorAll(selector));
    } catch (_e) {
        return [];
    }
}

function resolveDescriptorElement(meta, root = document) {
    if (!meta || !root) return null;

    const byContract = queryFirst(root, buildDataUiSelector(meta.dataUi));
    if (byContract) return byContract;

    if (meta.kind === UI_ELEMENT_KINDS.COLLECTION && meta.selector) {
        return queryFirst(root, meta.selector);
    }

    return null;
}

function resolveDescriptorElements(meta, root = document) {
    if (!meta || !root) return [];

    const byContract = queryAll(root, buildDataUiSelector(meta.dataUi));
    if (byContract.length > 0) return byContract;

    if (meta.kind === UI_ELEMENT_KINDS.COLLECTION && meta.selector) {
        return queryAll(root, meta.selector);
    }

    return [];
}

function coerceFieldValue(meta, rawValue) {
    if (!meta || rawValue === undefined) return rawValue;
    if (meta.valueType === "boolean") return Boolean(rawValue);
    if (meta.valueType === "number") {
        if (rawValue === "" || rawValue === null) return null;
        const n = Number(rawValue);
        return Number.isNaN(n) ? rawValue : n;
    }
    return rawValue;
}

/**
 * Create a facade instance bound to a declarative UI registry.
 */
export function createUiFacade(registry) {
    const flatMap = flattenUiRegistry(registry);

    function getMeta(key) {
        return flatMap.get(key) || null;
    }

    function requireMeta(key) {
        const meta = flatMap.get(key);
        if (!meta) {
            throw new Error(`Unknown UI facade key: "${key}"`);
        }
        return meta;
    }

    function el(key, root = document) {
        const meta = flatMap.get(key);
        if (!meta) return null;
        return resolveDescriptorElement(meta, root);
    }

    function all(key, root = document) {
        const meta = flatMap.get(key);
        if (!meta) return [];
        return resolveDescriptorElements(meta, root);
    }

    function exists(key, root = document) {
        return Boolean(el(key, root));
    }

    function getValue(key, root = document) {
        const meta = flatMap.get(key);
        const node = meta ? resolveDescriptorElement(meta, root) : null;
        if (!node) return undefined;

        const tag = (node.tagName || "").toUpperCase();
        if (tag === "INPUT" && (node.type === "checkbox" || node.type === "radio")) {
            return Boolean(node.checked);
        }
        if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") {
            return coerceFieldValue(meta, node.value);
        }
        return node.textContent;
    }

    function setValue(key, value, { root = document, dispatchChange = false } = {}) {
        const node = el(key, root);
        if (!node) return false;

        const tag = (node.tagName || "").toUpperCase();
        if (tag === "INPUT" && (node.type === "checkbox" || node.type === "radio")) {
            node.checked = Boolean(value);
        } else if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") {
            node.value = value ?? "";
            if (tag === "SELECT" && !dispatchChange && typeof node.dispatchEvent === "function" && typeof Event === "function") {
                node.dispatchEvent(new Event("customselect:sync"));
            }
        } else {
            node.textContent = value ?? "";
        }

        if (dispatchChange && typeof node.dispatchEvent === "function" && typeof Event === "function") {
            node.dispatchEvent(new Event("change", { bubbles: true }));
        }
        return true;
    }

    function setText(key, text, root = document) {
        const node = el(key, root);
        if (!node) return false;
        node.textContent = text == null ? "" : String(text);
        return true;
    }

    function setI18nText(key, i18nKey, text, root = document) {
        const node = el(key, root);
        if (!node) return false;
        if (i18nKey && typeof node.setAttribute === "function") {
            node.setAttribute("data-i18n", i18nKey);
        }
        node.textContent = text == null ? "" : String(text);
        return true;
    }

    function setState(key, state, { text, i18nKey, root = document } = {}) {
        const node = el(key, root);
        if (!node) return false;

        if (typeof node.setAttribute === "function") {
            if (state === null || state === undefined || state === "") {
                if (typeof node.removeAttribute === "function") {
                    node.removeAttribute("data-state");
                }
            } else {
                node.setAttribute("data-state", String(state));
            }
            if (i18nKey) {
                node.setAttribute("data-i18n", i18nKey);
            } else if (text !== undefined && typeof node.removeAttribute === "function") {
                node.removeAttribute("data-i18n");
            }
        }

        if (text !== undefined) {
            node.textContent = text == null ? "" : String(text);
        }
        return true;
    }

    function setVisible(key, visible, { display = "", root = document } = {}) {
        const node = el(key, root);
        if (!node || !node.style) return false;
        node.style.display = visible ? display : "none";
        if (typeof node.setAttribute === "function") {
            node.setAttribute("data-visible", visible ? "true" : "false");
        }
        return true;
    }

    function show(key, opts) {
        return setVisible(key, true, opts);
    }

    function hide(key, opts) {
        return setVisible(key, false, opts);
    }

    function setDisabled(key, disabled, root = document) {
        const node = el(key, root);
        if (!node) return false;
        node.disabled = Boolean(disabled);
        return true;
    }

    function toggleClass(key, className, force, root = document) {
        const node = el(key, root);
        if (!node || !node.classList) return false;
        if (force === undefined) {
            node.classList.toggle(className);
        } else {
            node.classList.toggle(className, Boolean(force));
        }
        return true;
    }

    /**
     * Single source of truth for modal open/close animations across all panel themes.
     * Adjust timing, easing, or keyframes here to change every modal uniformly.
     */
    const MODAL_ANIMATION = Object.freeze({
        duration: 200,
        openEasing: "cubic-bezier(0.16, 1, 0.3, 1)",
        closeEasing: "cubic-bezier(0.4, 0, 0.2, 1)",
        cardSelector: ".modal-card, .modal-content",
        backdropOpenKeyframes: [{ opacity: 0 }, { opacity: 1 }],
        backdropCloseKeyframes: [{ opacity: 1 }, { opacity: 0 }],
        cardOpenKeyframes: [
            { opacity: 0, transform: "scale(0.96) translateY(8px)" },
            { opacity: 1, transform: "scale(1) translateY(0)" },
        ],
        cardCloseKeyframes: [
            { opacity: 1, transform: "scale(1) translateY(0)" },
            { opacity: 0, transform: "scale(0.95) translateY(10px)" },
        ],
    });

    const activeModalAnims = new WeakMap();
    const modalAnimTokens = new WeakMap();

    function isModalElement(node) {
        if (!node) return false;
        const hasClass = (cls) => Boolean(
            node.classList && typeof node.classList.contains === "function" && node.classList.contains(cls),
        );
        if (hasClass("overlay")) return false;
        return hasClass("modal") || (typeof node.getAttribute === "function" && node.getAttribute("data-ui-kind") === "modal");
    }

    function prefersReducedMotion() {
        if (typeof document !== "undefined" && document.body?.classList?.contains("perf-lite")) {
            return true;
        }
        return typeof window !== "undefined"
            && typeof window.matchMedia === "function"
            && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    }

    function clearModalTransitionStyles(node) {
        if (!node || !node.style) return;
        node.style.display = "";
        node.style.pointerEvents = "";
    }

    function cancelModalAnim(node) {
        const nextToken = (modalAnimTokens.get(node) || 0) + 1;
        modalAnimTokens.set(node, nextToken);
        const anims = activeModalAnims.get(node);
        if (Array.isArray(anims)) {
            for (const anim of anims) {
                try {
                    if (anim && typeof anim.cancel === "function") anim.cancel();
                } catch {}
            }
            activeModalAnims.delete(node);
        }
        return nextToken;
    }

    function runModalAnimation(node, direction, onComplete) {
        if (typeof node.animate !== "function" || prefersReducedMotion()) {
            return false;
        }
        const token = modalAnimTokens.get(node) || 0;
        const isOpen = direction === "open";
        const options = {
            duration: MODAL_ANIMATION.duration,
            easing: isOpen ? MODAL_ANIMATION.openEasing : MODAL_ANIMATION.closeEasing,
            fill: isOpen ? "none" : "forwards",
        };
        const card = typeof node.querySelector === "function"
            ? node.querySelector(MODAL_ANIMATION.cardSelector)
            : null;
        const anims = [];
        try {
            const backdropAnim = node.animate(
                isOpen ? MODAL_ANIMATION.backdropOpenKeyframes : MODAL_ANIMATION.backdropCloseKeyframes,
                options,
            );
            if (backdropAnim) anims.push(backdropAnim);
            if (card && typeof card.animate === "function") {
                const cardAnim = card.animate(
                    isOpen ? MODAL_ANIMATION.cardOpenKeyframes : MODAL_ANIMATION.cardCloseKeyframes,
                    options,
                );
                if (cardAnim) anims.push(cardAnim);
            }
        } catch {
            return false;
        }
        if (anims.length === 0) return false;

        activeModalAnims.set(node, anims);
        let settled = false;
        const finalize = () => {
            if (settled || modalAnimTokens.get(node) !== token) return;
            settled = true;
            activeModalAnims.delete(node);
            // Clear inline display before canceling forwards fill so the hidden modal never flashes.
            if (onComplete) onComplete();
            for (const anim of anims) {
                try {
                    if (anim && typeof anim.cancel === "function") anim.cancel();
                } catch {}
            }
        };
        anims[0].onfinish = finalize;
        if (anims[0].finished && typeof anims[0].finished.then === "function") {
            anims[0].finished.then(finalize, () => {});
        }
        return true;
    }

    function openModalElement(node) {
        if (!node) return false;
        cancelModalAnim(node);
        clearModalTransitionStyles(node);
        if (node.classList) node.classList.add("active");
        if (typeof node.setAttribute === "function") node.setAttribute("data-state", "open");
        if (isModalElement(node)) {
            runModalAnimation(node, "open");
        }
        return true;
    }

    function closeModalElement(node) {
        if (!node) return false;
        const wasOpen = Boolean(
            (node.classList && typeof node.classList.contains === "function" && node.classList.contains("active"))
            || (typeof node.getAttribute === "function" && node.getAttribute("data-state") === "open"),
        );
        if (node.classList) node.classList.remove("active");
        if (typeof node.setAttribute === "function") node.setAttribute("data-state", "closed");
        if (!wasOpen) {
            if (!activeModalAnims.has(node)) {
                clearModalTransitionStyles(node);
            }
            return true;
        }
        if (!isModalElement(node)) return true;

        cancelModalAnim(node);
        if (node.style) {
            node.style.display = "flex";
            node.style.pointerEvents = "none";
        }
        const started = runModalAnimation(node, "close", () => clearModalTransitionStyles(node));
        if (!started) {
            clearModalTransitionStyles(node);
        }
        return true;
    }

    function openModal(key, root = document) {
        return openModalElement(el(key, root));
    }

    function closeModal(key, root = document) {
        return closeModalElement(el(key, root));
    }

    function on(key, eventName, handler, { root = document, options } = {}) {
        const nodes = all(key, root);
        if (nodes.length === 0) return () => {};
        for (const node of nodes) {
            node.addEventListener(eventName, handler, options);
        }
        return () => {
            for (const node of nodes) {
                if (typeof node.removeEventListener === "function") {
                    node.removeEventListener(eventName, handler, options);
                }
            }
        };
    }

    /**
     * Declaratively bind multiple action/field handlers from a { [facadeKey]: handler } map.
     * Uses each descriptor's default `event` (e.g. "click", "submit") unless overridden.
     */
    function bindActions(actionHandlers, { root = document, eventName = null } = {}) {
        const unsubscribers = [];
        if (!actionHandlers || typeof actionHandlers !== "object") return () => {};

        for (const [key, handler] of Object.entries(actionHandlers)) {
            if (typeof handler !== "function") continue;
            const meta = flatMap.get(key);
            const ev = eventName || (meta && meta.event) || (meta && meta.kind === UI_ELEMENT_KINDS.FIELD ? "change" : "click");
            unsubscribers.push(on(key, ev, handler, { root }));
        }

        return () => {
            for (const unsub of unsubscribers) unsub();
        };
    }

    /**
     * Read all field descriptors under a dot-prefix (e.g. "settings.security") into an object.
     * Uses `meta.bindKey` when defined, otherwise the relative field name.
     */
    function readGroup(groupPrefix, { root = document, includeHidden = true } = {}) {
        const prefix = groupPrefix.endsWith(".") ? groupPrefix : `${groupPrefix}.`;
        const result = {};

        for (const [key, meta] of flatMap.entries()) {
            if (!key.startsWith(prefix)) continue;
            if (meta.kind !== UI_ELEMENT_KINDS.FIELD) continue;
            if (!includeHidden && meta.control === "hidden") continue;
            if (!exists(key, root)) continue;

            const targetKey = meta.bindKey || key.slice(prefix.length);
            result[targetKey] = getValue(key, root);
        }

        return result;
    }

    /**
     * Populate all field descriptors under a dot-prefix from a data object.
     * Matches `data[meta.bindKey]` or `data[relativeKey]`.
     */
    function fillGroup(groupPrefix, data, { root = document, dispatchChange = false } = {}) {
        if (!data || typeof data !== "object") return 0;
        const prefix = groupPrefix.endsWith(".") ? groupPrefix : `${groupPrefix}.`;
        let updated = 0;

        for (const [key, meta] of flatMap.entries()) {
            if (!key.startsWith(prefix)) continue;
            if (meta.kind !== UI_ELEMENT_KINDS.FIELD) continue;

            const relKey = key.slice(prefix.length);
            const lookupKey = meta.bindKey && Object.prototype.hasOwnProperty.call(data, meta.bindKey)
                ? meta.bindKey
                : (Object.prototype.hasOwnProperty.call(data, relKey) ? relKey : null);

            if (!lookupKey) continue;
            if (setValue(key, data[lookupKey], { root, dispatchChange })) {
                updated += 1;
            }
        }

        return updated;
    }

    function delegate(containerKey, itemSelector, eventName, handler, { root = document } = {}) {
        const container = el(containerKey, root);
        if (!container) return () => {};

        const wrapped = (event) => {
            const target = event.target && typeof event.target.closest === "function"
                ? event.target.closest(itemSelector)
                : null;
            if (!target || !container.contains(target)) return;
            handler(event, target);
        };
        container.addEventListener(eventName, wrapped);
        return () => container.removeEventListener(eventName, wrapped);
    }

    /**
     * Render an array of items into a list container.
     * Supports skin-provided <template> elements or an explicit item builder callback.
     */
    function renderList(listKey, items, renderItem, { templateKey = null, emptyState = null, root = document } = {}) {
        const container = el(listKey, root);
        if (!container) return false;

        container.innerHTML = "";
        const list = Array.isArray(items) ? items : [];

        if (list.length === 0) {
            if (typeof emptyState === "function") {
                const emptyNode = emptyState();
                if (emptyNode) container.appendChild(emptyNode);
            }
            return true;
        }

        const tplNode = templateKey ? el(templateKey, root) : null;
        const fragment = typeof document.createDocumentFragment === "function"
            ? document.createDocumentFragment()
            : null;

        list.forEach((item, index) => {
            let rowNode = null;
            if (tplNode && "content" in tplNode) {
                const clone = tplNode.content.cloneNode(true);
                rowNode = renderItem(item, index, clone) || clone;
            } else {
                rowNode = renderItem(item, index, null);
            }
            if (rowNode) {
                if (fragment) {
                    fragment.appendChild(rowNode);
                } else {
                    container.appendChild(rowNode);
                }
            }
        });

        if (fragment) {
            container.appendChild(fragment);
        }
        return true;
    }

    /**
     * Populate cloned <template> elements declaratively using `data-slot`, `data-slot-html`,
     * and `data-action` markers so custom themes can change DOM tags and structure freely.
     */
    function fillTemplate(rootNode, { text = {}, html = {}, values = {}, attrs = {}, states = {} } = {}) {
        if (!rootNode || typeof rootNode.querySelectorAll !== "function") return rootNode;

        const findTargets = (slot) => Array.from(rootNode.querySelectorAll(`[data-slot="${slot}"], [data-action="${slot}"]`));

        for (const [slot, val] of Object.entries(text)) {
            for (const node of rootNode.querySelectorAll(`[data-slot="${slot}"]`)) {
                node.textContent = val == null ? "" : String(val);
            }
        }
        for (const [slot, val] of Object.entries(html)) {
            for (const node of rootNode.querySelectorAll(`[data-slot-html="${slot}"]`)) {
                node.innerHTML = val == null ? "" : String(val);
            }
        }
        for (const [slot, val] of Object.entries(values)) {
            for (const node of findTargets(slot)) {
                const tag = (node.tagName || "").toUpperCase();
                if (tag === "INPUT" && (node.type === "checkbox" || node.type === "radio")) {
                    node.checked = Boolean(val);
                } else if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") {
                    node.value = val ?? "";
                } else {
                    node.textContent = val ?? "";
                }
            }
        }
        for (const [slot, stateVal] of Object.entries(states)) {
            for (const node of findTargets(slot)) {
                if (typeof node.setAttribute === "function") {
                    if (stateVal === null || stateVal === undefined || stateVal === "") {
                        if (typeof node.removeAttribute === "function") node.removeAttribute("data-state");
                    } else {
                        node.setAttribute("data-state", String(stateVal));
                    }
                }
            }
        }
        for (const [slot, attrMap] of Object.entries(attrs)) {
            if (!attrMap || typeof attrMap !== "object") continue;
            for (const node of findTargets(slot)) {
                for (const [attrName, attrVal] of Object.entries(attrMap)) {
                    if (attrName === "disabled" || attrName === "checked") {
                        node[attrName] = Boolean(attrVal);
                    } else if (attrVal === null || attrVal === undefined || attrVal === false) {
                        if (typeof node.removeAttribute === "function") node.removeAttribute(attrName);
                    } else if (typeof node.setAttribute === "function") {
                        node.setAttribute(attrName, String(attrVal));
                    }
                }
            }
        }
        return rootNode;
    }

    /**
     * Stamp standardized `data-ui` and primitive contract attributes onto a
     * dynamically created DOM node for the given facade key.
     */
    function applyContract(node, key) {
        if (!node || typeof node.setAttribute !== "function") return node;
        const meta = requireMeta(key);
        if (meta.kind !== UI_ELEMENT_KINDS.COLLECTION) {
            node.setAttribute("data-ui", meta.dataUi);
        }
        node.setAttribute("data-ui-kind", meta.kind);
        if (meta.variant) node.setAttribute("data-ui-variant", meta.variant);
        if (meta.size) node.setAttribute("data-ui-size", meta.size);
        if (meta.control) node.setAttribute("data-ui-control", meta.control);
        return node;
    }

    function listKeys({ section = null, kind = null } = {}) {
        const keys = [];
        for (const [key, meta] of flatMap.entries()) {
            if (section && meta.section !== section) continue;
            if (kind && meta.kind !== kind) continue;
            keys.push(key);
        }
        return keys;
    }

    function listSections() {
        const sections = new Set();
        for (const meta of flatMap.values()) {
            if (meta.section) sections.add(meta.section);
        }
        return Array.from(sections);
    }

    function getPrimitivesSummary() {
        const byKind = {};
        const byVariant = {};
        const byControl = {};

        for (const meta of flatMap.values()) {
            byKind[meta.kind] = (byKind[meta.kind] || 0) + 1;
            if (meta.variant) byVariant[meta.variant] = (byVariant[meta.variant] || 0) + 1;
            if (meta.control) byControl[meta.control] = (byControl[meta.control] || 0) + 1;
        }
        return { total: flatMap.size, byKind, byVariant, byControl };
    }

    /**
     * Audit current DOM against the UI facade contract.
     * Useful when authoring or verifying a new skin/design.
     */
    function auditDom({ root = document, section = null, includeDynamic = false, includeOptional = false } = {}) {
        const bound = [];
        const missing = [];
        const skipped = [];

        for (const [key, meta] of flatMap.entries()) {
            if (section && meta.section !== section) continue;
            if (!includeDynamic && meta.dynamic) {
                skipped.push({ key, reason: "dynamic", kind: meta.kind });
                continue;
            }
            if (!includeOptional && meta.optional) {
                skipped.push({ key, reason: "optional", kind: meta.kind });
                continue;
            }

            const matched = resolveDescriptorElements(meta, root);
            if (matched.length > 0) {
                bound.push({
                    key,
                    kind: meta.kind,
                    count: matched.length,
                });
            } else {
                missing.push({
                    key,
                    kind: meta.kind,
                    dataUi: meta.dataUi,
                    selector: meta.selector || null,
                    component: meta.component || null,
                });
            }
        }

        return {
            total: flatMap.size,
            boundCount: bound.length,
            missingCount: missing.length,
            skippedCount: skipped.length,
            bound,
            missing,
            skipped,
        };
    }

    return Object.freeze({
        registry,
        entries: flatMap,
        getMeta,
        requireMeta,
        el,
        all,
        exists,
        getValue,
        setValue,
        setText,
        setI18nText,
        setState,
        setVisible,
        show,
        hide,
        setDisabled,
        toggleClass,
        openModal,
        closeModal,
        openModalElement,
        closeModalElement,
        on,
        bindActions,
        readGroup,
        fillGroup,
        delegate,
        renderList,
        fillTemplate,
        applyContract,
        listKeys,
        listSections,
        getPrimitivesSummary,
        auditDom,
    });
}
