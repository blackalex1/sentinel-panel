"""
log_streamer.py — Pure high-speed in-memory log streaming bus for all VPN cores.

Architecture:
  - Each VPN core (xray, hysteria, singbox) has an in-memory worker thread that
    pops real-time stdout/stderr lines from the sentinel-core Go supervisor pipes.
  - That thread calls push_log_line(core, line) with zero disk I/O and zero delay.
  - Browser SSE / WebSocket connections subscribe(core) to get an asyncio.Queue;
    they receive lines instantly as they are emitted by the core engine.
  - The last HISTORY_SIZE lines are stored in memory in a deque so newly-opened
    browser tabs get recent history immediately before live streaming starts.
"""

import asyncio
import json
import logging
import re
import threading
import time
from collections import deque
from typing import Literal

CoreName = Literal["xray", "hysteria", "singbox"]

HISTORY_SIZE = 200  # lines to keep in memory per core

# Per-core: deque of recent lines + set of subscriber queues
_lock = threading.Lock()

_history: dict[CoreName, deque] = {
    "xray":     deque(maxlen=HISTORY_SIZE),
    "hysteria": deque(maxlen=HISTORY_SIZE),
    "singbox":  deque(maxlen=HISTORY_SIZE),
}

# Each subscriber is an asyncio.Queue living in its own event-loop thread
_subscribers: dict[CoreName, set] = {
    "xray":     set(),
    "hysteria": set(),
    "singbox":  set(),
}


def push_log_line(core: CoreName, line: str) -> None:
    """Called by streamer threads when a new log line arrives from sentinel-core."""
    line = line.rstrip("\n\r")
    if not line:
        return

    with _lock:
        _history[core].append(line)
        dead = set()
        for q in list(_subscribers[core]):
            try:
                q.put_nowait(line)
            except asyncio.QueueFull:
                try:
                    q.get_nowait()
                    q.put_nowait(line)
                except Exception:
                    dead.add(q)
            except Exception:
                dead.add(q)
        _subscribers[core] -= dead


def clear_history(core: CoreName) -> None:
    """Clears buffered in-memory lines in Python log_streamer and drains subscriber queues."""
    with _lock:
        if core in _history:
            _history[core].clear()
        if core in _subscribers:
            for q in list(_subscribers[core]):
                while not q.empty():
                    try:
                        q.get_nowait()
                    except Exception:
                        break


_core_get_logs_fn = None
_core_pop_line_fn = None


def register_core_log_source(get_logs_fn, pop_line_fn) -> None:
    """Registers in-memory core log readers so log_streamer remains decoupled from sentinel_core_bridge."""
    global _core_get_logs_fn, _core_pop_line_fn
    _core_get_logs_fn = get_logs_fn
    _core_pop_line_fn = pop_line_fn


def get_history(core: CoreName) -> list[str]:
    """Returns a snapshot of recent lines from in-memory ring buffer."""
    with _lock:
        hist = list(_history[core])
        if hist:
            return hist

    if _core_get_logs_fn is not None:
        try:
            mem_logs = _core_get_logs_fn(core, HISTORY_SIZE)
            if mem_logs:
                with _lock:
                    for l in mem_logs:
                        _history[core].append(l)
                return mem_logs
        except Exception:
            pass

    return []


_tail_threads_started = False

def _core_log_worker(core: CoreName):
    """High-speed worker that drains in-memory pipes from sentinel-core."""
    import time

    while True:
        try:
            had_activity = False
            if _core_pop_line_fn is not None:
                # Batch drain all available lines in the in-memory queue
                while True:
                    line = _core_pop_line_fn(core, timeout_ms=0)
                    if not line:
                        break
                    had_activity = True
                    push_log_line(core, line)

            if had_activity:
                time.sleep(0.005)
            else:
                time.sleep(0.03)
        except Exception:
            time.sleep(0.2)



def ensure_log_tailers():
    """Ensures background in-memory log streamer threads are active."""
    global _tail_threads_started
    with _lock:
        if _tail_threads_started:
            return
        _tail_threads_started = True

    t1 = threading.Thread(target=_core_log_worker, args=("xray",), daemon=True, name="stream-xray")
    t2 = threading.Thread(target=_core_log_worker, args=("hysteria",), daemon=True, name="stream-hysteria")
    t3 = threading.Thread(target=_core_log_worker, args=("singbox",), daemon=True, name="stream-singbox")
    t1.start()
    t2.start()
    t3.start()


def subscribe(core: CoreName) -> asyncio.Queue:
    """Creates and registers an asyncio.Queue for a new SSE / WebSocket client."""
    ensure_log_tailers()
    q: asyncio.Queue = asyncio.Queue(maxsize=500)
    with _lock:
        _subscribers[core].add(q)
    return q


def unsubscribe(core: CoreName, q: asyncio.Queue) -> None:
    """Removes the queue when the SSE / WebSocket client disconnects."""
    with _lock:
        _subscribers[core].discard(q)


async def stream_core_logs_ws(websocket, core: CoreName) -> None:
    """Stream history and live log lines over an accepted WebSocket with immediate disconnect cleanup."""
    await websocket.accept()
    history = get_history(core)
    if history:
        await websocket.send_json({"event": "history", "data": history})

    q = subscribe(core)
    recv_task = asyncio.create_task(websocket.receive())
    q_task = None
    try:
        while True:
            q_task = asyncio.create_task(q.get())
            done, _ = await asyncio.wait(
                {q_task, recv_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if recv_task in done:
                msg = recv_task.result()
                if msg.get("type") == "websocket.disconnect":
                    break
                recv_task = asyncio.create_task(websocket.receive())
            if q_task in done:
                line = q_task.result()
                q_task = None
                await websocket.send_json({"event": "line", "data": line})
            elif q_task is not None:
                q_task.cancel()
                try:
                    await q_task
                except asyncio.CancelledError:
                    pass
                q_task = None
    except Exception:
        pass
    finally:
        for pending in (q_task, recv_task):
            if pending is not None and not pending.done():
                pending.cancel()
                try:
                    await pending
                except BaseException:
                    pass
        unsubscribe(core, q)
