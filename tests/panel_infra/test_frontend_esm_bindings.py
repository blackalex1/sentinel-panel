import re
import shutil
import subprocess
from pathlib import Path

import pytest

FRONTEND_JS_DIR = Path(__file__).resolve().parent.parent.parent / "frontend" / "js"


def test_no_assignments_to_imported_esm_bindings():
    """Ensure no ES module assigns directly to a read-only imported binding."""
    violations = []
    for js_file in sorted(FRONTEND_JS_DIR.rglob("*.js")):
        if "libs" in js_file.parts:
            continue
        text = js_file.read_text(encoding="utf-8")
        imported_names = set()
        for match in re.finditer(r"import\s*\{([^}]+)\}\s*from\s*[\"'][^\"']+[\"']", text, re.S):
            for part in match.group(1).split(","):
                part = part.strip()
                if not part:
                    continue
                local_name = part.split(" as ")[-1].strip()
                if local_name:
                    imported_names.add(local_name)

        for name in sorted(imported_names):
            # Detect direct reassignment/update at statement level (exclude ===, =>, and URL query strings).
            assign_re = re.compile(
                rf"(?:^|[;{{}}])\s*{re.escape(name)}\s*(?:=(?![>=])|[+\-*/%&|^]=|\+\+|--)"
            )
            for line_no, line in enumerate(text.splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith("//") or stripped.startswith("*"):
                    continue
                if assign_re.search(stripped):
                    violations.append(f"{js_file.relative_to(FRONTEND_JS_DIR)}:{line_no}: {stripped}")

    assert not violations, "Assignments to read-only ES module imports found:\n" + "\n".join(violations)


def test_clients_and_inbounds_modals_execute_without_readonly_errors():
    """Execute openClientsModal and openEditInboundModal in Node ESM runtime to verify live state setters."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node binary not available")

    clients_core_url = (FRONTEND_JS_DIR / "modules" / "clients" / "core.js").resolve().as_uri()
    clients_state_url = (FRONTEND_JS_DIR / "modules" / "clients" / "state.js").resolve().as_uri()
    inbounds_core_url = (FRONTEND_JS_DIR / "modules" / "inbounds" / "core.js").resolve().as_uri()
    inbounds_state_url = (FRONTEND_JS_DIR / "modules" / "inbounds" / "state.js").resolve().as_uri()

    script = f"""
const elements = new Map();
function makeEl(id) {{
  if (!elements.has(id)) {{
    elements.set(id, {{
      id,
      value: "",
      innerText: "",
      innerHTML: "",
      checked: false,
      disabled: false,
      dataset: {{}},
      options: [],
      style: {{}},
      classList: {{ add() {{}}, remove() {{}}, contains() {{ return false; }} }},
      addEventListener() {{}},
      dispatchEvent() {{}},
      appendChild() {{}},
      closest() {{ return null; }},
      querySelector() {{ return null; }},
      querySelectorAll() {{ return []; }},
      getAttribute() {{ return "basic"; }},
    }});
  }}
  return elements.get(id);
}}

globalThis.window = {{
  location: {{ pathname: "/ui_test/", search: "" }},
  addEventListener() {{}},
  dispatchEvent() {{}},
  QRCode: null,
}};
globalThis.localStorage = {{ getItem() {{ return "ru"; }}, setItem() {{}} }};
globalThis.Event = class Event {{ constructor(type, opts) {{ this.type = type; this.opts = opts; }} }};
globalThis.CustomEvent = class CustomEvent {{ constructor(type, opts) {{ this.type = type; this.detail = opts?.detail; }} }};
globalThis.document = {{
  cookie: "",
  addEventListener() {{}},
  removeEventListener() {{}},
  getElementById(id) {{ return makeEl(id); }},
  querySelector(sel) {{ return makeEl(sel); }},
  querySelectorAll() {{ return []; }},
  createElement() {{ return makeEl("dyn"); }},
}};

const sampleClients = [{{ id: "uuid-1", email: "user1", enable: true, limitIp: 0, totalGB: 0, expiryTime: 0 }}];
const sampleInbound = {{
  id: 1,
  remark: "VLESS Reality",
  port: 443,
  protocol: "vless",
  core: "singbox",
  settings: JSON.stringify({{ clients: sampleClients, decryption: "none" }}),
  streamSettings: JSON.stringify({{ security: "none", network: "tcp" }}),
  sniffing: JSON.stringify({{ enabled: true }}),
  clientStats: [{{ email: "user1", up: 10, down: 20, total: 0, enable: true, limitIp: 0 }}],
}};

globalThis.fetch = async (url) => ({{
  status: 200,
  ok: true,
  json: async () => {{
    if (String(url).includes("/panel/api/inbounds/list")) {{
      return {{ success: true, obj: [sampleInbound] }};
    }}
    if (String(url).includes("/panel/api/clients/onlines")) {{
      return {{ success: true, obj: [] }};
    }}
    return {{ success: true, obj: {{}} }};
  }},
}});

const clientsState = await import({clients_state_url!r});
const clientsCore = await import({clients_core_url!r});
clientsState.setEditModeEmail("old_user");
await clientsCore.openClientsModal(1);
if (clientsState.editModeClientEmail !== null) {{
  throw new Error("Expected editModeClientEmail to reset to null");
}}
if (clientsState.activeInboundProtocol !== "vless") {{
  throw new Error("Expected activeInboundProtocol to be 'vless', got " + clientsState.activeInboundProtocol);
}}

const inboundsState = await import({inbounds_state_url!r});
const inboundsCore = await import({inbounds_core_url!r});
await inboundsCore.openEditInboundModal(1);
if (!Array.isArray(inboundsState.originalClients) || inboundsState.originalClients.length !== 1) {{
  throw new Error("Expected originalClients to be populated");
}}
console.log("ESM_OK");
"""
    res = subprocess.run(
        [node_bin, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert res.returncode == 0, f"Node ESM check failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"
    assert "ESM_OK" in res.stdout


def test_outbound_link_importer_updates_protocol_engine_and_custom_select():
    """Verify pasting hysteria2://, tuic://, and vless:// updates engine, protocol options, and visible customSelect trigger."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node binary not available")

    modal_mgr_url = (FRONTEND_JS_DIR / "modules" / "routing" / "outbound" / "modal_manager.js").resolve().as_uri()
    link_imp_url = (FRONTEND_JS_DIR / "modules" / "routing" / "outbound" / "handlers" / "link_importer.js").resolve().as_uri()

    script = f"""
class MockNode {{
  constructor(tagName = "div", attrs = {{}}) {{
    this.tagName = tagName.toUpperCase();
    this.attributes = {{ ...attrs }};
    this.dataset = {{}};
    this.style = {{}};
    this.children = [];
    this.parentNode = null;
    this.parentElement = null;
    this.listeners = {{}};
    this._value = "";
    this._text = "";
    this._classes = new Set();
    this.disabled = false;
    this.checked = false;
    const cls = this._classes;
    this.classList = {{
      add: (...c) => c.forEach((x) => cls.add(x)),
      remove: (...c) => c.forEach((x) => cls.delete(x)),
      contains: (c) => cls.has(c),
    }};
    if (attrs.class) this.className = attrs.class;
  }}
  set className(val) {{
    this._classes = new Set(String(val || "").split(/\\s+/).filter(Boolean));
    this.attributes.class = val;
  }}
  get className() {{ return Array.from(this._classes).join(" "); }}
  setAttribute(k, v) {{
    this.attributes[k] = String(v);
    if (k === "id") this.id = String(v);
    if (k === "class") this.className = String(v);
  }}
  getAttribute(k) {{ return this.attributes[k] ?? null; }}
  hasAttribute(k) {{ return k in this.attributes; }}
  removeAttribute(k) {{ delete this.attributes[k]; }}
  set innerHTML(html) {{
    this.children = [];
    this._text = "";
    if (!html) return;
    const optRe = /<option[^>]*value="([^"]*)"[^>]*>([^<]*)<\\/option>/gi;
    let m;
    while ((m = optRe.exec(html)) !== null) {{
      const o = new MockNode("option");
      o.value = m[1];
      o.textContent = m[2];
      this.appendChild(o);
    }}
  }}
  get innerHTML() {{ return ""; }}
  set textContent(v) {{ this._text = String(v ?? ""); }}
  get textContent() {{
    if (this._text) return this._text;
    return this.children.map((c) => c.textContent).join("");
  }}
  set innerText(v) {{ this.textContent = v; }}
  get innerText() {{ return this.textContent; }}
  get options() {{ return this.children.filter((c) => c.tagName === "OPTION"); }}
  get selectedIndex() {{
    if (this.tagName !== "SELECT") return -1;
    const idx = this.options.findIndex((o) => String(o.value) === String(this._value));
    return idx >= 0 ? idx : (this.options.length > 0 ? 0 : -1);
  }}
  set selectedIndex(idx) {{
    const opts = this.options;
    if (opts[idx]) this._value = opts[idx].value;
  }}
  get value() {{
    if (this.tagName === "SELECT") {{
      const opts = this.options;
      if (opts.some((o) => String(o.value) === String(this._value))) return this._value;
      return opts.length > 0 ? opts[0].value : "";
    }}
    return this._value;
  }}
  set value(v) {{
    const s = String(v ?? "");
    if (this.tagName === "SELECT") {{
      const opts = this.options;
      if (opts.some((o) => String(o.value) === s)) {{
        this._value = s;
      }} else if (opts.length === 0) {{
        this._value = "";
      }}
    }} else {{
      this._value = s;
    }}
  }}
  appendChild(child) {{
    if (child.parentNode && child.parentNode !== this) {{
      child.parentNode.children = child.parentNode.children.filter((c) => c !== child);
    }}
    child.parentNode = this;
    child.parentElement = this;
    this.children.push(child);
    if (this.tagName === "SELECT" && child.tagName === "OPTION" && this._value === "") {{
      this._value = child.value;
    }}
    return child;
  }}
  insertBefore(newChild, refChild) {{
    const idx = this.children.indexOf(refChild);
    newChild.parentNode = this;
    newChild.parentElement = this;
    if (idx >= 0) this.children.splice(idx, 0, newChild);
    else this.children.push(newChild);
    return newChild;
  }}
  addEventListener(type, fn) {{ (this.listeners[type] ||= []).push(fn); }}
  dispatchEvent(ev) {{
    const list = this.listeners[ev.type] || [];
    for (const fn of list) fn({{ target: this, currentTarget: this, type: ev.type, preventDefault() {{}}, stopPropagation() {{}} }});
    if (ev.type === "change" && typeof this.onchange === "function") {{
      this.onchange({{ target: this }});
    }}
    return true;
  }}
  matches(sel) {{
    if (sel.includes(":not([data-custom-select-init])")) {{
      return this.tagName === "SELECT" && !this.dataset.customSelectInit;
    }}
    if (sel === "select[data-custom-select-init]") {{
      return this.tagName === "SELECT" && Boolean(this.dataset.customSelectInit);
    }}
    if (sel.startsWith(".")) return this._classes.has(sel.slice(1));
    const du = sel.match(/^\\[data-ui="([^"]+)"\\]$/);
    if (du) return this.attributes["data-ui"] === du[1];
    return this.tagName.toLowerCase() === sel.toLowerCase();
  }}
  _collectAll(out = []) {{
    for (const c of this.children) {{
      out.push(c);
      c._collectAll(out);
    }}
    return out;
  }}
  querySelectorAll(sel) {{
    return this._collectAll().filter((n) => n.matches(sel));
  }}
  querySelector(sel) {{
    return this.querySelectorAll(sel)[0] || null;
  }}
  closest() {{ return null; }}
}}

const root = new MockNode("div", {{ id: "outbound-modal", "data-ui": "outboundModal.root" }});
const titleEl = new MockNode("h3", {{ id: "outbound-modal-title", "data-ui": "outboundModal.title" }});
const formEl = new MockNode("form", {{ id: "outbound-form", "data-ui": "outboundModal.form" }});
formEl.reset = () => {{}};
const idEl = new MockNode("input", {{ id: "ob-id", "data-ui": "outboundModal.id" }});
const importEl = new MockNode("input", {{ id: "ob-import-link", "data-ui": "outboundModal.importLink" }});
const pasteBtnEl = new MockNode("button", {{ id: "ob-paste-link-btn", "data-ui": "outboundModal.pasteLinkBtn" }});
importEl.focus = () => {{}};
const protoRow = new MockNode("div");
const protoSel = new MockNode("select", {{ id: "ob-protocol", "data-ui": "outboundModal.protocol" }});
protoRow.appendChild(protoSel);
const engRow = new MockNode("div");
const engSel = new MockNode("select", {{ id: "ob-engine", "data-ui": "outboundModal.engine" }});
engRow.appendChild(engSel);
const tabsEl = new MockNode("div", {{ id: "outbound-modal-tabs", "data-ui": "outboundModal.tabsContainer" }});
const schemaEl = new MockNode("div", {{ id: "outbound-schema-container", "data-ui": "outboundModal.schemaContainer" }});
const fbSel = new MockNode("select", {{ id: "ob-fallback", "data-ui": "outboundModal.fallbackOutbound" }});
const toastMsgs = [];

formEl.appendChild(idEl);
formEl.appendChild(importEl);
formEl.appendChild(pasteBtnEl);
formEl.appendChild(protoRow);
formEl.appendChild(engRow);
formEl.appendChild(tabsEl);
formEl.appendChild(schemaEl);
formEl.appendChild(fbSel);
root.appendChild(titleEl);
root.appendChild(formEl);

globalThis.window = {{
  innerHeight: 900,
  location: {{ pathname: "/ui_test/", search: "" }},
  addEventListener() {{}},
  dispatchEvent() {{}},
}};
globalThis.localStorage = {{ getItem() {{ return "ru"; }}, setItem() {{}} }};
globalThis.Event = class Event {{ constructor(type, opts) {{ this.type = type; this.opts = opts; }} }};
globalThis.CustomEvent = class CustomEvent {{ constructor(type, opts) {{ this.type = type; this.detail = opts?.detail; }} }};
globalThis.MutationObserver = class MutationObserver {{ observe() {{}} disconnect() {{}} }};
globalThis.document = {{
  cookie: "",
  body: root,
  addEventListener() {{}},
  removeEventListener() {{}},
  createElement(tag) {{ return new MockNode(tag); }},
  getElementById(id) {{ return root._collectAll().find((n) => n.id === id) || null; }},
  querySelector(sel) {{
    if (root.matches(sel)) return root;
    return root.querySelector(sel);
  }},
  querySelectorAll(sel) {{
    const res = [];
    if (root.matches(sel)) res.push(root);
    return res.concat(root.querySelectorAll(sel));
  }},
}};

const mockSchema = {{
  engines: [
    {{ id: "xray-core", name: "Xray Core" }},
    {{ id: "sing-box", name: "Sing-box" }},
    {{ id: "hysteria2", name: "Hysteria 2" }},
  ],
  outboundProtocols: {{
    vless: {{ displayName: "VLESS", supportedEngines: ["xray-core", "sing-box"], tabDefinitions: [] }},
    hysteria2: {{ displayName: "Hysteria 2", supportedEngines: ["xray-core", "sing-box", "hysteria2"], tabDefinitions: [] }},
    tuic: {{ displayName: "TUIC v5", supportedEngines: ["sing-box"], tabDefinitions: [] }},
  }},
}};

let fetchCertPinCalls = 0;
globalThis.fetch = async (url, init) => {{
  const u = String(url);
  if (u.includes("/api/schema/capabilities")) return {{ status: 200, ok: true, json: async () => ({{ success: true, obj: mockSchema }}) }};
  if (u.includes("/api/routing/outbounds/fetch-cert-pin")) {{
    fetchCertPinCalls += 1;
    return {{ status: 200, ok: true, json: async () => ({{ success: true, pinSha256: "deadbeef" }}) }};
  }}
  if (u.includes("/api/routing/outbounds/parse-link")) {{
    const body = JSON.parse(init.body || "{{}}");
    if (body.link.startsWith("hysteria2://")) {{
      const insecure = body.link.includes("insecure=1");
      return {{ status: 200, ok: true, json: async () => ({{ success: true, obj: {{ protocol: "hysteria2", address: "hy2.sentinel.test", port: 443, password: "pw", sni: "hy2.sentinel.test", insecure, name: "Hy2" }} }}) }};
    }}
    if (body.link.startsWith("tuic://")) {{
      return {{ status: 200, ok: true, json: async () => ({{ success: true, obj: {{ protocol: "tuic", address: "tuic.sentinel.test", port: 443, uuid: "aaaaaaaa-1111-4222-8333-bbbbbbbbbbbb", password: "pw", sni: "tuic.sentinel.test", name: "Tuic" }} }}) }};
    }}
    if (body.link.startsWith("vless://")) {{
      return {{ status: 200, ok: true, json: async () => ({{ success: true, obj: {{ protocol: "vless", address: "vless.sentinel.test", port: 443, uuid: "aaaaaaaa-1111-4222-8333-bbbbbbbbbbbb", security: "reality", sni: "vless.sentinel.test", name: "Vless" }} }}) }};
    }}
  }}
  return {{ status: 200, ok: true, json: async () => ({{ success: true, obj: [] }}) }};
}};

const modalMgr = await import({modal_mgr_url!r});
const importer = await import({link_imp_url!r});
importer.bindLinkImporterListener();
await modalMgr.openOutboundModal();

function triggerText(sel) {{
  return sel.parentNode.querySelector(".custom-select-trigger").textContent;
}}

if (protoSel.value !== "vless" || triggerText(protoSel) !== "VLESS") {{
  throw new Error(`Expected initial VLESS/VLESS, got ${{protoSel.value}} / ${{triggerText(protoSel)}}`);
}}

// 1. Paste hysteria2://
importEl.value = "hysteria2://pw@hy2.sentinel.test:443?sni=hy2.sentinel.test#Hy2";
await importEl.listeners.input[0]({{ target: importEl }});
if (protoSel.value !== "hysteria2" || triggerText(protoSel) !== "Hysteria 2") {{
  throw new Error(`Expected protocol Hysteria 2 after hy2 paste, got ${{protoSel.value}} / ${{triggerText(protoSel)}}`);
}}
if (engSel.value !== "hysteria2" || triggerText(engSel) !== "Hysteria 2") {{
  throw new Error(`Expected engine hysteria2 after hy2 paste, got ${{engSel.value}} / ${{triggerText(engSel)}}`);
}}

// 2. Paste tuic:// (requires switching protocol list to sing-box options)
importEl.value = "tuic://aaaaaaaa-1111-4222-8333-bbbbbbbbbbbb:pw@tuic.sentinel.test:443?sni=tuic.sentinel.test#Tuic";
await importEl.listeners.input[0]({{ target: importEl }});
if (engSel.value !== "sing-box" || triggerText(engSel) !== "Sing-box") {{
  throw new Error(`Expected engine sing-box after tuic paste, got ${{engSel.value}} / ${{triggerText(engSel)}}`);
}}
if (protoSel.value !== "tuic" || triggerText(protoSel) !== "TUIC v5") {{
  throw new Error(`Expected protocol tuic after tuic paste, got ${{protoSel.value}} / ${{triggerText(protoSel)}}`);
}}

// 3. Paste vless:// (switches cleanly back to xray-core + vless)
importEl.value = "vless://aaaaaaaa-1111-4222-8333-bbbbbbbbbbbb@vless.sentinel.test:443?security=reality&sni=vless.sentinel.test#Vless";
await importEl.listeners.input[0]({{ target: importEl }});
if (engSel.value !== "xray-core" || triggerText(engSel) !== "Xray Core") {{
  throw new Error(`Expected engine xray-core after vless paste, got ${{engSel.value}} / ${{triggerText(engSel)}}`);
}}
if (protoSel.value !== "vless" || triggerText(protoSel) !== "VLESS") {{
  throw new Error(`Expected protocol vless after vless paste, got ${{protoSel.value}} / ${{triggerText(protoSel)}}`);
}}

// 4. Click paste-from-clipboard button to import hysteria2:// from navigator.clipboard.readText()
Object.defineProperty(globalThis, "navigator", {{
  value: {{
    clipboard: {{
      readText: async () => "hysteria2://pw@hy2.sentinel.test:443?sni=hy2.sentinel.test#Hy2",
    }},
  }},
  configurable: true,
}});
if (!Array.isArray(pasteBtnEl.listeners.click) || pasteBtnEl.listeners.click.length === 0) {{
  throw new Error("Expected click listener on outboundModal.pasteLinkBtn");
}}
await pasteBtnEl.listeners.click[0]();
if (importEl.value !== "hysteria2://pw@hy2.sentinel.test:443?sni=hy2.sentinel.test#Hy2") {{
  throw new Error(`Expected importEl populated from clipboard, got ${{importEl.value}}`);
}}
if (protoSel.value !== "hysteria2" || engSel.value !== "hysteria2") {{
  throw new Error(`Expected hysteria2/hysteria2 after paste button click, got ${{protoSel.value}} / ${{engSel.value}}`);
}}

// 5. Importing hysteria2:// with ?insecure=1 must keep allowInsecure=true and NOT call TCP fetch-cert-pin
importEl.value = "hysteria2://pw@hy2.sentinel.test:8443?sni=hy2.sentinel.test&insecure=1#Hy2Insecure";
await importEl.listeners.input[0]({{ target: importEl }});
if (fetchCertPinCalls !== 0) {{
  throw new Error(`Expected no TCP fetch-cert-pin calls for hysteria2://?insecure=1, got ${{fetchCertPinCalls}}`);
}}
if (modalMgr.getCurrentOutboundValues().allowInsecure !== true) {{
  throw new Error(`Expected allowInsecure=true preserved on hysteria2://?insecure=1 import, got ${{JSON.stringify(modalMgr.getCurrentOutboundValues())}}`);
}}
console.log("OUTBOUND_IMPORT_OK");
"""
    res = subprocess.run(
        [node_bin, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert res.returncode == 0, f"Node ESM check failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"
    assert "OUTBOUND_IMPORT_OK" in res.stdout


def test_outbound_manual_hy2_and_xray_to_singbox_strips_residual_reality():
    """Verify switching from VLESS REALITY (xray) to manual Hysteria 2 / Sing-box cleans residual REALITY fields."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node binary not available")

    modal_mgr_url = (FRONTEND_JS_DIR / "modules" / "routing" / "outbound" / "modal_manager.js").resolve().as_uri()
    payload_url = (FRONTEND_JS_DIR / "modules" / "routing" / "outbound" / "payload_builder.js").resolve().as_uri()

    script = f"""
class MockNode {{
  constructor(tagName = "div", attrs = {{}}) {{
    this.tagName = tagName.toUpperCase();
    this.attributes = {{ ...attrs }};
    this.dataset = {{}};
    this.style = {{}};
    this.children = [];
    this.parentNode = null;
    this.parentElement = null;
    this.listeners = {{}};
    this._value = "";
    this._text = "";
    this._classes = new Set();
    this.disabled = false;
    this.checked = false;
    const cls = this._classes;
    this.classList = {{
      add: (...c) => c.forEach((x) => cls.add(x)),
      remove: (...c) => c.forEach((x) => cls.delete(x)),
      contains: (c) => cls.has(c),
    }};
    if (attrs.class) this.className = attrs.class;
  }}
  set className(val) {{
    this._classes = new Set(String(val || "").split(/\\s+/).filter(Boolean));
    this.attributes.class = val;
  }}
  get className() {{ return Array.from(this._classes).join(" "); }}
  setAttribute(k, v) {{
    this.attributes[k] = String(v);
    if (k === "id") this.id = String(v);
    if (k === "class") this.className = String(v);
  }}
  getAttribute(k) {{ return this.attributes[k] ?? null; }}
  hasAttribute(k) {{ return k in this.attributes; }}
  removeAttribute(k) {{ delete this.attributes[k]; }}
  set innerHTML(html) {{ this.children = []; this._text = ""; }}
  get innerHTML() {{ return ""; }}
  set textContent(v) {{ this._text = String(v ?? ""); }}
  get textContent() {{ return this._text || this.children.map((c) => c.textContent).join(""); }}
  set innerText(v) {{ this.textContent = v; }}
  get innerText() {{ return this.textContent; }}
  get options() {{ return this.children.filter((c) => c.tagName === "OPTION"); }}
  get selectedIndex() {{
    if (this.tagName !== "SELECT") return -1;
    const idx = this.options.findIndex((o) => String(o.value) === String(this._value));
    return idx >= 0 ? idx : (this.options.length > 0 ? 0 : -1);
  }}
  set selectedIndex(idx) {{
    const opts = this.options;
    if (opts[idx]) this._value = opts[idx].value;
  }}
  get value() {{
    if (this.tagName === "SELECT") {{
      const opts = this.options;
      if (opts.some((o) => String(o.value) === String(this._value))) return this._value;
      return opts.length > 0 ? opts[0].value : "";
    }}
    return this._value;
  }}
  set value(v) {{
    const s = String(v ?? "");
    if (this.tagName === "SELECT") {{
      const opts = this.options;
      if (opts.some((o) => String(o.value) === s)) this._value = s;
      else if (opts.length === 0) this._value = "";
    }} else {{
      this._value = s;
    }}
  }}
  appendChild(child) {{
    if (child.parentNode && child.parentNode !== this) {{
      child.parentNode.children = child.parentNode.children.filter((c) => c !== child);
    }}
    child.parentNode = this;
    child.parentElement = this;
    this.children.push(child);
    if (this.tagName === "SELECT" && child.tagName === "OPTION" && this._value === "") this._value = child.value;
    return child;
  }}
  insertBefore(newChild, refChild) {{
    const idx = this.children.indexOf(refChild);
    newChild.parentNode = this;
    newChild.parentElement = this;
    if (idx >= 0) this.children.splice(idx, 0, newChild);
    else this.children.push(newChild);
    return newChild;
  }}
  addEventListener(type, fn) {{ (this.listeners[type] ||= []).push(fn); }}
  dispatchEvent(ev) {{
    for (const fn of (this.listeners[ev.type] || [])) fn({{ target: this, currentTarget: this, type: ev.type, preventDefault() {{}}, stopPropagation() {{}} }});
    if (ev.type === "change" && typeof this.onchange === "function") this.onchange({{ target: this }});
    return true;
  }}
  matches(sel) {{
    if (sel.includes(":not([data-custom-select-init])")) return this.tagName === "SELECT" && !this.dataset.customSelectInit;
    if (sel === "select[data-custom-select-init]") return this.tagName === "SELECT" && Boolean(this.dataset.customSelectInit);
    const du = sel.match(/^\\[data-ui="([^"]+)"\\]$/);
    if (du) return this.attributes["data-ui"] === du[1];
    return this.tagName.toLowerCase() === sel.toLowerCase();
  }}
  _collectAll(out = []) {{
    for (const c of this.children) {{ out.push(c); c._collectAll(out); }}
    return out;
  }}
  querySelectorAll(sel) {{ return this._collectAll().filter((n) => n.matches(sel)); }}
  querySelector(sel) {{ return this.querySelectorAll(sel)[0] || null; }}
  closest() {{ return null; }}
}}

const root = new MockNode("div", {{ id: "outbound-modal", "data-ui": "outboundModal.root" }});
const formEl = new MockNode("form", {{ id: "outbound-form", "data-ui": "outboundModal.form" }});
formEl.reset = () => {{}};
const idEl = new MockNode("input", {{ id: "ob-id", "data-ui": "outboundModal.id" }});
const protoSel = new MockNode("select", {{ id: "ob-protocol", "data-ui": "outboundModal.protocol" }});
const engSel = new MockNode("select", {{ id: "ob-engine", "data-ui": "outboundModal.engine" }});
const tabsEl = new MockNode("div", {{ id: "outbound-modal-tabs", "data-ui": "outboundModal.tabsContainer" }});
const schemaEl = new MockNode("div", {{ id: "outbound-schema-container", "data-ui": "outboundModal.schemaContainer" }});
const fbSel = new MockNode("select", {{ id: "ob-fallback", "data-ui": "outboundModal.fallbackOutbound" }});
formEl.appendChild(idEl);
formEl.appendChild(protoSel);
formEl.appendChild(engSel);
formEl.appendChild(tabsEl);
formEl.appendChild(schemaEl);
formEl.appendChild(fbSel);
root.appendChild(formEl);

globalThis.window = {{ innerHeight: 900, location: {{ pathname: "/ui_test/", search: "" }}, addEventListener() {{}}, dispatchEvent() {{}} }};
globalThis.localStorage = {{ getItem() {{ return "ru"; }}, setItem() {{}} }};
globalThis.Event = class Event {{ constructor(type) {{ this.type = type; }} }};
globalThis.CustomEvent = class CustomEvent {{ constructor(type, opts) {{ this.type = type; this.detail = opts?.detail; }} }};
globalThis.MutationObserver = class MutationObserver {{ observe() {{}} disconnect() {{}} }};
globalThis.document = {{
  cookie: "",
  body: root,
  addEventListener() {{}},
  removeEventListener() {{}},
  createElement(tag) {{ return new MockNode(tag); }},
  getElementById(id) {{ return root._collectAll().find((n) => n.id === id) || null; }},
  querySelector(sel) {{ return root.matches(sel) ? root : root.querySelector(sel); }},
  querySelectorAll(sel) {{ const r = root.matches(sel) ? [root] : []; return r.concat(root.querySelectorAll(sel)); }},
}};

const mockSchema = {{
  engines: [
    {{ id: "xray-core", name: "Xray Core" }},
    {{ id: "sing-box", name: "Sing-box" }},
    {{ id: "hysteria2", name: "Hysteria 2" }},
  ],
  outboundProtocols: {{
    vless: {{
      displayName: "VLESS",
      defaultTransport: "tcp",
      defaultSecurity: "reality",
      supportedEngines: ["xray-core", "sing-box"],
      supportedSecurity: ["reality", "tls", "none"],
      supportedTransports: ["tcp", "ws", "grpc", "xhttp"],
      engineTransports: {{ "xray-core": ["tcp", "ws", "grpc", "xhttp"], "sing-box": ["tcp", "ws", "grpc"] }},
      engineSecurity: {{ "xray-core": ["reality", "tls", "none"], "sing-box": ["reality", "tls", "none"] }},
      tabDefinitions: [],
    }},
    hysteria2: {{
      displayName: "Hysteria 2",
      defaultTransport: "quic",
      defaultSecurity: "tls",
      supportedEngines: ["xray-core", "sing-box", "hysteria2"],
      supportedSecurity: ["tls"],
      supportedTransports: ["quic"],
      engineTransports: {{ "xray-core": ["quic"], "sing-box": ["quic"], "hysteria2": ["quic"] }},
      engineSecurity: {{ "xray-core": ["tls"], "sing-box": ["tls"], "hysteria2": ["tls"] }},
      tabDefinitions: [],
    }},
  }},
}};

const existingXrayReality = {{
  id: 42,
  remark: "Xray VLESS",
  protocol: "vless",
  tag: "vless-xr",
  enable: 1,
  settings: JSON.stringify({{ vnext: [{{ address: "198.51.100.1", port: 443, users: [{{ id: "11111111-1111-4111-8111-111111111111", flow: "xtls-rprx-vision", encryption: "none" }}] }}] }}),
  stream_settings: JSON.stringify({{
    network: "xhttp",
    security: "reality",
    realitySettings: {{ serverName: "www.microsoft.com", publicKey: "pbk-xr", shortId: "ab12", spiderX: "/xr", mldsa65Verify: "pqv-xr", fingerprint: "chrome" }},
  }}),
}};

globalThis.fetch = async (url) => {{
  const u = String(url);
  if (u.includes("/api/schema/capabilities")) return {{ status: 200, ok: true, json: async () => ({{ success: true, obj: mockSchema }}) }};
  if (u.includes("/api/routing/outbounds")) return {{ status: 200, ok: true, json: async () => ({{ success: true, obj: [existingXrayReality] }}) }};
  return {{ status: 200, ok: true, json: async () => ({{ success: true, obj: [] }}) }};
}};

const modalMgr = await import({modal_mgr_url!r});
const payloadBuilder = await import({payload_url!r});

// 1. Create new modal starts at VLESS Reality; switching to Sing-box + Hysteria2 must clear REALITY defaults.
await modalMgr.openOutboundModal();
engSel.value = "sing-box";
engSel.onchange();
protoSel.value = "hysteria2";
protoSel.onchange();
modalMgr.setCurrentOutboundValues({{
  host: "hy2.manual.test",
  port: 443,
  password: "pw",
  portHopping: "40000-50000",
  hopInterval: "30s",
  upMbps: 50,
  downMbps: 150,
  obfs: "salamander",
  obfsPassword: "obpw",
  sni: "hy2.manual.test",
}});
const manualHy2 = payloadBuilder.buildOutboundPayload(modalMgr.getCurrentOutboundValues()).flatValues;
if (manualHy2.security !== "tls" || manualHy2.network !== "quic") {{
  throw new Error(`Expected HY2 security=tls network=quic, got security=${{manualHy2.security}} network=${{manualHy2.network}}`);
}}
if (manualHy2.publicKey || manualHy2.shortId || manualHy2.spiderX || manualHy2.mldsa65Verify || manualHy2.realitySettings) {{
  throw new Error(`Unexpected residual REALITY fields on manual HY2: ${{JSON.stringify(manualHy2)}}`);
}}
if (manualHy2.portHopping !== "40000-50000" || manualHy2.hopInterval !== "30s" || manualHy2.obfs !== "salamander" || manualHy2.obfsPassword !== "obpw") {{
  throw new Error(`Missing HY2 fields: ${{JSON.stringify(manualHy2)}}`);
}}

// 2. Edit existing Xray VLESS REALITY (xhttp + spiderX + mldsa65Verify) and switch to Sing-box -> strips Xray-only REALITY & xhttp fields.
await modalMgr.openOutboundModal(42);
engSel.value = "sing-box";
engSel.onchange();
const switchedSb = payloadBuilder.buildOutboundPayload(modalMgr.getCurrentOutboundValues()).flatValues;
if (switchedSb.network !== "tcp" || switchedSb.spiderX || switchedSb.mldsa65Verify || switchedSb.realitySettings) {{
  throw new Error(`Expected Sing-box switch to strip spiderX/mldsa65Verify/xhttp, got: ${{JSON.stringify(switchedSb)}}`);
}}
if (switchedSb.security !== "reality" || switchedSb.publicKey !== "pbk-xr") {{
  throw new Error(`Expected VLESS REALITY core params preserved for Sing-box, got: ${{JSON.stringify(switchedSb)}}`);
}}

// 3. Switch protocol from VLESS REALITY to Hysteria2 -> strips all REALITY fields.
protoSel.value = "hysteria2";
protoSel.onchange();
const switchedHy2 = payloadBuilder.buildOutboundPayload(modalMgr.getCurrentOutboundValues()).flatValues;
if (switchedHy2.security !== "tls" || switchedHy2.network !== "quic" || switchedHy2.publicKey || switchedHy2.shortId || switchedHy2.realitySettings) {{
  throw new Error(`Expected switching VLESS REALITY -> HY2 to strip REALITY completely, got: ${{JSON.stringify(switchedHy2)}}`);
}}

// 4. Editing existing HY2 outbound with settings.insecure=true and tlsSettings without allowInsecure preserves allowInsecure,
//    and payloadBuilder strips stale legacy insecure/allow_insecure aliases when allowInsecure is unchecked.
const existingHy2Legacy = {{
  id: 77,
  remark: "HY2 Legacy",
  protocol: "hysteria2",
  tag: "hy2-legacy",
  enable: 1,
  settings: JSON.stringify({{ server: "203.0.113.20", port: 8443, password: "pw", insecure: true }}),
  stream_settings: JSON.stringify({{ network: "quic", security: "tls", tlsSettings: {{ serverName: "hy2.example.test", pinnedPeerCertSha256: "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855" }} }}),
}};
globalThis.fetch = async (url) => {{
  const u = String(url);
  if (u.includes("/api/schema/capabilities")) return {{ status: 200, ok: true, json: async () => ({{ success: true, obj: mockSchema }}) }};
  if (u.includes("/api/routing/outbounds")) return {{ status: 200, ok: true, json: async () => ({{ success: true, obj: [existingHy2Legacy] }}) }};
  return {{ status: 200, ok: true, json: async () => ({{ success: true, obj: [] }}) }};
}};
await modalMgr.openOutboundModal(77);
const loadedHy2 = payloadBuilder.buildOutboundPayload(modalMgr.getCurrentOutboundValues()).flatValues;
if (loadedHy2.allowInsecure !== true || "insecure" in loadedHy2 || "allow_insecure" in loadedHy2) {{
  throw new Error(`Expected allowInsecure=true preserved and legacy insecure aliases stripped, got: ${{JSON.stringify(loadedHy2)}}`);
}}
console.log("OUTBOUND_REALITY_CLEANUP_OK");
"""
    res = subprocess.run(
        [node_bin, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert res.returncode == 0, f"Node ESM REALITY cleanup check failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}"
    assert "OUTBOUND_REALITY_CLEANUP_OK" in res.stdout
