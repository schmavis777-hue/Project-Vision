"""HTTP-Server: HUD, Chat-API (Server-Sent Events), Gedächtnis, Erinnerungen, Sprache.

Lauscht standardmäßig nur auf 127.0.0.1. Host- und Origin-Prüfung schützen vor
CSRF und DNS-Rebinding; außerhalb von localhost ist ein Zugriffstoken Pflicht.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import secrets
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel

from . import __version__, llm, mcp, phone, scheduler, speech, tools
from .agent import agent
from .config import settings
from .memory import store
from .safety import recent_actions

log = logging.getLogger("vision.server")
WEB = Path(__file__).parent / "web"
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1"}
_subscribers: set[asyncio.Queue[dict[str, Any]]] = set()


async def _broadcast(event: dict[str, Any]) -> None:
    for q in list(_subscribers):
        q.put_nowait(event)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    tools.load_builtin()
    scheduler.add_notifier(_broadcast)
    from . import files as fs
    await asyncio.to_thread(fs.cleanup)
    bg = [asyncio.create_task(scheduler.run_forever())]
    from .remote import role as _role
    if _role() != "client":  # Aufträge laufen dort, wo Vision zu Hause ist (PC oder Server)
        from . import missions
        bg.append(asyncio.create_task(missions.run_forever()))
    names = await mcp.start_all()
    if names:
        log.info("MCP-Server aktiv: %s", ", ".join(names))
    if settings.telegram_token:
        from .telegram import run_bot
        bg.append(asyncio.create_task(run_bot()))
    if phone.enabled():
        start_phone_server()
    from . import telephony
    from .remote import role
    if telephony.configured() and role() != "client":
        bg.append(asyncio.create_task(telephony.run()))
    yield
    for t in bg:
        t.cancel()
    await mcp.stop_all()


app = FastAPI(title="Vision", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None)
_phone_task: asyncio.Task[Any] | None = None


def start_phone_server() -> bool:
    """Zweiter Server fürs Handy (HTTPS, Heimnetz). Teilt sich App, Gedächtnis und Agent mit dem PC."""
    global _phone_task
    if _phone_task and not _phone_task.done():
        return True
    import uvicorn
    phone.ensure_token()
    cfg = uvicorn.Config(app, lifespan="off", log_level="warning", access_log=False,
                         **phone.server_config())  # type: ignore[arg-type]
    _phone_task = asyncio.create_task(uvicorn.Server(cfg).serve())
    log.info("Handy-Zugang: %s", phone.pair_url().split("?")[0])
    return True


_LOOPBACK = {"127.0.0.1", "::1", "localhost", "testclient"}
_PUBLIC = {"/", "/manifest.webmanifest", "/icon.svg", "/sw.js", "/apple-touch-icon.png", "/icon-192.png",
           "/icon-512.png"}


def _is_local(request: Request) -> bool:
    return bool(request.client) and request.client.host in _LOOPBACK  # type: ignore[union-attr]


@app.middleware("http")
async def guard(request: Request, call_next: Any) -> Response:
    local = _is_local(request)
    host = (request.headers.get("host") or "").rsplit(":", 1)[0].lower().strip("[]")
    if local and settings.host in _LOCAL_HOSTS:
        # Schutz vor DNS-Rebinding: lokaler Browser darf nur localhost als Host benutzen
        if host not in {h.strip("[]") for h in _LOCAL_HOSTS}:
            return JSONResponse({"error": "Host nicht erlaubt"}, status_code=403)
    origin = request.headers.get("origin")
    if origin and request.method not in {"GET", "HEAD", "OPTIONS"}:
        o_host = origin.split("://", 1)[-1].rsplit(":", 1)[0].lower().strip("[]")
        if o_host != host:
            return JSONResponse({"error": "Origin nicht erlaubt"}, status_code=403)
    path = request.url.path
    needs_token = (not local) or (settings.host not in _LOCAL_HOSTS and bool(settings.access_token))
    if needs_token and path not in _PUBLIC and not path.startswith("/fonts/"):
        token = request.headers.get("x-vision-token") or request.query_params.get("token") or ""
        if not settings.access_token or not secrets.compare_digest(token, settings.access_token):
            return JSONResponse({"error": "Token fehlt oder falsch – QR-Code am PC neu scannen"}, status_code=401)
    if path in {"/pair", "/api/phone"} and not local:
        return JSONResponse({"error": "Nur am PC selbst erreichbar"}, status_code=403)
    resp: Response = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


# ------------------------------------------------------------------------- Seiten
def _page(name: str) -> HTMLResponse:
    """HTML mit der eingestellten Sprache ausliefern (<html lang="de|en">)."""
    from .i18n import lang
    html = (WEB / name).read_text(encoding="utf-8").replace('<html lang="de">', f'<html lang="{lang()}">', 1)
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/")
async def index() -> HTMLResponse:
    return _page("index.html")


@app.get("/manifest.webmanifest")
async def manifest(token: str = "") -> JSONResponse:
    start = "/"
    if token and settings.access_token and secrets.compare_digest(token, settings.access_token):
        start = f"/?token={token}"  # installierte Handy-App bleibt angemeldet
    return JSONResponse({"name": settings.name, "short_name": settings.name, "start_url": start, "scope": "/",
                         "display": "standalone", "background_color": "#05070d", "theme_color": "#05070d",
                         "orientation": "portrait", "lang": "de",
                         "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
                                   {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png",
                                    "purpose": "any maskable"},
                                   {"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml"}]})


@app.get("/fonts/{name}")
async def fonts(name: str) -> FileResponse:
    path = (WEB / "fonts" / name).resolve()
    if path.parent != (WEB / "fonts").resolve() or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="font/woff2", headers={"Cache-Control": "public, max-age=31536000"})


@app.get("/sw.js")
async def service_worker() -> FileResponse:
    return FileResponse(WEB / "sw.js", media_type="application/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/apple-touch-icon.png")
@app.get("/icon-192.png")
@app.get("/icon-512.png")
async def png_icon(request: Request) -> FileResponse:
    name = request.url.path.lstrip("/")
    return FileResponse(WEB / name, media_type="image/png")


@app.get("/pair")
async def pair_page() -> HTMLResponse:
    return _page("pair.html")


@app.get("/api/phone")
async def phone_status() -> dict[str, Any]:
    from . import remote
    on = phone.enabled()
    url = phone.pair_url() if on else ""
    pc_code = ""
    if on and remote.role() == "server":
        try:
            pc_code = remote.make_code()
        except RuntimeError:
            pass
    app_code = ""
    if on:
        try:
            app_code = remote.make_code()   # Android-App: Adresse + Zugang + Zertifikat-Fingerabdruck
        except RuntimeError:
            pass
    return {"enabled": on, "url": url, "qr": phone.qr_svg(url) if on else None,
            "app_qr": phone.qr_svg(app_code) if app_code else None,
            "https": bool(phone.ensure_cert()) if on else None, "ip": phone.lan_ip(), "port": phone.PHONE_PORT,
            "pc_code": pc_code, "pc": remote.hub.info if remote.hub.connected() else None}


# Android-App: freie KI-Schlüssel übernehmen, damit sie auch ohne PC weiterdenkt.
# Nur mit Zugangstoken (wie jede Anfrage von aussen). Mail-, Telegram- und Telefon-Geheimnisse nie.
_APP_KEYS = {"groq": "GROQ_API_KEY", "gemini": "GEMINI_API_KEY", "nvidia": "NVIDIA_API_KEY",
             "openrouter": "OPENROUTER_API_KEY", "mistral": "MISTRAL_API_KEY", "zai": "ZAI_API_KEY",
             "sambanova": "SAMBANOVA_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}


@app.get("/api/phone/keys")
async def phone_keys() -> dict[str, Any]:
    if os.environ.get("VISION_PHONE_SHARE_KEYS", "1") == "0":
        return {"keys": {}}
    keys = {k: os.environ.get(env, "").strip() for k, env in _APP_KEYS.items()}
    return {"keys": {k: v for k, v in keys.items() if v}}


@app.post("/api/phone")
async def phone_toggle(body: dict[str, Any]) -> dict[str, Any]:
    if body.get("rotate"):  # neuen QR-Code: alte Handys verlieren den Zugang
        settings.access_token = ""
        phone.ensure_token()
        return await phone_status()
    on = bool(body.get("enabled"))
    phone.set_enabled(on)
    if on:
        start_phone_server()
    elif _phone_task and not _phone_task.done():
        _phone_task.cancel()
    return await phone_status()


@app.get("/icon.svg")
async def icon() -> FileResponse:
    return FileResponse(WEB / "icon.svg", media_type="image/svg+xml")


# ------------------------------------------------------------------------- Chat
class ChatIn(BaseModel):
    message: str = ""
    conversation_id: str | None = None
    images: list[str] = []
    files: list[str] = []
    channel: str = "chat"


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.post("/api/chat")
async def chat(body: ChatIn) -> StreamingResponse:
    if not body.message.strip() and not body.images and not body.files:
        raise HTTPException(400, "Leere Nachricht")
    if len(body.images) > 4:
        raise HTTPException(400, "Maximal 4 Bilder")

    async def gen() -> AsyncIterator[str]:
        await _broadcast({"type": "state", "state": "thinking"})
        try:
            async for ev in agent.run(body.conversation_id, body.message, images=body.images or None,
                                      files=body.files or None, channel=body.channel):
                if ev["type"] == "tool_start":
                    await _broadcast({"type": "state", "state": "tool", "label": ev["label"]})
                elif ev["type"] == "tool_end":
                    await _broadcast({"type": "state", "state": "thinking"})
                yield _sse(ev)
        except Exception as exc:  # noqa: BLE001
            log.exception("Chat-Fehler")
            yield _sse({"type": "error", "text": f"Interner Fehler: {exc}"})
        finally:
            await _broadcast({"type": "state", "state": "idle"})

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/upload")
async def upload(file: UploadFile) -> dict[str, Any]:
    """Datei hochladen (PDF, Word, Excel, Text, Code …). Antwort: id für /api/chat → files."""
    from . import files as fs
    data = await file.read()
    try:
        meta = await asyncio.to_thread(fs.save, file.filename or "datei", data)
    except ValueError as exc:
        raise HTTPException(413, str(exc)) from exc
    meta.pop("path", None)
    return meta


@app.websocket("/api/agent")
async def agent_socket(ws: WebSocket) -> None:
    """Der PC-Agent verbindet sich hier (Server-Modus)."""
    from .remote import hub
    token = ws.headers.get("x-vision-token") or ws.query_params.get("token") or ""
    if not settings.access_token or not secrets.compare_digest(token, settings.access_token):
        await ws.close(code=4401)
        return
    await ws.accept()
    try:
        hello = json.loads(await ws.receive_text())
        await hub.attach(ws, hello)
        while True:
            msg = json.loads(await ws.receive_text())
            if msg.get("type") == "result":
                hub.resolve(msg)
    except (WebSocketDisconnect, RuntimeError, json.JSONDecodeError):
        pass
    finally:
        if hub.ws is ws:
            await hub.detach()


@app.get("/api/events")
async def events() -> StreamingResponse:
    q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
    _subscribers.add(q)

    async def gen() -> AsyncIterator[str]:
        try:
            yield _sse({"type": "hello"})
            while True:
                try:
                    ev = await asyncio.wait_for(q.get(), 25)
                    yield _sse(ev)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            _subscribers.discard(q)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


# ------------------------------------------------------------------------- Gespräche
@app.get("/api/conversations")
async def conversations() -> list[dict[str, Any]]:
    return store().conversations()


@app.get("/api/conversations/{cid}")
async def conversation(cid: str) -> dict[str, Any]:
    conv = store().conversation(cid)
    if not conv:
        raise HTTPException(404)
    msgs = []
    for _, m in store().messages(cid):
        if m.get("role") in {"user", "assistant"} and m.get("content"):
            c = m["content"]
            if isinstance(c, list):
                c = " ".join(p.get("text", "") for p in c if p.get("type") == "text") + " 🖼️"
            if m["role"] == "user" and "<datei" in c:
                names = re.findall(r'<datei name="([^"]+)">', c)
                c = re.sub(r"\n*\[Angehängte Datei:.*?</datei>", "", c, flags=re.S).strip()
                c += "".join(f"\n\n📎 {n}" for n in names)
            msgs.append({"role": m["role"], "content": c})
    return {**conv, "messages": msgs}


@app.delete("/api/conversations/{cid}")
async def delete_conversation(cid: str) -> dict[str, bool]:
    store().delete_conversation(cid)
    return {"ok": True}


# ------------------------------------------------------------------------- Gedächtnis & Erinnerungen
class MemoryIn(BaseModel):
    text: str


@app.get("/api/memory")
async def memory_list() -> list[dict[str, Any]]:
    return store().all_memories()


@app.post("/api/memory")
async def memory_add(body: MemoryIn) -> dict[str, Any]:
    return store().remember(body.text, kind="manual")


@app.delete("/api/memory/{mid}")
async def memory_delete(mid: int) -> dict[str, int]:
    return {"deleted": store().forget(mid)}


@app.get("/api/reminders")
async def reminders() -> list[dict[str, Any]]:
    return store().reminders()


@app.delete("/api/reminders/{rid}")
async def reminder_delete(rid: int) -> dict[str, bool]:
    return {"ok": store().cancel_reminder(rid)}


# ------------------------------------------------------------------------- Status
@app.get("/api/status")
async def status() -> dict[str, Any]:
    return {
        "name": settings.name, "version": __version__, "lang": __import__("vision.i18n", fromlist=["lang"]).lang(),
        "language": settings.language, **llm.status(),
        "role": __import__("vision.remote", fromlist=["role"]).role(),
        "pc": __import__("vision.remote", fromlist=["hub"]).hub.info if __import__("vision.remote", fromlist=["hub"]).hub.connected() else None,
        "tools": [{"name": t.name, "risky": t.risky} for t in tools.active_tools()],
        "speech": speech.capabilities(),
        "calls": __import__("vision.telephony", fromlist=["status_info"]).status_info(),
    }


# ------------------------------------------------------------------------- Aufträge & Team
@app.get("/api/missions")
async def missions_overview() -> dict[str, Any]:
    from . import missions, team
    s = store()
    items = [{**m, "when": missions.describe_schedule(m["schedule"])} for m in s.missions()]
    log_ = s.worklog(limit=40)
    waiting = [e for e in log_ if e["level"] == "approval"]
    return {"missions": items, "log": log_, "waiting": waiting,
            "team": [{"name": x.name, "description": x.description, "custom": x.custom} for x in team.team().values()],
            "quiet": missions.quiet_now()}


@app.post("/api/missions/{mid}")
async def mission_action(mid: int, body: dict[str, Any]) -> dict[str, str]:
    from .missions import change_mission
    return {"result": change_mission(mid, str(body.get("action", "")))}


@app.post("/api/approvals/{eid}")
async def approval_answer(eid: int, body: dict[str, Any]) -> dict[str, str]:
    from .missions import answer_approval
    return {"result": await answer_approval(eid, bool(body.get("yes")))}


def t_(key: str) -> str:
    from .i18n import t
    return t(key)


@app.post("/api/call")
async def call_me_now(body: dict[str, Any]) -> dict[str, str]:
    """„Ruf mich an“-Knopf: Vision ruft dein Handy an (Twilio)."""
    from . import telephony
    return {"result": await telephony.call_owner(str(body.get("message") or t_("call_greet")))}


_weather_cache: dict[str, Any] = {"t": 0.0, "data": None}
_boot = __import__("time").time()


@app.get("/api/telemetry")
async def telemetry() -> dict[str, Any]:
    """Live-Werte für die HUD-Anzeigen (CPU, RAM, Akku, Wetter, Laufzeit)."""
    import os
    import time as _t
    out: dict[str, Any] = {"uptime": int(_t.time() - _boot), "memories": len(store().all_memories()),
                           "reminders": len(store().reminders()), "city": settings.home_city}
    try:
        import psutil
        out["cpu"] = psutil.cpu_percent(interval=None)
        out["ram"] = psutil.virtual_memory().percent
        bat = psutil.sensors_battery()
        if bat:
            out["battery"] = round(bat.percent)
            out["charging"] = bool(bat.power_plugged)
    except ImportError:
        try:
            out["cpu"] = round(os.getloadavg()[0] * 100 / (os.cpu_count() or 1), 1)
        except (AttributeError, OSError):
            pass
    if settings.home_city and _t.time() - _weather_cache["t"] > 900:
        _weather_cache["t"] = _t.time()
        try:
            from .tools.web import get_weather
            w = await get_weather(settings.home_city, 1)
            if isinstance(w, dict):
                _weather_cache["data"] = {"temp": w["jetzt"]["temp"], "text": w["jetzt"]["wetter"]}
        except Exception:  # noqa: BLE001
            pass
    out["weather"] = _weather_cache["data"]
    return out


@app.get("/api/actions")
async def actions(limit: int = 50) -> list[dict[str, Any]]:
    return recent_actions(limit)


# ------------------------------------------------------------------------- Sprache
class SettingsIn(BaseModel):
    language: str | None = None          # de | en | auto
    provider_order: str | None = None    # z. B. "nvidia,groq,gemini"
    prefer_local: bool | None = None
    ollama_model: str | None = None


@app.get("/api/settings")
async def get_settings() -> dict[str, Any]:
    import os
    from .i18n import lang
    return {"language": settings.language, "ui": lang(),
            "provider_order": os.environ.get("VISION_PROVIDER_ORDER", ""),
            "prefer_local": os.environ.get("VISION_PREFER_LOCAL", "") in {"1", "true", "yes", "ja"},
            "ollama_model": settings.ollama_model,
            "available": [p.name for p in llm.providers() if not p.local]}


@app.post("/api/settings")
async def set_settings(body: SettingsIn) -> dict[str, Any]:
    from .config import set_env
    if body.language is not None:
        val = body.language.lower().strip()
        if val not in {"de", "en", "auto"}:
            raise HTTPException(400, "language: de, en oder auto")
        set_env("VISION_LANGUAGE", val)
        settings.language = val
    if body.provider_order is not None:
        order = ",".join(x.strip().lower() for x in body.provider_order.split(",") if x.strip())
        set_env("VISION_PROVIDER_ORDER", order)
    if body.prefer_local is not None:
        set_env("VISION_PREFER_LOCAL", "1" if body.prefer_local else "")
    if body.ollama_model is not None and body.ollama_model.strip():
        set_env("VISION_OLLAMA_MODEL", body.ollama_model.strip())
        settings.ollama_model = body.ollama_model.strip()
    await _broadcast({"type": "settings"})
    return await get_settings()


class LiveIn(BaseModel):
    on: bool
    goal: str = ""
    interval: int = 8


@app.get("/api/live")
async def live_status() -> dict[str, Any]:
    from .live import watcher
    return watcher.status()


@app.post("/api/live")
async def live_toggle(body: LiveIn) -> dict[str, Any]:
    from .live import watcher
    if not body.on:
        return await watcher.stop("vom Nutzer")
    try:
        return await watcher.start(body.goal, body.interval)
    except RuntimeError as exc:
        raise HTTPException(400, str(exc)) from exc


class StateIn(BaseModel):
    state: str
    label: str = ""


@app.post("/api/state")
async def set_state(body: StateIn) -> dict[str, bool]:
    """Sprachmodus/Widget melden ihren Zustand (hören, sprechen …) an alle Oberflächen."""
    await _broadcast({"type": "state", "state": body.state, "label": body.label})
    return {"ok": True}


class SpeakIn(BaseModel):
    text: str
    voice: str | None = None


@app.post("/api/tts")
async def tts(body: SpeakIn) -> Response:
    audio = await speech.synthesize(body.text, body.voice)
    if audio is None:
        return Response(status_code=204)  # Browser-Stimme verwenden
    return Response(audio, media_type="audio/mpeg")


@app.post("/api/transcribe")
async def transcribe(file: UploadFile) -> dict[str, str]:
    data = await file.read()
    if len(data) > 25 * 2**20:
        raise HTTPException(413, "Audio zu groß")
    text = await speech.transcribe(data)
    if text is None:
        raise HTTPException(501, "Lokale Spracherkennung nicht installiert (pip install 'vision-assistant[voice]')")
    return {"text": text}
