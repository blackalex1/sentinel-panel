import asyncio
import json
from fastapi import APIRouter, Request, WebSocket, status
from fastapi.responses import StreamingResponse
import backend.routes.singbox
from backend.auth import decoy_response, check_ws_auth
from backend.config import SINGBOX_LOG_PATH
from backend.cores.singbox import (
    start_singbox, stop_singbox, restart_singbox, get_singbox_logs
)
from backend.cores.singbox.service import get_last_singbox_error
from backend.infra.i18n import t, get_lang

router = APIRouter()

@router.get("/api/singbox/status")
async def singbox_status(request: Request):
    if not backend.routes.singbox.check_auth(request):
        return decoy_response()
    running = backend.routes.singbox.is_singbox_running()
    return {"running": running, "error": "" if running else (get_last_singbox_error() or "")}

@router.post("/api/singbox/action")
async def singbox_action(request: Request, payload: dict):
    if not backend.routes.singbox.check_auth(request):
        return decoy_response()

    lang = get_lang(request)
    action = payload.get("action")
    if action == "restart":
        success = await asyncio.to_thread(restart_singbox)
    elif action == "stop":
        await asyncio.to_thread(stop_singbox)
        success = True
    elif action == "start":
        success = await asyncio.to_thread(start_singbox)
    else:
        err = t("singbox_invalid_action", lang=lang, category="backend")
        return {"success": False, "error": err, "msg": err}

    if not success:
        err = get_last_singbox_error() or f"Sing-box {action} failed"
        return {"success": False, "error": err, "msg": err}

    return {"success": True}

@router.get("/api/singbox/logs")
async def singbox_logs(request: Request):
    if not backend.routes.singbox.check_auth(request):
        return decoy_response()
    logs = get_singbox_logs()
    return {"success": True, "logs": logs}

@router.get("/api/singbox/logs/stream")
async def singbox_logs_stream(request: Request):
    """SSE endpoint for real-time sing-box log streaming."""
    if not backend.routes.singbox.check_auth(request):
        return decoy_response()

    from backend.infra.log_streamer import get_history, subscribe, unsubscribe

    async def event_generator():
        history = get_history("singbox")
        if history:
            payload = json.dumps(history, ensure_ascii=False)
            yield f"event: history\ndata: {payload}\n\n"
        q = subscribe("singbox")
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
            unsubscribe("singbox", q)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )

@router.websocket("/api/singbox/logs/ws")
async def singbox_logs_ws(websocket: WebSocket):
    """Secure real-time WebSocket stream for sing-box logs with strict authorization."""
    if not check_ws_auth(websocket):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    from backend.infra.log_streamer import stream_core_logs_ws
    await stream_core_logs_ws(websocket, "singbox")

@router.post("/api/singbox/logs/clear")
async def clear_singbox_logs(request: Request):
    if not backend.routes.singbox.check_auth(request):
        return decoy_response()
    try:
        from backend.sentinel_core_bridge import clear_in_memory_core_logs
        from backend.infra.log_streamer import clear_history
        clear_in_memory_core_logs("singbox")
        clear_history("singbox")
        if SINGBOX_LOG_PATH.exists():
            with open(SINGBOX_LOG_PATH, "w", encoding="utf-8") as f:
                f.truncate(0)
        return {"success": True}
    except Exception as e:
        return {"success": False, "msg": str(e)}
