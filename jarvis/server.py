"""Lokaler Server: liefert die Oberfläche und verbindet sie per WebSocket mit dem Agenten."""
import asyncio
import json
import uuid

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .agent import Agent
from .tools.browser import browser

app = FastAPI(title="Jarvis")
app.mount("/static", StaticFiles(directory=str(config.WEB_DIR)), name="static")


@app.get("/")
async def index():
    return FileResponse(config.WEB_DIR / "index.html")


@app.on_event("shutdown")
async def _shutdown():
    await browser.close()


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    # nur lokale Verbindungen
    if ws.client and ws.client.host not in ("127.0.0.1", "::1", "localhost"):
        await ws.close()
        return
    await ws.accept()

    pending: dict[str, asyncio.Future] = {}
    send_lock = asyncio.Lock()

    async def emit(msg: dict):
        async with send_lock:
            try:
                await ws.send_text(json.dumps(msg, ensure_ascii=False))
            except Exception:
                pass

    async def confirm(title: str, detail: str) -> bool:
        cid = uuid.uuid4().hex
        fut = asyncio.get_running_loop().create_future()
        pending[cid] = fut
        await emit({"type": "confirm", "id": cid, "title": title, "detail": detail})
        try:
            return await asyncio.wait_for(fut, timeout=300)
        except asyncio.TimeoutError:
            return False
        finally:
            pending.pop(cid, None)

    agent = Agent(emit, confirm)
    task: asyncio.Task | None = None

    await emit({"type": "hello", "user": config.USER_NAME, "model": config.MODEL,
                "version": config.VERSION, "has_key": bool(config.API_KEY)})

    try:
        while True:
            msg = json.loads(await ws.receive_text())
            kind = msg.get("type")
            if kind == "user":
                text = (msg.get("text") or "").strip()
                if not text:
                    continue
                if not config.API_KEY:
                    await emit({"type": "error", "text": "Kein ANTHROPIC_API_KEY in der .env-Datei."})
                    continue
                if task and not task.done():
                    await emit({"type": "error", "text": "Ich arbeite noch – sag „Stopp“ oder warte kurz."})
                    continue
                task = asyncio.create_task(agent.handle(text))
            elif kind == "confirm_reply":
                fut = pending.get(msg.get("id"))
                if fut and not fut.done():
                    fut.set_result(bool(msg.get("ok")))
            elif kind == "stop":
                if task and not task.done():
                    task.cancel()
                for fut in pending.values():
                    if not fut.done():
                        fut.set_result(False)
            elif kind == "reset":
                if task and not task.done():
                    task.cancel()
                agent.reset()
                await emit({"type": "status", "state": "idle"})
    except WebSocketDisconnect:
        if task and not task.done():
            task.cancel()
