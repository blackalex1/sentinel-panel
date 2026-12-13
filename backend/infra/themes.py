import json
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from backend.config import FRONTEND_DIR
from backend.database import get_setting

THEMES_DIR = FRONTEND_DIR / "themes"
THEME_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
LANG_CODE_RE = re.compile(r"^[A-Za-z]{2,16}(?:[-_][A-Za-z0-9]{2,16})?\Z")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
CUSTOM_THEME_MODES = {"overlay", "full"}

DEFAULT_THEME_META = {
    "id": "default",
    "name": "Cyber Glass (Default)",
    "name_i18n": {
        "ru": "Cyber Glass (Стандартная)",
        "en": "Cyber Glass (Default)",
    },
    "description": "Signature dark glassmorphism theme with frosted panels and neon accents.",
    "description_i18n": {
        "ru": "Фирменное тёмное оформление с матовым стеклом и неоновыми акцентами.",
        "en": "Signature dark glassmorphism theme with frosted panels and neon accents.",
    },
    "mode": "builtin",
    "stylesheets": [],
    "replaceDefaultStyles": False,
    "hasCustomIndex": False,
    "overriddenComponents": [],
}

_THEME_BUNDLE_CACHE: Dict[str, Tuple[Tuple[Tuple[str, int], ...], Dict[str, str]]] = {}


def is_valid_theme_id(theme_id: Optional[str]) -> bool:
    return bool(theme_id and THEME_ID_RE.match(str(theme_id)))


def _safe_theme_dir(theme_id: Optional[str]) -> Optional[Path]:
    if not is_valid_theme_id(theme_id) or str(theme_id).startswith("_"):
        return None
    if not THEMES_DIR.exists():
        return None
    try:
        themes_root = THEMES_DIR.resolve()
        candidate = (THEMES_DIR / str(theme_id)).resolve()
        if not candidate.is_relative_to(themes_root) or candidate == themes_root:
            return None
        if candidate.is_dir():
            return candidate
    except Exception:
        return None
    return None


def _sanitize_theme_stylesheets(theme_dir: Path, theme_id: str, raw_list) -> List[str]:
    result: List[str] = []
    if not isinstance(raw_list, list):
        return result

    theme_root = theme_dir.resolve()
    prefix = f"themes/{theme_id}/"
    for rel in raw_list:
        if not isinstance(rel, str):
            continue
        norm_rel = rel.replace("\\", "/").lstrip("/")
        if norm_rel.startswith(prefix):
            norm_rel = norm_rel[len(prefix):]
        if not norm_rel.endswith(".css"):
            continue
        try:
            resolved = (theme_dir / norm_rel).resolve()
            if resolved.is_relative_to(theme_root) and resolved.is_file():
                result.append(f"themes/{theme_id}/{norm_rel}")
        except Exception:
            continue
    return result


def _sanitize_theme_text(value: str) -> str:
    """Strip unsafe ASCII control characters from theme manifest and locale text."""
    return _CONTROL_CHARS_RE.sub("", value)


def _normalize_i18n_map(raw) -> Dict[str, str]:
    """Normalize a {lang: text} mapping from theme manifests or locale payloads."""
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, str] = {}
    for k, v in raw.items():
        if isinstance(k, str) and isinstance(v, str):
            clean_val = _sanitize_theme_text(v)
            if not clean_val.strip():
                continue
            lang_key = k.strip().lower()
            if LANG_CODE_RE.match(lang_key):
                out[lang_key] = clean_val
    return out


def _extract_theme_locale_dict(payload) -> Dict[str, str]:
    """Extract flat UI translation strings from <theme_id>.locale.<lang>.json."""
    if not isinstance(payload, dict):
        return {}
    source = payload.get("frontend") if isinstance(payload.get("frontend"), dict) else payload
    result: Dict[str, str] = {}
    for k, v in source.items():
        if isinstance(k, str) and isinstance(v, str):
            clean_key = _sanitize_theme_text(k).strip()
            if clean_key:
                result[clean_key] = _sanitize_theme_text(v)
    return result


def get_theme_locale_translations(theme_id: Optional[str], lang: Optional[str]) -> Dict[str, str]:
    """Load translations from themes/<theme_id>/<theme_id>.locale.<lang>.json safely."""
    theme_dir = _safe_theme_dir(theme_id)
    if not theme_dir or not lang:
        return {}
    lang_norm = str(lang).strip().lower()
    if not LANG_CODE_RE.match(lang_norm):
        return {}

    tid = theme_dir.name
    theme_root = theme_dir.resolve()
    candidates = [lang_norm]
    short_lang = lang_norm.split("-", 1)[0].split("_", 1)[0]
    if short_lang and short_lang != lang_norm and LANG_CODE_RE.match(short_lang):
        candidates.append(short_lang)

    for code in candidates:
        locale_path = (theme_dir / f"{tid}.locale.{code}.json").resolve()
        if not locale_path.is_relative_to(theme_root) or not locale_path.is_file():
            continue
        try:
            payload = json.loads(locale_path.read_text(encoding="utf-8"))
            return _extract_theme_locale_dict(payload)
        except Exception:
            return {}
    return {}


def _collect_theme_locale_meta(theme_dir: Path, theme_id: str) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Read optional theme_name/theme_description fallbacks from <theme_id>.locale.<lang>.json files."""
    names: Dict[str, str] = {}
    descs: Dict[str, str] = {}
    prefix = f"{theme_id}.locale."
    theme_root = theme_dir.resolve()

    for path in sorted(theme_dir.glob(f"{theme_id}.locale.*.json")):
        if not path.is_file():
            continue
        fname = path.name
        if not fname.startswith(prefix) or not fname.endswith(".json"):
            continue
        lang_code = fname[len(prefix):-len(".json")].strip().lower()
        if not LANG_CODE_RE.match(lang_code):
            continue
        try:
            resolved = path.resolve()
            if not resolved.is_relative_to(theme_root):
                continue
            data = _extract_theme_locale_dict(json.loads(resolved.read_text(encoding="utf-8")))
        except Exception:
            continue

        name_val = data.get("theme_name") or data.get("name")
        desc_val = data.get("theme_description") or data.get("description")
        if isinstance(name_val, str) and name_val.strip():
            names[lang_code] = name_val
        if isinstance(desc_val, str) and desc_val.strip():
            descs[lang_code] = desc_val

    return names, descs


def merge_theme_locale(
    base_translations: Dict[str, str],
    theme_id: Optional[str],
    lang: Optional[str],
    exact_lang_available: bool = True,
) -> Dict[str, str]:
    """Return a copy of base_translations merged with the active theme's locale file."""
    merged = dict(base_translations or {})
    active_theme = resolve_theme_id(theme_id)
    theme_translations = get_theme_locale_translations(active_theme, lang)
    if theme_translations:
        merged.update(theme_translations)
        return merged

    # Theme does not ship a file for the exact requested language: apply en/ru fallback cleanly
    for fallback_lang in ("en", "ru"):
        if lang and fallback_lang == str(lang).strip().lower():
            continue
        fallback_translations = get_theme_locale_translations(active_theme, fallback_lang)
        if not fallback_translations:
            continue
        if exact_lang_available:
            for k, v in fallback_translations.items():
                merged.setdefault(k, v)
        else:
            merged.update(fallback_translations)
        break
    return merged


def get_theme_manifest(theme_id: Optional[str]) -> Dict:
    theme_dir = _safe_theme_dir(theme_id)
    if not theme_dir:
        return dict(DEFAULT_THEME_META)

    tid = theme_dir.name
    manifest_data = {}
    manifest_file = theme_dir / "theme.json"
    if manifest_file.is_file():
        try:
            manifest_data = json.loads(manifest_file.read_text(encoding="utf-8"))
        except Exception:
            manifest_data = {}

    stylesheets = _sanitize_theme_stylesheets(theme_dir, tid, manifest_data.get("stylesheets"))
    if not stylesheets and (theme_dir / "css" / "theme.css").is_file():
        stylesheets = [f"themes/{tid}/css/theme.css"]

    overridden: List[str] = []
    if tid != "default":
        comp_dir = theme_dir / "components"
        if comp_dir.is_dir():
            for full_path in sorted(comp_dir.rglob("*.html")):
                if full_path.is_file():
                    overridden.append(f"components/{full_path.relative_to(comp_dir).as_posix()}")

    locale_names, locale_descs = _collect_theme_locale_meta(theme_dir, tid)
    raw_name = manifest_data.get("name")
    raw_desc = manifest_data.get("description")

    name_i18n = {
        **locale_names,
        **(_normalize_i18n_map(raw_name) if isinstance(raw_name, dict) else {}),
        **_normalize_i18n_map(manifest_data.get("name_i18n")),
    }
    description_i18n = {
        **locale_descs,
        **(_normalize_i18n_map(raw_desc) if isinstance(raw_desc, dict) else {}),
        **_normalize_i18n_map(manifest_data.get("description_i18n")),
    }

    fallback_name = _sanitize_theme_text(
        raw_name
        if isinstance(raw_name, str) and raw_name.strip()
        else (name_i18n.get("en") or name_i18n.get("ru") or next(iter(name_i18n.values()), tid))
    )
    fallback_desc = _sanitize_theme_text(
        raw_desc
        if isinstance(raw_desc, str) and raw_desc.strip()
        else (description_i18n.get("en") or description_i18n.get("ru") or next(iter(description_i18n.values()), ""))
    )

    default_mode = "builtin" if tid == "default" else ("full" if (theme_dir / "index.html").is_file() else "overlay")
    raw_mode = str(manifest_data.get("mode") or "").strip().lower()
    mode = "builtin" if tid == "default" else (raw_mode if raw_mode in CUSTOM_THEME_MODES else default_mode)
    return {
        "id": tid,
        "name": str(fallback_name),
        "name_i18n": name_i18n,
        "description": str(fallback_desc),
        "description_i18n": description_i18n,
        "mode": mode,
        "stylesheets": stylesheets,
        "replaceDefaultStyles": bool(manifest_data.get("replaceDefaultStyles", False)),
        "hasCustomIndex": (theme_dir / "index.html").is_file(),
        "overriddenComponents": overridden,
    }


def _is_theme_pack_dir(theme_dir: Path) -> bool:
    return (
        (theme_dir / "theme.json").is_file()
        or (theme_dir / "index.html").is_file()
        or (theme_dir / "css").is_dir()
        or (theme_dir / "components").is_dir()
    )


def list_themes() -> List[Dict]:
    default_dir = _safe_theme_dir("default")
    themes: List[Dict] = [get_theme_manifest("default") if default_dir else dict(DEFAULT_THEME_META)]
    if not THEMES_DIR.is_dir():
        return themes

    for entry in sorted(THEMES_DIR.iterdir(), key=lambda p: p.name.lower()):
        if (
            not entry.is_dir()
            or entry.name == "default"
            or entry.name.startswith("_")
            or entry.name.startswith(".")
        ):
            continue
        candidate = _safe_theme_dir(entry.name)
        if candidate and _is_theme_pack_dir(candidate):
            themes.append(get_theme_manifest(entry.name))
    return themes


def resolve_theme_id(requested_theme: Optional[str] = None) -> str:
    if requested_theme:
        req = str(requested_theme).strip()
        if req == "default":
            return "default"
        if _safe_theme_dir(req):
            return req

    try:
        stored = get_setting("ui_theme", "default")
    except Exception:
        stored = "default"

    if stored and stored != "default" and _safe_theme_dir(stored):
        return str(stored)
    return "default"


def get_theme_index_path(theme_id: Optional[str]) -> Optional[Path]:
    for candidate_id in (theme_id, "default"):
        theme_dir = _safe_theme_dir(candidate_id)
        if not theme_dir:
            continue
        index_path = (theme_dir / "index.html").resolve()
        if index_path.is_relative_to(theme_dir.resolve()) and index_path.is_file():
            return index_path

    return None


def _collect_html_files(base_dir: Path) -> List[Tuple[str, Path, int]]:
    items: List[Tuple[str, Path, int]] = []
    if not base_dir.is_dir():
        return items
    resolved_base = base_dir.resolve()
    for root, _, files in os.walk(base_dir):
        for file in files:
            if not file.endswith(".html"):
                continue
            full_path = (Path(root) / file).resolve()
            if not full_path.is_relative_to(resolved_base):
                continue
            rel = f"components/{full_path.relative_to(resolved_base).as_posix()}"
            try:
                mtime_ns = full_path.stat().st_mtime_ns
            except OSError:
                mtime_ns = 0
            items.append((rel, full_path, mtime_ns))
    items.sort(key=lambda item: item[0])
    return items


def _get_base_components_dir() -> Path:
    return THEMES_DIR / "default" / "components"


def get_bundled_components(theme_id: Optional[str] = None, nocache: bool = False) -> Tuple[str, Dict[str, str]]:
    active_theme = resolve_theme_id(theme_id)
    base_comp_dir = _get_base_components_dir()
    base_files = _collect_html_files(base_comp_dir)

    overlay_files: List[Tuple[str, Path, int]] = []
    if active_theme != "default":
        theme_dir = _safe_theme_dir(active_theme)
        if theme_dir:
            overlay_files = _collect_html_files(theme_dir / "components")

    signature = tuple(
        [(f"base:{rel}", mtime) for rel, _, mtime in base_files]
        + [(f"theme:{active_theme}:{rel}", mtime) for rel, _, mtime in overlay_files]
    )

    if not nocache and active_theme in _THEME_BUNDLE_CACHE:
        cached_sig, cached_components = _THEME_BUNDLE_CACHE[active_theme]
        if cached_sig == signature:
            return active_theme, cached_components

    components: Dict[str, str] = {}
    for rel, full_path, _ in base_files + overlay_files:
        try:
            components[rel] = full_path.read_text(encoding="utf-8")
        except Exception:
            pass

    _THEME_BUNDLE_CACHE[active_theme] = (signature, components)
    return active_theme, components
