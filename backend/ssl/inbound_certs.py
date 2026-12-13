import copy
import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import time
from pathlib import Path
from typing import Iterable, Optional

from backend.config import CONFIG_DIR

INBOUND_CERTS_DIR = CONFIG_DIR / "certs" / "inbounds"

_VALID_SNI_ITEM_RE = re.compile(r"^(?:\*\.)?[A-Za-z0-9](?:[A-Za-z0-9._:-]{0,251}[A-Za-z0-9])?$")
_COMMITTED_FILE_RE = re.compile(r"^ib_(\d+)_.*\.(?:crt|key)$")


def get_inbound_certs_dir() -> Path:
    """Returns the persistent storage directory for managed inbound TLS certificates."""
    return Path(INBOUND_CERTS_DIR)


def get_inbound_drafts_dir() -> Path:
    """Returns the staging directory for unsaved modal certificate drafts."""
    return get_inbound_certs_dir() / "_drafts"


def _sanitize_slug(value: str, default: str = "tls", max_len: int = 36) -> str:
    raw = str(value or "").strip().lower()
    raw = raw.replace("*.", "wild-")
    slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-")
    if not slug:
        slug = default
    if len(slug) > max_len:
        slug = slug[:max_len].strip("-") or default
    return slug


def _parse_sni_list(raw_sni: str) -> list[str]:
    items = []
    seen = set()
    for part in str(raw_sni or "").split(","):
        cleaned = part.strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        items.append(cleaned)
    return items


def validate_sni_input(raw_sni: str) -> tuple[bool, list[str]]:
    """Validates optional comma-separated SNI hostnames or IPs."""
    text = str(raw_sni or "").strip()
    if not text:
        return True, []
    snis = _parse_sni_list(text)
    if not snis:
        return True, []
    for item in snis:
        if len(item) > 253 or ".." in item or not _VALID_SNI_ITEM_RE.fullmatch(item):
            return False, []
    return True, snis


def _resolve_cert_label_slug(
    sni: str = "",
    port: int = 0,
    server_domain: str = "",
    server_ip: str = "",
) -> str:
    sni_list = _parse_sni_list(sni)
    if sni_list:
        return _sanitize_slug(sni_list[0], default="sni")
    if server_domain:
        return _sanitize_slug(server_domain, default="domain")
    if port and int(port) > 0:
        return f"port-{int(port)}"
    if server_ip:
        return _sanitize_slug(server_ip, default="ip")
    return "self"


def _resolve_path_within(raw_path: str, allowed_dir: Path) -> Optional[Path]:
    text = str(raw_path or "").strip()
    if not text:
        return None
    try:
        resolved = Path(text).resolve(strict=False)
        root_resolved = allowed_dir.resolve(strict=False)
        if resolved != root_resolved and resolved.is_relative_to(root_resolved):
            return resolved
    except Exception:
        return None
    return None


def _sibling_pair_path(path: Path) -> Optional[Path]:
    if path.suffix == ".crt":
        return path.with_suffix(".key")
    if path.suffix == ".key":
        return path.with_suffix(".crt")
    return None


def _unlink_silent(path: Optional[Path]) -> bool:
    if path is None:
        return False
    try:
        if path.is_file():
            path.unlink()
            return True
    except FileNotFoundError:
        return False
    except Exception as exc:
        logging.warning("Failed to remove managed certificate file %s: %s", path, exc)
    return False


def _chmod_cert_pair(cert_path: Path, key_path: Path) -> None:
    if os.name == "nt":
        return
    try:
        os.chmod(cert_path, 0o644)
    except Exception:
        pass
    try:
        os.chmod(key_path, 0o600)
    except Exception:
        pass


def _cert_short_hash(cert_path: Path) -> str:
    try:
        digest = hashlib.sha256(cert_path.read_bytes()).hexdigest()
        return digest[:8]
    except Exception:
        return secrets.token_hex(4)


def _extract_sni_from_stream(stream_settings: dict) -> str:
    if not isinstance(stream_settings, dict):
        return ""
    ts = stream_settings.get("tlsSettings")
    if isinstance(ts, dict):
        sn = str(ts.get("serverName") or ts.get("server_name") or "").strip()
        if sn:
            return sn
    return ""


def _collect_referenced_cert_paths(inbounds: Optional[Iterable[dict]] = None) -> set[Path]:
    if inbounds is None:
        from backend.database import get_all_inbounds

        inbounds = get_all_inbounds() or []

    certs_root = get_inbound_certs_dir()
    refs: set[Path] = set()
    for ib in inbounds:
        raw_ss = ib.get("stream_settings") if "stream_settings" in ib else ib.get("streamSettings")
        if isinstance(raw_ss, str):
            try:
                ss = json.loads(raw_ss or "{}")
            except Exception:
                ss = {}
        elif isinstance(raw_ss, dict):
            ss = raw_ss
        else:
            ss = {}

        ts = ss.get("tlsSettings")
        if not isinstance(ts, dict):
            continue
        certs = ts.get("certificates")
        if not isinstance(certs, list):
            continue
        for item in certs:
            if not isinstance(item, dict):
                continue
            for key_name in ("certificateFile", "keyFile", "certificatePath", "keyPath"):
                resolved = _resolve_path_within(item.get(key_name), certs_root)
                if resolved is not None:
                    refs.add(resolved)
                    sib = _sibling_pair_path(resolved)
                    if sib is not None:
                        refs.add(sib)
    return refs


def generate_inbound_draft_cert(
    sni: str = "",
    protocol: str = "vmess",
    port: int = 0,
    lang: str = "ru",
) -> dict:
    """Generates a self-signed certificate pair inside the staging _drafts directory."""
    from backend.database import get_setting
    from backend.infra.i18n import t
    from backend.sentinel_core_bridge import ensure_self_signed_cert

    valid, snis = validate_sni_input(sni)
    if not valid:
        return {
            "success": False,
            "msg": t("inbound_cert_invalid_sni", lang=lang, category="backend"),
        }

    # Sweep stale drafts lazily before allocating a new staging pair
    cleanup_orphan_inbound_certs(draft_ttl_seconds=3600)

    drafts_dir = get_inbound_drafts_dir()
    drafts_dir.mkdir(parents=True, exist_ok=True)

    server_ip = str(get_setting("server_ip") or "").strip()
    server_domain = str(get_setting("server_domain") or "").strip()

    proto_slug = _sanitize_slug(protocol or "tls", default="tls", max_len=16)
    label_slug = _resolve_cert_label_slug(sni, port=port, server_domain=server_domain, server_ip=server_ip)
    token = secrets.token_hex(6)
    stem = f"draft_{token}_{proto_slug}_{label_slug}"
    cert_path = drafts_dir / f"{stem}.crt"
    key_path = drafts_dir / f"{stem}.key"

    res = ensure_self_signed_cert({
        "certPath": str(cert_path),
        "keyPath": str(key_path),
        "serverIp": server_ip,
        "serverDomain": server_domain,
        "snis": snis,
        "expectedSnis": snis,
        "validDays": 3650,
        "force": True,
        "lang": lang or "ru",
    })
    ok = bool(cert_path.is_file() and key_path.is_file() and (res.get("valid") or res.get("success") or res.get("exists")))
    if not ok:
        _unlink_silent(cert_path)
        _unlink_silent(key_path)
        return {
            "success": False,
            "msg": str(res.get("error") or t("inbound_cert_generate_failed", lang=lang, category="backend")),
        }

    _chmod_cert_pair(cert_path, key_path)
    return {
        "success": True,
        "certPath": str(cert_path),
        "keyPath": str(key_path),
        "fingerprintSha256": str(res.get("fingerprint_sha256") or ""),
        "commonName": str(res.get("common_name") or (snis[0] if snis else server_domain or "localhost")),
        "sans": list(res.get("sans") or []),
        "expiresAt": str(res.get("expires_at") or ""),
        "isDraft": True,
    }


def discard_inbound_draft_certs(paths: Iterable[str]) -> int:
    """Deletes staged draft certificate files that are no longer needed and not referenced in DB."""
    if not paths:
        return 0
    drafts_dir = get_inbound_drafts_dir()
    if not drafts_dir.exists():
        return 0

    referenced = _collect_referenced_cert_paths()
    removed = 0
    seen_targets: set[Path] = set()
    for raw_p in paths:
        target = _resolve_path_within(str(raw_p or ""), drafts_dir)
        if target is None:
            continue
        for candidate in (target, _sibling_pair_path(target)):
            if candidate is None or candidate in seen_targets:
                continue
            seen_targets.add(candidate)
            if candidate in referenced:
                continue
            if _unlink_silent(candidate):
                removed += 1
    return removed


def commit_inbound_managed_certs(
    inbound_id: int,
    protocol: str,
    port: int,
    stream_settings: Optional[dict],
) -> dict:
    """Promotes staged draft certs and normalizes managed filenames for a saved inbound."""
    updated_ss = copy.deepcopy(stream_settings) if isinstance(stream_settings, dict) else {}
    certs_dir = get_inbound_certs_dir()
    certs_dir.mkdir(parents=True, exist_ok=True)

    ts = updated_ss.get("tlsSettings")
    certs = ts.get("certificates") if isinstance(ts, dict) else None

    keep_resolved: set[Path] = set()
    moved_pairs: dict[tuple[Path, Path], tuple[Path, Path]] = {}
    if isinstance(certs, list):
        from backend.database import get_setting

        server_ip = str(get_setting("server_ip") or "").strip()
        server_domain = str(get_setting("server_domain") or "").strip()
        sni = _extract_sni_from_stream(updated_ss)
        proto_slug = _sanitize_slug(protocol or "tls", default="tls", max_len=16)
        label_slug = _resolve_cert_label_slug(sni, port=port, server_domain=server_domain, server_ip=server_ip)

        for item in certs:
            if not isinstance(item, dict):
                continue
            cf_raw = str(item.get("certificateFile") or "").strip()
            kf_raw = str(item.get("keyFile") or "").strip()
            src_cert = _resolve_path_within(cf_raw, certs_dir)
            src_key = _resolve_path_within(kf_raw, certs_dir)
            if src_cert is None or src_key is None:
                continue

            if (src_cert, src_key) in moved_pairs:
                dst_cert, dst_key = moved_pairs[(src_cert, src_key)]
                item["certificateFile"] = str(dst_cert)
                item["keyFile"] = str(dst_key)
                keep_resolved.add(dst_cert)
                keep_resolved.add(dst_key)
                continue

            if not src_cert.is_file() or not src_key.is_file():
                keep_resolved.add(src_cert)
                keep_resolved.add(src_key)
                continue

            short_hash = _cert_short_hash(src_cert)
            stem = f"ib_{int(inbound_id)}_{proto_slug}_{label_slug}_{short_hash}"
            dst_cert = (certs_dir / f"{stem}.crt").resolve(strict=False)
            dst_key = (certs_dir / f"{stem}.key").resolve(strict=False)

            if src_cert != dst_cert:
                shutil.move(str(src_cert), str(dst_cert))
            if src_key != dst_key:
                shutil.move(str(src_key), str(dst_key))
            _chmod_cert_pair(dst_cert, dst_key)

            moved_pairs[(src_cert, src_key)] = (dst_cert, dst_key)
            item["certificateFile"] = str(dst_cert)
            item["keyFile"] = str(dst_key)
            keep_resolved.add(dst_cert)
            keep_resolved.add(dst_key)

    # Remove previous managed cert/key pairs belonging to this inbound that are no longer referenced
    other_refs = _collect_referenced_cert_paths_excluding(inbound_id)
    prefix = f"ib_{int(inbound_id)}_"
    try:
        for entry in certs_dir.iterdir():
            if not entry.is_file() or not entry.name.startswith(prefix):
                continue
            resolved_entry = entry.resolve(strict=False)
            if resolved_entry not in keep_resolved and resolved_entry not in other_refs:
                _unlink_silent(resolved_entry)
    except Exception as exc:
        logging.warning("Failed cleaning obsolete certs for inbound %s: %s", inbound_id, exc)

    return updated_ss


def _collect_referenced_cert_paths_excluding(exclude_inbound_id: int) -> set[Path]:
    from backend.database import get_all_inbounds

    inbounds = [
        ib for ib in (get_all_inbounds() or [])
        if int(ib.get("id") or -1) != int(exclude_inbound_id)
    ]
    return _collect_referenced_cert_paths(inbounds)


def delete_managed_certs_for_inbound(inbound_id: int) -> int:
    """Removes all managed cert/key files owned by the deleted inbound."""
    certs_dir = get_inbound_certs_dir()
    if not certs_dir.exists():
        return 0
    remaining_refs = _collect_referenced_cert_paths()
    prefix = f"ib_{int(inbound_id)}_"
    removed = 0
    try:
        for entry in certs_dir.iterdir():
            if not entry.is_file() or not entry.name.startswith(prefix):
                continue
            resolved_entry = entry.resolve(strict=False)
            if resolved_entry in remaining_refs:
                continue
            if _unlink_silent(resolved_entry):
                removed += 1
    except Exception as exc:
        logging.warning("Failed deleting certs for inbound %s: %s", inbound_id, exc)
    return removed


def cleanup_orphan_inbound_certs(draft_ttl_seconds: int = 3600, committed_grace_seconds: int = 60) -> int:
    """Removes expired _drafts and orphaned committed inbound certificate files."""
    certs_dir = get_inbound_certs_dir()
    drafts_dir = get_inbound_drafts_dir()
    if not certs_dir.exists():
        return 0

    from backend.database import get_all_inbounds

    try:
        inbounds = get_all_inbounds() or []
    except Exception:
        return 0

    active_ids = {int(ib["id"]) for ib in inbounds if ib.get("id") is not None}
    referenced = _collect_referenced_cert_paths(inbounds)
    now = time.time()
    removed = 0

    if drafts_dir.exists():
        try:
            for entry in drafts_dir.iterdir():
                if not entry.is_file():
                    continue
                resolved_entry = entry.resolve(strict=False)
                if resolved_entry in referenced:
                    continue
                try:
                    age = now - entry.stat().st_mtime
                except Exception:
                    age = draft_ttl_seconds + 1
                if age >= draft_ttl_seconds:
                    if _unlink_silent(resolved_entry):
                        removed += 1
        except Exception as exc:
            logging.warning("Failed cleaning inbound draft certs: %s", exc)

    try:
        for entry in certs_dir.iterdir():
            if not entry.is_file():
                continue
            m = _COMMITTED_FILE_RE.match(entry.name)
            if not m:
                continue
            owner_id = int(m.group(1))
            resolved_entry = entry.resolve(strict=False)
            if resolved_entry in referenced:
                continue
            try:
                age = now - entry.stat().st_mtime
            except Exception:
                age = committed_grace_seconds + 1
            if owner_id not in active_ids or age >= committed_grace_seconds:
                if _unlink_silent(resolved_entry):
                    removed += 1
    except Exception as exc:
        logging.warning("Failed cleaning orphan inbound certs: %s", exc)

    return removed
