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
