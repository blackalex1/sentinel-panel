"""Parity and regression tests ensuring all UI, backend, bot, updater, and Go core strings stay in locales."""

import ast
import json
import os
import re
from pathlib import Path

import pytest


PANEL_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = PANEL_DIR.parent
LOCALES_DIR = PANEL_DIR / "locales"
SENTINEL_CORE_LOCALES_DIR = REPO_ROOT / "sentinel_core" / "pkg" / "i18n" / "locales"

CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")
BRACE_PLACEHOLDER_RE = re.compile(r"\{([A-Za-z0-9_]+)\}")
PRINTF_VERB_RE = re.compile(r"%(?:\d+\$)?[+-]?[\d.]*[svdxqft]")

# Intentional non-UI Cyrillic literals allowed in Python runtime files:
# - backend/infra/themes.py: DEFAULT_THEME_META inline theme manifest schema (matches theme.json)
# - backend/routes/system/settings_routes/update.py: status-word normalizer for installed/not-installed checks
ALLOWED_PY_CYRILLIC_FILES = {
    str(Path("backend") / "infra" / "themes.py"),
    str(Path("backend") / "routes" / "system" / "settings_routes" / "update.py"),
}


def _load_locale(lang: str) -> dict:
    path = LOCALES_DIR / f"{lang}.json"
    assert path.is_file(), f"Missing locale file: {path}"
    return json.loads(path.read_text(encoding="utf-8"))


def _strip_js_comments(src: str) -> str:
    out = []
    i = 0
    n = len(src)
    in_str = None
    while i < n:
        ch = src[i]
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(src[i + 1])
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue
        if src[i : i + 2] == "//":
            while i < n and src[i] != "\n":
                i += 1
            continue
        if src[i : i + 2] == "/*":
            end = src.find("*/", i + 2)
            if end == -1:
                break
            out.append("\n" * src[i : end + 2].count("\n"))
            i = end + 2
            continue
        if ch in ('"', "'", "`"):
            in_str = ch
        out.append(ch)
        i += 1
    return "".join(out)


def test_panel_locales_key_and_placeholder_parity():
    """ru.json and en.json must match key-for-key and placeholder-for-placeholder across all categories."""
    ru = _load_locale("ru")
    en = _load_locale("en")

    assert set(ru.keys()) == set(en.keys())

    for cat in ("frontend", "backend", "bot", "updater", "core"):
        ru_cat = ru.get(cat, {})
        en_cat = en.get(cat, {})
        assert set(ru_cat.keys()) == set(en_cat.keys()), (
            f"Key mismatch in category '{cat}': "
            f"ru_only={sorted(set(ru_cat) - set(en_cat))}, "
            f"en_only={sorted(set(en_cat) - set(ru_cat))}"
        )

        for key in sorted(ru_cat):
            rv = str(ru_cat[key])
            ev = str(en_cat[key])
            assert rv.strip(), f"Empty ru value for {cat}.{key}"
            assert ev.strip(), f"Empty en value for {cat}.{key}"

            if cat == "core":
                assert PRINTF_VERB_RE.findall(rv) == PRINTF_VERB_RE.findall(ev), (
                    f"Go printf verbs differ for core.{key}: RU={rv!r} EN={ev!r}"
                )
            else:
                assert set(BRACE_PLACEHOLDER_RE.findall(rv)) == set(BRACE_PLACEHOLDER_RE.findall(ev)), (
                    f"Format placeholders differ for {cat}.{key}: RU={rv!r} EN={ev!r}"
                )


def test_go_core_locales_match_panel_bundle():
    """Embedded sentinel_core locale files must stay synchronized with panel/locales['core']."""
    if not SENTINEL_CORE_LOCALES_DIR.is_dir():
        pytest.skip("sentinel_core locales directory not present alongside panel/")

    ru = _load_locale("ru")
    en = _load_locale("en")
    go_ru = json.loads((SENTINEL_CORE_LOCALES_DIR / "ru.json").read_text(encoding="utf-8"))
    go_en = json.loads((SENTINEL_CORE_LOCALES_DIR / "en.json").read_text(encoding="utf-8"))

    assert ru["core"] == go_ru, "panel/locales/ru.json['core'] differs from sentinel_core/pkg/i18n/locales/ru.json"
    assert en["core"] == go_en, "panel/locales/en.json['core'] differs from sentinel_core/pkg/i18n/locales/en.json"


def test_frontend_js_and_html_keys_exist_in_locales():
    """Every static t()/tHtml() key and data-i18n attribute in frontend must exist in both locales."""
    ru_fe = _load_locale("ru")["frontend"]
    en_fe = _load_locale("en")["frontend"]

    js_dir = PANEL_DIR / "frontend" / "js"
    # Match static literal keys not immediately followed by '+' string concatenation (e.g. "audit_action_" + act)
    t_call_re = re.compile(r"""\b(?:t|tHtml)\(\s*(['"])([^'"]+)\1(?!\s*\+)""")

    missing_js = []
    for js_file in sorted(js_dir.rglob("*.js")):
        clean = _strip_js_comments(js_file.read_text(encoding="utf-8"))
        for match in t_call_re.finditer(clean):
            key = match.group(2)
            if key not in ru_fe or key not in en_fe:
                line_no = clean[: match.start()].count("\n") + 1
                missing_js.append(f"{js_file.relative_to(PANEL_DIR)}:{line_no}: {key}")

    assert not missing_js, f"Missing frontend JS i18n keys: {missing_js[:20]}"

    fe_dir = PANEL_DIR / "frontend"
    html_attr_re = re.compile(r"""data-i18n(?:-[a-z-]+)?=['"]([^'"]+)['"]""")
    missing_html = []
    for html_file in sorted(fe_dir.rglob("*.html")):
        text = html_file.read_text(encoding="utf-8")
        for match in html_attr_re.finditer(text):
            key = match.group(1)
            if key not in ru_fe or key not in en_fe:
                line_no = text[: match.start()].count("\n") + 1
                missing_html.append(f"{html_file.relative_to(PANEL_DIR)}:{line_no}: {key}")

    assert not missing_html, f"Missing HTML data-i18n keys: {missing_html[:20]}"


def test_no_unintended_hardcoded_cyrillic_or_route_english_in_python():
    """Runtime Python modules must route user-facing strings through locales rather than literals."""
    cyrillic_violations = []
    english_route_violations = []

    for root_name in ("backend", "bot", "updater"):
        root_dir = PANEL_DIR / root_name
        for py_file in sorted(root_dir.rglob("*.py")):
            if "__pycache__" in py_file.parts or "tests" in py_file.parts or py_file.name == "i18n.py":
                continue

            src = py_file.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(py_file))
            doc_nodes = set()
            for node in ast.walk(tree):
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
                        if isinstance(node.body[0].value.value, str):
                            doc_nodes.add(id(node.body[0].value))

            rel = str(py_file.relative_to(PANEL_DIR))
            lines = src.splitlines()

            if rel not in ALLOWED_PY_CYRILLIC_FILES:
                for node in ast.walk(tree):
                    if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc_nodes:
                        if CYRILLIC_RE.search(node.value):
                            ln = getattr(node, "lineno", 0)
                            cyrillic_violations.append(f"{rel}:{ln}: {node.value[:60]!r}")

            if "routes" in py_file.parts:
                for node in ast.walk(tree):
                    if isinstance(node, ast.Dict):
                        for k, v in zip(node.keys, node.values):
                            if isinstance(k, ast.Constant) and k.value in ("msg", "message", "error", "detail"):
                                if isinstance(v, (ast.Constant, ast.JoinedStr)):
                                    val_str = v.value if isinstance(v, ast.Constant) else ""
                                    ln = getattr(v, "lineno", 0)
                                    line_txt = lines[ln - 1].strip() if ln else ""
                                    if isinstance(v, ast.Constant):
                                        if isinstance(val_str, str) and val_str.strip():
                                            english_route_violations.append(f"{rel}:{ln}: {k.value}={val_str!r}")
                                    elif "t(" not in line_txt:
                                        english_route_violations.append(f"{rel}:{ln}: {line_txt[:80]}")

    assert not cyrillic_violations, f"Hardcoded Cyrillic literals found in Python runtime: {cyrillic_violations[:15]}"
    assert not english_route_violations, f"Hardcoded route msg/detail literals found: {english_route_violations[:15]}"


def test_translations_work_for_both_ru_and_en(monkeypatch):
    """Spot-check runtime localization across backend, bot, and updater helpers."""
    from backend.infra.i18n import t
    from updater.ui import ut

    assert t("ssl_success", lang="ru", category="backend") == "Сертификат успешно выпущен и установлен."
    assert t("ssl_success", lang="en", category="backend") == "Certificate issued and installed successfully."
    assert t("admin_blocked", lang="en", category="backend") == "Blocked by administrator"
    assert t("qr_caption", lang="en", category="bot", proto="VLESS", index=1) == "QR code VLESS (1)"

    monkeypatch.setenv("PANEL_LANG", "en")
    monkeypatch.setenv("SENTINEL_LANG", "en")
    assert "Root privileges" in ut("root_required")


def test_panel_language_propagates_to_core_ffi(client, isolated_db):
    """Changing panel language via DB, API, or configure_supervisor must switch Go core locale."""
    from backend.database import set_setting
    from backend.sentinel_core_bridge import (
        configure_supervisor,
        get_core_language,
        get_sentinel_lib,
        lookup_geoip,
        set_core_language,
    )

    lib = get_sentinel_lib()
    if lib is None:
        pytest.skip("sentinel-core shared library not available in test environment")

    try:
        set_setting("language", "en")
        assert get_core_language() == "en"
        assert lookup_geoip("192.168.1.1").get("summary") == "Local network"

        set_setting("language", "ru")
        assert get_core_language() == "ru"
        assert lookup_geoip("192.168.1.1").get("summary") == "Локальная сеть"

        headers = {"Authorization": "Bearer test_bearer_token"}
        res_en = client.post("/api/settings/update", json={"language": "en"}, headers=headers)
        assert res_en.status_code == 200 and res_en.json().get("success") is True
        assert get_core_language() == "en"
        assert lookup_geoip("192.168.1.1").get("summary") == "Local network"

        res_ru = client.post("/api/settings/update", json={"language": "ru"}, headers=headers)
        assert res_ru.status_code == 200 and res_ru.json().get("success") is True
        assert get_core_language() == "ru"
        assert lookup_geoip("192.168.1.1").get("summary") == "Локальная сеть"

        assert configure_supervisor(language="en") is True
        assert get_core_language() == "en"
    finally:
        set_setting("language", "ru")
        set_core_language("ru")


def test_run_core_command_propagates_panel_locale(isolated_db):
    """CLI subprocesses spawned via run_core_command must inherit active panel locale and panel/locales."""
    from backend.database import set_setting
    from backend.sentinel_core_bridge.ffi import run_core_command

    try:
        set_setting("language", "en")
        geo_en = run_core_command(["geoip", "--ip", "192.168.1.1"])
        if isinstance(geo_en, dict) and "error" in geo_en and "not found" in str(geo_en["error"]):
            pytest.skip("sentinel-core CLI binary not present in test environment")
        assert geo_en.get("summary") == "Local network"

        schema_en = run_core_command(["schema"])
        assert isinstance(schema_en, dict) and "protocols" in schema_en

        set_setting("language", "ru")
        geo_ru = run_core_command(["geoip", "--ip", "192.168.1.1"])
        assert geo_ru.get("summary") == "Локальная сеть"
    finally:
        set_setting("language", "ru")


def test_frontend_language_switch_does_not_post_decoy_fields():
    """Frontend changeLanguage must only POST {language} so toggling language never triggers core restarts."""
    src = (PANEL_DIR / "frontend" / "js" / "i18n.js").read_text(encoding="utf-8")
    m = re.search(r"async function changeLanguage\(langCode\)\s*\{(.*?)\n\}", src, flags=re.DOTALL)
    assert m is not None, "changeLanguage() not found in frontend/js/i18n.js"
    body = m.group(1)
    assert "/api/settings/update" in body
    assert "decoy_type" not in body and "decoy_value" not in body
