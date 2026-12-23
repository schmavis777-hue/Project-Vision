"""Kommandozeile.

    vision            Server + HUD im Browser starten
    vision --voice    zusätzlich freihändiger Sprachmodus („Vision, …“)
    vision chat       im Terminal chatten
    vision ask "…"    eine Frage, eine Antwort
    vision desktop    schwebendes Widget + Tray-Icon (ideal für Windows)
    vision autostart on   mit Windows/macOS/Linux starten
    vision phone on   Handy verbinden (QR-Code)
    vision server     Server-Modus (alter Laptop, Raspberry Pi …) – läuft rund um die Uhr
    vision connect CODE   diesen PC mit dem Server koppeln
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


def _L(de: str, en: str) -> str:  # noqa: N802
    from .i18n import lang
    return en if lang() == "en" else de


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
    print(f"   v{__version__}  ·  {_L('KI', 'AI')}: {', '.join(cloud) or c(_L('nur lokal (Ollama)', 'local only (Ollama)'), 'yellow')}")
    if not cloud:
        print(c("   " + _L("Tipp: 'vision setup' für einen kostenlosen Cloud-Key (NVIDIA/Groq/Gemini) – viel schneller.",
                          "Tip: run 'vision setup' to add a free cloud key (NVIDIA/Groq/Gemini) – much faster."), "dim"))
    url = f"http://{'localhost' if settings.host in {'127.0.0.1', '0.0.0.0'} else settings.host}:{settings.port}/"
    if settings.access_token:
        url += f"?token={settings.access_token}"
    print(f"   HUD: {c(url, 'bold')}")
    from . import phone
    if phone.enabled():
        print(f"   {_L('Handy', 'Phone')}: {c(phone.pair_url(), 'bold')}   (QR: http://localhost:{settings.port}/pair)")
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
        print("\n" + _L("Tschüss! 👋", "Bye! 👋"))


# ------------------------------------------------------------------------------ server
def cmd_server(args: argparse.Namespace) -> None:
    import os

    from . import phone, remote
    from .config import set_env, settings
    set_env("VISION_ROLE", "server")
    if not phone.enabled():
        phone.set_enabled(True)
    phone.ensure_token()
    code = remote.make_code()
    url = phone.pair_url()
    if args.what == "code" or sys.stdout is None or not sys.stdout.isatty() or os.environ.get("INVOCATION_ID"):
        # als Dienst (systemd) oder „vision server code“: nur die Kopplungsdaten ausgeben
        print(f"PC-Code / PC code:\n{code}\n\nHandy / Phone:\n{url}", flush=True)
        if args.what == "code":
            phone.print_qr(url)
            return
    else:
        print(c(BANNER, "cyan"))
        print(c("\n   " + _L("SERVER-MODUS", "SERVER MODE") + f"  ·  v{__version__}", "bold"))
        print(c("\n   📱 " + _L("Handy: QR-Code scannen (gleiches WLAN)", "Phone: scan the QR code (same Wi-Fi)"), "green"))
        phone.print_qr(url)
        print(f"   {url}\n")
        print(c("   💻 " + _L("PC koppeln – am PC einmal eingeben:", "Pair your PC – run this once on the PC:"), "green"))
        print("   " + c(f"vision connect {code}", "bold") + "\n")
        print(c("   " + _L("(Code später wieder anzeigen: vision server code)", "(show the code again later: vision server code)"), "dim"))
    import uvicorn
    try:
        uvicorn.run("vision.server:app", host="127.0.0.1", port=settings.port, log_level="warning", access_log=False)
    except KeyboardInterrupt:
        pass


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
    ("NVIDIA_API_KEY", ("NVIDIA NIM – kostenlos, Nemotron 3.5 Lightning (wie in OpenUltron)",
                        "NVIDIA NIM – free, Nemotron 3.5 Lightning (as in OpenUltron)"), "https://build.nvidia.com"),
    ("GROQ_API_KEY", ("Groq – extrem schnell, kostenlos", "Groq – extremely fast, free"), "https://console.groq.com/keys"),
    ("GEMINI_API_KEY", ("Google Gemini – kostenlos, sehr klug, kann Bilder sehen",
                        "Google Gemini – free, very smart, understands images"), "https://aistudio.google.com/apikey"),
    ("OPENROUTER_API_KEY", ("OpenRouter – viele kostenlose ':free'-Modelle", "OpenRouter – many free ':free' models"),
     "https://openrouter.ai/keys"),
    ("ZAI_API_KEY", ("Z.ai GLM – GLM-4.7-Flash dauerhaft gratis, auch mit Bildmodell",
                     "Z.ai GLM – GLM-4.7-Flash free forever, incl. an image model"), "https://z.ai/manage-apikey/apikey-list"),
    ("SAMBANOVA_API_KEY", ("SambaNova – sehr schnell, DeepSeek & Llama gratis (Limits pro Minute)",
                           "SambaNova – very fast, DeepSeek & Llama free (per-minute limits)"), "https://cloud.sambanova.ai/apis"),
    ("CLOUDFLARE_API_TOKEN", ("Cloudflare Workers AI – 10'000 Neurons/Tag gratis (braucht auch die Account-ID)",
                              "Cloudflare Workers AI – 10,000 neurons/day free (also needs the account ID)"),
     "https://dash.cloudflare.com/profile/api-tokens"),
    ("COHERE_API_KEY", ("Cohere – Trial-Key gratis, 1000 Aufrufe/Monat (gute Reserve)",
                        "Cohere – free trial key, 1,000 calls/month (good reserve)"), "https://dashboard.cohere.com/api-keys"),
    ("HF_TOKEN", ("Hugging Face – viele Modelle mit einem Token, kleines Gratis-Guthaben",
                  "Hugging Face – many models with one token, small free credit"), "https://huggingface.co/settings/tokens"),
    ("ANTHROPIC_API_KEY", ("Anthropic Claude – beste Qualität (kostenpflichtig)", "Anthropic Claude – best quality (paid)"),
     "https://console.anthropic.com"),
    ("OPENAI_API_KEY", ("OpenAI (kostenpflichtig)", "OpenAI (paid)"), "https://platform.openai.com/api-keys"),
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
    import os

    from .config import ENV_FILE, HOME
    HOME.mkdir(parents=True, exist_ok=True)
    env = _read_env(ENV_FILE)
    print(c(BANNER, "cyan"))

    lang_in = input(f"\n  Sprache / Language – de, en, auto [{env.get('VISION_LANGUAGE', 'de')}]: ").strip().lower()
    if lang_in in {"de", "en", "auto", "deutsch", "english", "englisch"}:
        env["VISION_LANGUAGE"] = {"deutsch": "de", "english": "en", "englisch": "en"}.get(lang_in, lang_in)
    env.setdefault("VISION_LANGUAGE", "de")
    en = env["VISION_LANGUAGE"] == "en"

    def L(de: str, en_text: str) -> str:  # noqa: N802
        return en_text if en else de

    yes = {"", "j", "ja", "y", "yes"}
    print(c("\n  " + L("Einrichtung – Enter übernimmt den Wert in [Klammern].",
                        "Setup – press Enter to keep the value in [brackets].") + "\n", "bold"))

    def ask_val(key: str, prompt: str, secret: bool = False) -> None:
        cur = env.get(key, "")
        shown = (cur[:6] + "…") if (secret and cur) else cur
        val = input(f"  {prompt} [{shown}]: ").strip()
        if val:
            env[key] = val

    ask_val("VISION_USER_NAME", L("Wie heißt du?", "What's your name?"))
    ask_val("VISION_HOME_CITY", L("Deine Stadt (fürs Wetter)", "Your city (for the weather)"))
    print(c("\n  " + L("KI-Anbieter – mindestens einen eintragen (kostenlos reicht völlig).",
                        "AI providers – add at least one (the free tiers are plenty)."), "bold"))
    print(c("  " + L("Empfehlung: NVIDIA oder Groq (Tempo) + Gemini (Intelligenz & Bilder). Mehr Keys = mehr Ausfallsicherheit.",
                     "Recommended: NVIDIA or Groq (speed) + Gemini (smarts & images). More keys = more reliability.")
            + "\n", "dim"))
    for key, label, url in PROVIDERS_HELP:
        print(f"  {c(L(*label), 'cyan')}\n  {c(url, 'dim')}")
        ask_val(key, key, secret=True)
        if key == "CLOUDFLARE_API_TOKEN" and env.get(key):
            ask_val("CLOUDFLARE_ACCOUNT_ID", L("Cloudflare Account-ID (im Dashboard rechts unten)",
                                               "Cloudflare account ID (bottom right in the dashboard)"))
    found = [k for k, _, _ in PROVIDERS_HELP if env.get(k)]
    if len(found) > 1:
        names = ",".join({"HF": "huggingface", "ZAI": "zai"}.get(k.split("_")[0], k.split("_")[0].lower()) for k in found)
        print(c("\n  " + L(f"Reihenfolge der Anbieter (zuerst gefragt → zuletzt). Vorschlag: {names}",
                            f"Provider order (asked first → last). Suggestion: {names}"), "dim"))
        ask_val("VISION_PROVIDER_ORDER", L("Reihenfolge, durch Komma getrennt (leer = Standard)",
                                           "Order, comma-separated (empty = default)"))
    print(c("\n  " + L("OmniRoute (optional, falls du es schon aus OpenUltron nutzt)",
                        "OmniRoute (optional, if you already use it from OpenUltron)"), "bold"))
    ask_val("OMNIROUTE_URL", L("OmniRoute-Adresse, z. B. http://127.0.0.1:20128 (leer = nicht nutzen)",
                               "OmniRoute address, e.g. http://127.0.0.1:20128 (empty = don't use)"))
    if env.get("OMNIROUTE_URL"):
        ask_val("OMNIROUTE_MODEL", L("Modell/Combo: 'auto' (ohne Keys) oder z. B. ultron-free",
                                     "Model/combo: 'auto' (no keys needed) or e.g. ultron-free"))
    print(c("\n  " + L("Lokale KI (Fallback ohne Internet)", "Local AI (fallback without internet)"), "bold"))
    print(c("  " + L("Installiere Ollama (ollama.com) und lade ein Modell: ollama pull qwen3:4b",
                     "Install Ollama (ollama.com) and pull a model: ollama pull qwen3:4b"), "dim"))
    ask_val("VISION_OLLAMA_MODEL", L("Lokales Modell", "Local model"))
    server_role = os.environ.get("VISION_ROLE", "").lower() == "server"
    if not server_role:
        print(c("\n  " + L("Handy", "Phone"), "bold"))
    v = "" if server_role else input("  " + L("Vision auch aufs Handy holen (gleiches WLAN, per QR-Code)? [j/N]: ",
                       "Use Vision on your phone too (same Wi-Fi, via QR code)? [y/N]: ")).strip().lower()
    if v in yes - {""}:
        env["VISION_PHONE"] = "1"
    if not server_role:
        print(c("\n  " + L("Vision-Server (optional)", "Vision server (optional)"), "bold"))
        print(c("  " + L("Läuft Vision auf einem eigenen Server (z. B. alter Laptop)? Dann hier den PC-Code einfügen.",
                         "Does Vision run on a server of its own (e.g. an old laptop)? Then paste the PC code here."), "dim"))
        code = input("  " + L("PC-Code (leer = kein Server): ", "PC code (empty = no server): ")).strip()
        if code:
            try:
                from . import remote
                res = remote.connect(code)
                print(c("  ✓ " + L("Gekoppelt mit", "Paired with") + f" {res['url']}", "green"))
            except Exception as exc:  # noqa: BLE001
                print(c(f"  ✗ {exc}", "red"))
    print(c("\n  " + L("Selbstständig arbeiten – wie Jarvis", "Working on its own – like Jarvis"), "bold"))
    print(c("  " + L("Herzschlag: Vision prüft regelmässig Mails, Termine & deine Checkliste (~/.vision/HEARTBEAT.md)",
                     "Heartbeat: Vision regularly checks mail, calendar & your checklist (~/.vision/HEARTBEAT.md)"), "dim"))
    print(c("  " + L("und meldet sich nur, wenn etwas wichtig ist. Kostet pro Prüfung eine KI-Anfrage.",
                     "and only speaks up when something matters. Costs one AI request per check."), "dim"))
    hb = input("  " + L("Alle wie viele Minuten? (0 = aus, Empfehlung 30) ", "Every how many minutes? (0 = off, recommended 30) ")
               + f"[{env.get('VISION_HEARTBEAT_MINUTES', '0')}]: ").strip()
    if hb.isdigit():
        env["VISION_HEARTBEAT_MINUTES"] = hb
    ask_val("VISION_QUIET_HOURS", L("Ruhezeit – da ruft Vision nicht von selbst an (z. B. 22-7)",
                                    "Quiet hours – Vision won't call on its own (e.g. 22-7)"))
    env.setdefault("VISION_QUIET_HOURS", "22-7")

    print(c("\n  " + L("Telefon – Vision anrufen und von Vision angerufen werden (optional, Twilio)",
                        "Phone – call Vision and get called by Vision (optional, Twilio)"), "bold"))
    print(c("  " + L("Konto: https://www.twilio.com/try-twilio  →  Nummer kaufen  →  Account SID + Auth Token kopieren.",
                     "Account: https://www.twilio.com/try-twilio  →  buy a number  →  copy Account SID + Auth Token."), "dim"))
    want = input("  " + L("Telefon einrichten? [j/N]: ", "Set up phone calls? [y/N]: ")).strip().lower()
    if want in yes - {""}:
        ask_val("TWILIO_ACCOUNT_SID", "Account SID (AC…)")
        ask_val("TWILIO_AUTH_TOKEN", "Auth Token", secret=True)
        ask_val("TWILIO_NUMBER", L("Deine Twilio-Nummer (z. B. +41 44 …)", "Your Twilio number (e.g. +1 415 …)"))
        ask_val("VISION_CALL_OWNER", L("DEINE Handynummer (nur diese darf Vision anrufen)",
                                       "YOUR mobile number (only this one may call Vision)"))
        ask_val("VISION_CALL_PIN", L("PIN zusätzlich (leer = keine; empfohlen, 4–6 Ziffern)",
                                     "Extra PIN (empty = none; recommended, 4–6 digits)"), secret=True)
        pol = input("  " + L("Bei Erinnerungen anrufen: [m]arkierte (wenn du „ruf mich an“ sagst) / [a]lle / [n]ie [m]: ",
                             "Call for reminders: [m]arked (when you say “call me”) / [a]ll / [n]ever [m]: ")).strip().lower()
        env["VISION_CALL_REMINDERS"] = {"a": "all", "n": "off"}.get(pol[:1], "marked")
        live = input("  " + L("Bei dringenden Live-Modus-Warnungen anrufen? [J/n]: ",
                              "Call for urgent live mode warnings? [Y/n]: ")).strip().lower()
        env["VISION_CALL_ON_LIVE"] = "urgent" if live in yes else "off"
        from .tunnel import find_cloudflared
        if not find_cloudflared():
            print(c("  ! " + L("Damit du Vision ANRUFEN kannst, braucht es cloudflared (gratis):",
                               "To be able to CALL Vision, cloudflared is needed (free):"), "yellow"))
            print(c("    Windows:  winget install --id Cloudflare.cloudflared", "dim"))
            print(c("    Debian:   " + L("wird von install-server.sh installiert", "installed by install-server.sh"), "dim"))
            print(c("    macOS:    brew install cloudflared", "dim"))

    print(c("\n  " + L("Optional", "Optional"), "bold"))
    ask_val("TELEGRAM_BOT_TOKEN", L("Telegram-Bot-Token (von @BotFather)", "Telegram bot token (from @BotFather)"), secret=True)
    print(c("  " + L("E-Mail: Gmail, Outlook/Hotmail, GMX, web.de, Bluewin, iCloud, Yahoo, T-Online … werden erkannt.",
                     "E-mail: Gmail, Outlook/Hotmail, GMX, iCloud, Yahoo and more are detected automatically."), "dim"))
    print(c("  " + L("Nutze ein App-Passwort (Gmail/Outlook/iCloud: in den Kontoeinstellungen unter Sicherheit).",
                     "Use an app password (Gmail/Outlook/iCloud: account settings → security)."), "dim"))
    ask_val("EMAIL_ADDRESS", L("E-Mail-Adresse (für Mails lesen/senden)", "E-mail address (to read/send mail)"))
    if env.get("EMAIL_ADDRESS"):
        ask_val("EMAIL_PASSWORD", L("App-Passwort der E-Mail", "E-mail app password"), secret=True)
    print(c("  " + L("Kalender lesen: geheime iCal-Adresse (Google: Kalender-Einstellungen → „Privatadresse im iCal-Format“;",
                     "Read your calendar: secret iCal address (Google: calendar settings → “Secret address in iCal format”;"), "dim"))
    print(c("  " + L("Outlook: Einstellungen → Kalender → Freigegebene Kalender → Kalender veröffentlichen → ICS-Link)",
                     "Outlook: Settings → Calendar → Shared calendars → Publish a calendar → ICS link)"), "dim"))
    ask_val("GOOGLE_CALENDAR_ICS", L("iCal-Adresse deines Kalenders", "Your calendar's iCal address"), secret=True)

    lines = ["# Vision – " + L("Konfiguration (wird nie ins Internet geschickt)", "configuration (never sent anywhere)")]
    lines += [f"{k}={v}" for k, v in env.items() if v]
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        ENV_FILE.chmod(0o600)
    except OSError:
        pass
    print(c("\n  ✓ " + L("Gespeichert in", "Saved to") + f" {ENV_FILE}", "green"))
    if env.get("VISION_PHONE") == "1":
        import os as _os

        from . import phone
        _os.environ["VISION_PHONE"] = "1"
        phone.ensure_token()
        print(c("  📱 " + L("Handy: Nach dem Start Rechtsklick auf die Kugel → Handy verbinden (oder: vision phone).",
                           "Phone: after starting, right-click the orb → Connect phone (or: vision phone)."), "green"))
    if server_role:
        print("  " + L("Server neu starten, damit es gilt:", "Restart the server to apply:") + "  "
              + c("sudo systemctl restart vision", "bold") + "\n")
        return
    try:
        from . import autostart
        if input("\n  " + L("Soll Vision mit dem PC starten (Widget + Tray)? [J/n]: ",
                            "Start Vision with your PC (widget + tray)? [Y/n]: ")).strip().lower() in yes:
            autostart.set_enabled(True)
            print(c("  ✓ " + L("Autostart aktiv", "Autostart enabled"), "green"))
    except Exception as exc:  # noqa: BLE001
        print(c("  " + L("Autostart nicht möglich", "Autostart not possible") + f": {exc}", "yellow"))
    print("  " + L("Starte jetzt mit:", "Start now with:") + "  " + c("vision desktop", "bold") + "   "
          + L("(oder 'vision doctor' zum Prüfen)", "(or 'vision doctor' to check)") + "\n")


def cmd_call(args: argparse.Namespace) -> None:
    from . import telephony
    from .tunnel import find_cloudflared
    what = " ".join(args.what).strip() or "status"
    info = telephony.status_info()
    if what == "status":
        if not info["configured"]:
            print(c("  " + _L("Telefon ist nicht eingerichtet. Starte:  vision setup",
                              "Phone calls are not set up. Run:  vision setup"), "yellow"))
            return
        print(c(f"\n  📞 {info['number']}", "green"))
        print("  " + _L("Darf anrufen:", "Allowed caller:") + f" {', '.join(info['owner'])}"
              + ("  (+ PIN)" if info["pin"] else ""))
        print("  " + _L("Erinnerungen:", "Reminders:") + f" {info['reminders']}   Live: {info['live']}")
        cf = find_cloudflared()
        print("  cloudflared: " + (c("✓ " + cf, "green") if cf else c(_L("fehlt – nur Rückrufe möglich",
                                                                          "missing – outgoing calls only"), "yellow")))
        print(c("  " + _L("Die öffentliche Adresse wird beim Start von Vision automatisch bei Twilio eingetragen.",
                          "The public address is set at Twilio automatically when Vision starts."), "dim") + "\n")
        return
    msg = _L("Hallo! Hier ist Vision. Der Test hat funktioniert.", "Hello! This is Vision. The test worked.") \
        if what == "test" else what
    print(asyncio.run(telephony.call_owner(msg)))


# ------------------------------------------------------------------------------ doctor
def cmd_doctor(args: argparse.Namespace) -> None:
    from . import llm, speech, tools
    from .config import ENV_FILE, settings

    print(c("\n  Vision Doctor\n", "bold"))
    print(f"  {_L('Konfiguration', 'Configuration')}: {ENV_FILE} {'✓' if ENV_FILE.exists() else c(_L('(fehlt – vision setup)', '(missing – run vision setup)'), 'yellow')}")
    print(f"  {_L('Daten', 'Data')}:         {settings.db_path}")
    print(f"  {_L('Sprache', 'Language')}:       {settings.language}")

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
                note = _L("  (Ollama nicht gestartet?)", "  (Ollama not running?)") if p.local else ""
                print(f"  {c('✗', 'red')} {p.name:<11} {type(exc).__name__}{note}")

    print(c("\n  " + _L("KI-Anbieter (Reihenfolge = Fallback)", "AI providers (order = fallback)"), "bold"))
    asyncio.run(ping())
    caps = speech.capabilities()
    print(c("\n  " + _L("Sprache", "Voice"), "bold"))
    print(f"  {_L('Server-Stimme', 'Server voice')} (edge-tts): {'✓' if caps['server_tts'] else _L('– (Browser-Stimme wird genutzt)', '– (browser voice is used)')}")
    print(f"  {_L('Lokale Erkennung', 'Local recognition')} (whisper): {'✓' if caps['server_stt'] else _L('– (Browser-Erkennung wird genutzt)', '– (browser recognition is used)')}")
    active = tools.active_tools()
    print(c(f"\n  {_L('Werkzeuge', 'Tools')} ({len(active)})", "bold"))
    print("  " + ", ".join(t.name + ("*" if t.risky else "") for t in active))
    print(c("  " + _L("* = fragt vor Ausführung nach Bestätigung", "* = asks for confirmation before running") + "\n", "dim"))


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
    p_srv = sub.add_parser("server", help="Server-Modus (z. B. alter Laptop): läuft ohne Bildschirm rund um die Uhr")
    p_srv.add_argument("what", nargs="?", choices=["run", "code"], default="run")
    p_con = sub.add_parser("connect", help="diesen PC mit einem Vision-Server koppeln")
    p_con.add_argument("code")
    sub.add_parser("disconnect", help="Kopplung mit dem Vision-Server aufheben")
    p_phone = sub.add_parser("phone", help="Handy-Zugang: on/off/status/neu (zeigt QR-Code)")
    p_phone.add_argument("mode", choices=["on", "off", "status", "neu"], nargs="?", default="status")
    p_call = sub.add_parser("call", help="Telefon: status, test (Vision ruft dich an) oder eine Nachricht")
    p_call.add_argument("what", nargs="*", default=["status"])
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
    elif args.cmd == "server":
        cmd_server(args)
    elif args.cmd == "connect":
        from . import remote
        try:
            res = remote.connect(args.code)
        except Exception as exc:  # noqa: BLE001
            print(c(f"✗ {exc}", "red"))
            sys.exit(1)
        print(c("✓ " + _L("Gekoppelt mit", "Paired with") + f" {res['url']}", "green"))
        print("  " + _L("Starte jetzt (oder neu):", "Now start (or restart):") + "  " + c("vision desktop", "bold"))
        print(c("  " + _L("Der PC verbindet sich ab jetzt automatisch, sobald er läuft.",
                          "From now on this PC connects automatically whenever it's running."), "dim"))
    elif args.cmd == "disconnect":
        from . import remote
        remote.disconnect()
        print(c(_L("Kopplung aufgehoben – Vision läuft wieder nur lokal.", "Unpaired – Vision runs locally again."), "green"))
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
    elif args.cmd == "call":
        cmd_call(args)
    elif args.cmd == "voice":
        from . import tools
        from .voice import main as voice_main
        tools.load_builtin()
        asyncio.run(voice_main())
    else:
        cmd_serve(args)


if __name__ == "__main__":
    main()
