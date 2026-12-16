"""Kommandozeile.

    vision            Server + HUD im Browser starten
    vision --voice    zusätzlich freihändiger Sprachmodus („Vision, …“)
    vision chat       im Terminal chatten
    vision ask "…"    eine Frage, eine Antwort
    vision desktop    schwebendes Widget + Tray-Icon (ideal für Windows)
    vision autostart on   mit Windows/macOS/Linux starten
    vision phone on   Handy verbinden (QR-Code)
    vision setup      Einrichtungsassistent (API-Keys, Name, Stadt)
    vision doctor     prüft alle KI-Anbieter und Funktionen
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import threading
import time
import webbrowser

from . import __version__

C = {"cyan": "\033[96m", "dim": "\033[2m", "bold": "\033[1m", "green": "\033[92m", "red": "\033[91m",
     "yellow": "\033[93m", "end": "\033[0m"}
if sys.platform == "win32" and sys.stdout is not None:
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleMode(ctypes.windll.kernel32.GetStdHandle(-11), 7)  # type: ignore[attr-defined]
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass


def c(text: str, color: str) -> str:
    return f"{C[color]}{text}{C['end']}"


BANNER = r"""
   ██╗   ██╗██╗███████╗██╗ ██████╗ ███╗   ██╗
   ██║   ██║██║██╔════╝██║██╔═══██╗████╗  ██║
   ██║   ██║██║███████╗██║██║   ██║██╔██╗ ██║
   ╚██╗ ██╔╝██║╚════██║██║██║   ██║██║╚██╗██║
    ╚████╔╝ ██║███████║██║╚██████╔╝██║ ╚████║
     ╚═══╝  ╚═╝╚══════╝╚═╝ ╚═════╝ ╚═╝  ╚═══╝"""


# ------------------------------------------------------------------------------ serve
def cmd_serve(args: argparse.Namespace) -> None:
    import uvicorn

    from .config import settings
    from .llm import providers

    print(c(BANNER, "cyan"))
    cloud = [p.name for p in providers() if not p.local]
    print(f"   v{__version__}  ·  KI: {', '.join(cloud) or c('nur lokal (Ollama)', 'yellow')}")
    if not cloud:
        print(c("   Tipp: 'vision setup' für einen kostenlosen Cloud-Key (Groq/Gemini) – viel schneller.", "dim"))
    url = f"http://{'localhost' if settings.host in {'127.0.0.1', '0.0.0.0'} else settings.host}:{settings.port}/"
    if settings.access_token:
        url += f"?token={settings.access_token}"
    print(f"   HUD: {c(url, 'bold')}")
    from . import phone
    if phone.enabled():
        print(f"   Handy: {c(phone.pair_url(), 'bold')}   (QR-Code: http://localhost:{settings.port}/pair)")
    print()

    if not args.no_browser:
        threading.Thread(target=lambda: (time.sleep(1.2), webbrowser.open(url)), daemon=True).start()

    config = uvicorn.Config("vision.server:app", host=settings.host, port=settings.port,
                            log_level="warning", access_log=False)
    server = uvicorn.Server(config)

    async def main() -> None:
        tasks = [asyncio.create_task(server.serve())]
        if args.voice:
            from .voice import main as voice_main
            tasks.append(asyncio.create_task(voice_main()))
        await asyncio.gather(*tasks)

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nTschüss! 👋")


# ------------------------------------------------------------------------------ chat
async def _chat_once(conv: str | None, text: str) -> str | None:
    from .agent import agent
    cid = conv
    started = False
    async for ev in agent.run(conv, text):
        t = ev["type"]
        if t == "conv":
            cid = ev["id"]
        elif t == "meta" and not started:
            print(c(f"  [{ev.get('provider')} · {ev.get('model')}]", "dim"))
        elif t == "token":
            if not started:
                print(c("Vision › ", "cyan"), end="")
                started = True
            print(ev["text"], end="", flush=True)
        elif t == "tool_start":
            print(c(f"  ⚙ {ev['label']} …", "dim"))
        elif t == "tool_end" and not ev["ok"]:
            print(c(f"  ✗ {ev['preview'][:120]}", "red"))
        elif t == "escalate":
            print(c("  ↑ wechsle zum stärkeren Modell", "dim"))
        elif t == "error":
            print(c(f"Fehler: {ev['text']}", "red"))
    print()
    return cid


def cmd_chat(args: argparse.Namespace) -> None:
    from . import tools
    tools.load_builtin()
    print(c(BANNER, "cyan"))
    print(c("   Schreib einfach los. /neu = neues Gespräch, /exit = beenden.\n", "dim"))

    async def loop() -> None:
        conv: str | None = None
        while True:
            try:
                text = (await asyncio.to_thread(input, c("Du › ", "green"))).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not text:
                continue
            if text in {"/exit", "/quit", "exit"}:
                break
            if text in {"/neu", "/new"}:
                conv = None
                print(c("  Neues Gespräch.", "dim"))
                continue
            conv = await _chat_once(conv, text)
        await _finish_background()

    asyncio.run(loop())


async def _finish_background() -> None:
    """Lernen/Zusammenfassen im Hintergrund noch abschließen lassen."""
    from .agent import _background
    if _background:
        await asyncio.wait(list(_background), timeout=20)


def cmd_ask(args: argparse.Namespace) -> None:
    from . import tools
    from .agent import ask
    tools.load_builtin()

    async def run() -> str:
        answer, _ = await ask(" ".join(args.question))
        await _finish_background()
        return answer

    print(asyncio.run(run()))


# ------------------------------------------------------------------------------ setup
PROVIDERS_HELP = [
    ("GROQ_API_KEY", "Groq – extrem schnell, kostenlos", "https://console.groq.com/keys"),
    ("GEMINI_API_KEY", "Google Gemini – kostenlos, sehr klug, kann Bilder sehen", "https://aistudio.google.com/apikey"),
    ("OPENROUTER_API_KEY", "OpenRouter – viele kostenlose ':free'-Modelle", "https://openrouter.ai/keys"),
    ("NVIDIA_API_KEY", "NVIDIA NIM – kostenlos, Nemotron 3.5 Lightning (wie in OpenUltron)", "https://build.nvidia.com"),
    ("ANTHROPIC_API_KEY", "Anthropic Claude – beste Qualität (kostenpflichtig)", "https://console.anthropic.com"),
    ("OPENAI_API_KEY", "OpenAI (kostenpflichtig)", "https://platform.openai.com/api-keys"),
]


def _read_env(path) -> dict[str, str]:  # type: ignore[no-untyped-def]
    out: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, _, v = line.partition("=")
                out[k.strip()] = v.strip()
    return out


def cmd_setup(args: argparse.Namespace) -> None:
    from .config import ENV_FILE, HOME
    HOME.mkdir(parents=True, exist_ok=True)
    env = _read_env(ENV_FILE)
    print(c(BANNER, "cyan"))
    print(c("\n  Einrichtung – Enter übernimmt den Wert in [Klammern].\n", "bold"))

    def ask_val(key: str, prompt: str, secret: bool = False) -> None:
        cur = env.get(key, "")
        shown = (cur[:6] + "…") if (secret and cur) else cur
        val = input(f"  {prompt} [{shown}]: ").strip()
        if val:
            env[key] = val

    ask_val("VISION_USER_NAME", "Wie heißt du?")
    ask_val("VISION_HOME_CITY", "Deine Stadt (fürs Wetter)")
    print(c("\n  KI-Anbieter – mindestens einen eintragen (kostenlos reicht völlig).", "bold"))
    print(c("  Empfehlung: Groq (Tempo) + Gemini (Intelligenz & Bilder). Mehr Keys = mehr Ausfallsicherheit.\n", "dim"))
    for key, label, url in PROVIDERS_HELP:
        print(f"  {c(label, 'cyan')}\n  {c(url, 'dim')}")
        ask_val(key, key, secret=True)
    found = [k for k, _, _ in PROVIDERS_HELP if env.get(k)]
    if len(found) > 1:
        names = ",".join(k.split("_")[0].lower() for k in found)
        print(c(f"\n  Reihenfolge der Anbieter (zuerst gefragt → zuletzt). Vorschlag: {names}", "dim"))
        ask_val("VISION_PROVIDER_ORDER", "Reihenfolge, durch Komma getrennt (leer = Standard)")
    print(c("\n  OmniRoute (optional, falls du es schon aus OpenUltron nutzt)", "bold"))
    ask_val("OMNIROUTE_URL", "OmniRoute-Adresse, z. B. http://127.0.0.1:20128 (leer = nicht nutzen)")
    if env.get("OMNIROUTE_URL"):
        ask_val("OMNIROUTE_MODEL", "Modell/Combo: 'auto' (ohne Keys) oder z. B. ultron-free")
    print(c("\n  Lokale KI (Fallback ohne Internet)", "bold"))
    print(c("  Installiere Ollama (ollama.com) und lade ein Modell: ollama pull qwen3:4b", "dim"))
    ask_val("VISION_OLLAMA_MODEL", "Lokales Modell")
    print(c("\n  Handy", "bold"))
    v = input("  Vision auch aufs Handy holen (gleiches WLAN, per QR-Code)? [j/N]: ").strip().lower()
    if v in {"j", "ja", "y", "yes"}:
        env["VISION_PHONE"] = "1"
    print(c("\n  Optional", "bold"))
    ask_val("TELEGRAM_BOT_TOKEN", "Telegram-Bot-Token (von @BotFather)", secret=True)
    print(c("  E-Mail: Gmail, Outlook/Hotmail, GMX, web.de, Bluewin, iCloud, Yahoo, T-Online … werden erkannt.", "dim"))
    print(c("  Nutze ein App-Passwort (Gmail/Outlook/iCloud: in den Kontoeinstellungen unter Sicherheit).", "dim"))
    ask_val("EMAIL_ADDRESS", "E-Mail-Adresse (für Mails lesen/senden)")
    if env.get("EMAIL_ADDRESS"):
        ask_val("EMAIL_PASSWORD", "App-Passwort der E-Mail", secret=True)
    print(c("  Kalender lesen: geheime iCal-Adresse (Google: Kalender-Einstellungen → „Privatadresse im iCal-Format“;", "dim"))
    print(c("  Outlook: Einstellungen → Kalender → Freigegebene Kalender → Kalender veröffentlichen → ICS-Link)", "dim"))
    ask_val("GOOGLE_CALENDAR_ICS", "iCal-Adresse deines Kalenders", secret=True)

    lines = ["# Vision – Konfiguration (wird nie ins Internet geschickt)"]
    lines += [f"{k}={v}" for k, v in env.items() if v]
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        ENV_FILE.chmod(0o600)
    except OSError:
        pass
    print(c(f"\n  ✓ Gespeichert in {ENV_FILE}", "green"))
    if env.get("VISION_PHONE") == "1":
        from . import phone
        import os as _os
        _os.environ["VISION_PHONE"] = "1"
        phone.ensure_token()
        print(c("  📱 Handy: Nach dem Start im HUD → System → Handy den QR-Code scannen (oder: vision phone).", "green"))
    try:
        from . import autostart
        if input("\n  Soll Vision mit dem PC starten (Widget + Tray)? [J/n]: ").strip().lower() in {"", "j", "ja", "y", "yes"}:
            autostart.set_enabled(True)
            print(c("  ✓ Autostart aktiv", "green"))
    except Exception as exc:  # noqa: BLE001
        print(c(f"  Autostart nicht möglich: {exc}", "yellow"))
    print("  Starte jetzt mit:  " + c("vision", "bold") + "   (oder 'vision doctor' zum Prüfen)\n")


# ------------------------------------------------------------------------------ doctor
def cmd_doctor(args: argparse.Namespace) -> None:
    from . import llm, speech, tools
    from .config import ENV_FILE, settings

    print(c("\n  Vision Doctor\n", "bold"))
    print(f"  Konfiguration: {ENV_FILE} {'✓' if ENV_FILE.exists() else c('(fehlt – vision setup)', 'yellow')}")
    print(f"  Daten:         {settings.db_path}")

    async def ping() -> None:
        for p in llm.providers():
            t0 = time.perf_counter()
            body = {"model": p.fast, "messages": [{"role": "user", "content": "Antworte nur mit: OK"}],
                    "max_tokens": 5}
            import httpx
            headers = {"Authorization": f"Bearer {p.api_key}"} if p.api_key else {}
            try:
                async with httpx.AsyncClient(timeout=20) as cl:
                    r = await cl.post(f"{p.base_url}/chat/completions", json=body, headers=headers)
                ms = (time.perf_counter() - t0) * 1000
                if r.status_code == 200:
                    print(f"  {c('✓', 'green')} {p.name:<11} {p.fast:<45} {ms:5.0f} ms")
                else:
                    print(f"  {c('✗', 'red')} {p.name:<11} {p.fast:<45} HTTP {r.status_code}: {r.text[:80]}")
            except Exception as exc:  # noqa: BLE001
                note = "  (Ollama nicht gestartet?)" if p.local else ""
                print(f"  {c('✗', 'red')} {p.name:<11} {type(exc).__name__}{note}")

    print(c("\n  KI-Anbieter", "bold"))
    asyncio.run(ping())
    caps = speech.capabilities()
    print(c("\n  Sprache", "bold"))
    print(f"  Server-Stimme (edge-tts): {'✓' if caps['server_tts'] else '– (Browser-Stimme wird genutzt)'}")
    print(f"  Lokale Erkennung (whisper): {'✓' if caps['server_stt'] else '– (Browser-Erkennung wird genutzt)'}")
    active = tools.active_tools()
    print(c(f"\n  Werkzeuge ({len(active)})", "bold"))
    print("  " + ", ".join(t.name + ("*" if t.risky else "") for t in active))
    print(c("  * = fragt vor Ausführung nach Bestätigung\n", "dim"))


# ------------------------------------------------------------------------------ main
def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="vision", description="Vision – dein persönlicher KI-Assistent")
    parser.add_argument("--version", action="version", version=f"Vision {__version__}")
    parser.add_argument("--voice", action="store_true", help="freihändigen Sprachmodus aktivieren")
    parser.add_argument("--no-browser", action="store_true", help="Browser nicht automatisch öffnen")
    parser.add_argument("-v", "--verbose", action="store_true", help="ausführliche Logs")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("chat", help="im Terminal chatten")
    p_ask = sub.add_parser("ask", help="eine einzelne Frage stellen")
    p_ask.add_argument("question", nargs="+")
    sub.add_parser("setup", help="Einrichtungsassistent")
    sub.add_parser("doctor", help="Einrichtung prüfen")
    sub.add_parser("voice", help="nur Sprachmodus (ohne HUD)")
    p_desk = sub.add_parser("desktop", help="schwebendes Widget + Tray-Icon")
    p_desk.add_argument("--voice", action="store_true", dest="desk_voice")
    p_phone = sub.add_parser("phone", help="Handy-Zugang: on/off/status/neu (zeigt QR-Code)")
    p_phone.add_argument("mode", choices=["on", "off", "status", "neu"], nargs="?", default="status")
    p_auto = sub.add_parser("autostart", help="mit dem PC starten: on/off/status")
    p_auto.add_argument("mode", choices=["on", "off", "status"], nargs="?", default="status")
    p_auto.add_argument("--voice", action="store_true", dest="auto_voice")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if args.cmd == "chat":
        cmd_chat(args)
    elif args.cmd == "ask":
        cmd_ask(args)
    elif args.cmd == "setup":
        cmd_setup(args)
    elif args.cmd == "doctor":
        cmd_doctor(args)
    elif args.cmd == "desktop":
        from .desktop import main as desktop_main
        desktop_main(voice=True if (args.voice or args.desk_voice) else None)
    elif args.cmd == "phone":
        from . import phone
        if args.mode == "neu":
            from .config import settings
            settings.access_token = ""
            import os
            os.environ.pop("VISION_TOKEN", None)
            phone.ensure_token()
            print(c("✓ Neuer Code – bereits verbundene Handys müssen neu scannen.", "green"))
        elif args.mode != "status":
            phone.set_enabled(args.mode == "on")
        if phone.enabled():
            url = phone.pair_url()
            print(c("\n  📱 Handy-Zugang ist AN", "green"))
            print("  Scanne diesen Code mit der Handy-Kamera (gleiches WLAN):\n")
            phone.print_qr(url)
            print(f"\n  {url}\n")
            print(c("  Die Warnung „nicht privat“ beim ersten Öffnen ist normal (eigenes Zertifikat).", "dim"))
            print(c("  Vision neu starten, falls es gerade läuft. Bequemer: im HUD → System → Handy.\n", "dim"))
        else:
            print(c("  Handy-Zugang ist aus. Einschalten mit:  vision phone on", "dim"))
    elif args.cmd == "autostart":
        from . import autostart
        if args.mode != "status":
            autostart.set_enabled(args.mode == "on", voice=args.auto_voice)
        on = autostart.is_enabled()
        print(c("✓ Vision startet mit dem PC (Widget + Tray)." if on else "Autostart ist aus.", "green" if on else "dim"))
    elif args.cmd == "voice":
        from . import tools
        from .voice import main as voice_main
        tools.load_builtin()
        asyncio.run(voice_main())
    else:
        cmd_serve(args)


if __name__ == "__main__":
    main()
