import json
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

PANEL_DIR = Path(__file__).resolve().parent.parent.parent
FRONTEND_DIR = PANEL_DIR / "frontend"
FACADE_DIR = FRONTEND_DIR / "facade"


class _HtmlContractCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.data_ui_keys = set()
        self.interactive_ids_with_ui = set()
        self.interactive_ids_missing_ui = set()

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        dui = attr_map.get("data-ui")
        if dui:
            self.data_ui_keys.add(dui)

        el_id = attr_map.get("id")
        if not el_id:
            return
        classes = set((attr_map.get("class") or "").split())
        is_interactive = (
            tag in ("button", "input", "select", "textarea", "form", "canvas", "tbody")
            or "modal" in classes
            or "tab-content" in classes
            or "settings-section-panel" in classes
        )
        if is_interactive:
            if dui:
                self.interactive_ids_with_ui.add(el_id)
            else:
                self.interactive_ids_missing_ui.add(el_id)


def _collect_active_html_contracts():
    collector = _HtmlContractCollector()
    default_theme_dir = FRONTEND_DIR / "themes" / "default"
    html_files = [default_theme_dir / "index.html"]
    html_files.extend(sorted((default_theme_dir / "components").rglob("*.html")))

    for path in html_files:
        collector.feed(path.read_text(encoding="utf-8"))
    return collector.data_ui_keys, collector.interactive_ids_missing_ui


def test_facade_esm_exports_and_runtime_behavior():
    """Verify facade ESM modules, unified primitives, direct data-ui resolution, and HTML coverage in Node."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node binary not available")

    facade_url = (FACADE_DIR / "index.js").resolve().as_uri()
    shared_core_url = (FRONTEND_DIR / "js" / "modules" / "shared" / "core_controller.js").resolve().as_uri()
    shared_client_url = (FRONTEND_DIR / "js" / "modules" / "shared" / "client_presenter.js").resolve().as_uri()
    xray_core_url = (FRONTEND_DIR / "js" / "modules" / "xray" / "core.js").resolve().as_uri()
    hysteria_core_url = (FRONTEND_DIR / "js" / "modules" / "hysteria" / "core.js").resolve().as_uri()
    singbox_core_url = (FRONTEND_DIR / "js" / "modules" / "singbox" / "core.js").resolve().as_uri()

    script = f"""
const {{
  ui, UI_REGISTRY, UI_FIELDS, UI_SECTIONS, UI_ELEMENT_KINDS,
  UI_PRIMITIVES, UI_PATTERNS, BUTTON_VARIANTS, FIELD_CONTROLS, createUiFacade,
}} = await import({facade_url!r});

if (!ui || !UI_REGISTRY || !UI_FIELDS || !UI_SECTIONS || !UI_ELEMENT_KINDS || !UI_PRIMITIVES || !UI_PATTERNS) {{
  throw new Error("Missing expected exports from facade/index.js");
}}
if (UI_FIELDS.size < 200) {{
  throw new Error("Expected full panel UI catalog (>200 entries), got " + UI_FIELDS.size);
}}

// Build a minimal DOM stub supporting direct data-ui + collection selectors + events + template cloning
function makeNode(tag, attrs = {{}}) {{
  const listeners = new Map();
  const children = [];
  const classSet = new Set((attrs.class || "").split(/\\s+/).filter(Boolean));
  const node = {{
    tagName: tag.toUpperCase(),
    id: attrs.id || "",
    type: attrs.type || "",
    value: attrs.value || "",
    checked: Boolean(attrs.checked),
    disabled: false,
    textContent: "",
    innerHTML: "",
    style: {{}},
    attrs: {{ ...attrs }},
    children,
    classList: {{
      add(c) {{ classSet.add(c); }},
      remove(c) {{ classSet.delete(c); }},
      contains(c) {{ return classSet.has(c); }},
      toggle(c, force) {{
        if (force === undefined) {{
          if (classSet.has(c)) {{ classSet.delete(c); return false; }}
          classSet.add(c); return true;
        }}
        if (force) classSet.add(c); else classSet.delete(c);
        return Boolean(force);
      }},
    }},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return this.attrs[k] ?? null; }},
    removeAttribute(k) {{ delete this.attrs[k]; }},
    addEventListener(ev, fn) {{
      if (!listeners.has(ev)) listeners.set(ev, []);
      listeners.get(ev).push(fn);
    }},
    removeEventListener(ev, fn) {{
      const list = listeners.get(ev) || [];
      listeners.set(ev, list.filter(x => x !== fn));
    }},
    dispatchEvent(ev) {{
      for (const fn of (listeners.get(ev.type) || [])) fn(ev);
    }},
    appendChild(child) {{ children.push(child); return child; }},
    contains(other) {{ return this === other || children.includes(other); }},
    closest(sel) {{
      if (sel === ".item" && classSet.has("item")) return this;
      return null;
    }},
    querySelector(sel) {{
      for (const c of children) {{
        if (sel === `[data-ui="${{c.attrs["data-ui"]}}"]`) return c;
        if (sel === ".col-item" && c.classList.contains("col-item")) return c;
        const deep = c.querySelector(sel);
        if (deep) return deep;
      }}
      return null;
    }},
    querySelectorAll(sel) {{
      const res = [];
      for (const c of children) {{
        if (sel === `[data-ui="${{c.attrs["data-ui"]}}"]`) res.push(c);
        if (sel === ".col-item" && c.classList.contains("col-item")) res.push(c);
        res.push(...c.querySelectorAll(sel));
      }}
      return res;
    }},
  }};
  return node;
}}

const root = makeNode("div");
const unboundIdBtn = makeNode("button", {{ id: "old-btn" }});
const contractBtn = makeNode("button", {{ "data-ui": "sample.btn" }});
const textInput = makeNode("input", {{ "data-ui": "sample.textOnly", id: "txt-in", type: "text" }});
const numInput = makeNode("input", {{ "data-ui": "sample.port", id: "num-in", type: "number" }});
const checkInput = makeNode("input", {{ "data-ui": "sample.flag", id: "chk-in", type: "checkbox" }});
const colItemA = makeNode("button", {{ class: "col-item" }});
const colItemB = makeNode("button", {{ class: "col-item" }});
const badge = makeNode("span", {{ "data-ui": "sample.badge" }});
const modal = makeNode("div", {{ "data-ui": "sample.modal" }});
const listEl = makeNode("ul", {{ "data-ui": "sample.list" }});
const tplEl = makeNode("template", {{ "data-ui": "sample.rowTpl" }});
tplEl.content = {{
  cloneNode() {{ return makeNode("li", {{ class: "item" }}); }}
}};
[unboundIdBtn, contractBtn, textInput, numInput, checkInput, colItemA, colItemB, badge, modal, listEl, tplEl].forEach(n => root.appendChild(n));

globalThis.window = {{
  addEventListener() {{}},
  dispatchEvent() {{}},
}};
globalThis.localStorage = {{ getItem() {{ return "ru"; }}, setItem() {{}} }};
globalThis.document = {{
  addEventListener() {{}},
  removeEventListener() {{}},
  getElementById() {{ return null; }},
  querySelector(sel) {{ return root.querySelector(sel); }},
  querySelectorAll(sel) {{ return root.querySelectorAll(sel); }},
  createDocumentFragment() {{ return makeNode("fragment"); }},
}};
globalThis.Event = class Event {{ constructor(type) {{ this.type = type; }} }};

const testFacade = createUiFacade({{
  sample: {{
    btn: {{ kind: "action", section: "test", variant: BUTTON_VARIANTS.PRIMARY, size: "md" }},
    textOnly: {{ kind: "field", section: "test", valueType: "string", control: FIELD_CONTROLS.TEXT, bindKey: "api_token" }},
    port: {{ kind: "field", section: "test", valueType: "number", control: FIELD_CONTROLS.NUMBER, bindKey: "listen_port" }},
    flag: {{ kind: "field", section: "test", valueType: "boolean", control: FIELD_CONTROLS.SWITCH, bindKey: "enabled" }},
    items: {{ kind: "collection", section: "test", selector: ".col-item" }},
    badge: {{ kind: "state", section: "test" }},
    modal: {{ kind: "modal", section: "test" }},
    list: {{ kind: "list", section: "test" }},
    rowTpl: {{ kind: "template", section: "test" }},
    missingField: {{ kind: "field", section: "test", control: FIELD_CONTROLS.TEXT }},
    dynField: {{ kind: "field", section: "test", control: FIELD_CONTROLS.TEXT, dynamic: true }},
  }},
}});

// Direct data-ui resolution (no #id fallback)
if (testFacade.el("sample.btn") !== contractBtn) {{
  throw new Error("Expected [data-ui] element to resolve sample.btn");
}}
if (testFacade.el("sample.missingField") !== null) {{
  throw new Error("Expected missingField to resolve null");
}}
if (testFacade.all("sample.items").length !== 2) {{
  throw new Error("Expected collection selector to resolve 2 items");
}}
// Batch fillGroup + readGroup with bindKey & valueType coercion
const filled = testFacade.fillGroup("sample", {{ api_token: "secret-1", listen_port: 8443, enabled: true }});
if (filled !== 3) throw new Error("Expected fillGroup to update 3 fields, got " + filled);
const groupData = testFacade.readGroup("sample");
if (groupData.api_token !== "secret-1" || groupData.listen_port !== 8443 || groupData.enabled !== true) {{
  throw new Error("readGroup mismatch: " + JSON.stringify(groupData));
}}
// bindActions
let clicked = 0;
const unbind = testFacade.bindActions({{ "sample.btn": () => {{ clicked += 1; }} }});
contractBtn.dispatchEvent(new Event("click"));
unbind();
contractBtn.dispatchEvent(new Event("click"));
if (clicked !== 1) throw new Error("bindActions / unbind failed, clicked=" + clicked);
// applyContract for dynamic elements
const dynNode = makeNode("button");
testFacade.applyContract(dynNode, "sample.btn");
if (
  dynNode.getAttribute("data-ui") !== "sample.btn" ||
  dynNode.getAttribute("data-ui-kind") !== "action" ||
  dynNode.getAttribute("data-ui-variant") !== "primary" ||
  dynNode.getAttribute("data-ui-size") !== "md"
) {{
  throw new Error("applyContract failed: " + JSON.stringify(dynNode.attrs));
}}
testFacade.applyContract(textInput, "sample.textOnly");
if (textInput.getAttribute("data-ui-control") !== "text") {{
  throw new Error("applyContract failed to set data-ui-control");
}}
// State + Modal + List template
testFacade.setState("sample.badge", "enabled", {{ text: "ON" }});
if (badge.getAttribute("data-state") !== "enabled" || badge.textContent !== "ON") {{
  throw new Error("setState failed");
}}
testFacade.openModal("sample.modal");
if (!modal.classList.contains("active") || modal.getAttribute("data-state") !== "open") {{
  throw new Error("openModal failed");
}}
testFacade.closeModal("sample.modal");
if (modal.classList.contains("active") || modal.getAttribute("data-state") !== "closed") {{
  throw new Error("closeModal failed");
}}
testFacade.renderList("sample.list", ["a", "b"], (item, _idx, clone) => {{
  clone.textContent = item;
  return clone;
}}, {{ templateKey: "sample.rowTpl" }});
if (listEl.children.length !== 1 || listEl.children[0].children.length !== 2) {{
  throw new Error("renderList with template failed");
}}
// Audit DOM
const audit = testFacade.auditDom();
if (audit.missingCount !== 1 || audit.missing[0].key !== "sample.missingField") {{
  throw new Error("auditDom mismatch: " + JSON.stringify(audit));
}}

// Verify every descriptor in UI_FIELDS satisfies pure data-ui contract rules
const invalidMeta = [];
for (const [key, meta] of UI_FIELDS.entries()) {{
  if (meta.kind === "action" && !meta.variant) invalidMeta.push(key + " (missing variant)");
  if (meta.kind === "field" && !meta.control) invalidMeta.push(key + " (missing control)");
  if ("legacySelector" in meta) invalidMeta.push(key + " (forbidden legacySelector)");
  if ("fallbackSelectors" in meta) invalidMeta.push(key + " (forbidden fallbackSelectors)");
  if (meta.kind === "collection" && !meta.selector) invalidMeta.push(key + " (collection missing selector)");
}}
if (invalidMeta.length > 0) {{
  throw new Error("Invalid descriptors in UI_FIELDS: " + invalidMeta.join(", "));
}}

// Smoke import unified shared & core modules in Node ESM
const sharedCore = await import({shared_core_url!r});
const sharedClient = await import({shared_client_url!r});
const xrayCore = await import({xray_core_url!r});
const hysteriaCore = await import({hysteria_core_url!r});
const singboxCore = await import({singbox_core_url!r});
if (
  typeof sharedCore.createCoreTabController !== "function" ||
  typeof sharedClient.formatClientStatusHtml !== "function" ||
  typeof xrayCore.loadCoreInfo !== "function" ||
  typeof hysteriaCore.loadHysteriaCoreInfo !== "function" ||
  typeof singboxCore.loadSingboxCoreInfo !== "function"
) {{
  throw new Error("Unified shared/core module export check failed");
}}

// Serialize all entries from UI_FIELDS for Python-side HTML verification
const exported = [];
for (const [key, meta] of UI_FIELDS.entries()) {{
  exported.push({{
    key,
    dataUi: meta.dataUi,
    kind: meta.kind,
    section: meta.section || null,
    component: meta.component || null,
    dynamic: Boolean(meta.dynamic),
    optional: Boolean(meta.optional),
  }});
}}
console.log("FACADE_JSON:" + JSON.stringify(exported));
"""
    res = subprocess.run(
        [node_bin, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert res.returncode == 0, f"Node facade test failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"

    marker = "FACADE_JSON:"
    json_line = next((line for line in res.stdout.splitlines() if line.startswith(marker)), None)
    assert json_line is not None, f"Missing FACADE_JSON output:\n{res.stdout}"

    entries = json.loads(json_line[len(marker):])
    html_data_ui_keys, interactive_missing_ui = _collect_active_html_contracts()

    # 1. Every non-dynamic, non-optional, non-collection entry in UI_FIELDS must exist as data-ui="..." in active HTML.
    missing_from_html = [
        f"{entry['key']} ({entry['component']})"
        for entry in entries
        if not entry["dynamic"]
        and not entry["optional"]
        and entry["kind"] != "collection"
        and entry["dataUi"] not in html_data_ui_keys
    ]
    assert not missing_from_html, (
        "Static facade entries missing direct data-ui attribute in active HTML:\n"
        + "\n".join(missing_from_html)
    )

    # 2. Every interactive HTML element with an ID in active HTML templates must have data-ui="...".
    assert not interactive_missing_ui, (
        "Interactive HTML IDs missing direct data-ui contract in active templates:\n"
        + "\n".join(sorted(interactive_missing_ui))
    )


def test_facade_template_and_delegation_runtime():
    """Verify fillTemplate, renderList (<template>), and delegate runtime helpers in Node ESM."""
    import shutil
    import subprocess
    from pathlib import Path
    import pytest

    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js is required for ESM facade template/delegation test")

    panel_dir = Path(__file__).resolve().parents[2]
    facade_uri = (panel_dir / "frontend" / "facade" / "index.js").as_uri()

    script = f"""
const makeEl = (tag, opts = {{}}) => {{
  const el = {{
    tagName: tag.toUpperCase(),
    id: opts.id || "",
    value: opts.value || "",
    textContent: opts.textContent || "",
    innerHTML: "",
    children: [],
    parentElement: null,
    style: {{}},
    attrs: {{ ...(opts.attrs || {{}}) }},
    listeners: {{}},
    classList: {{
      _set: new Set(opts.classes || []),
      add(...items) {{ items.forEach((i) => this._set.add(i)); }},
      remove(...items) {{ items.forEach((i) => this._set.delete(i)); }},
      toggle(item, force) {{
        if (force === undefined) {{
          if (this._set.has(item)) {{ this._set.delete(item); return false; }}
          this._set.add(item); return true;
        }}
        if (force) this._set.add(item); else this._set.delete(item);
        return Boolean(force);
      }},
      contains(item) {{ return this._set.has(item); }},
    }},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; }},
    removeAttribute(k) {{ delete this.attrs[k]; }},
    hasAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this.attrs, k); }},
    appendChild(child) {{
      if (child && child.__isFragment) {{
        for (const c of child.children) this.appendChild(c);
        return child;
      }}
      child.parentElement = this;
      this.children.push(child);
      return child;
    }},
    addEventListener(type, fn) {{
      if (!this.listeners[type]) this.listeners[type] = [];
      this.listeners[type].push(fn);
    }},
    closest(selector) {{
      let cur = this;
      while (cur) {{
        if (matches(cur, selector)) return cur;
        cur = cur.parentElement;
      }}
      return null;
    }},
    contains(node) {{
      let cur = node;
      while (cur) {{
        if (cur === this) return true;
        cur = cur.parentElement;
      }}
      return false;
    }},
    cloneNode(deep = false) {{
      const copy = makeEl(this.tagName, {{ id: this.id, value: this.value, textContent: this.textContent, attrs: this.attrs, classes: Array.from(this.classList._set) }});
      if (deep) {{
        for (const c of this.children) copy.appendChild(c.cloneNode(true));
      }}
      return copy;
    }},
    querySelector(sel) {{ return this.querySelectorAll(sel)[0] || null; }},
    querySelectorAll(sel) {{
      const out = [];
      const walk = (node) => {{
        for (const c of node.children) {{
          if (matches(c, sel)) out.push(c);
          walk(c);
        }}
      }};
      walk(this);
      return out;
    }},
  }};
  return el;
}};

const matches = (el, selector) => {{
  if (!el || !selector) return false;
  for (const part of selector.split(",").map((s) => s.trim()).filter(Boolean)) {{
    const attrMatch = part.match(/^\\[([\\w-]+)=['"]?([^'"\\]]+)['"]?\\]$/);
    if (attrMatch) {{
      if (el.getAttribute(attrMatch[1]) === attrMatch[2]) return true;
      continue;
    }}
    const hasAttrMatch = part.match(/^\\[([\\w-]+)\\]$/);
    if (hasAttrMatch) {{
      if (el.hasAttribute(hasAttrMatch[1])) return true;
      continue;
    }}
    if (part.startsWith("#") && el.id === part.slice(1)) return true;
  }}
  return false;
}};

const docRoot = makeEl("body");
const listContainer = makeEl("div", {{ attrs: {{ "data-ui": "sample.list" }} }});
const tplEl = makeEl("template", {{ attrs: {{ "data-ui": "sample.tpl" }} }});
const article = makeEl("article");
const titleSlot = makeEl("span", {{ attrs: {{ "data-slot": "title" }} }});
const htmlSlot = makeEl("span", {{ attrs: {{ "data-slot-html": "badge" }} }});
const toggleInput = makeEl("input", {{ attrs: {{ "data-action": "toggle-row" }} }});
const btn = makeEl("button", {{ attrs: {{ "data-action": "edit-row" }} }});
const btnIcon = makeEl("i");
btn.appendChild(btnIcon);
article.appendChild(titleSlot);
article.appendChild(htmlSlot);
article.appendChild(toggleInput);
article.appendChild(btn);
tplEl.content = {{ firstElementChild: article, cloneNode: () => article.cloneNode(true) }};
docRoot.appendChild(listContainer);
docRoot.appendChild(tplEl);

globalThis.document = {{
  body: docRoot,
  getElementById: (id) => docRoot.querySelector("#" + id),
  querySelector: (sel) => docRoot.querySelector(sel),
  querySelectorAll: (sel) => docRoot.querySelectorAll(sel),
  createElement: (tag) => makeEl(tag),
  createDocumentFragment: () => ({{ __isFragment: true, children: [], appendChild(c) {{ this.children.push(c); }} }}),
}};

const {{ createUiFacade, UI_ELEMENT_KINDS, BUTTON_VARIANTS, FIELD_CONTROLS }} = await import("{facade_uri}");
const facade = createUiFacade({{
  sample: {{
    list: {{ kind: UI_ELEMENT_KINDS.LIST, selector: '[data-ui="sample.list"]', description: "list" }},
    tpl: {{ kind: UI_ELEMENT_KINDS.TEMPLATE, selector: '[data-ui="sample.tpl"]', description: "tpl" }},
    btn: {{ kind: UI_ELEMENT_KINDS.ACTION, variant: BUTTON_VARIANTS.PRIMARY, selector: '[data-ui="sample.btn"]', description: "btn" }},
    input: {{ kind: UI_ELEMENT_KINDS.FIELD, control: FIELD_CONTROLS.TEXT, selector: '[data-ui="sample.input"]', description: "in" }},
  }},
}});

facade.renderList("sample.list", [
  {{ id: "row-1", title: "VLESS Alpha", badgeHtml: "<b>TLS</b>", name: "alpha" }},
  {{ id: "row-2", title: "Hysteria Beta", badgeHtml: "<b>QUIC</b>", name: "beta" }},
], (item, _idx, clone) => {{
  facade.fillTemplate(clone, {{
    text: {{ title: item.title }},
    html: {{ badge: item.badgeHtml }},
    attrs: {{ "edit-row": {{ "data-id": item.id }} }},
    values: {{ "toggle-row": item.name }},
    states: {{ article: "enabled" }},
  }});
  return clone;
}}, {{ templateKey: "sample.tpl" }});

if (listContainer.children.length !== 2) {{
  throw new Error("Expected 2 rendered children, got " + listContainer.children.length);
}}
const firstRendered = listContainer.children[0];
if (firstRendered.querySelector('[data-slot="title"]').textContent !== "VLESS Alpha") {{
  throw new Error("fillTemplate did not populate [data-slot='title']");
}}
if (firstRendered.querySelector('[data-slot-html="badge"]').innerHTML !== "<b>TLS</b>") {{
  throw new Error("fillTemplate did not populate [data-slot-html='badge']");
}}
if (firstRendered.querySelector('[data-action="toggle-row"]').value !== "alpha") {{
  throw new Error("fillTemplate did not populate [data-action='toggle-row'] value");
}}

let clickedId = null;
facade.delegate("sample.list", '[data-action="edit-row"]', "click", (_e, matchedEl) => {{
  clickedId = matchedEl.getAttribute("data-id");
}});
const renderedBtn = firstRendered.querySelector('[data-action="edit-row"]');
const renderedIcon = renderedBtn.children[0];
for (const handler of listContainer.listeners.click || []) {{
  handler({{ target: renderedIcon }});
}}
if (clickedId !== "row-1") {{
  throw new Error("delegate failed to match closest action element; got " + clickedId);
}}
console.log("FACADE_RUNTIME_OK");
"""
    res = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=15)
    assert res.returncode == 0, f"Node facade runtime test failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"
    assert "FACADE_RUNTIME_OK" in res.stdout


def test_zero_inline_handlers_in_frontend():
    """Ensure active HTML templates and frontend JS HTML strings have zero inline on* event attributes."""
    import re
    from pathlib import Path

    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    inline_re = re.compile(r"""\bon(?:click|change|input|mouseenter|mouseleave|submit)\s*=\s*["']""", re.I)
    offenders = []

    html_files = []
    if (frontend_dir / "index.html").is_file():
        html_files.append(frontend_dir / "index.html")
    if (frontend_dir / "components").is_dir():
        html_files.extend(sorted((frontend_dir / "components").rglob("*.html")))
    themes_dir = frontend_dir / "themes"
    if themes_dir.is_dir():
        html_files.extend(sorted(themes_dir.rglob("*.html")))

    for path in html_files:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        for m in inline_re.finditer(text):
            offenders.append(f"{path.relative_to(frontend_dir)}: {m.group(0)}")

    js_dir = frontend_dir / "js"
    for path in sorted(js_dir.rglob("*.js")):
        if "libs" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for m in inline_re.finditer(text):
            offenders.append(f"{path.relative_to(frontend_dir)}: {m.group(0)}")

    assert not offenders, "Inline DOM event handlers found:\n" + "\n".join(offenders)


def test_minimal_blueprint_theme_contract_coverage():
    """Verify starter theme minimal-blueprint preserves facade data-ui & template slot contracts."""
    import re
    from pathlib import Path

    theme_inbounds = (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "themes"
        / "minimal-blueprint"
        / "components"
        / "inbounds.html"
    )
    assert theme_inbounds.is_file(), "Starter theme minimal-blueprint/components/inbounds.html is missing"
    html = theme_inbounds.read_text(encoding="utf-8")

    required_ui = [
        "inbounds.root",
        "inbounds.addBtn",
        "inbounds.searchInput",
        "inbounds.sortSelect",
        "inbounds.list",
        "inbounds.cardTemplate",
    ]
    found_ui = set(re.findall(r'data-ui="([^"]+)"', html))
    missing_ui = [key for key in required_ui if key not in found_ui]
    assert not missing_ui, f"Theme minimal-blueprint missing data-ui keys: {missing_ui}"

    required_slots = ["remark", "protocol", "core", "port", "up", "down", "clientsCount"]
    found_slots = set(re.findall(r'data-slot="([^"]+)"', html))
    missing_slots = [s for s in required_slots if s not in found_slots]
    assert not missing_slots, f"Theme minimal-blueprint missing template data-slot markers: {missing_slots}"

    required_actions = ["toggle-inbound", "open-clients", "edit-inbound", "delete-inbound"]
    found_actions = set(re.findall(r'data-action="([^"]+)"', html))
    missing_actions = [a for a in required_actions if a not in found_actions]
    assert not missing_actions, f"Theme minimal-blueprint missing template data-action markers: {missing_actions}"


def test_obsidian_glass_theme_contract_coverage():
    """Verify full Obsidian Glass theme preserves every facade contract, template slot, and CSP rule."""
    import json
    import re
    from pathlib import Path

    theme_root = (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "themes"
        / "obsidian-glass"
    )
    manifest = json.loads((theme_root / "theme.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "obsidian-glass"
    assert manifest["mode"] == "full"
    assert manifest["replaceDefaultStyles"] is True
    assert manifest["stylesheets"] == ["themes/obsidian-glass/css/theme.css"]
    assert (theme_root / "css" / "theme.css").is_file()

    expected_contracts = {
        theme_root / "index.html": {
            "ui": {
                "loading.overlay",
                "loading.title",
                "loading.subtitle",
                "login.overlay",
                "login.form",
                "login.credentialsGroup",
                "login.username",
                "login.password",
                "login.twoFaGroup",
                "login.totpGroup",
                "login.totpCode",
                "login.twoFaDivider",
                "login.tgTwoFaMessage",
                "login.backBtn",
                "login.submitBtn",
                "login.errorText",
                "app.container",
                "app.sidebar",
                "app.contentArea",
                "nav.dashboardBtn",
                "nav.inboundsBtn",
                "nav.xrayBtn",
                "nav.hysteriaBtn",
                "nav.singboxBtn",
                "nav.routingBtn",
                "nav.settingsBtn",
                "nav.settingsUpdateBadge",
                "nav.usernameDisplay",
                "nav.logoutBtn",
                "topbar.tabTitle",
                "topbar.langSelect",
                "topbar.xrayStatusBadge",
                "topbar.hysteriaStatusBadge",
                "topbar.singboxStatusBadge",
                "shared.toastContainer",
            },
            "slots": set(),
            "actions": set(),
        },
        theme_root / "components" / "dashboard.html": {
            "ui": {
                "dashboard.root",
                "dashboard.charts.cpuCanvas",
                "dashboard.charts.cpuPercentText",
                "dashboard.charts.cpuDetailText",
                "dashboard.charts.ramCanvas",
                "dashboard.charts.ramPercentText",
                "dashboard.charts.ramDetailText",
                "dashboard.charts.swapCanvas",
                "dashboard.charts.swapPercentText",
                "dashboard.charts.swapDetailText",
                "dashboard.charts.diskCanvas",
                "dashboard.charts.diskPercentText",
                "dashboard.charts.diskDetailText",
                "dashboard.charts.globalTrafficCanvas",
                "dashboard.metrics.netSpeedDown",
                "dashboard.metrics.netSpeedUp",
                "dashboard.metrics.openTrafficDetailsBtn",
                "dashboard.metrics.uptime",
                "dashboard.metrics.netDownTotal",
                "dashboard.metrics.netUpTotal",
                "dashboard.metrics.xrayState",
                "dashboard.metrics.xrayVersion",
                "dashboard.metrics.hysteriaState",
                "dashboard.metrics.hysteriaVersion",
                "dashboard.metrics.singboxState",
                "dashboard.metrics.singboxVersion",
                "dashboard.metrics.serverIp",
                "dashboard.metrics.bbrStatus",
                "dashboard.metrics.enableBbrBtn",
                "dashboard.clients.filterOnline",
                "dashboard.clients.filterBlocked",
                "dashboard.clients.searchInput",
                "dashboard.clients.refreshBtn",
                "dashboard.clients.tableBody",
                "dashboard.clients.rowTemplate",
                "dashboard.inboundsSummary.badge",
                "dashboard.inboundsSummary.list",
                "dashboard.inboundsSummary.itemTemplate",
                "dashboard.inboundsSummary.clientsCount",
            },
            "slots": {"email", "inbound", "up", "down", "expiry", "protocol", "remark", "clients", "stateText"},
            "html_slots": {"status", "limits"},
            "actions": {"open-inbound", "links", "edit", "delete", "open-inbound-summary"},
        },
        theme_root / "components" / "inbounds.html": {
            "ui": {
                "inbounds.root",
                "inbounds.addBtn",
                "inbounds.searchInput",
                "inbounds.sortSelect",
                "inbounds.list",
                "inbounds.cardTemplate",
            },
            "slots": {"remark", "protocol", "core", "port", "up", "down", "clientsCount"},
            "actions": {"toggle-inbound", "open-clients", "edit-inbound", "delete-inbound"},
        },
        theme_root / "components" / "xray.html": {
            "ui": {
                "xray.root",
                "xray.prereleaseToggle",
                "xray.currVersion",
                "xray.latestVersion",
                "xray.prereleaseBadge",
                "xray.versionSelect",
                "xray.updateBtn",
                "xray.restartBtn",
                "xray.stopBtn",
                "xray.geoCard",
                "xray.geoStatusGrid",
                "xray.geoipStatusCard",
                "xray.geoipBadge",
                "xray.geoipMeta",
                "xray.geositeStatusCard",
                "xray.geositeBadge",
                "xray.geositeMeta",
                "xray.geoUrlInputs",
                "xray.geoipUrlInput",
                "xray.geositeUrlInput",
                "xray.geoSaveBtn",
                "xray.geoUpdateBtn",
                "xray.geoResetBtn",
                "xray.geoUpdateStatus",
                "xray.copyLogsBtn",
                "xray.clearLogsBtn",
                "xray.logsTerminal",
                "xray.configModeBadge",
                "xray.configSaveBtn",
                "xray.configResetBtn",
                "xray.configTabParsedBtn",
                "xray.configTabRawBtn",
                "xray.configParsedContainer",
                "xray.configRawContainer",
                "xray.configCopyBtn",
                "xray.configRawTextarea",
            },
            "slots": set(),
            "actions": set(),
        },
        theme_root / "components" / "hysteria.html": {
            "ui": {
                "hysteria.root",
                "hysteria.prereleaseToggle",
                "hysteria.currVersion",
                "hysteria.latestVersion",
                "hysteria.prereleaseBadge",
                "hysteria.versionSelect",
                "hysteria.updateBtn",
                "hysteria.restartBtn",
                "hysteria.stopBtn",
                "hysteria.certCard",
                "hysteria.certStatusBadge",
                "hysteria.reissueCertBtn",
                "hysteria.certAlertBox",
                "hysteria.certAlertList",
                "hysteria.certFingerprint",
                "hysteria.copyFpBtn",
                "hysteria.certCn",
                "hysteria.certSans",
                "hysteria.certExpiry",
                "hysteria.inboundSelectWrapper",
                "hysteria.configInboundSelect",
                "hysteria.copyLogsBtn",
                "hysteria.clearLogsBtn",
                "hysteria.logsTerminal",
                "hysteria.configModeBadge",
                "hysteria.configSaveBtn",
                "hysteria.configResetBtn",
                "hysteria.configTabParsedBtn",
                "hysteria.configTabRawBtn",
                "hysteria.configParsedContainer",
                "hysteria.configRawContainer",
                "hysteria.configCopyBtn",
                "hysteria.configRawTextarea",
            },
            "slots": set(),
            "actions": set(),
        },
        theme_root / "components" / "singbox.html": {
            "ui": {
                "singbox.root",
                "singbox.prereleaseToggle",
                "singbox.currVersion",
                "singbox.latestVersion",
                "singbox.prereleaseBadge",
                "singbox.versionSelect",
                "singbox.updateBtn",
                "singbox.restartBtn",
                "singbox.stopBtn",
                "singbox.copyLogsBtn",
                "singbox.clearLogsBtn",
                "singbox.logsTerminal",
                "singbox.configModeBadge",
                "singbox.configSaveBtn",
                "singbox.configResetBtn",
                "singbox.configTabParsedBtn",
                "singbox.configTabRawBtn",
                "singbox.configParsedContainer",
                "singbox.configRawContainer",
                "singbox.configCopyBtn",
                "singbox.configRawTextarea",
            },
            "slots": set(),
            "actions": set(),
        },
    }

    for html_path, spec in expected_contracts.items():
        assert html_path.is_file(), f"Missing obsidian-glass file: {html_path}"
        html = html_path.read_text(encoding="utf-8")
        # Strict CSP: zero inline event handlers and zero inline <script> bodies
        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html, re.IGNORECASE), (
            f"obsidian-glass file must not contain inline <script>: {html_path}"
        )
        assert not re.search(r"\bon[a-z]+\s*=", html, re.IGNORECASE), (
            f"obsidian-glass file must not contain inline on*= handlers: {html_path}"
        )

        found_ui = set(re.findall(r'data-ui="([^"]+)"', html))
        missing_ui = sorted(spec["ui"] - found_ui)
        assert not missing_ui, f"{html_path.name} missing data-ui keys: {missing_ui}"

        if spec["slots"]:
            found_slots = set(re.findall(r'data-slot="([^"]+)"', html))
            missing_slots = sorted(spec["slots"] - found_slots)
            assert not missing_slots, f"{html_path.name} missing data-slot keys: {missing_slots}"

        if spec.get("html_slots"):
            found_html_slots = set(re.findall(r'data-slot-html="([^"]+)"', html))
            missing_html = sorted(spec["html_slots"] - found_html_slots)
            assert not missing_html, f"{html_path.name} missing data-slot-html keys: {missing_html}"

        if spec["actions"]:
            found_actions = set(re.findall(r'data-action="([^"]+)"', html))
            missing_actions = sorted(spec["actions"] - found_actions)
            assert not missing_actions, f"{html_path.name} missing data-action keys: {missing_actions}"

    index_html = (theme_root / "index.html").read_text(encoding="utf-8")
    app_container_match = re.search(r'<div[^>]*id="app-container"[^>]*>', index_html)
    assert app_container_match is not None, "obsidian-glass/index.html missing #app-container"
    assert "display: none" not in app_container_match.group(0).lower(), (
        "#app-container must not use inline display:none because app.js toggles .active class only"
    )
    assert "sentinel-mascot-wrapper" not in index_html
    assert "sentinelMascotCanvas" not in index_html
    assert "img/logo.svg" in index_html
    assert "brand-title-animated" in index_html
    theme_css = (theme_root / "css" / "theme.css").read_text(encoding="utf-8")
    assert ".app-shell.active" in theme_css, "obsidian-glass/css/theme.css must reveal .app-shell.active"
    assert '.switch-toggle input[data-ui-control="switch"]' in theme_css
    assert ".switch-chip" in theme_css
    assert ".wide-split-grid" in theme_css
    dash_html = (theme_root / "components" / "dashboard.html").read_text(encoding="utf-8")
    assert "wide-split-grid" in dash_html


def test_obsidian_glass_theme_endpoints_and_security(client, monkeypatch):
    """Verify obsidian-glass theme serving, CSP path rules, and component bundle inheritance."""
    from backend.config import settings

    secret = settings.PANEL_SECRET_PATH.strip("/")
    res_themes = client.get("/api/themes")
    assert res_themes.status_code == 200
    themes_by_id = {t["id"]: t for t in res_themes.json().get("themes", [])}
    assert "obsidian-glass" in themes_by_id
    og_meta = themes_by_id["obsidian-glass"]
    assert og_meta["mode"] == "full"
    assert og_meta["replaceDefaultStyles"] is True
    assert og_meta["stylesheets"] == ["themes/obsidian-glass/css/theme.css"]

    # Unauthenticated UI shell & stylesheet access under secret path
    res_index = client.get(f"/{secret}/?theme=obsidian-glass")
    assert res_index.status_code == 200
    assert "themes/obsidian-glass/css/theme.css" in res_index.text
    assert 'href="css/style.css' not in res_index.text

    res_css = client.get(f"/{secret}/themes/obsidian-glass/css/theme.css")
    assert res_css.status_code == 200
    assert "--bg-app: #0c0d11" in res_css.text

    # Private HTML components, raw index.html, manifest, and traversal must stay blocked unauth
    for blocked in (
        f"/{secret}/themes/obsidian-glass/index.html",
        f"/{secret}/themes/obsidian-glass/components/dashboard.html",
        f"/{secret}/themes/obsidian-glass/theme.json",
        f"/{secret}/themes/obsidian-glass/css/../components/dashboard.html",
    ):
        assert client.get(blocked).status_code == 404, f"Expected 404 for {blocked}"

    # Authenticated bundle serves obsidian-glass screens + inherited default routing/settings/modals
    login_resp = client.post("/login", json={"username": "test_admin", "password": "test_password"})
    assert login_resp.status_code == 200
    res_bundle = client.get("/api/components/bundle?theme=obsidian-glass&nocache=1")
    assert res_bundle.status_code == 200
    payload = res_bundle.json()
    assert payload.get("theme") == "obsidian-glass"
    comps = payload.get("components", {})
    assert "stat-card" in comps.get("components/dashboard.html", "")
    assert "block-item" in comps.get("components/inbounds.html", "")
    assert "core-workspace" in comps.get("components/xray.html", "")
    assert "core-workspace" in comps.get("components/hysteria.html", "")
    assert "core-workspace" in comps.get("components/singbox.html", "")
    # Inherited from default theme seamlessly
    assert 'id="tab-routing"' in comps.get("components/routing.html", "")
    assert 'id="tab-settings"' in comps.get("components/settings.html", "")
    assert 'id="inbound-modal"' in comps.get("components/inbound-modal.html", "")


def test_multi_theme_api_security_and_switching(client):
    """Verify /api/themes, /api/components/bundle overlays, static security, and ui_theme settings."""
    from backend.config import settings
    from backend.database import get_setting, set_setting

    secret = settings.PANEL_SECRET_PATH
    client.cookies.clear()

    # 1. Public theme catalog lists default (backed by themes/default) and minimal-blueprint
    res_themes = client.get("/api/themes")
    assert res_themes.status_code == 200
    themes_data = res_themes.json()
    theme_ids = [item["id"] for item in themes_data.get("themes", [])]
    assert theme_ids[0] == "default"
    assert "minimal-blueprint" in theme_ids
    default_meta = next(item for item in themes_data["themes"] if item["id"] == "default")
    assert default_meta.get("hasCustomIndex") is True

    # 2. Bundle API remains auth-gated (decoy 404 when unauthenticated)
    res_bundle_unauth = client.get("/api/components/bundle?theme=minimal-blueprint")
    assert res_bundle_unauth.status_code == 404

    # 3. Entrypoint serves themes/default/index.html; theme CSS is readable unauthenticated,
    # while theme HTML templates, manifests, and path traversal remain blocked unauthenticated.
    res_entry = client.get(f"/{secret}/")
    assert res_entry.status_code == 200
    assert "themes/default/css/style.css" in res_entry.text

    res_default_css = client.get(f"/{secret}/themes/default/css/style.css")
    assert res_default_css.status_code == 200
    for comp_css in ("forms.css", "buttons.css", "tables.css", "scrollbars.css", "facade-primitives.css"):
        res_comp_css = client.get(f"/{secret}/themes/default/css/components/{comp_css}")
        assert res_comp_css.status_code == 200, f"Expected 200 for {comp_css}, got {res_comp_css.status_code}"

    res_css = client.get(f"/{secret}/themes/minimal-blueprint/css/theme.css")
    assert res_css.status_code == 200

    blocked_unauth_paths = [
        f"/{secret}/themes/default/components/dashboard.html",
        f"/{secret}/themes/default/theme.json",
        f"/{secret}/themes/default/index.html",
        f"/{secret}/THEMES/default/theme.json",
        f"/{secret}/themes/default/Components/dashboard.HTML",
        f"/{secret}/themes/README.md",
        f"/{secret}/themes/minimal-blueprint/components/inbounds.html",
        f"/{secret}/themes/minimal-blueprint/theme.json",
        f"/{secret}/themes/minimal-blueprint/css/../components/inbounds.html",
        f"/{secret}/themes/minimal-blueprint/css/../../../../backend/main.py",
    ]
    from backend.infra.themes import is_valid_theme_id
    assert is_valid_theme_id("minimal-blueprint") is True
    assert is_valid_theme_id("minimal-blueprint\n") is False
    assert is_valid_theme_id("../minimal-blueprint") is False
    for path in blocked_unauth_paths:
        res_blocked = client.get(path)
        assert res_blocked.status_code == 404, f"Expected 404 for unauth path {path}, got {res_blocked.status_code}"

    # 4. Login + CSRF and verify authenticated bundle overlay + settings persistence
    login_resp = client.post("/login", json={"username": "test_admin", "password": "test_password"})
    assert login_resp.status_code == 200
    assert login_resp.json().get("success") is True

    csrf_resp = client.get("/csrf-token")
    assert csrf_resp.status_code == 200
    csrf_token = csrf_resp.json()["obj"]

    try:
        default_bundle = client.get("/api/components/bundle?theme=default&nocache=1")
        assert default_bundle.status_code == 200
        default_bundle_json = default_bundle.json()
        assert default_bundle_json.get("theme") == "default"
        assert "components/dashboard.html" in default_bundle_json.get("components", {})
        assert "components/inbounds.html" in default_bundle_json.get("components", {})
        appearance_html = default_bundle_json.get("components", {}).get("components/settings/appearance.html", "")
        assert 'data-ui="settings.appearance.themesList"' in appearance_html
        assert 'data-ui="settings.appearance.themeCardTemplate"' in appearance_html

        bundle_resp = client.get("/api/components/bundle?theme=minimal-blueprint&nocache=1")
        assert bundle_resp.status_code == 200
        bundle_json = bundle_resp.json()
        assert bundle_json.get("theme") == "minimal-blueprint"
        inbounds_html = bundle_json.get("components", {}).get("components/inbounds.html", "")
        assert "blueprint-inbound-row" in inbounds_html
        assert 'data-ui="inbounds.cardTemplate"' in inbounds_html

        # Update persistent ui_theme via settings API (and verify preview cookie gets cleared)
        client.cookies.set("sentinel_ui_theme", "obsidian-glass", domain="testserver.local", path="/")
        upd_resp = client.post(
            "/api/settings/update",
            json={"ui_theme": "minimal-blueprint"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert upd_resp.status_code == 200
        assert upd_resp.json().get("success") is True
        assert get_setting("ui_theme") == "minimal-blueprint"
        set_cookies = " ".join(upd_resp.headers.get_list("set-cookie")).lower()
        assert "sentinel_ui_theme=" in set_cookies and "max-age=0" in set_cookies

        # GET /api/themes (without ?theme param) should now reflect active_theme = minimal-blueprint
        themes_res = client.get("/api/themes")
        assert "no-store" in themes_res.headers.get("cache-control", "").lower()
        themes_after = themes_res.json()
        assert themes_after.get("active_theme") == "minimal-blueprint"

        # Invalid theme name should never persist as raw traversal or unknown ID
        for bad_theme in ("../evil", "does-not-exist-theme"):
            bad_resp = client.post(
                "/api/settings/update",
                json={"ui_theme": bad_theme},
                headers={"X-CSRF-Token": csrf_token},
            )
            assert bad_resp.status_code == 200
            assert get_setting("ui_theme") != bad_theme
    finally:
        client.cookies.delete("sentinel_ui_theme")
        set_setting("ui_theme", "default")


def test_dynamic_theme_discovery_for_newly_added_folder(client, tmp_path, monkeypatch):
    """Verify dropping a new theme folder into THEMES_DIR exposes it automatically via /api/themes."""
    import shutil as _shutil
    import backend.infra.themes as themes_mod

    themes_root = tmp_path / "themes"
    themes_root.mkdir()
    _shutil.copytree(FRONTEND_DIR / "themes" / "default", themes_root / "default")
    # Empty directory should be ignored
    (themes_root / "empty-dir").mkdir()

    monkeypatch.setattr(themes_mod, "THEMES_DIR", themes_root)

    res_before = client.get("/api/themes")
    assert res_before.status_code == 200
    ids_before = [item["id"] for item in res_before.json()["themes"]]
    assert ids_before == ["default"]

    # Drop a brand-new theme directory on disk without touching any config list
    custom_dir = themes_root / "neon-ocean"
    (custom_dir / "css").mkdir(parents=True)
    (custom_dir / "css" / "theme.css").write_text(":root { --primary: #00d4ff; }\n", encoding="utf-8")
    (custom_dir / "theme.json").write_text(
        json.dumps({"id": "neon-ocean", "name": "Neon Ocean", "description": "Auto-discovered theme"}),
        encoding="utf-8",
    )

    res_after = client.get("/api/themes")
    assert res_after.status_code == 200
    themes_by_id = {item["id"]: item for item in res_after.json()["themes"]}
    assert "neon-ocean" in themes_by_id
    assert themes_by_id["neon-ocean"]["name"] == "Neon Ocean"
    assert themes_by_id["neon-ocean"]["stylesheets"] == ["themes/neon-ocean/css/theme.css"]
    assert "empty-dir" not in themes_by_id


def test_self_contained_theme_localization_and_locale_files(client, tmp_path, monkeypatch):
    """Verify theme.json i18n fields and <theme_id>.locale.<lang>.json work across all themes."""
    import shutil as _shutil
    import backend.infra.themes as themes_mod
    from backend.infra.i18n import _translations

    # 1. Verify all 3 shipped themes carry name_i18n/description_i18n + per-theme locale files
    res_shipped = client.get("/api/themes")
    assert res_shipped.status_code == 200
    shipped = {item["id"]: item for item in res_shipped.json()["themes"]}
    for tid in ("default", "minimal-blueprint", "obsidian-glass"):
        assert tid in shipped
        assert set(("ru", "en")).issubset(shipped[tid].get("name_i18n", {}).keys())
        assert set(("ru", "en")).issubset(shipped[tid].get("description_i18n", {}).keys())
        for lang in ("ru", "en"):
            loc_file = FRONTEND_DIR / "themes" / tid / f"{tid}.locale.{lang}.json"
            assert loc_file.is_file(), f"Missing {loc_file}"

    # 2. Verify temporary custom theme with ONLY theme.json i18n + <id>.locale.<lang>.json
    themes_root = tmp_path / "themes"
    themes_root.mkdir()
    _shutil.copytree(FRONTEND_DIR / "themes" / "default", themes_root / "default")

    aurora_dir = themes_root / "aurora-sky"
    (aurora_dir / "css").mkdir(parents=True)
    (aurora_dir / "css" / "theme.css").write_text(":root { --primary: #38bdf8; }\n", encoding="utf-8")
    (aurora_dir / "theme.json").write_text(
        json.dumps(
            {
                "id": "aurora-sky",
                "name": "Aurora Sky",
                "name_i18n": {"ru": "Северное сияние", "en": "Aurora Sky"},
                "description": "Cool arctic gradient theme.",
                "description_i18n": {"ru": "Арктическое оформление.", "en": "Cool arctic gradient theme."},
            }
        ),
        encoding="utf-8",
    )
    (aurora_dir / "aurora-sky.locale.ru.json").write_text(
        json.dumps({"aurora_custom_banner": "Режим сияния", "nav_dashboard": "Сводка Сияния"}),
        encoding="utf-8",
    )
    (aurora_dir / "aurora-sky.locale.en.json").write_text(
        json.dumps({"frontend": {"aurora_custom_banner": "Aurora Mode", "nav_dashboard": "Aurora Overview"}}),
        encoding="utf-8",
    )

    # Theme with descriptions ONLY inside <id>.locale.<lang>.json
    locale_only_dir = themes_root / "solar-flare"
    (locale_only_dir / "css").mkdir(parents=True)
    (locale_only_dir / "css" / "theme.css").write_text(":root { --primary: #f59e0b; }\n", encoding="utf-8")
    (locale_only_dir / "solar-flare.locale.ru.json").write_text(
        json.dumps({"theme_name": "Солнечная вспышка", "theme_description": "Тёплое оформление из файла локали."}),
        encoding="utf-8",
    )
    (locale_only_dir / "solar-flare.locale.en.json").write_text(
        json.dumps({"theme_name": "Solar Flare", "theme_description": "Warm theme translated via locale file."}),
        encoding="utf-8",
    )

    # Theme shipping only English locale file should not clobber existing Russian panel keys
    en_only_dir = themes_root / "en-only"
    (en_only_dir / "css").mkdir(parents=True)
    (en_only_dir / "css" / "theme.css").write_text(":root { --primary: #22c55e; }\n", encoding="utf-8")
    (en_only_dir / "en-only.locale.en.json").write_text(
        json.dumps({"en_only_badge": "Green Skin", "nav_dashboard": "English Dashboard Override"}),
        encoding="utf-8",
    )

    monkeypatch.setattr(themes_mod, "THEMES_DIR", themes_root)

    res_themes = client.get("/api/themes")
    assert res_themes.status_code == 200
    by_id = {item["id"]: item for item in res_themes.json()["themes"]}
    assert by_id["aurora-sky"]["name_i18n"]["ru"] == "Северное сияние"
    assert by_id["aurora-sky"]["description_i18n"]["ru"] == "Арктическое оформление."
    assert by_id["solar-flare"]["name_i18n"]["ru"] == "Солнечная вспышка"
    assert by_id["solar-flare"]["description_i18n"]["en"] == "Warm theme translated via locale file."

    orig_ru_dashboard = _translations["ru"]["frontend"].get("nav_dashboard")
    loc_ru = client.get("/api/locales/ru?theme=aurora-sky")
    assert loc_ru.status_code == 200
    ru_obj = loc_ru.json()["obj"]
    assert ru_obj["aurora_custom_banner"] == "Режим сияния"
    assert ru_obj["nav_dashboard"] == "Сводка Сияния"
    assert _translations["ru"]["frontend"].get("nav_dashboard") == orig_ru_dashboard
    assert "aurora_custom_banner" not in _translations["ru"]["frontend"]

    loc_en = client.get("/api/locales/en?theme=aurora-sky")
    assert loc_en.status_code == 200
    assert loc_en.json()["obj"]["aurora_custom_banner"] == "Aurora Mode"
    assert loc_en.json()["obj"]["nav_dashboard"] == "Aurora Overview"

    loc_en_only_in_ru = client.get("/api/locales/ru?theme=en-only")
    assert loc_en_only_in_ru.status_code == 200
    assert loc_en_only_in_ru.json()["obj"]["en_only_badge"] == "Green Skin"
    assert loc_en_only_in_ru.json()["obj"]["nav_dashboard"] == orig_ru_dashboard

    assert themes_mod.get_theme_locale_translations("aurora-sky", "../../secret") == {}
    assert themes_mod.get_theme_locale_translations("../evil", "ru") == {}


def test_theme_json_and_locale_injection_hardening(client, tmp_path, monkeypatch):
    """Verify theme manifest sanitization, control-char stripping, and i18n HTML escaping."""
    import shutil as _shutil
    import backend.infra.themes as themes_mod

    themes_root = tmp_path / "themes"
    themes_root.mkdir()
    _shutil.copytree(FRONTEND_DIR / "themes" / "default", themes_root / "default")

    evil_dir = themes_root / "evil-theme"
    (evil_dir / "css").mkdir(parents=True)
    (evil_dir / "css" / "theme.css").write_text(":root { --primary: #000; }\n", encoding="utf-8")
    (evil_dir / "theme.json").write_text(
        json.dumps(
            {
                "id": "evil-theme",
                "name": "Evil\x00Name",
                "name_i18n": {"ru": "Злая\x07Тема", "bad/lang": "ignored"},
                "description_i18n": {"ru": "Desc\x00WithCtrl"},
                "mode": "<script>alert(1)</script>",
                "stylesheets": ["javascript:alert(1)", "../default/css/style.css", "css/theme.css"],
            }
        ),
        encoding="utf-8",
    )
    (evil_dir / "evil-theme.locale.ru.json").write_text(
        json.dumps({"settings_appearance_applying": "<img src=x onerror=alert(1)>\x00 \" onclick=\"x"}),
        encoding="utf-8",
    )

    monkeypatch.setattr(themes_mod, "THEMES_DIR", themes_root)

    themes_res = client.get("/api/themes")
    assert themes_res.status_code == 200
    evil = {item["id"]: item for item in themes_res.json()["themes"]}["evil-theme"]
    assert evil["mode"] == "overlay"
    assert evil["stylesheets"] == ["themes/evil-theme/css/theme.css"]
    assert evil["name"] == "EvilName"
    assert evil["name_i18n"] == {"ru": "ЗлаяТема"}
    assert evil["description_i18n"] == {"ru": "DescWithCtrl"}

    loc_res = client.get("/api/locales/ru?theme=evil-theme")
    assert loc_res.status_code == 200
    assert "\x00" not in loc_res.json()["obj"]["settings_appearance_applying"]

    node_bin = shutil.which("node")
    if node_bin:
        i18n_url = (FRONTEND_DIR / "js" / "i18n.js").resolve().as_uri()
        js_check = (
            "globalThis.window={addEventListener:()=>{}};"
            "globalThis.localStorage={getItem:()=>'ru',setItem:()=>{}};"
            "import(" + repr(i18n_url) + ").then(({escapeHtml, tHtml, translations})=>{"
            "Object.assign(translations,{xss:'<img src=x onerror=alert(1)> \" onclick=\"evil()'});"
            "const out=tHtml('xss');"
            "if(out.includes('<')||out.includes('>')||out.includes('\"')) process.exit(2);"
            "if(escapeHtml(\"'test'\")!=='&#39;test&#39;') process.exit(3);"
            "console.log(out);"
            "});"
        )
        proc = subprocess.run([node_bin, "--input-type=module", "-e", js_check], capture_output=True, text=True, timeout=15)
        assert proc.returncode == 0, proc.stderr
        assert "&lt;img src=x onerror=alert(1)&gt;" in proc.stdout


def test_no_unescaped_i18n_in_frontend_html_templates():
    """Ensure frontend JS modules never interpolate raw t(...) directly into HTML strings."""
    bad = []
    safe_sinks = ("showToast", "ui.setText", ".textContent", ".innerText")
    for js_file in sorted((FRONTEND_DIR / "js").rglob("*.js")):
        if "libs" in js_file.parts:
            continue
        lines = js_file.read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines, 1):
            if not re.search(r"\bt\s*\(", line):
                continue
            if "escapeHtml" in line or "tHtml" in line or any(s in line for s in safe_sinks):
                continue
            has_html = ("<" in line and ">" in line) or ("innerHTML" in line) or ("insertAdjacentHTML" in line)
            if not has_html:
                ctx = "\n".join(lines[max(0, idx - 4) : min(len(lines), idx + 3)])
                ctx_no_clear = re.sub(r'\.innerHTML\s*=\s*(?:""|\'\')', "", ctx)
                if any(s in ctx_no_clear for s in ("innerHTML", "insertAdjacentHTML")):
                    has_html = True
            if has_html:
                bad.append(f"{js_file.relative_to(FRONTEND_DIR)}:{idx}: {line.strip()}")

    assert not bad, "Unescaped t(...) found inside HTML template/sink:\n" + "\n".join(bad)


def test_all_js_and_html_facade_keys_exist_in_registry():
    """Verify every ui.* key, targetKey, templateKey, bindActions key, and HTML data-ui exists in UI_FIELDS."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js is required to inspect UI_FIELDS")

    facade_url = (FACADE_DIR / "index.js").resolve().as_uri()
    res = subprocess.run(
        [node_bin, "--input-type=module", "-e", f"import {{ UI_FIELDS }} from {facade_url!r}; console.log(JSON.stringify(Array.from(UI_FIELDS.keys())));"],
        capture_output=True, text=True, timeout=15, check=True,
    )
    valid_keys = set(json.loads(res.stdout))

    call_patterns = [
        re.compile(r"""\bui\.\w+\(\s*["']([^"']+)["']"""),
        re.compile(r"""(?:templateKey|targetKey)\s*:\s*["']([^"']+)["']"""),
        re.compile(r"""\b(?:dashboard|inbounds|xray|hysteria|singbox|routing|settings)\s*:\s*["']([^"']+\.[^"']+)["']"""),
    ]
    missing = []
    for js_file in sorted((FRONTEND_DIR / "js").rglob("*.js")):
        if "libs" in js_file.parts:
            continue
        text = js_file.read_text(encoding="utf-8")
        for line_no, line in enumerate(text.splitlines(), 1):
            for pat in call_patterns:
                for m in pat.finditer(line):
                    key = m.group(1)
                    if key not in valid_keys:
                        missing.append(f"{js_file.relative_to(FRONTEND_DIR)}:{line_no} -> {key}")
        for m in re.finditer(r"ui\.bindActions\(\s*\{(.*?)\}", text, re.S):
            for km in re.finditer(r'["\']([^"\']+)["\']\s*:', m.group(1)):
                key = km.group(1)
                if key not in valid_keys:
                    missing.append(f"{js_file.relative_to(FRONTEND_DIR)} bindActions -> {key}")

    themes_dir = FRONTEND_DIR / "themes"
    if themes_dir.is_dir():
        for html_file in sorted(themes_dir.rglob("*.html")):
            text = html_file.read_text(encoding="utf-8")
            for line_no, line in enumerate(text.splitlines(), 1):
                for m in re.finditer(r'data-ui="([^"]+)"', line):
                    key = m.group(1)
                    if key not in valid_keys:
                        missing.append(f"{html_file.relative_to(FRONTEND_DIR)}:{line_no} data-ui -> {key}")

    assert not missing, "Unregistered UI facade keys referenced in frontend:\n" + "\n".join(missing)


def test_hysteria_cert_status_badge_not_reverted_by_translate_page():
    """Ensure loadHysteriaCertStatus updates data-i18n and empty loadHysteriaConfig never reverts badge to Checking..."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node binary not available")

    hysteria_core_url = (FRONTEND_DIR / "js" / "modules" / "hysteria" / "core.js").resolve().as_uri()
    hysteria_render_url = (FRONTEND_DIR / "js" / "modules" / "hysteria" / "config_ui" / "render.js").resolve().as_uri()
    i18n_url = (FRONTEND_DIR / "js" / "i18n.js").resolve().as_uri()
    facade_url = (FACADE_DIR / "index.js").resolve().as_uri()

    script = f"""
function makeEl(tag, attrs = {{}}) {{
  const children = [];
  const classSet = new Set((attrs.class || "").split(/\\s+/).filter(Boolean));
  const el = {{
    tagName: tag.toUpperCase(),
    id: attrs.id || "",
    value: "",
    textContent: attrs.textContent || "",
    _innerHTML: "",
    style: {{}},
    attrs: {{ ...attrs }},
    children,
    classList: {{
      add(c) {{ classSet.add(c); }},
      remove(c) {{ classSet.delete(c); }},
      contains(c) {{ return classSet.has(c); }},
      toggle(c, f) {{ if (f) classSet.add(c); else classSet.delete(c); }},
    }},
    set innerHTML(val) {{
      this._innerHTML = String(val || "");
      this.children = [];
      const m = this._innerHTML.match(/data-i18n="([^"]+)"[^>]*>([^<]*)</);
      if (m) {{
        this.children.push(makeEl("div", {{ "data-i18n": m[1], textContent: m[2] }}));
      }}
    }},
    get innerHTML() {{ return this._innerHTML; }},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; }},
    hasAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this.attrs, k); }},
    removeAttribute(k) {{ delete this.attrs[k]; }},
    appendChild(child) {{ children.push(child); return child; }},
    replaceChildren(...items) {{ children.length = 0; children.push(...items); }},
    querySelector(sel) {{ return this.querySelectorAll(sel)[0] || null; }},
    querySelectorAll(sel) {{
      const out = [];
      const matchAttr = (node, selector) => {{
        const eq = selector.match(/^\\[([\\w-]+)="([^"]+)"\\]$/);
        if (eq) return node.getAttribute(eq[1]) === eq[2];
        const bare = selector.match(/^\\[([\\w-]+)\\]$/);
        if (bare) return node.hasAttribute(bare[1]);
        return false;
      }};
      const walk = (node) => {{
        for (const c of node.children) {{
          if (matchAttr(c, sel)) out.push(c);
          walk(c);
        }}
      }};
      walk(this);
      return out;
    }},
  }};
  return el;
}}

const root = makeEl("div");
const badge = makeEl("span", {{
  id: "hysteria-cert-status-badge",
  "data-ui": "hysteria.certStatusBadge",
  "data-ui-kind": "state",
  "data-i18n": "hysteria_cert_status_checking",
}});
const fp = makeEl("span", {{ "data-ui": "hysteria.certFingerprint" }});
const cn = makeEl("span", {{ "data-ui": "hysteria.certCn" }});
const sans = makeEl("span", {{ "data-ui": "hysteria.certSans" }});
const expiry = makeEl("span", {{ "data-ui": "hysteria.certExpiry" }});
const alertBox = makeEl("div", {{ "data-ui": "hysteria.certAlertBox" }});
const alertList = makeEl("ul", {{ "data-ui": "hysteria.certAlertList" }});
const parsedContainer = makeEl("div", {{ "data-ui": "hysteria.configParsedContainer" }});
const rawPre = makeEl("textarea", {{ "data-ui": "hysteria.configRawTextarea" }});
const selectWrapper = makeEl("div", {{ "data-ui": "hysteria.inboundSelectWrapper" }});
const staleBadge = makeEl("span", {{
  "data-ui": "settings.update.panelStatusBadge",
  "data-ui-kind": "state",
  "data-i18n": "checking",
  textContent: "Проверка...",
}});
[badge, fp, cn, sans, expiry, alertBox, alertList, parsedContainer, rawPre, selectWrapper, staleBadge].forEach(n => root.appendChild(n));

globalThis.window = {{
  location: {{ pathname: "/", search: "" }},
  addEventListener() {{}},
  dispatchEvent() {{}},
}};
globalThis.localStorage = {{ getItem() {{ return "ru"; }}, setItem() {{}} }};
globalThis.CustomEvent = class CustomEvent {{ constructor(type, opts) {{ this.type = type; this.detail = opts?.detail; }} }};
globalThis.document = {{
  addEventListener() {{}},
  removeEventListener() {{}},
  createElement: (tag) => makeEl(tag),
  querySelector: (sel) => root.querySelector(sel),
  querySelectorAll: (sel) => root.querySelectorAll(sel),
}};

let certMode = "valid";
globalThis.fetch = async (url) => {{
  const u = String(url);
  if (u.includes("/api/hysteria/certificate/status")) {{
    if (certMode === "fail") return {{ status: 500, ok: false, json: async () => ({{ success: false }}) }};
    if (certMode === "reissue") {{
      return {{
        status: 200, ok: true,
        json: async () => ({{
          success: true,
          obj: {{ valid: false, needs_reissue: true, reissue_reasons: ["SAN mismatch"], sans: [] }},
        }}),
      }};
    }}
    return {{
      status: 200, ok: true,
      json: async () => ({{
        success: true,
        obj: {{ valid: true, needs_reissue: false, fingerprint_sha256: "ab".repeat(32), common_name: "localhost", sans: ["localhost"], expires_at: "2036-01-01", days_left: 3650 }},
      }}),
    }};
  }}
  if (u.includes("/api/hysteria/config")) {{
    return {{ status: 200, ok: true, json: async () => ({{ success: true, configs: [] }}) }};
  }}
  return {{ status: 200, ok: true, json: async () => ({{ success: true }}) }};
}};

const i18n = await import({i18n_url!r});
Object.assign(i18n.translations, {{
  hysteria_cert_status_checking: "Проверка...",
  hysteria_cert_status_valid: "Валиден",
  hysteria_cert_status_needs_reissue: "Требуется перевыпуск",
  hysteria_cert_status_error: "Ошибка",
  hysteria_cert_days_left: "{{days}} дн.",
  config_no_active_inbounds: "Нет активных подключений Hysteria 2",
  checking: "Проверка...",
}});
i18n.translatePage();

const hysteriaCore = await import({hysteria_core_url!r});
const hysteriaRender = await import({hysteria_render_url!r});
const {{ ui }} = await import({facade_url!r});

await hysteriaCore.loadHysteriaCertStatus();
await hysteriaRender.loadHysteriaConfig();
if (badge.getAttribute("data-state") !== "valid") {{
  throw new Error("Expected data-state=valid, got " + badge.getAttribute("data-state"));
}}
if (badge.getAttribute("data-i18n") !== "hysteria_cert_status_valid") {{
  throw new Error("Expected data-i18n=hysteria_cert_status_valid, got " + badge.getAttribute("data-i18n"));
}}
if (badge.textContent !== "Валиден") {{
  throw new Error("Expected badge text 'Валиден', got " + badge.textContent);
}}

// Global translatePage (e.g. language switch) must translate to new language instead of reverting to Checking...
Object.assign(i18n.translations, {{ hysteria_cert_status_valid: "Valid" }});
i18n.translatePage();
if (badge.textContent !== "Valid") {{
  throw new Error("Expected badge text 'Valid' after translatePage(), got " + badge.textContent);
}}

certMode = "reissue";
await hysteriaCore.loadHysteriaCertStatus();
if (badge.getAttribute("data-state") !== "needs_reissue" || badge.getAttribute("data-i18n") !== "hysteria_cert_status_needs_reissue") {{
  throw new Error("Reissue state/i18n mismatch");
}}

certMode = "fail";
await hysteriaCore.loadHysteriaCertStatus();
if (badge.getAttribute("data-state") !== "error" || badge.textContent !== "Ошибка") {{
  throw new Error("Error fallback mismatch: state=" + badge.getAttribute("data-state") + " text=" + badge.textContent);
}}

ui.setState("settings.update.panelStatusBadge", "up_to_date", {{ text: "Актуально" }});
if (staleBadge.hasAttribute("data-i18n")) {{
  throw new Error("Expected setState with text and no i18nKey to clear stale data-i18n");
}}
console.log("HYSTERIA_CERT_BADGE_OK");
"""
    res = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=15)
    assert res.returncode == 0, f"Node test failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"
    assert "HYSTERIA_CERT_BADGE_OK" in res.stdout


def test_routing_modals_close_on_backdrop_click():
    """Ensure outboundModal and routingRuleModal close when clicking backdrop, but not when clicking/dragging inside card."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node binary not available")

    outbound_listeners_url = (FRONTEND_DIR / "js" / "modules" / "routing" / "outbound" / "listeners.js").resolve().as_uri()
    rules_listeners_url = (FRONTEND_DIR / "js" / "modules" / "routing" / "rules" / "listeners.js").resolve().as_uri()
    facade_url = (FACADE_DIR / "index.js").resolve().as_uri()

    script = f"""
function makeEl(tag, attrs = {{}}) {{
  const children = [];
  const listeners = {{}};
  const classSet = new Set((attrs.class || "").split(/\\s+/).filter(Boolean));
  return {{
    tagName: tag.toUpperCase(),
    id: attrs.id || "",
    dataset: {{}},
    style: {{}},
    attrs: {{ ...attrs }},
    children,
    classList: {{
      add(c) {{ classSet.add(c); }},
      remove(c) {{ classSet.delete(c); }},
      contains(c) {{ return classSet.has(c); }},
      toggle(c, f) {{ if (f) classSet.add(c); else classSet.delete(c); }},
    }},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; }},
    hasAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this.attrs, k); }},
    removeAttribute(k) {{ delete this.attrs[k]; }},
    appendChild(child) {{ children.push(child); return child; }},
    addEventListener(type, fn) {{ (listeners[type] ||= []).push(fn); }},
    dispatchEvent(ev) {{
      for (const fn of (listeners[ev.type] || [])) fn(ev);
    }},
    querySelector(sel) {{ return this.querySelectorAll(sel)[0] || null; }},
    querySelectorAll(sel) {{
      const out = [];
      const eq = sel.match(/^\\[([\\w-]+)="([^"]+)"\\]$/);
      const walk = (node) => {{
        for (const c of node.children) {{
          if (eq && c.getAttribute(eq[1]) === eq[2]) out.push(c);
          walk(c);
        }}
      }};
      walk(this);
      return out;
    }},
  }};
}}

const root = makeEl("div");
const outboundModal = makeEl("div", {{ "data-ui": "outboundModal.root", "data-ui-kind": "modal" }});
const outboundCard = makeEl("div", {{ class: "modal-card" }});
outboundModal.appendChild(outboundCard);

const ruleModal = makeEl("div", {{ "data-ui": "routingRuleModal.root", "data-ui-kind": "modal" }});
const ruleCard = makeEl("div", {{ class: "modal-card" }});
ruleModal.appendChild(ruleCard);

root.appendChild(outboundModal);
root.appendChild(ruleModal);

globalThis.window = {{
  location: {{ pathname: "/", search: "" }},
  addEventListener() {{}},
  dispatchEvent() {{}},
}};
globalThis.localStorage = {{ getItem() {{ return "ru"; }}, setItem() {{}} }};
globalThis.document = {{
  addEventListener() {{}},
  removeEventListener() {{}},
  querySelector: (sel) => root.querySelector(sel),
  querySelectorAll: (sel) => root.querySelectorAll(sel),
}};

const {{ ui }} = await import({facade_url!r});
const {{ setupOutboundFormListeners }} = await import({outbound_listeners_url!r});
const {{ setupRoutingRulesListeners }} = await import({rules_listeners_url!r});

setupOutboundFormListeners();
setupRoutingRulesListeners();

for (const [key, modal, card] of [
  ["outboundModal.root", outboundModal, outboundCard],
  ["routingRuleModal.root", ruleModal, ruleCard],
]) {{
  ui.openModal(key);
  if (!modal.classList.contains("active")) throw new Error(key + " did not open");

  // 1. Clicking inside card must NOT close modal
  modal.dispatchEvent({{ type: "mousedown", target: card }});
  modal.dispatchEvent({{ type: "click", target: card }});
  if (!modal.classList.contains("active")) throw new Error(key + " closed on inside click");

  // 2. Dragging text from inside card out onto backdrop must NOT close modal
  modal.dispatchEvent({{ type: "mousedown", target: card }});
  modal.dispatchEvent({{ type: "click", target: modal }});
  if (!modal.classList.contains("active")) throw new Error(key + " closed on drag from card to backdrop");

  // 3. Direct click on backdrop MUST close modal
  modal.dispatchEvent({{ type: "mousedown", target: modal }});
  modal.dispatchEvent({{ type: "click", target: modal }});
  if (modal.classList.contains("active") || modal.getAttribute("data-state") !== "closed") {{
    throw new Error(key + " did not close on backdrop click");
  }}
}}
console.log("ROUTING_MODAL_BACKDROP_OK");
"""
    res = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=15)
    assert res.returncode == 0, f"Node test failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"
    assert "ROUTING_MODAL_BACKDROP_OK" in res.stdout


def test_global_modal_backdrop_close_covers_all_panel_modals():
    """Ensure bindGlobalModalBackdropClose closes inbound, clients, client, links, json, and routing modals while ignoring overlays."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node binary not available")

    ui_url = (FRONTEND_DIR / "js" / "ui.js").resolve().as_uri()
    facade_url = (FACADE_DIR / "index.js").resolve().as_uri()

    script = f"""
function makeEl(tag, attrs = {{}}) {{
  const children = [];
  const classSet = new Set((attrs.class || "").split(/\\s+/).filter(Boolean));
  return {{
    tagName: tag.toUpperCase(),
    id: attrs.id || "",
    dataset: {{}},
    style: {{}},
    attrs: {{ ...attrs }},
    children,
    parentElement: null,
    parentNode: null,
    classList: {{
      add(c) {{ classSet.add(c); }},
      remove(c) {{ classSet.delete(c); }},
      contains(c) {{ return classSet.has(c); }},
      toggle(c, f) {{ if (f) classSet.add(c); else classSet.delete(c); }},
    }},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; }},
    hasAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this.attrs, k); }},
    removeAttribute(k) {{ delete this.attrs[k]; }},
    appendChild(child) {{ child.parentElement = this; child.parentNode = this; children.push(child); return child; }},
    querySelector(sel) {{ return this.querySelectorAll(sel)[0] || null; }},
    querySelectorAll(sel) {{
      const out = [];
      const eq = sel.match(/^\\[([\\w-]+)="([^"]+)"\\]$/);
      const walk = (node) => {{
        for (const c of node.children) {{
          if (eq && c.getAttribute(eq[1]) === eq[2]) out.push(c);
          walk(c);
        }}
      }};
      walk(this);
      return out;
    }},
  }};
}}

const docListeners = {{}};
const root = makeEl("div");
const modalSpecs = [
  ["inboundModal.root", "inbound-modal"],
  ["clientsModal.root", "clients-modal"],
  ["clientModal.root", "client-modal"],
  ["linksModal.root", "links-modal"],
  ["jsonModal.root", "json-edit-modal"],
  ["outboundModal.root", "outbound-modal"],
  ["routingRuleModal.root", "routing-rule-modal"],
  ["routingPresetModal.root", "routing-preset-import-modal"],
];
const modals = modalSpecs.map(([key, id]) => {{
  const modal = makeEl("div", {{ id, class: "modal", "data-ui": key, "data-ui-kind": "modal" }});
  const card = makeEl("div", {{ class: "modal-card" }});
  const innerInput = makeEl("input");
  card.appendChild(innerInput);
  modal.appendChild(card);
  root.appendChild(modal);
  return {{ key, modal, innerInput }};
}});

const loginOverlay = makeEl("div", {{ id: "login-overlay", class: "overlay active", "data-ui": "login.overlay", "data-ui-kind": "overlay" }});
root.appendChild(loginOverlay);

globalThis.window = {{
  location: {{ pathname: "/", search: "" }},
  addEventListener() {{}},
  dispatchEvent() {{}},
}};
globalThis.localStorage = {{ getItem() {{ return "ru"; }}, setItem() {{}} }};
globalThis.document = {{
  addEventListener(type, fn) {{ (docListeners[type] ||= []).push(fn); }},
  removeEventListener() {{}},
  querySelector: (sel) => root.querySelector(sel),
  querySelectorAll: (sel) => root.querySelectorAll(sel),
}};
function dispatchDoc(type, ev) {{
  for (const fn of (docListeners[type] || [])) fn(ev);
}}

const {{ ui }} = await import({facade_url!r});
const {{ bindGlobalModalBackdropClose }} = await import({ui_url!r});
bindGlobalModalBackdropClose();

for (const {{ key, modal, innerInput }} of modals) {{
  ui.openModal(key);

  // Clicking inner input must keep modal open
  dispatchDoc("mousedown", {{ target: innerInput }});
  dispatchDoc("click", {{ target: innerInput }});
  if (!modal.classList.contains("active")) throw new Error(key + " closed on inner click");

  // Dragging from inner input to backdrop must keep modal open
  dispatchDoc("mousedown", {{ target: innerInput }});
  dispatchDoc("click", {{ target: modal }});
  if (!modal.classList.contains("active")) throw new Error(key + " closed on inner-to-backdrop drag");

  // Direct backdrop click closes modal
  dispatchDoc("mousedown", {{ target: modal }});
  dispatchDoc("click", {{ target: modal }});
  if (modal.classList.contains("active") || modal.getAttribute("data-state") !== "closed") {{
    throw new Error(key + " did not close via global backdrop click");
  }}
}}

// Overlay (login) must NOT close on backdrop click
dispatchDoc("mousedown", {{ target: loginOverlay }});
dispatchDoc("click", {{ target: loginOverlay }});
if (!loginOverlay.classList.contains("active")) {{
  throw new Error("loginOverlay closed unexpectedly on backdrop click");
}}
console.log("GLOBAL_MODAL_BACKDROP_OK");
"""
    res = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=15)
    assert res.returncode == 0, f"Node test failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"
    assert "GLOBAL_MODAL_BACKDROP_OK" in res.stdout


def test_unified_modal_animation_lifecycle():
    """Verify open/close modal animations run from runtime.js and handle double-close, reopen race, overlays, and reduced motion."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node binary not available")

    facade_url = (FACADE_DIR / "index.js").resolve().as_uri()
    ui_url = (FRONTEND_DIR / "js" / "ui.js").resolve().as_uri()

    script = f"""
function makeEl(tag, attrs = {{}}) {{
  const children = [];
  const classSet = new Set((attrs.class || "").split(/\\s+/).filter(Boolean));
  const animCalls = [];
  const node = {{
    tagName: tag.toUpperCase(),
    id: attrs.id || "",
    dataset: {{}},
    style: {{ display: "", pointerEvents: "" }},
    attrs: {{ ...attrs }},
    children,
    parentElement: null,
    parentNode: null,
    animCalls,
    classList: {{
      add(c) {{ classSet.add(c); }},
      remove(c) {{ classSet.delete(c); }},
      contains(c) {{ return classSet.has(c); }},
      toggle(c, f) {{ if (f) classSet.add(c); else classSet.delete(c); }},
    }},
    setAttribute(k, v) {{ this.attrs[k] = String(v); }},
    getAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; }},
    hasAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this.attrs, k); }},
    removeAttribute(k) {{ delete this.attrs[k]; }},
    appendChild(child) {{ child.parentElement = this; child.parentNode = this; children.push(child); return child; }},
    animate(keyframes, options) {{
      const anim = {{
        keyframes,
        options,
        canceled: false,
        onfinish: null,
        cancel() {{ this.canceled = true; }},
      }};
      animCalls.push(anim);
      return anim;
    }},
    querySelector(sel) {{ return this.querySelectorAll(sel)[0] || null; }},
    querySelectorAll(sel) {{
      const out = [];
      const eq = sel.match(/^\\[([\\w-]+)="([^"]+)"\\]$/);
      const classes = sel.split(",").map((s) => s.trim()).filter((s) => s.startsWith(".")).map((s) => s.slice(1));
      const walk = (n) => {{
        for (const c of n.children) {{
          if (eq && c.getAttribute(eq[1]) === eq[2]) out.push(c);
          else if (classes.length && classes.some((cls) => c.classList.contains(cls))) out.push(c);
          walk(c);
        }}
      }};
      walk(this);
      return out;
    }},
  }};
  return node;
}}

let reducedMotion = false;
const docListeners = {{}};
const root = makeEl("div");

const inboundModal = makeEl("div", {{ id: "inbound-modal", class: "modal", "data-ui": "inboundModal.root", "data-ui-kind": "modal" }});
const inboundCard = makeEl("div", {{ class: "modal-card" }});
inboundModal.appendChild(inboundCard);
root.appendChild(inboundModal);

const trafficModal = makeEl("div", {{ id: "global-traffic-details-modal", class: "modal", "data-ui": "globalTrafficModal.root", "data-ui-kind": "modal" }});
const trafficCard = makeEl("div", {{ class: "modal-content" }});
trafficModal.appendChild(trafficCard);
root.appendChild(trafficModal);

const loadingOverlay = makeEl("div", {{ id: "loading-overlay", class: "overlay active", "data-ui": "loading.overlay", "data-ui-kind": "modal" }});
root.appendChild(loadingOverlay);

globalThis.window = {{
  location: {{ pathname: "/", search: "" }},
  matchMedia: () => ({{ matches: reducedMotion }}),
  addEventListener() {{}},
  dispatchEvent() {{}},
}};
globalThis.localStorage = {{ getItem() {{ return "ru"; }}, setItem() {{}} }};
globalThis.document = {{
  addEventListener(type, fn) {{ (docListeners[type] ||= []).push(fn); }},
  removeEventListener() {{}},
  querySelector: (sel) => root.querySelector(sel),
  querySelectorAll: (sel) => root.querySelectorAll(sel),
}};
function dispatchDoc(type, ev) {{
  for (const fn of (docListeners[type] || [])) fn(ev);
}}

const {{ ui }} = await import({facade_url!r});
const {{ bindGlobalModalBackdropClose }} = await import({ui_url!r});
bindGlobalModalBackdropClose();

// 1. Open and close animate backdrop and .modal-card, holding display=flex until finish.
ui.openModal("inboundModal.root");
if (!inboundModal.classList.contains("active") || inboundModal.animCalls.length !== 1 || inboundCard.animCalls.length !== 1) {{
  throw new Error("Expected open animation on both modal backdrop and card");
}}
if (inboundModal.animCalls[0].keyframes[0].opacity !== 0 || inboundModal.animCalls[0].keyframes[1].opacity !== 1) {{
  throw new Error("Unexpected open keyframes");
}}

ui.closeModal("inboundModal.root");
if (inboundModal.classList.contains("active") || inboundModal.getAttribute("data-state") !== "closed") {{
  throw new Error("closeModal must remove active synchronously");
}}
if (inboundModal.style.display !== "flex" || inboundModal.style.pointerEvents !== "none") {{
  throw new Error("closeModal must keep modal rendered without pointer events while animating");
}}
if (inboundModal.animCalls.length !== 2 || inboundCard.animCalls.length !== 2) {{
  throw new Error("Expected close animation on both modal backdrop and card");
}}
const closeBackdropAnim = inboundModal.animCalls[1];
const closeCardAnim = inboundCard.animCalls[1];
if (closeBackdropAnim.options.fill !== "forwards") {{
  throw new Error("Close animation must fill forwards until completion cleanup");
}}

// 2. Duplicate close call while already animating must not cancel active close animation.
ui.closeModalElement(inboundModal);
if (inboundModal.animCalls.length !== 2 || closeBackdropAnim.canceled || inboundModal.style.display !== "flex") {{
  throw new Error("Duplicate close call interrupted active close animation");
}}

closeBackdropAnim.onfinish();
if (inboundModal.style.display !== "" || inboundModal.style.pointerEvents !== "") {{
  throw new Error("Expected inline display and pointerEvents cleared after close animation finishes");
}}
if (!closeBackdropAnim.canceled || !closeCardAnim.canceled) {{
  throw new Error("Expected close animations canceled after hiding modal");
}}

// 3. Closing an already-closed modal must not trigger an animation.
ui.closeModal("inboundModal.root");
if (inboundModal.animCalls.length !== 2 || inboundModal.style.display !== "") {{
  throw new Error("Closed modal animated unexpectedly");
}}

// 4. Rapid close -> reopen cancels previous close animation and ignores stale onfinish.
ui.openModal("inboundModal.root");
ui.closeModal("inboundModal.root");
const staleCloseAnim = inboundModal.animCalls[inboundModal.animCalls.length - 1];
ui.openModal("inboundModal.root");
const latestOpenAnim = inboundModal.animCalls[inboundModal.animCalls.length - 1];
if (!staleCloseAnim.canceled || latestOpenAnim.canceled) {{
  throw new Error("Reopening mid-close must cancel stale close animation only");
}}
if (!inboundModal.classList.contains("active") || inboundModal.style.display !== "" || inboundModal.style.pointerEvents !== "") {{
  throw new Error("Reopened modal did not restore active state cleanly");
}}
staleCloseAnim.onfinish();
if (!inboundModal.classList.contains("active") || latestOpenAnim.canceled) {{
  throw new Error("Stale close onfinish affected reopened modal");
}}

// 5. Global backdrop click triggers unified close animation on .modal-content modals too.
ui.openModal("globalTrafficModal.root");
dispatchDoc("mousedown", {{ target: trafficModal }});
dispatchDoc("click", {{ target: trafficModal }});
if (trafficModal.classList.contains("active") || trafficModal.animCalls.length !== 2 || trafficCard.animCalls.length !== 2) {{
  throw new Error("Backdrop click did not trigger unified close animation on traffic modal");
}}
trafficModal.animCalls[1].onfinish();
if (trafficModal.style.display !== "") {{
  throw new Error("Traffic modal inline display not cleared after animation");
}}

// 6. Overlays must never trigger modal animations even when data-ui-kind="modal".
ui.closeModal("loading.overlay");
if (loadingOverlay.classList.contains("active") || loadingOverlay.animCalls.length !== 0 || loadingOverlay.style.display !== "") {{
  throw new Error("Overlay element triggered modal animation unexpectedly");
}}

// 7. Reduced motion skips JS animation while toggling modal state cleanly.
reducedMotion = true;
const callsBeforeReduced = inboundCard.animCalls.length;
ui.closeModal("inboundModal.root");
if (inboundCard.animCalls.length !== callsBeforeReduced || inboundModal.style.display !== "" || inboundModal.classList.contains("active")) {{
  throw new Error("prefers-reduced-motion close should skip WAAPI animation");
}}

console.log("UNIFIED_MODAL_ANIMATION_OK");
"""
    res = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=15)
    assert res.returncode == 0, f"Node test failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"
    assert "UNIFIED_MODAL_ANIMATION_OK" in res.stdout


def test_gpu_optimizations_and_perf_lite_invariants():
    """Verify CSS/Canvas GPU bloat stays removed and perf-lite/mascot work cleanly in Node ESM."""
    themes_dir = FRONTEND_DIR / "themes"
    mascot_src = (FRONTEND_DIR / "js" / "modules" / "dashboard" / "mascot.js").read_text(encoding="utf-8")
    layout_css = (themes_dir / "default" / "css" / "layout.css").read_text(encoding="utf-8")
    obsidian_css = (themes_dir / "obsidian-glass" / "css" / "theme.css").read_text(encoding="utf-8")
    login_css = (themes_dir / "default" / "css" / "pages" / "login.css").read_text(encoding="utf-8")
    dashboard_css = (themes_dir / "default" / "css" / "pages" / "dashboard.css").read_text(encoding="utf-8")
    settings_css = (themes_dir / "default" / "css" / "pages" / "settings.css").read_text(encoding="utf-8")
    logo_svg = (FRONTEND_DIR / "img" / "logo.svg").read_text(encoding="utf-8")
    ui_js = (FRONTEND_DIR / "js" / "ui.js").read_text(encoding="utf-8")

    # No multi-pass Canvas shadowBlur (> 0) or 144Hz spin-skipping in mascot
    assert not re.search(r"ctx\.shadowBlur\s*=(?!\s*0\b)", mascot_src)
    assert "setReducedMotion" in mascot_src

    # SVG logo rendered via <img>/<link> must remain static so Chrome does not repaint 30+ FPS across page
    assert "@keyframes" not in logo_svg
    assert "<animate" not in logo_svg

    # No moving aurora backgrounds under backdrop-filter and no fixed background repaints
    for name, css_text in (("default/layout.css", layout_css), ("obsidian-glass/theme.css", obsidian_css)):
        assert "floatAurora" not in css_text, f"Infinite aurora animation returned in {name}"
        assert "background-attachment: fixed" not in css_text, f"Repaint-heavy fixed attachment returned in {name}"
        assert "body.perf-lite" in css_text, f"Missing body.perf-lite override in {name}"

    # Hidden overlays must be display:none so infinite spinner animations cannot run at 180Hz behind opacity:0
    overlay_block = re.search(r"\.overlay\s*\{([^}]*)\}", layout_css)
    assert overlay_block and re.search(r"display\s*:\s*none\b", overlay_block.group(1))
    assert ".overlay:not(.active) .spinner" in layout_css
    assert ".overlay:not(.active) .spinner" in obsidian_css
    glass_block = re.search(r"\.glass-card\s*\{([^}]*)\}", layout_css)
    assert glass_block and re.search(r"backdrop-filter\s*:\s*none\b", glass_block.group(1))
    sidebar_block = re.search(r"\.sidebar\s*\{([^}]*)\}", layout_css)
    assert sidebar_block and re.search(r"backdrop-filter\s*:\s*none\b", sidebar_block.group(1))

    assert "sentinelTextShimmer" not in login_css
    assert "statusBreathGreen" not in dashboard_css
    assert "statusBreathRose" not in dashboard_css
    assert "livePulse" not in dashboard_css
    assert "pulse-update-badge" not in settings_css
    assert "core-pbar-shimmer-anim" not in settings_css
    assert "blur(20px) saturate(180%)" not in ui_js

    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node binary not available")

    facade_url = (FACADE_DIR / "index.js").resolve().as_uri()
    ui_url = (FRONTEND_DIR / "js" / "ui.js").resolve().as_uri()
    mascot_url = (FRONTEND_DIR / "js" / "modules" / "dashboard" / "mascot.js").resolve().as_uri()
    appearance_url = (FRONTEND_DIR / "js" / "modules" / "settings" / "appearance.js").resolve().as_uri()

    script = f"""
const store = new Map();
const winListeners = new Map();
const docListeners = new Map();
let matchReduced = false;

function makeClassList(initial = []) {{
  const set = new Set(initial);
  return {{
    add: (...cls) => cls.forEach((c) => set.add(c)),
    remove: (...cls) => cls.forEach((c) => set.delete(c)),
    contains: (c) => set.has(c),
    toggle: (c, force) => {{
      const next = force === undefined ? !set.has(c) : Boolean(force);
      if (next) set.add(c);
      else set.delete(c);
      return next;
    }},
  }};
}}

const perfCheckbox = {{
  id: "setting-perf-lite",
  checked: false,
  listeners: {{}},
  addEventListener(type, fn) {{ (this.listeners[type] ||= []).push(fn); }},
  removeEventListener() {{}},
  getAttribute(k) {{ return k === "data-ui" ? "settings.appearance.perfLiteToggle" : null; }},
  style: {{}},
  classList: makeClassList(),
}};

const modalEl = {{
  id: "inbound-modal",
  animCalls: [],
  attrs: {{ id: "inbound-modal", class: "modal", "data-ui": "inboundModal.root", "data-ui-kind": "modal" }},
  style: {{}},
  classList: makeClassList(["modal"]),
  animate(kf, opt) {{ this.animCalls.push({{ kf, opt }}); return {{ onfinish: null, cancel() {{}} }}; }},
  getAttribute(k) {{ return this.attrs[k] ?? null; }},
  setAttribute(k, v) {{ this.attrs[k] = String(v); }},
  querySelectorAll() {{ return []; }},
  querySelector() {{ return null; }},
}};

const rootBody = {{ classList: makeClassList() }};
const rootEl = {{ classList: makeClassList() }};

globalThis.CustomEvent = class CustomEvent {{
  constructor(type, init = {{}}) {{ this.type = type; this.detail = init.detail; }}
}};
globalThis.localStorage = {{
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
}};
globalThis.window = {{
  devicePixelRatio: 1,
  innerWidth: 1280,
  innerHeight: 720,
  location: {{ pathname: "/", search: "" }},
  matchMedia: () => ({{ matches: matchReduced, addEventListener() {{}} }}),
  addEventListener(t, fn) {{ (winListeners.get(t) || winListeners.set(t, []).get(t)).push(fn); }},
  removeEventListener(t, fn) {{
    const arr = winListeners.get(t) || [];
    winListeners.set(t, arr.filter((x) => x !== fn));
  }},
  dispatchEvent(ev) {{
    for (const fn of (winListeners.get(ev.type) || [])) fn(ev);
    return true;
  }},
}};
globalThis.document = {{
  hidden: false,
  documentElement: rootEl,
  body: rootBody,
  addEventListener(t, fn) {{ (docListeners.get(t) || docListeners.set(t, []).get(t)).push(fn); }},
  removeEventListener(t, fn) {{
    const arr = docListeners.get(t) || [];
    docListeners.set(t, arr.filter((x) => x !== fn));
  }},
  querySelector(sel) {{
    if (sel.includes("perfLiteToggle") || sel === "#setting-perf-lite") return perfCheckbox;
    if (sel.includes("inboundModal.root") || sel === "#inbound-modal") return modalEl;
    return null;
  }},
  querySelectorAll() {{ return []; }},
}};

let rafCounter = 0;
const activeRafs = new Map();
globalThis.requestAnimationFrame = (fn) => {{
  const id = ++rafCounter;
  activeRafs.set(id, fn);
  return id;
}};
globalThis.cancelAnimationFrame = (id) => activeRafs.delete(id);

const {{ ui }} = await import({facade_url!r});
const uiMod = await import({ui_url!r});
const {{ SentinelServerMascot }} = await import({mascot_url!r});
const appearanceMod = await import({appearance_url!r});

// 1. Auto-detect OS prefers-reduced-motion when unset
matchReduced = true;
const detected = uiMod.initPerfLiteMode();
if (!detected || !rootBody.classList.contains("perf-lite")) {{
  throw new Error("Expected initPerfLiteMode() to honor prefers-reduced-motion when unset");
}}

// 2. Explicit user override persists and controls body.perf-lite + modal WAAPI skip
matchReduced = false;
uiMod.setPerfLitePreference(false);
if (uiMod.isPerfLiteEnabled() || rootBody.classList.contains("perf-lite")) {{
  throw new Error("Expected setPerfLitePreference(false) to clear perf-lite class");
}}
ui.openModal("inboundModal.root");
if (modalEl.animCalls.length !== 1) {{
  throw new Error("Expected normal mode to animate modal open");
}}
uiMod.setPerfLitePreference(true);
ui.closeModal("inboundModal.root");
if (modalEl.animCalls.length !== 1) {{
  throw new Error("Expected body.perf-lite mode to skip modal WAAPI animation");
}}

// 3. Appearance toggle binds & updates preference cleanly
appearanceMod.setupAppearanceListeners();
if (!perfCheckbox.checked) {{
  throw new Error("Expected perf checkbox synced to true");
}}
perfCheckbox.checked = false;
for (const fn of (perfCheckbox.listeners.change || [])) fn();
if (uiMod.isPerfLiteEnabled() || rootBody.classList.contains("perf-lite")) {{
  throw new Error("Expected toggle change to disable perf-lite");
}}

// 4. Mascot canvas: caches halo/chassis gradients, draws zero shadowBlur, stops loops in reducedMotion & sleep & hidden
let radialGradCalls = 0;
let linearGradCalls = 0;
const noop = () => {{}};
const mockCtx = {{
  save: noop, restore: noop, clearRect: noop, scale: noop, translate: noop, rotate: noop,
  beginPath: noop, closePath: noop, moveTo: noop, lineTo: noop, arc: noop, rect: noop,
  fill: noop, stroke: noop,
  createRadialGradient: () => {{ radialGradCalls += 1; return {{ addColorStop: noop }}; }},
  createLinearGradient: () => {{ linearGradCalls += 1; return {{ addColorStop: noop }}; }},
}};
const mockCanvas = {{
  width: 0, height: 0,
  getContext: () => mockCtx,
  getBoundingClientRect: () => ({{ left: 0, top: 0, width: 120, height: 120 }}),
  addEventListener: noop,
  removeEventListener: noop,
}};

const mascot = new SentinelServerMascot(mockCanvas, null);
mascot.draw(100);
mascot.draw(200);
if (radialGradCalls !== 1 || linearGradCalls !== 1) {{
  throw new Error(`Expected gradient cache hit across frames (radial=${{radialGradCalls}}, linear=${{linearGradCalls}})`);
}}

mascot.setReducedMotion(true);
if (activeRafs.size !== 1) {{
  throw new Error(`Expected single on-demand draw queued for reducedMotion, got ${{activeRafs.size}}`);
}}
const [[singleId, singleFn]] = [...activeRafs.entries()];
activeRafs.delete(singleId);
singleFn(300);
if (activeRafs.size !== 0 || mascot._loopActive) {{
  throw new Error("Expected reducedMotion draw to schedule zero follow-up frames");
}}

mascot.setReducedMotion(false);
mascot.setRunningState(false);
mascot.sleepProgress = 0.99;
mascot.currentColor = {{ ...mascot.targetColor }};
if (mascot._isSettledIdle() !== true) {{
  throw new Error("Expected settled sleeping mascot to report _isSettledIdle() === true");
}}
// Visibility change to hidden clears pending rAF
globalThis.document.hidden = true;
for (const fn of (docListeners.get("visibilitychange") || [])) fn();
if (activeRafs.size !== 0 || mascot._loopActive) {{
  throw new Error("Expected hidden tab to cancel mascot loop and clear active rAFs");
}}

    mascot.destroy();
    console.log("GPU_OPTIMIZATIONS_AND_PERF_LITE_OK");
    """
    res = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=15)
    assert res.returncode == 0, f"Node test failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"
    assert "GPU_OPTIMIZATIONS_AND_PERF_LITE_OK" in res.stdout


def test_update_version_display_avoids_double_v_prefix():
    """Ensure locale templates and formatVersionDisplay never render double 'vv' prefixes."""
    for lang in ("ru", "en"):
        data = json.loads((PANEL_DIR / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
        fe = data["frontend"]
        for key, val in fe.items():
            if key.startswith("update_panel_") or key.startswith("update_core_"):
                assert "v{ver}" not in str(val), f"Found duplicate 'v{{ver}}' template in {lang}.json frontend.{key}: {val!r}"

    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node binary not available")

    update_url = (FRONTEND_DIR / "js" / "modules" / "settings" / "update.js").resolve().as_uri()
    script = f"""
globalThis.localStorage = {{ getItem() {{ return "ru"; }}, setItem() {{}} }};
globalThis.window = {{ addEventListener() {{}}, dispatchEvent() {{}}, location: {{ pathname: "/", search: "" }} }};
globalThis.document = {{ addEventListener() {{}}, removeEventListener() {{}}, querySelector() {{ return null; }}, querySelectorAll() {{ return []; }} }};
const {{ formatVersionDisplay }} = await import({update_url!r});
const cases = [
  ["0.0.14", "v0.0.14"],
  ["v0.0.14", "v0.0.14"],
  ["V0.0.14", "v0.0.14"],
  ["vv0.0.14", "v0.0.14"],
  ["installed", "installed"],
  ["", ""],
];
for (const [inp, expected] of cases) {{
  const got = formatVersionDisplay(inp);
  if (got !== expected) {{
    throw new Error(`formatVersionDisplay(${{inp}}) returned ${{got}}, expected ${{expected}}`);
  }}
}}
console.log("UPDATE_VERSION_PREFIX_OK");
"""
    res = subprocess.run([node_bin, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=15)
    assert res.returncode == 0, f"Node test failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"
    assert "UPDATE_VERSION_PREFIX_OK" in res.stdout
