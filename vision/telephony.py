"""Echte Telefonnummer für Vision (Twilio).

* Du rufst Vision an → Twilio erkennt deine Sprache → Vision denkt (mit allen
  Werkzeugen) → antwortet mit seiner eigenen Stimme. Hin und her wie ein
  normales Telefonat.
* Vision ruft DICH an: bei Erinnerungen, bei dringenden Live-Modus-Warnungen
  oder wenn du sagst „ruf mich an, wenn …“.

Sicherheit:
* Nur Anrufe von deiner eigenen Nummer (VISION_CALL_OWNER) werden angenommen.
* Jede Anfrage muss von Twilio signiert sein (X-Twilio-Signature).
* Optional eine PIN (VISION_CALL_PIN), die du auf der Tastatur eingibst.
* Riskante Aktionen fragen wie immer nach deinem „Ja“.
* Der öffentliche Tunnel zeigt NUR auf diesen kleinen Telefon-Server
  (Port 8767), nie auf das HUD oder die Handy-App.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any
from xml.sax.saxutils import escape

import httpx
from fastapi import FastAPI, Request, Response

from . import scheduler
from .i18n import lang, t

log = logging.getLogger("vision.telephony")

API = "https://api.twilio.com/2010-04-01"


def _e(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def call_port() -> int:
    return int(_e("VISION_CALL_PORT", "8767") or 8767)


# ---------------------------------------------------------------------------- Nummern
def norm(number: str) -> str:
    """'+41 79 123 45 67', '0041791234567', '079 123 45 67' → '+41791234567'."""
    raw = re.sub(r"[^\d+]", "", number or "")
    if raw.startswith("00"):
        raw = "+" + raw[2:]
    elif raw.startswith("0") and raw:
        raw = "+" + (_e("VISION_CALL_COUNTRY", "41") or "41") + raw[1:]
    elif raw and not raw.startswith("+"):
        raw = "+" + raw
    return raw


def owner_numbers() -> list[str]:
    return [norm(n) for n in _e("VISION_CALL_OWNER").split(",") if norm(n)]


def configured() -> bool:
    return bool(_e("TWILIO_ACCOUNT_SID") and _e("TWILIO_AUTH_TOKEN") and _e("TWILIO_NUMBER") and owner_numbers())


_public = ""


def public_url() -> str:
    return (_e("VISION_PUBLIC_URL") or _public).rstrip("/")


def set_public_url(url: str) -> None:
    global _public
    _public = url.rstrip("/")


# ---------------------------------------------------------------------------- Signatur
def signature(url: str, params: dict[str, str], token: str) -> str:
    data = url + "".join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()


def valid_signature(url: str, params: dict[str, str], sig: str, token: str) -> bool:
    return bool(sig) and hmac.compare_digest(signature(url, params, token), sig)


# ---------------------------------------------------------------------------- Sprache
def stt_lang() -> str:
    return _e("VISION_CALL_LANGUAGE") or ("en-US" if lang() == "en" else "de-DE")


def _say(text: str) -> str:
    from .speech import _clean_for_speech
    voice = _e("VISION_CALL_VOICE") or ("Polly.Matthew-Neural" if lang() == "en" else "Polly.Daniel-Neural")
    return f'<Say language="{stt_lang()}" voice="{voice}">{escape(_clean_for_speech(text))}</Say>'


_audio: dict[str, tuple[bytes, float]] = {}
_phrase_cache: dict[str, str] = {}


async def speak(text: str, cache: bool = False) -> str:
    """TwiML zum Sprechen: Visions eigene Stimme (Edge Neural) – sonst die Twilio-Stimme."""
    base = public_url()
    if cache and text in _phrase_cache and _phrase_cache[text].split("/")[-1][:-4] in _audio:
        return f"<Play>{base}{_phrase_cache[text]}</Play>"
    if base and _e("VISION_CALL_TTS", "edge") != "twilio":
        from . import speech
        audio = await speech.synthesize(text)
        if audio:
            now = time.time()
            for k, (_, ts) in list(_audio.items()):
                if now - ts > 900 and "/" + k + ".mp3" not in _phrase_cache.values():
                    _audio.pop(k, None)
            aid = secrets.token_urlsafe(12)
            _audio[aid] = (audio, now)
            path = f"/voice/audio/{aid}.mp3"
            if cache:
                _phrase_cache[text] = path
            return f"<Play>{base}{path}</Play>"
    return _say(text)


def twiml(*parts: str) -> Response:
    body = '<?xml version="1.0" encoding="UTF-8"?><Response>' + "".join(parts) + "</Response>"
    return Response(body, media_type="application/xml")


def gather(inner: str, action: str = "/voice/turn") -> str:
    model = _e("VISION_CALL_SPEECH_MODEL")
    extra = f' speechModel="{escape(model)}"' if model else ""
    return (f'<Gather input="speech" action="{action}" method="POST" language="{stt_lang()}" '
            f'speechTimeout="auto" timeout="7" actionOnEmptyResult="true"{extra}>{inner}</Gather>')


# ---------------------------------------------------------------------------- Anruf-Zustand
@dataclass
class Call:
    sid: str
    conv: str
    authed: bool
    started: float = field(default_factory=time.time)
    empties: int = 0
    pin_tries: int = 0
    waits: int = 0
    job: asyncio.Task[Any] | None = None


_calls: dict[str, Call] = {}
_outbox: dict[str, tuple[str, str | None]] = {}

_BYE = re.compile(r"\b(tschüss|tschüs|tschau|ciao|auf wiederhören|auf wiedersehen|leg auf|auflegen|das war'?s|"
                  r"bye|goodbye|good bye|hang up|that'?s all|adieu|ade|uf wiederluege)\b", re.IGNORECASE)


def _is_bye(text: str) -> bool:
    return len(text.split()) <= 6 and bool(_BYE.search(text))


def _new_call(sid: str, authed: bool) -> Call:
    from .memory import store
    now = time.time()
    for k, c in list(_calls.items()):
        if now - c.started > 3 * 3600:
            _calls.pop(k, None)
    s = store()
    cid = s.new_conversation(t("call_title"))
    call = Call(sid=sid, conv=cid, authed=authed)
    _calls[sid] = call
    return call


def _greeting() -> str:
    from .config import settings
    return t("call_greet_name", n=settings.user_name) if settings.user_name else t("call_greet")


# ---------------------------------------------------------------------------- Webhooks
voice_app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


async def _form(request: Request) -> dict[str, str] | None:
    form = {k: str(v) for k, v in (await request.form()).items()}
    if _e("VISION_CALL_SKIP_SIGNATURE") == "1":  # nur für Tests
        return form
    base = public_url()
    if not base:
        log.warning("Anruf abgelehnt: keine öffentliche Adresse bekannt (Signatur nicht prüfbar)")
        return None
    url = base + request.url.path + (f"?{request.url.query}" if request.url.query else "")
    if not valid_signature(url, form, request.headers.get("X-Twilio-Signature", ""), _e("TWILIO_AUTH_TOKEN")):
        log.warning("Anruf abgelehnt: ungültige Twilio-Signatur")
        return None
    return form


def _forbidden() -> Response:
    return Response(status_code=403)


@voice_app.get("/voice/audio/{name}")
async def audio(name: str) -> Response:
    item = _audio.get(name.removesuffix(".mp3"))
    if not item:
        return Response(status_code=404)
    return Response(item[0], media_type="audio/mpeg")


@voice_app.post("/voice/incoming")
async def incoming(request: Request) -> Response:
    form = await _form(request)
    if form is None:
        return _forbidden()
    caller = norm(form.get("From", ""))
    if caller not in owner_numbers():
        log.warning("Unbekannter Anrufer %s abgewiesen", caller[:6] + "…")
        return twiml(_say(t("call_reject")), "<Hangup/>")
    pin = _e("VISION_CALL_PIN")
    call = _new_call(form.get("CallSid", secrets.token_hex(8)), authed=not pin)
    if pin:
        return twiml(f'<Gather input="dtmf" numDigits="{len(pin)}" action="/voice/pin" method="POST" timeout="10">'
                     f'{await speak(t("call_pin"), cache=True)}</Gather>', "<Hangup/>")
    log.info("Eingehender Anruf (%s)", call.sid[-6:])
    return twiml(gather(await speak(_greeting(), cache=True)), "<Redirect method=\"POST\">/voice/turn</Redirect>")


@voice_app.post("/voice/pin")
async def pin_entered(request: Request) -> Response:
    form = await _form(request)
    if form is None:
        return _forbidden()
    call = _calls.get(form.get("CallSid", ""))
    if not call:
        return twiml("<Hangup/>")
    if hmac.compare_digest(form.get("Digits", ""), _e("VISION_CALL_PIN")):
        call.authed = True
        return twiml(gather(await speak(_greeting(), cache=True)))
    call.pin_tries += 1
    if call.pin_tries >= 2:
        return twiml(_say(t("call_pin_wrong")), "<Hangup/>")
    pin = _e("VISION_CALL_PIN")
    return twiml(f'<Gather input="dtmf" numDigits="{len(pin)}" action="/voice/pin" method="POST" timeout="10">'
                 f'{await speak(t("call_pin"), cache=True)}</Gather>', "<Hangup/>")


@voice_app.post("/voice/turn")
async def turn(request: Request) -> Response:
    form = await _form(request)
    if form is None:
        return _forbidden()
    call = _calls.get(form.get("CallSid", ""))
    if not call or not call.authed:
        return twiml("<Hangup/>")
    text = (form.get("SpeechResult") or "").strip()
    if not text:
        call.empties += 1
        if call.empties >= 3:
            return twiml(await speak(t("call_bye"), cache=True), "<Hangup/>")
        return twiml(gather(await speak(t("call_still_there"), cache=True)))
    call.empties = 0
    if _is_bye(text):
        _calls.pop(call.sid, None)
        return twiml(await speak(t("call_bye"), cache=True), "<Hangup/>")
    from .agent import ask
    log.info("Anruf: %s", text[:80])
    call.waits = 0
    call.job = asyncio.create_task(ask(text, conv_id=call.conv, channel="phone"))
    return await _answer_or_wait(call)


@voice_app.post("/voice/wait")
async def wait(request: Request) -> Response:
    form = await _form(request)
    if form is None:
        return _forbidden()
    call = _calls.get(form.get("CallSid", ""))
    if not call or not call.job:
        return twiml(gather(await speak(t("call_still_there"), cache=True)))
    return await _answer_or_wait(call)


async def _answer_or_wait(call: Call, budget: float = 8.0) -> Response:
    assert call.job is not None
    try:
        text, _ = await asyncio.wait_for(asyncio.shield(call.job), timeout=budget)
    except asyncio.TimeoutError:
        call.waits += 1
        if call.waits > 8:  # über eine Minute: Antwort kommt später als Nachricht
            job = call.job
            call.job = None
            job.add_done_callback(lambda j: _deliver_late(j))
            return twiml(gather(await speak(t("call_slow"), cache=True)))
        filler = await speak(t("call_moment"), cache=True) if call.waits == 1 else '<Pause length="1"/>'
        return twiml(filler, '<Redirect method="POST">/voice/wait</Redirect>')
    except Exception as exc:  # noqa: BLE001
        log.error("Anruf-Antwort fehlgeschlagen: %s", exc)
        call.job = None
        return twiml(gather(await speak(t("call_error"), cache=True)))
    call.job = None
    return twiml(gather(await speak(text or t("call_error"))))


def _deliver_late(job: asyncio.Task[Any]) -> None:
    if job.cancelled() or job.exception():
        return
    text, _ = job.result()
    asyncio.get_event_loop().create_task(
        scheduler.notify({"type": "call_answer", "title": t("call_title"), "text": text, "no_call": True}))


@voice_app.post("/voice/outbound")
async def outbound(request: Request, m: str = "") -> Response:
    form = await _form(request)
    if form is None:
        return _forbidden()
    message, conv = _outbox.pop(m, ("", None))
    if not message:
        return twiml("<Hangup/>")
    sid = form.get("CallSid", secrets.token_hex(8))
    if conv:  # Rückfrage eines Auftrags: „ja“ am Telefon geht direkt an diesen Auftrag
        _calls[sid] = Call(sid=sid, conv=conv, authed=True)
        return twiml('<Pause length="1"/>', gather(await speak(message)))
    call = _new_call(sid, authed=True)
    from .memory import store
    store().add_message(call.conv, {"role": "assistant", "content": message})
    return twiml('<Pause length="1"/>', gather(await speak(message + " " + t("call_reply_q"))))


@voice_app.post("/voice/status")
async def status(request: Request) -> Response:
    form = await _form(request)
    if form is None:
        return _forbidden()
    if form.get("CallStatus") in {"completed", "busy", "failed", "no-answer", "canceled"}:
        call = _calls.pop(form.get("CallSid", ""), None)
        if call and call.job and not call.job.done():
            call.job.add_done_callback(lambda j: _deliver_late(j))
    return Response(status_code=204)


# ---------------------------------------------------------------------------- Twilio-API
async def _twilio(method: str, path: str, data: dict[str, str] | None = None,
                  params: dict[str, str] | None = None) -> dict[str, Any]:
    sid, token = _e("TWILIO_ACCOUNT_SID"), _e("TWILIO_AUTH_TOKEN")
    async with httpx.AsyncClient(timeout=20, auth=(sid, token)) as c:
        r = await c.request(method, f"{API}/Accounts/{sid}{path}", data=data, params=params)
    if r.status_code >= 400:
        try:
            msg = r.json().get("message", r.text)
        except ValueError:
            msg = r.text
        raise RuntimeError(f"Twilio {r.status_code}: {msg}")
    return r.json()


_recent_calls: deque[float] = deque()


async def call_owner(message: str, conv_id: str | None = None) -> str:
    """Ruft den Besitzer an und sagt `message`. Danach kann er direkt antworten (wenn der Tunnel läuft)."""
    if not configured():
        return t("call_not_configured")
    now = time.time()
    while _recent_calls and now - _recent_calls[0] > 3600:
        _recent_calls.popleft()
    limit = int(_e("VISION_CALL_MAX_PER_HOUR", "4") or 4)
    if len(_recent_calls) >= limit:
        return t("call_limit", n=limit)
    data = {"To": owner_numbers()[0], "From": norm(_e("TWILIO_NUMBER")), "Timeout": "30"}
    base = public_url()
    if base and _running:
        mid = secrets.token_urlsafe(10)
        _outbox[mid] = (message, conv_id)
        data["Url"] = f"{base}/voice/outbound?m={mid}"
        data["StatusCallback"] = f"{base}/voice/status"
    else:  # ohne Tunnel: nur ansagen (zweimal), keine Antwort möglich
        data["Twiml"] = f'<Response><Pause length="1"/>{_say(message)}<Pause length="1"/>{_say(message)}</Response>'
    try:
        res = await _twilio("POST", "/Calls.json", data=data)
    except Exception as exc:  # noqa: BLE001
        log.error("Anruf fehlgeschlagen: %s", exc)
        return t("call_failed", e=str(exc)[:200])
    _recent_calls.append(now)
    log.info("Rufe an (%s)", res.get("sid", "")[-6:])
    return t("call_started")


async def configure_number() -> bool:
    """Stellt die Twilio-Nummer automatisch auf die aktuelle Tunnel-Adresse um."""
    base = public_url()
    if not base or _e("VISION_CALL_AUTOCONFIG", "1") == "0":
        return False
    try:
        found = await _twilio("GET", "/IncomingPhoneNumbers.json", params={"PhoneNumber": norm(_e("TWILIO_NUMBER"))})
        nums = found.get("incoming_phone_numbers") or []
        if not nums:
            log.error("Twilio-Nummer %s nicht in diesem Konto gefunden", _e("TWILIO_NUMBER"))
            return False
        await _twilio("POST", f"/IncomingPhoneNumbers/{nums[0]['sid']}.json", data={
            "VoiceUrl": f"{base}/voice/incoming", "VoiceMethod": "POST",
            "StatusCallback": f"{base}/voice/status", "StatusCallbackMethod": "POST"})
    except Exception as exc:  # noqa: BLE001
        log.error("Twilio-Nummer konnte nicht eingestellt werden: %s", exc)
        return False
    log.info("Telefon bereit: %s → %s", _e("TWILIO_NUMBER"), base)
    return True


# ---------------------------------------------------------------------------- Rückrufe
_last_live_call = 0.0


def reminder_policy() -> str:
    return (_e("VISION_CALL_REMINDERS", "marked") or "marked").lower()


async def _on_event(event: dict[str, Any]) -> None:
    global _last_live_call
    if event.get("no_call"):
        return
    from .missions import quiet_now
    kind = event.get("type")
    if kind == "reminder":
        pol = reminder_policy()
        # „Ruf mich um 6 an“ gilt immer – automatische Anrufe nicht in der Ruhezeit
        if (pol == "marked" and event.get("call")) or (pol == "all" and (event.get("call") or not quiet_now())):
            await call_owner(t("call_reminder", v=event.get("text", "")))
    elif kind == "live" and event.get("urgent") and _e("VISION_CALL_ON_LIVE", "urgent") == "urgent":
        if time.time() - _last_live_call > 900 and not quiet_now():
            _last_live_call = time.time()
            await call_owner(t("call_live", v=event.get("text", "")))
    elif kind == "mission" and event.get("urgent") and not quiet_now():
        await call_owner(t("call_mission", m=event.get("title", "").lstrip("⚙ "), v=event.get("text", "")))


# ---------------------------------------------------------------------------- Start
_running = False


async def run() -> None:
    """Telefon-Server (nur Telefon-Routen, lokal) + Tunnel + automatische Twilio-Einstellung."""
    global _running
    import uvicorn
    scheduler.add_notifier(_on_event)
    cfg = uvicorn.Config(voice_app, host="127.0.0.1", port=call_port(), log_level="warning",
                         access_log=False, lifespan="off")
    server = uvicorn.Server(cfg)
    task = asyncio.create_task(server.serve())
    _running = True
    try:
        if _e("VISION_PUBLIC_URL"):
            await configure_number()
        elif _e("VISION_CALL_TUNNEL", "auto") != "off":
            from .tunnel import quick_tunnel

            async def got(url: str) -> None:
                set_public_url(url)
                await asyncio.sleep(3)  # neue Adresse kurz ankommen lassen
                await configure_number()
            await quick_tunnel(call_port(), got)
        await task
    finally:
        _running = False
        server.should_exit = True


def status_info() -> dict[str, Any]:
    return {"configured": configured(), "number": _e("TWILIO_NUMBER"), "public_url": public_url(),
            "owner": [n[:5] + "…" + n[-2:] for n in owner_numbers()], "running": _running,
            "reminders": reminder_policy(), "live": _e("VISION_CALL_ON_LIVE", "urgent"),
            "pin": bool(_e("VISION_CALL_PIN"))}
