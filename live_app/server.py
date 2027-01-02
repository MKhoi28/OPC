"""FastAPI app: /health, WS /ws/call, /calls (SPEC-live-app), /check/image and /check/link
(SPEC-msg-check).

Thin on purpose: windows.py cuts audio, session.py decides what each window turns into, msg_check
looks at images and links.
"""

from __future__ import annotations

import asyncio
import json
import secrets
import threading
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware

from live_app.session import Registry, Session, brief, new_session, process, summary
from live_app.windows import Windower
from scam_model.detector import Detector

MAX_CALLS = 3  # floor(2 s / T4 p95 0.63 s), T20 bench 2026-11-14
MAX_CALL_S = 15 * 60
MAX_FRAME_BYTES = 1 << 20  # ~11 s at 48 kHz; bigger frames would be windowed in one go
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_LINK_BYTES = 4096  # more than a QR code can hold
MAX_VISITS = 4  # links opened at once: slow pages must not take the threads that calls need


def create_app(
    detector: Detector,
    *,
    token: str,
    origins: list[str],
    model: str = "stub",
    device: str = "cpu",
    window_s: float = 2.0,
    max_calls: int = MAX_CALLS,
    max_call_s: float = MAX_CALL_S,
) -> FastAPI:
    app = FastAPI(title="Live scam-call detector")
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"])
    registry = Registry()
    analyze_lock = threading.Lock()  # Detector isn't thread-safe: one analyze() at a time
    visits = asyncio.Semaphore(MAX_VISITS)
    active = 0

    def token_ok(t: str) -> bool:
        return secrets.compare_digest(t.encode(), token.encode())

    def run_window(session, audio) -> list[dict]:
        with analyze_lock:
            return process(session, detector, audio)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "model": model, "device": device, "window_s": window_s}

    @app.get("/calls")
    def list_calls(
        token: str = "", caller: str | None = None, callee: str | None = None
    ) -> list[dict]:
        """Recent calls, newest first (in memory, last 50); `caller` and `callee` filter by number
        (callee: the subscriber's phone sees only its own calls)."""
        if not token_ok(token):
            raise HTTPException(401, "bad token")
        return [
            brief(s)
            for s in registry.recent()
            if (caller is None or s.caller == caller) and (callee is None or s.callee == callee)
        ]

    def find_call(call_id: str, token: str) -> Session:
        if not token_ok(token):
            raise HTTPException(401, "bad token")
        if (s := registry.get(call_id)) is None:
            raise HTTPException(404, "unknown call")
        return s

    @app.get("/calls/{call_id}")
    def get_call(call_id: str, token: str = "") -> dict:
        return summary(find_call(call_id, token))

    @app.post("/calls/{call_id}/report")
    def report_call(call_id: str, token: str = "") -> dict:
        """The subscriber reports this call to the operator; the console's queue shows it."""
        s = find_call(call_id, token)
        s.reported = True
        return brief(s)

    @app.post("/calls/{call_id}/decision")
    def decide_call(call_id: str, value: Literal["escalated", "reviewed"], token: str = "") -> dict:
        """What the fraud team decided. Only recorded: nothing is blocked or hung up."""
        s = find_call(call_id, token)
        s.decision = value
        return brief(s)

    @app.post("/check/image")
    async def check_reported_image(request: Request, token: str = "") -> dict:
        """The body is the PNG or JPEG file itself, at most 5 MiB (SPEC-msg-check)."""
        if not token_ok(token):
            raise HTTPException(401, "bad token")
        body = await read_body(request, MAX_IMAGE_BYTES, "image over 5 MiB")
        try:
            from msg_check.check import ImageError, check_image  # optional extra: [msg]
        except ImportError as e:
            raise HTTPException(503, "image check not installed: pip install -e .[msg]") from e
        try:
            return await asyncio.to_thread(check_image, body)
        except ImageError as e:
            raise HTTPException(e.status, str(e)) from e

    @app.post("/check/link")
    async def open_reported_link(request: Request, token: str = "") -> dict:
        """The body is the address as plain text. Opens the page here, not on the phone."""
        if not token_ok(token):
            raise HTTPException(401, "bad token")
        body = await read_body(request, MAX_LINK_BYTES, "address too long")
        try:
            from msg_check.visit import visit  # optional extra: [msg]
        except ImportError as e:
            raise HTTPException(503, "link check not installed: pip install -e .[msg]") from e
        async with visits:
            return await asyncio.to_thread(visit, body.decode("utf-8", "replace"))

    @app.websocket("/ws/call")
    async def ws_call(ws: WebSocket, token: str = "") -> None:
        nonlocal active
        await ws.accept()
        origin = ws.headers.get("origin")  # browsers send it; CLI clients don't
        if not token_ok(token):
            return await reject(ws, "bad token")
        if origin and origin not in origins:
            return await reject(ws, "origin not allowed")
        if active >= max_calls:
            return await reject(ws, f"server busy: {max_calls} calls already running")
        active += 1
        try:
            await run_call(ws)
        finally:
            active -= 1

    async def run_call(ws: WebSocket) -> None:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max_call_s
        send_lock = asyncio.Lock()  # the receive loop and the worker both send
        queue: asyncio.Queue = asyncio.Queue()
        session = windower = worker = None
        rate, received_s = 0, 0.0

        async def send(msg: dict) -> None:
            async with send_lock:
                await ws.send_json(msg)

        async def error(message: str) -> None:
            await send({"type": "error", "message": message})

        async def work() -> None:
            # one worker per call keeps windows in order; none are dropped
            while (audio := await queue.get()) is not None:
                for msg in await asyncio.to_thread(run_window, session, audio):
                    await send(msg)

        try:
            while True:
                try:
                    msg = await asyncio.wait_for(ws.receive(), deadline - loop.time())
                except TimeoutError:
                    await error(f"call limit reached ({max_call_s / 60:g} min)")
                    break
                if msg["type"] == "websocket.disconnect":
                    return
                if msg.get("bytes") is not None:
                    frame = msg["bytes"]
                    if session is None:
                        await error("send start first")
                    elif len(frame) > MAX_FRAME_BYTES:
                        await error(f"frame too large: max {MAX_FRAME_BYTES} bytes")
                    else:
                        for audio in windower.push(frame):
                            queue.put_nowait(audio)
                            if queue.qsize() > 1:
                                await send({"type": "lag", "behind_s": queue.qsize() * window_s})
                        received_s += len(frame) / 2 / rate
                        if received_s > max_call_s:
                            await error(f"call limit reached ({max_call_s / 60:g} min)")
                            break
                    continue
                try:
                    data = json.loads(msg.get("text") or "")
                    kind = data["type"]
                except (json.JSONDecodeError, TypeError, KeyError):
                    await error("malformed message")
                    continue
                if kind == "start":
                    if session is not None:
                        await error("call already started")
                        continue
                    try:
                        windower = Windower(data.get("sample_rate"), window_s)
                        session = new_session(detector, data.get("caller"), data.get("callee"))
                    except ValueError as e:
                        await error(str(e))
                        continue
                    rate = data["sample_rate"]
                    registry.add(session)
                    worker = asyncio.create_task(work())
                    await send({"type": "started", "call_id": session.call_id})
                elif kind == "stop":
                    break
                else:
                    await error(f"unknown message type: {kind}")

            if session is not None:  # stop or call limit: finish the call
                if (tail := windower.flush()) is not None:
                    queue.put_nowait(tail)
                queue.put_nowait(None)
                await worker
                session.active = False
                await send(summary(session))
            await ws.close()
        finally:
            if session is not None:
                session.active = False
            if worker is not None and not worker.done():
                worker.cancel()  # client left mid-call; the window in progress still finishes

    return app


async def read_body(request: Request, limit: int, too_long: str) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise HTTPException(413, too_long)
    return bytes(body)


async def reject(ws: WebSocket, message: str) -> None:
    await ws.send_json({"type": "error", "message": message})
    await ws.close(code=1008)  # policy violation
