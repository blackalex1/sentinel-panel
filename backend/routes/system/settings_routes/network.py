import os
import sys
from fastapi import APIRouter, Request
from backend.infra.host_client import host_client

router = APIRouter()

@router.get("/api/system/bbr")
async def get_bbr_status_api(request: Request):
    import backend.routes.system as system_facade
    if not system_facade.check_auth(request):
        return system_facade.decoy_response()
    
    import os
    try:
        if os.path.exists("/proc/sys/net/ipv4/tcp_congestion_control"):
            with open("/proc/sys/net/ipv4/tcp_congestion_control", "r") as f:
                content = f.read().strip()
                return {"success": True, "bbr_enabled": (content == "bbr")}
    except Exception:
        pass

    res = host_client.send_command("get_bbr_status", timeout=1.0)
    return res

@router.post("/api/system/bbr/enable")
async def enable_bbr_api(request: Request):
    import backend.routes.system as system_facade
    if not system_facade.check_auth(request):
        return system_facade.decoy_response()

    res = host_client.send_command("enable_bbr", timeout=10.0)
    if (not res.get("success") or res.get("msg", "").startswith("[Mock]")) and sys.platform == "linux" and not os.path.exists("/.dockerenv"):
        try:
            from host.agent.optimizations import enable_bbr as direct_enable_bbr
            success, msg = direct_enable_bbr()
            res = {"success": success, "msg": msg}
        except Exception as exc:
            if not res.get("success"):
                res = {"success": False, "msg": str(exc)}

    if res.get("success") and not host_client.allow_mock:
        if str(res.get("msg", "")).startswith("[Mock]"):
            from backend.infra.i18n import t, get_lang
            res = {"success": False, "msg": t("host_agent_unavailable", lang=get_lang(), category="backend", socket=host_client.socket_path)}
        elif os.path.exists("/proc/sys/net/ipv4/tcp_congestion_control"):
            try:
                with open("/proc/sys/net/ipv4/tcp_congestion_control", "r") as f:
                    cc_val = f.read().strip()
                if cc_val != "bbr":
                    from backend.infra.i18n import t, get_lang
                    res = {"success": False, "msg": t("bbr_verify_failed", lang=get_lang(), category="backend", cc=cc_val or "unknown")}
            except Exception:
                pass

    from backend.alerts.audit import log_action, get_actor_username
    actor = get_actor_username(request)
    if res.get("success"):
        log_action(actor, "enable_bbr", details="status:success")
    else:
        log_action(actor, "enable_bbr", details=f"status:failed, error:{res.get('msg')}")
    return res

@router.get("/api/system/optimization/status")
async def get_optimization_status_api(request: Request):
    import backend.routes.system as system_facade
    if not system_facade.check_auth(request):
        return system_facade.decoy_response()

    res = host_client.send_command("get_optimization_status")
    if (not res.get("success") or host_client.is_mock):
        import sys, os
        if sys.platform == "linux" and not os.path.exists("/.dockerenv"):
            try:
                from host.agent.optimizations import get_optimization_status as direct_get_optimization_status
                if direct_get_optimization_status():
                    return {"success": True, "optimized": True}
            except Exception:
                pass
    return res

@router.post("/api/system/optimization/apply")
async def apply_optimizations_api(request: Request):
    import backend.routes.system as system_facade
    if not system_facade.check_auth(request):
        return system_facade.decoy_response()

    res = host_client.send_command("apply_optimizations", timeout=15.0)
    if (not res.get("success") or res.get("msg", "").startswith("[Mock]")) and sys.platform == "linux" and not os.path.exists("/.dockerenv"):
        try:
            from host.agent.optimizations import apply_network_optimizations as direct_apply_network_optimizations
            success, msg = direct_apply_network_optimizations()
            res = {"success": success, "msg": msg}
        except Exception as e:
            if not res.get("success"):
                res = {"success": False, "msg": str(e)}

    if res.get("success") and not host_client.allow_mock and str(res.get("msg", "")).startswith("[Mock]"):
        from backend.infra.i18n import t, get_lang
        res = {"success": False, "msg": t("host_agent_unavailable", lang=get_lang(), category="backend", socket=host_client.socket_path)}

    from backend.alerts.audit import log_action, get_actor_username
    actor = get_actor_username(request)
    if res.get("success"):
        log_action(actor, "apply_network_optimizations", details="status:success")
    else:
        log_action(actor, "apply_network_optimizations", details=f"status:failed, error:{res.get('msg')}")
    return res

@router.get("/api/system/ipv6/status")
async def get_ipv6_status_api(request: Request):
    import backend.routes.system as system_facade
    if not system_facade.check_auth(request):
        return system_facade.decoy_response()
    
    import os
    try:
        proc_path = "/proc/sys/net/ipv6/conf/all/disable_ipv6"
        if os.path.exists(proc_path):
            with open(proc_path, "r") as f:
                val = f.read().strip()
                return {"success": True, "ipv6_disabled": (val == "1"), "supported": True}
    except Exception:
        pass

    res = host_client.send_command("get_ipv6_status", timeout=2.0)
    return res

@router.post("/api/system/ipv6/set")
async def set_ipv6_status_api(request: Request):
    import backend.routes.system as system_facade
    if not system_facade.check_auth(request):
        return system_facade.decoy_response()
    
    try:
        body = await request.json()
        disable = bool(body.get("disable", True))
    except Exception:
        disable = True

    res = host_client.send_command("set_ipv6_disabled", {"disable": disable}, timeout=10.0)
    if (not res.get("success") or res.get("msg", "").startswith("[Mock]")) and sys.platform == "linux" and not os.path.exists("/.dockerenv"):
        try:
            from host.agent.optimizations import set_ipv6_disabled as direct_set_ipv6
            success, msg = direct_set_ipv6(disable)
            res = {"success": success, "msg": msg}
        except Exception as exc:
            if not res.get("success"):
                res = {"success": False, "msg": str(exc)}

    if res.get("success") and not host_client.allow_mock:
        if str(res.get("msg", "")).startswith("[Mock]"):
            from backend.infra.i18n import t, get_lang
            res = {"success": False, "msg": t("host_agent_unavailable", lang=get_lang(), category="backend", socket=host_client.socket_path)}
        else:
            proc_path = "/proc/sys/net/ipv6/conf/all/disable_ipv6"
            if os.path.exists(proc_path):
                try:
                    with open(proc_path, "r") as f:
                        actual_val = f.read().strip()
                    expected_val = "1" if disable else "0"
                    if actual_val != expected_val:
                        from backend.infra.i18n import t, get_lang
                        res = {
                            "success": False,
                            "msg": t(
                                "network_ipv6_sysctl_mismatch",
                                lang=get_lang(),
                                category="backend",
                                expected=expected_val,
                                actual=actual_val,
                            ),
                        }
                except Exception:
                    pass

    from backend.alerts.audit import log_action, get_actor_username
    actor = get_actor_username(request)
    action_name = "disable_ipv6" if disable else "enable_ipv6"
    if res.get("success"):
        log_action(actor, action_name, details="status:success")
    else:
        log_action(actor, action_name, details=f"status:failed, error:{res.get('msg')}")
    return res

