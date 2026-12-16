"""Server-Modus: Vision läuft rund um die Uhr auf einem Server (z. B. alter Laptop mit Debian),
dein PC verbindet sich als „PC-Agent“, sobald er an ist.

    Laptop:  vision server            → zeigt QR-Code (Handy) und PC-Code
    PC:      vision connect <CODE>    → einmalig koppeln, danach automatisch

Ablauf:
* Der PC baut eine verschlüsselte WebSocket-Verbindung zum Server auf (nur ausgehend,
  keine Portfreigabe am PC nötig) und meldet seine Werkzeuge an: Apps öffnen, Medien,
  Zwischenablage, Bildschirm, Dateien, Word, Termine, Live-Modus …
* Der Server ruft diese Werkzeuge über die Verbindung auf. Bestätigungen („Soll ich die
  Mail senden?“) passieren wie immer auf dem Server, bevor etwas am PC ausgeführt wird.
* Ist der PC aus, sind diese Werkzeuge einfach weg – alles andere läuft weiter.

Sicherheit: Der Server nutzt ein selbst erstelltes Zertifikat. Der Kopplungscode enthält
dessen Fingerabdruck (SHA-256); der PC prüft ihn bei jeder Verbindung (Certificate Pinning)
und schickt den geheimen Token nur an genau diesen Server.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import socket
import ssl
import uuid
from pathlib import Path
from typing import Any, AsyncIterator

from .config import settings

log = logging.getLogger("vision.remote")

# Werkzeuge, die auf dem PC laufen müssen (und im Server-Modus nicht lokal auf dem Server)
PC_TOOLS = {
    "open_app", "media_control", "read_clipboard", "write_clipboard", "look_at_screen", "system_info",
    "lock_screen", "power", "list_files", "search_files", "read_file", "write_file", "run_python", "run_shell",
    "create_word_document", "add_calendar_event",
}


def role() -> str:
    return os.environ.get("VISION_ROLE", "").strip().lower() or ("client" if server_url() else "local")


def server_url() -> str:
    return os.environ.get("VISION_SERVER_URL", "").strip().rstrip("/")


def server_token() -> str:
    return os.environ.get("VISION_SERVER_TOKEN", "").strip()


def cert_file() -> Path:
    return settings.data_dir / "server-cert.pem"


# =============================================================================== Kopplungscode
def make_code() -> str:
    """Kopplungscode für den PC (auf dem Server erzeugt)."""
    from . import phone
    paths = phone.ensure_cert()
    if not paths:
        raise RuntimeError("Für den Server-Modus wird 'cryptography' benötigt (pip install cryptography).")
    pem = Path(paths[0]).read_text()
    der = ssl.PEM_cert_to_DER_cert(pem)
    data = {"u": f"https://{phone.lan_ip()}:{phone.PHONE_PORT}", "h": socket.gethostname(),
            "p": phone.PHONE_PORT, "t": phone.ensure_token(), "f": hashlib.sha256(der).hexdigest()}
    return "VISION-" + base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode().rstrip("=")


def parse_code(code: str) -> dict[str, Any]:
    raw = code.strip().removeprefix("VISION-")
    raw += "=" * (-len(raw) % 4)
    data = json.loads(base64.urlsafe_b64decode(raw))
    if not {"u", "t", "f"} <= data.keys():
        raise ValueError("Ungültiger Code")
    return data


def fetch_and_pin(url: str, fingerprint: str) -> str:
    """Zertifikat vom Server holen, Fingerabdruck prüfen, lokal speichern."""
    host, _, port = url.split("://", 1)[-1].partition(":")
    pem = ssl.get_server_certificate((host, int(port or 443)), timeout=8)
    der = ssl.PEM_cert_to_DER_cert(pem)
    if hashlib.sha256(der).hexdigest() != fingerprint:
        raise RuntimeError("Fingerabdruck des Server-Zertifikats stimmt nicht – Verbindung abgebrochen.")
    cert_file().write_text(pem)
    return pem


def ssl_context() -> ssl.SSLContext:
    """Vertraut genau dem gekoppelten Server-Zertifikat (Pinning). Den Host prüfen wir nicht,
    damit eine neue IP-Adresse des Servers die Verbindung nicht bricht – das Zertifikat bleibt gleich."""
    ctx = ssl.create_default_context(cafile=str(cert_file()))
    ctx.check_hostname = False
    return ctx


def connect(code: str) -> dict[str, Any]:
    """Auf dem PC: Code prüfen, Zertifikat pinnen, Einstellungen speichern."""
    from .config import set_env
    data = parse_code(code)
    urls = [data["u"]]
    if data.get("h"):
        urls.append(f"https://{data['h']}:{data.get('p', 8766)}")
        urls.append(f"https://{data['h']}.local:{data.get('p', 8766)}")
    last: Exception | None = None
    pin_error: Exception | None = None
    for url in urls:
        try:
            fetch_and_pin(url, data["f"])
            set_env("VISION_SERVER_URL", url)
            set_env("VISION_SERVER_TOKEN", data["t"])
            set_env("VISION_SERVER_FP", data["f"])
            set_env("VISION_SERVER_HOST", data.get("h", ""))
            return {"url": url}
        except Exception as exc:  # noqa: BLE001
            last = exc
            if "Fingerabdruck" in str(exc):
                pin_error = exc
    if pin_error:
        raise RuntimeError(str(pin_error))  # Sicherheit geht vor: nie „nicht erreichbar“ melden
    raise RuntimeError(f"Server nicht erreichbar: {last}")


def disconnect() -> None:
    from .config import set_env
    for k in ("VISION_SERVER_URL", "VISION_SERVER_TOKEN", "VISION_SERVER_FP", "VISION_SERVER_HOST"):
        set_env(k, "")


# =============================================================================== Server-Seite
class Hub:
    """Verwaltet den verbundenen PC-Agenten auf dem Server."""

    def __init__(self) -> None:
        self.ws: Any = None
        self.info: dict[str, Any] = {}
        self.pending: dict[str, asyncio.Future[Any]] = {}
        self.originals: dict[str, Any] = {}
        self._lock = asyncio.Lock()

    def connected(self) -> bool:
        return self.ws is not None

    async def attach(self, ws: Any, hello: dict[str, Any]) -> None:
        from .tools import REGISTRY, Tool
        if self.ws is not None:
            try:
                await self.ws.close(code=4000)
            except Exception:  # noqa: BLE001
                pass
            await self.detach()
        self.ws = ws
        self.info = {"name": hello.get("name", "PC"), "os": hello.get("os", "")}
        for spec in hello.get("tools", []):
            name = spec.get("name")
            if name not in PC_TOOLS:
                continue
            original = REGISTRY.get(name)
            self.originals[name] = original
            tool = Tool(name, spec.get("description", name), spec.get("parameters", {"type": "object"}),
                        fn=None, risky=bool(spec.get("risky")),  # type: ignore[arg-type]
                        summary=getattr(original, "summary", None))
            tool.remote = True  # type: ignore[attr-defined]
            tool.run = self._runner(name)  # type: ignore[method-assign]
            REGISTRY[name] = tool
        log.info("PC verbunden: %s (%d Werkzeuge)", self.info["name"], len(self.originals))
        from . import scheduler
        await scheduler.notify({"type": "pc_state", "on": True, "name": self.info["name"], "silent": True})

    async def detach(self) -> None:
        from .tools import REGISTRY
        for name, original in self.originals.items():
            if original is None:
                REGISTRY.pop(name, None)
            else:
                REGISTRY[name] = original
        self.originals.clear()
        for fut in self.pending.values():
            if not fut.done():
                fut.set_exception(RuntimeError("PC hat die Verbindung getrennt"))
        self.pending.clear()
        was = self.ws is not None
        self.ws = None
        if was:
            log.info("PC getrennt")
            from . import scheduler
            await scheduler.notify({"type": "pc_state", "on": False, "silent": True})

    def _runner(self, name: str) -> Any:
        async def run(args: dict[str, Any]) -> str:
            res = await self.call(name, args)
            return res if isinstance(res, str) else json.dumps(res, ensure_ascii=False)
        return run

    async def call(self, name: str, args: dict[str, Any] | None = None, timeout: float = 120) -> Any:
        if self.ws is None:
            raise RuntimeError("Der PC ist gerade nicht verbunden.")
        cid = uuid.uuid4().hex[:12]
        fut: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        self.pending[cid] = fut
        async with self._lock:
            await self.ws.send_text(json.dumps({"type": "call", "id": cid, "name": name, "args": args or {}}))
        try:
            return await asyncio.wait_for(fut, timeout)
        finally:
            self.pending.pop(cid, None)

    def resolve(self, msg: dict[str, Any]) -> None:
        fut = self.pending.get(msg.get("id", ""))
        if fut and not fut.done():
            if msg.get("error"):
                fut.set_exception(RuntimeError(msg["error"]))
            else:
                fut.set_result(msg.get("result"))


hub = Hub()


# =============================================================================== PC-Seite (Agent)
async def run_agent(stop: asyncio.Event | None = None) -> None:
    """Verbindet den PC mit dem Server und führt dessen Werkzeugaufrufe aus. Verbindet sich selbst neu."""
    import platform

    import websockets

    from . import tools
    tools.load_builtin()
    url = server_url().replace("https://", "wss://") + "/api/agent"
    delay = 3.0
    while not (stop and stop.is_set()):
        try:
            kw: dict[str, Any] = {"ssl": ssl_context(), "max_size": 24 * 2**20, "ping_interval": 20,
                                  "additional_headers": {"X-Vision-Token": server_token()}, "open_timeout": 10}
            if int(websockets.__version__.split(".")[0]) >= 15:
                kw["proxy"] = None  # Heimnetz: nie über einen System-Proxy
            async with websockets.connect(url, **kw) as ws:
                specs = []
                for t in tools.active_tools():
                    if t.name in PC_TOOLS:
                        specs.append({"name": t.name, "description": t.description, "parameters": t.parameters,
                                      "risky": t.risky})
                await ws.send(json.dumps({"type": "hello", "name": socket.gethostname(),
                                          "os": f"{platform.system()} {platform.release()}", "tools": specs}))
                log.info("Mit Server verbunden: %s", url)
                delay = 3.0
                async for raw in ws:
                    msg = json.loads(raw)
                    if msg.get("type") == "call":
                        asyncio.create_task(_handle(ws, msg))
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            log.info("Server nicht erreichbar (%s) – neuer Versuch in %.0fs", exc, delay)
        await asyncio.sleep(delay)
        delay = min(delay * 1.6, 30.0)


async def _handle(ws: Any, msg: dict[str, Any]) -> None:
    from . import tools
    name, args = msg.get("name", ""), msg.get("args") or {}
    reply: dict[str, Any] = {"type": "result", "id": msg.get("id")}
    try:
        if name == "_thumb":
            from .live import _thumb_default
            reply["result"] = await asyncio.to_thread(_thumb_default)
        elif name == "_screenshot":
            from .tools.pc import screenshot_b64
            reply["result"] = await asyncio.to_thread(screenshot_b64, int(args.get("max_side", 1280)))
        else:
            t = tools.get(name)
            if not t or name not in PC_TOOLS:
                raise RuntimeError(f"Werkzeug {name} gibt es auf diesem PC nicht")
            reply["result"] = await t.run(args)
    except Exception as exc:  # noqa: BLE001
        reply["error"] = f"{type(exc).__name__}: {exc}"
    await ws.send(json.dumps(reply, ensure_ascii=False, default=str))


# =============================================================================== PC-Seite: Chat über den Server
def http_kwargs() -> dict[str, Any]:
    return {"verify": ssl_context()} if server_url().startswith("https") else {}


async def chat_events(conv: str | None, text: str, channel: str = "chat") -> AsyncIterator[dict[str, Any]]:
    """Wie agent.run, nur über den Server (für den Sprachmodus am PC im Client-Modus)."""
    import httpx
    async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=8), **http_kwargs()) as c:
        async with c.stream("POST", f"{server_url()}/api/chat", headers={"X-Vision-Token": server_token()},
                            json={"message": text, "conversation_id": conv, "channel": channel}) as r:
            async for line in r.aiter_lines():
                if line.startswith("data:"):
                    yield json.loads(line[5:])
