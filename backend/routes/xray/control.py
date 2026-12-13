import asyncio
import json
from fastapi import APIRouter, Request, WebSocket, status
from fastapi.responses import StreamingResponse
from backend.auth import check_ws_auth

from backend.cores.xray import (
    restart_xray, get_xray_logs, is_xray_running, stop_xray, start_xray
)
from backend.cores.hysteria import restart_hysteria
from backend.infra.i18n import t, get_lang

router = APIRouter()

@router.get("/api/xray/status")
async def xray_status(request: Request):
    import backend.routes.xray as xray_facade
    if not xray_facade.check_auth(request):
        return xray_facade.decoy_response()
    from backend.cores.xray.service import get_last_xray_error
    running = is_xray_running()
    return {"running": running, "error": "" if running else get_last_xray_error()}

@router.post("/api/xray/action")
async def xray_action(request: Request, payload: dict):
    import backend.routes.xray as xray_facade
    if not xray_facade.check_auth(request):
        return xray_facade.decoy_response()
        
    lang = get_lang(request)
    action = payload.get("action")
    if action == "restart":
        def _restart_both():
            res = restart_xray()
            restart_hysteria()
            return res
        success = await asyncio.to_thread(_restart_both)
    elif action == "stop":
        await asyncio.to_thread(stop_xray)
        success = True
    elif action == "start":
        success = await asyncio.to_thread(start_xray)
    else:
        return {"success": False, "msg": t("xray_invalid_action", lang=lang, category="backend")}
    
    resp = {"success": success}
    if not success:
        from backend.cores.xray.service import get_last_xray_error
        err_msg = get_last_xray_error()
        if err_msg:
            resp["error"] = err_msg
            resp["msg"] = err_msg
    return resp

@router.get("/api/xray/logs")
async def xray_logs(request: Request):
    import backend.routes.xray as xray_facade
    if not xray_facade.check_auth(request):
        return xray_facade.decoy_response()
    logs = get_xray_logs()
    return {"success": True, "logs": logs}

@router.get("/api/xray/logs/stream")
async def xray_logs_stream(request: Request):
    """Server-Sent Events endpoint for real-time Xray log streaming."""
    import backend.routes.xray as xray_facade
    if not xray_facade.check_auth(request):
        return xray_facade.decoy_response()

    from backend.infra.log_streamer import get_history, subscribe, unsubscribe

    async def event_generator():
        history = get_history("xray")
        if history:
            payload = json.dumps(history, ensure_ascii=False)
            yield f"event: history\ndata: {payload}\n\n"

        q = subscribe("xray")
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    line = await asyncio.wait_for(q.get(), timeout=15.0)
                    payload = json.dumps(line, ensure_ascii=False)
                    yield f"event: line\ndata: {payload}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            unsubscribe("xray", q)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )

@router.websocket("/api/xray/logs/ws")
async def xray_logs_ws(websocket: WebSocket):
    """Secure real-time WebSocket stream for Xray logs with strict authorization."""
    if not check_ws_auth(websocket):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    from backend.infra.log_streamer import stream_core_logs_ws
    await stream_core_logs_ws(websocket, "xray")

@router.post("/api/xray/logs/clear")
async def clear_xray_logs(request: Request):
    import backend.routes.xray as xray_facade
    if not xray_facade.check_auth(request):
        return xray_facade.decoy_response()
    try:
        from backend.config import XRAY_LOG_PATH
        from backend.sentinel_core_bridge import clear_in_memory_core_logs
        from backend.infra.log_streamer import clear_history
        clear_in_memory_core_logs("xray")
        clear_history("xray")
        if XRAY_LOG_PATH.exists():
            with open(XRAY_LOG_PATH, "w", encoding="utf-8") as f:
                f.truncate(0)
        return {"success": True}
    except Exception as e:
        return {"success": False, "msg": str(e)}

