"""Lokaler Server: liefert die Oberfläche und verbindet sie per WebSocket mit dem Agenten."""
from __future__ import annotations
import asyncio
import json
import os
import uuid

import base64
import re as _re

from fastapi import FastAPI, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

IMG_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp"}

from . import config
from .agent import Agent
from .ollama_agent import OllamaAgent, ollama_models, warm_up
from .tools.browser import browser

app = FastAPI(title="Jarvis")
app.mount("/static", StaticFiles(directory=str(config.WEB_DIR)), name="static")

_connections = 0


@app.get("/")
async def index():
    return FileResponse(config.WEB_DIR / "index.html")


def _save_upload(filename: str, data: bytes) -> dict:
    from pathlib import Path
    updir = config.WORKSPACE / "uploads"
    updir.mkdir(parents=True, exist_ok=True)
    safe = _re.sub(r"[^\w.\- ]", "_", (filename or "datei"))[:120] or "datei"
    dest = updir / safe
    i = 1
    while dest.exists():
        dest = updir / f"{Path(safe).stem}-{i}{Path(safe).suffix}"
        i += 1
    dest.write_bytes(data)
    return {"path": str(dest), "name": dest.name, "is_image": dest.suffix.lower() in IMG_EXT, "size": len(data)}


try:
    # Datei-Upload braucht python-multipart. Fehlt es, bleibt der Rest der App trotzdem lauffähig.
    import multipart  # noqa: F401

    @app.post("/upload")
    async def upload(file: UploadFile):
        return JSONResponse(_save_upload(file.filename or "datei", await file.read()))
except Exception:
    import base64 as _b64

    @app.post("/upload_b64")
    async def upload_b64(payload: dict):
        data = _b64.b64decode((payload.get("data_b64") or "").split(",")[-1])
        return JSONResponse(_save_upload(payload.get("name", "datei"), data))


@app.on_event("shutdown")
async def _shutdown():
    await browser.close()


async def _exit_if_closed():
    """App-Fenster zu und kein neues innerhalb von 20 s → Jarvis beenden."""
    await asyncio.sleep(20)
    if _connections == 0 and config.EXIT_ON_CLOSE:
        print("  Fenster geschlossen – Jarvis beendet sich.")
        try:
            await browser.close()
        finally:
            os._exit(0)


async def choose_provider() -> tuple[str, str, list[str]]:
    """(provider, ollama_model, installierte_modelle)"""
    saved = config.load_settings()
    models = await ollama_models()
    provider = saved.get("provider") or config.PROVIDER
    if provider not in ("ollama", "claude"):
        provider = "ollama" if models else "claude"
    # Hat der Nutzer im Zahnrad selbst gewählt, gilt das. Sonst bestes werkzeugfähiges Modell nehmen.
    if saved.get("ollama_model"):
        model = saved["ollama_model"]
        if models and model not in models:
            base = model.split(":")[0]
            model = next((m for m in models if m.split(":")[0] == base), models[0])
    else:
        model = _best_model(models) or config.OLLAMA_MODEL
    return provider, model, models


# Werkzeugfähige Modelle, von gut nach einfach – Gemma kann Werkzeuge nur über den Text-Umweg
_PREFERRED = ["qwen3", "qwen2.5", "llama3.1", "llama3.2", "mistral", "gpt-oss", "command-r"]


def _best_model(models: list[str]) -> str | None:
    if not models:
        return None
    for pref in _PREFERRED:
        for m in models:
            if m.split(":")[0].lower().startswith(pref):
                return m
    return models[0]


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    global _connections
    if ws.client and ws.client.host not in ("127.0.0.1", "::1", "localhost"):
        await ws.close()
        return
    await ws.accept()
    _connections += 1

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

    provider, ollama_model, models = await choose_provider()

    def make_agent():
        if provider == "ollama":
            return OllamaAgent(emit, confirm, ollama_model)
        return Agent(emit, confirm)

    agent = make_agent()
    task: asyncio.Task | None = None
    queue: list[dict] = []  # Nachrichten (+Anhänge), die während der Arbeit geschrieben wurden

    def qtexts():
        return [q["text"] for q in queue]

    def run_next():
        nonlocal task
        if queue:
            nxt = queue.pop(0)
            asyncio.create_task(emit({"type": "dequeued", "text": nxt["text"], "items": qtexts()}))
            task = asyncio.create_task(handle_then_next(nxt))

    async def handle_then_next(item: dict):
        try:
            await agent.handle(item["text"], item.get("attachments"))
        finally:
            run_next()

    if provider == "ollama" and models:
        asyncio.create_task(warm_up(ollama_model))

    async def hello():
        await emit({
            "type": "hello", "user": config.USER_NAME, "version": config.VERSION,
            "provider": provider, "model": ollama_model if provider == "ollama" else config.MODEL,
            "claude_model": config.MODEL, "ollama_models": models,
            "has_key": config.HAS_CLAUDE_KEY, "ollama_running": bool(models),
            "confirm": config.confirm_dangerous(),
        })

    await hello()

    async def stats_loop():
        from . import stats
        try:
            stats.sample()  # erster Aufruf primt cpu_percent/net
            while True:
                await asyncio.sleep(1.5)
                try:
                    await emit({"type": "stats", "data": stats.sample()})
                except Exception:
                    break
        except Exception:
            pass
    stats_task = asyncio.create_task(stats_loop())

    try:
        while True:
            msg = json.loads(await ws.receive_text())
            kind = msg.get("type")
            if kind == "user":
                text = (msg.get("text") or "").strip()
                if not text:
                    continue
                if provider == "claude" and not config.HAS_CLAUDE_KEY:
                    await emit({"type": "error", "text": "Kein Claude API-Key in .env – oder stell im Zahnrad auf die lokale KI (Ollama) um."})
                    continue
                item = {"text": text, "attachments": msg.get("attachments") or []}
                if task and not task.done():
                    queue.append(item)  # läuft noch → anstellen, Jarvis beantwortet es danach
                    await emit({"type": "queued", "text": text, "items": qtexts()})
                    continue
                task = asyncio.create_task(handle_then_next(item))
            elif kind == "confirm_reply":
                fut = pending.get(msg.get("id"))
                if fut and not fut.done():
                    fut.set_result(bool(msg.get("ok")))
            elif kind == "stop":
                queue.clear()
                await emit({"type": "queue", "items": []})
                if task and not task.done():
                    task.cancel()
                for fut in pending.values():
                    if not fut.done():
                        fut.set_result(False)
                await emit({"type": "status", "state": "idle"})
            elif kind == "unqueue":
                i = msg.get("index")
                if isinstance(i, int) and 0 <= i < len(queue):
                    queue.pop(i)
                await emit({"type": "queue", "items": qtexts()})
            elif kind == "reset":
                queue.clear()
                if task and not task.done():
                    task.cancel()
                agent.reset()
                await emit({"type": "queue", "items": []})
                await emit({"type": "status", "state": "idle"})
            elif kind == "set_confirm":
                config.save_settings(confirm=bool(msg.get("confirm", True)))
            elif kind == "set_provider":
                queue.clear()
                if task and not task.done():
                    task.cancel()
                new_p = msg.get("provider", provider)
                new_m = msg.get("ollama_model") or ollama_model
                config.save_settings(provider=new_p, ollama_model=new_m)
                provider, ollama_model, models = await choose_provider()
                agent = make_agent()
                if provider == "ollama" and models:
                    asyncio.create_task(warm_up(ollama_model))
                await hello()
                await emit({"type": "status", "state": "idle"})
    except WebSocketDisconnect:
        pass
    finally:
        _connections -= 1
        stats_task.cancel()
        if task and not task.done():
            task.cancel()
        if _connections == 0:
            asyncio.create_task(_exit_if_closed())
