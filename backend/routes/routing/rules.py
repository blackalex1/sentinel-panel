from fastapi import APIRouter, Request
import json
from backend.database import (
    get_all_routing_rules, get_routing_rule_by_id, add_routing_rule,
    update_routing_rule, delete_routing_rule, update_rules_priority
)
from backend.auth import check_auth, decoy_response
from backend.alerts.audit import log_action, get_actor_username
from backend.infra.service_restart import restart_services_background
from backend.infra.i18n import t, get_lang

from backend.sentinel_core_bridge import get_capabilities_schema, get_preset_details, get_routing_presets, optimize_rules, validate_routing_rule_via_core

router = APIRouter()


def _validate_and_normalize_rule(outbound_tag: str, inbound_tags: list, users: list, domains: list, ips: list, ports: list, protocols: list, lang: str) -> tuple[bool, str, list, list]:
    """Validates routing rule requirements and normalizes matchers via Go sentinel-core."""
    res = validate_routing_rule_via_core({
        "outbound_tag": outbound_tag,
        "inbound_tags": list(inbound_tags or []),
        "users": list(users or []),
        "domains": list(domains or []),
        "ips": list(ips or []),
        "ports": [str(p) for p in (ports or [])],
        "protocols": list(protocols or []),
        "lang": lang,
    })
    if not res.get("valid"):
        return False, str(res.get("error") or t("routing_at_least_one_condition_required", lang=lang, category="backend")), list(domains or []), list(ips or [])
    return True, "", list(res.get("normalized_domains") or []), list(res.get("normalized_ips") or [])

@router.get("/api/v1/routing/presets")
@router.get("/api/routing/presets")
async def list_presets_api(request: Request):
    """Lists all atomic routing presets directly from sentinel-core."""
    if not check_auth(request):
        return decoy_response()
    
    presets_list = get_routing_presets()
    return {"success": True, "obj": presets_list}

@router.get("/api/v1/routing/presets/{preset_id}")
@router.get("/api/routing/presets/{preset_id}")
async def get_preset_details_api(request: Request, preset_id: str):
    """Returns details of a specific routing preset from sentinel-core."""
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    details = get_preset_details(preset_id)
    if not details:
        return {"success": False, "msg": t("routing_preset_not_found", lang=lang, category="backend")}
    return {"success": True, "obj": details}

@router.get("/api/routing/rules")
async def list_rules_api(request: Request):
    """Lists all configured routing rules."""
    if not check_auth(request):
        return decoy_response()
    return {"success": True, "obj": get_all_routing_rules()}

@router.post("/api/routing/rules/create")
async def create_rule_api(request: Request, payload: dict):
    """Creates a new routing rule."""
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    remark = payload.get("remark", "").strip()
    outbound_tag = payload.get("outbound_tag", "").strip()
    inbound_tags = payload.get("inbound_tags", [])
    users = payload.get("users", [])
    domains = payload.get("domains", [])
    ips = payload.get("ips", [])
    ports = payload.get("ports", [])
    protocols = payload.get("protocols", [])
    enable = int(payload.get("enable", 1))
    
    valid, err_msg, domains, ips = _validate_and_normalize_rule(
        outbound_tag, inbound_tags, users, domains, ips, ports, protocols, lang
    )
    if not valid:
        return {"success": False, "msg": err_msg}
    rule_id = add_routing_rule(remark, outbound_tag, inbound_tags, users, domains, ips, protocols, enable, ports=ports)

    restart_services_background()

    actor = get_actor_username(request)
    log_action(actor, "create_routing_rule", target=remark or f"rule-{rule_id}", details=f"outbound:{outbound_tag}")
    
    return {"success": True, "id": rule_id}

@router.post("/api/routing/rules/update/{id}")
async def update_rule_api(request: Request, id: int, payload: dict):
    """Updates an existing routing rule by ID."""
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    remark = payload.get("remark", "").strip()
    outbound_tag = payload.get("outbound_tag", "").strip()
    inbound_tags = payload.get("inbound_tags", [])
    users = payload.get("users", [])
    domains = payload.get("domains", [])
    ips = payload.get("ips", [])
    ports = payload.get("ports")
    protocols = payload.get("protocols", [])
    enable = int(payload.get("enable", 1))
    sort_order = payload.get("sort_order")
    
    existing_rule = get_routing_rule_by_id(id)
    effective_ports = ports if ports is not None else ((existing_rule or {}).get("ports") or [])
    valid, err_msg, domains, ips = _validate_and_normalize_rule(
        outbound_tag, inbound_tags, users, domains, ips, effective_ports, protocols, lang
    )
    if not valid:
        return {"success": False, "msg": err_msg}
    success = update_routing_rule(id, remark, outbound_tag, inbound_tags, users, domains, ips, protocols, enable, sort_order, ports=ports)
    if not success:
        return {"success": False, "msg": t("routing_rule_not_found", lang=lang, category="backend")}

    # Синхронизируем настройки быстрых правил, если редактировалось одно из них
    try:
        from backend.cores.adapters.routing_presets import find_quick_rule
        from backend.database import set_setting, db_session
        presets = get_routing_presets()
        with db_session() as session:
            for p in presets:
                pid = p.get("id", "")
                key = "ip_checkers" if pid == "ip_checkers" else f"block_{pid}"
                q_rule = find_quick_rule(session, key)
                if q_rule and q_rule.id == id:
                    set_setting(key, "true" if enable == 1 else "false")
                    set_setting(f"{key}_outbound", outbound_tag)
                    break
    except Exception:
        pass
        
    restart_services_background()

    actor = get_actor_username(request)
    log_action(actor, "update_routing_rule", target=remark or f"rule-{id}", details=f"outbound:{outbound_tag}, enable:{enable}")
    
    return {"success": True}

@router.post("/api/routing/rules/delete/{id}")
async def delete_rule_api(request: Request, id: int):
    """Deletes a routing rule by ID."""
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    rule = get_routing_rule_by_id(id)
    if not rule:
        return {"success": False, "msg": t("routing_rule_not_found", lang=lang, category="backend")}
        
    if "api" in rule.get("inbound_tags", []) and rule.get("outbound_tag") == "api":
         return {"success": False, "msg": t("routing_system_api_rule_cannot_delete", lang=lang, category="backend")}
         
    success = delete_routing_rule(id)
    if not success:
        return {"success": False, "msg": t("routing_rule_delete_failed", lang=lang, category="backend")}

    restart_services_background()

    actor = get_actor_username(request)
    log_action(actor, "delete_routing_rule", target=rule.get("remark") or f"rule-{id}")
    
    return {"success": True}

@router.post("/api/routing/rules/sort")
async def sort_rules_api(request: Request, payload: dict):
    """Updates sorting orders priorities for routing rules."""
    if not check_auth(request):
        return decoy_response()
        
    lang = get_lang(request)
    rule_ids = payload.get("rule_ids", [])
    if not rule_ids:
        return {"success": False, "msg": t("routing_rule_ids_empty", lang=lang, category="backend")}
        
    success = update_rules_priority(rule_ids)

    restart_services_background()

    actor = get_actor_username(request)
    log_action(actor, "sort_routing_rules", details=f"order:{rule_ids}")
    
    return {"success": True}

@router.get("/api/routing/rules/export")
async def export_rules_preset_api(request: Request):
    """Exports all configured routing rules as a JSON preset file."""
    if not check_auth(request):
        return decoy_response()

    rules = get_all_routing_rules()
    export_data = {
        "version": 1,
        "generator": "Sentinel-Panel",
        "description": "Routing Rules Preset Template",
        "rules": rules
    }

    actor = get_actor_username(request)
    log_action(actor, "export_routing_rules_preset", details=f"count:{len(rules)}")

    return {"success": True, "preset": export_data}

@router.post("/api/routing/rules/import")
async def import_rules_preset_api(request: Request, payload: dict):
    """Imports routing rules from a JSON preset payload with validation and sanitization."""
    if not check_auth(request):
        return decoy_response()

    lang = get_lang(request)
    mode = payload.get("mode", "append")  # "append" or "overwrite"
    preset_data = payload.get("preset", {})
    if isinstance(preset_data, str):
        try:
            preset_data = json.loads(preset_data)
        except Exception:
            return {"success": False, "msg": t("routing_preset_invalid_json", lang=lang, category="backend")}

    rules = None
    if isinstance(preset_data, dict):
        if "rules" in preset_data and isinstance(preset_data["rules"], list):
            rules = preset_data["rules"]
        elif "domains" in preset_data or "ips" in preset_data or "protocols" in preset_data or "ports" in preset_data:
            out_target = "blocked" if preset_data.get("defaultTarget") == "block" else preset_data.get("defaultTarget", "direct")
            rules = [{
                "remark": preset_data.get("name", preset_data.get("id", "Imported Rule")),
                "outbound_tag": out_target,
                "domains": preset_data.get("domains", []),
                "ips": preset_data.get("ips", []),
                "ports": preset_data.get("ports", []),
                "protocols": preset_data.get("protocols", []),
                "enable": 1
            }]

    if rules is None:
        return {"success": False, "msg": t("routing_preset_no_rules", lang=lang, category="backend")}

    if mode == "overwrite":
        all_existing = get_all_routing_rules()
        for r in all_existing:
            # Do not delete system API rule
            if "api" in r.get("inbound_tags", []) and r.get("outbound_tag") == "api":
                continue
            delete_routing_rule(r["id"])

    imported_count = 0
    for r in rules:
        if not isinstance(r, dict):
            continue
        remark = str(r.get("remark") or r.get("name") or "").strip()
        raw_target = str(r.get("outbound_tag") or r.get("target") or "").strip()
        if raw_target == "block":
            outbound_tag = "blocked"
        elif raw_target == "proxy":
            outbound_tag = "proxy"
        else:
            outbound_tag = raw_target
        
        inbound_tags = r.get("inbound_tags") if isinstance(r.get("inbound_tags"), list) else []
        users = r.get("users") if isinstance(r.get("users"), list) else []
        domains = r.get("domains") if isinstance(r.get("domains"), list) else []
        ips = r.get("ips") if isinstance(r.get("ips"), list) else []
        ports = r.get("ports") if isinstance(r.get("ports"), list) else []
        protocols = r.get("protocols") if isinstance(r.get("protocols"), list) else []
        raw_enable = r.get("enable", r.get("enabled", 1))
        enable = 1 if raw_enable in (True, 1, "1", "true") else 0

        if not outbound_tag:
            continue

        ok, _, domains, ips = _validate_and_normalize_rule(
            outbound_tag, inbound_tags, users, domains, ips, ports, protocols, lang
        )
        if not ok:
            continue
        add_routing_rule(
            remark=remark or "Imported Rule",
            outbound_tag=outbound_tag,
            inbound_tags=inbound_tags,
            users=users,
            domains=domains,
            ips=ips,
            protocols=protocols,
            enable=enable,
            ports=ports
        )
        imported_count += 1

    restart_services_background()

    actor = get_actor_username(request)
    log_action(actor, "import_routing_rules_preset", details=f"mode:{mode}, count:{imported_count}")

    return {"success": True, "imported": imported_count, "msg": t("routing_rules_imported_count", lang=lang, category="backend", count=imported_count)}


@router.post("/api/routing/rules/optimize")
async def optimize_stored_rules_api(request: Request):
    """Deduplicates and compresses domains/CIDRs across stored routing rules via sentinel-core."""
    if not check_auth(request):
        return decoy_response()

    all_rules = get_all_routing_rules() or []
    updated = 0
    for r in all_rules:
        domains = r.get("domains") or []
        ips = r.get("ips") or []
        if not domains and not ips:
            continue
        ok, _, opt_domains, opt_ips = _validate_and_normalize_rule(
            r.get("outbound_tag", "direct"),
            r.get("inbound_tags", []),
            r.get("users", []),
            domains,
            ips,
            r.get("ports", []),
            r.get("protocols", []),
            get_lang(request),
        )
        if not ok:
            continue
        if opt_domains != domains or opt_ips != ips:
            update_routing_rule(
                r["id"],
                r.get("remark", ""),
                r.get("outbound_tag", "direct"),
                r.get("inbound_tags", []),
                r.get("users", []),
                opt_domains,
                opt_ips,
                r.get("protocols", []),
                int(r.get("enable", 1)),
                r.get("sort_order"),
            )
            updated += 1

    if updated > 0:
        restart_services_background()
    actor = get_actor_username(request)
    log_action(actor, "optimize_routing_rules", details=f"updated:{updated}")
    return {"success": True, "optimized": updated}

