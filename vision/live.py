"""Live-Modus: Vision schaut mit und meldet sich von selbst, wenn es etwas Hilfreiches sieht.

* Nimmt alle paar Sekunden ein kleines Vorschaubild auf und vergleicht es mit dem
  letzten. Nur wenn sich der Bildschirm wirklich verändert hat (oder lange nichts
  passiert ist), wird ein Bild an das Vision-Modell geschickt → schont Gratis-Limits.
* Das Modell entscheidet, ob es sich lohnt, dich anzusprechen (Fehlermeldung,
  Bug im Code, besserer Schachzug, Phishing-Verdacht …). Sonst bleibt es still.
* Die letzte Beschreibung des Bildschirms fließt in jede Antwort ein: „Was meinst
  du dazu?“ funktioniert also ohne Erklärung, worum es geht.
* Schaltet sich nach einer Stunde von selbst aus (VISION_LIVE_MAX_MIN).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from collections import deque
from typing import Any, Callable

from . import llm, scheduler
from .config import settings
from .i18n import L, t
from .tools import tool

log = logging.getLogger("vision.live")

MIN_INTERVAL = 4
MAX_CALLS_PER_HOUR = int(os.environ.get("VISION_LIVE_MAX_CALLS", "90") or 90)


def _thumb_default() -> list[int] | None:
    """32×18 Graustufen-Vorschau des Bildschirms (sehr schnell, bleibt lokal)."""
    try:
        import mss
        from PIL import Image
    except ImportError:
        return None
    with mss.mss() as sct:
        shot = sct.grab(sct.monitors[1])
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    return list(img.convert("L").resize((32, 18)).getdata())


def _diff(a: list[int] | None, b: list[int] | None) -> float:
    if not a or not b or len(a) != len(b):
        return 1.0
    return sum(abs(x - y) for x, y in zip(a, b)) / (255 * len(a))


class LiveWatcher:
    def __init__(self, thumb: Callable[[], list[int] | None] = _thumb_default,
                 capture: Callable[[], str] | None = None) -> None:
        self.thumb = thumb
        self.capture = capture
        self.on = False
        self.goal = ""
        self.interval = 8
        self.started = 0.0
        self.summary = ""
        self.summary_at = 0.0
        self.hints: deque[str] = deque(maxlen=8)
        self.calls: deque[float] = deque()
        self._task: asyncio.Task[None] | None = None
        self._last_thumb: list[int] | None = None
        self._last_analysis = 0.0

    # ------------------------------------------------------------------ Steuerung
    def status(self) -> dict[str, Any]:
        return {"on": self.on, "goal": self.goal, "interval": self.interval,
                "minutes": round((time.time() - self.started) / 60, 1) if self.on else 0,
                "summary": self.summary, "hints": list(self.hints)}

    async def start(self, goal: str = "", interval: int = 8) -> dict[str, Any]:
        if os.environ.get("VISION_SCREEN_CLOUD", "1") == "0" and not settings.ollama_vision_model:
            raise RuntimeError("Bildschirm darf nicht in die Cloud (VISION_SCREEN_CLOUD=0), aber kein lokales "
                               "Vision-Modell eingestellt (VISION_OLLAMA_VISION_MODEL).")
        from .remote import hub, role
        if role() == "server" and self.thumb is _thumb_default:
            if not hub.connected():
                raise RuntimeError(L("Der PC ist gerade nicht verbunden.", "The PC is not connected right now."))
        elif self.thumb() is None:
            raise RuntimeError("Für den Live-Modus bitte installieren: pip install mss pillow")
        self.goal = goal.strip()
        self.interval = max(MIN_INTERVAL, int(interval or 8))
        if not self.on:
            self.on = True
            self.started = time.time()
            self.hints.clear()
            self._last_thumb = None
            self._last_analysis = 0.0
            self._task = asyncio.create_task(self._loop())
        await scheduler.notify({"type": "live_state", "on": True, "goal": self.goal, "silent": True})
        return self.status()

    async def stop(self, reason: str = "") -> dict[str, Any]:
        was_on = self.on
        self.on = False
        if self._task and not self._task.done() and self._task is not asyncio.current_task():
            self._task.cancel()
        self.summary = ""
        if was_on:
            await scheduler.notify({"type": "live_state", "on": False, "reason": reason, "silent": True})
        return self.status()

    # ------------------------------------------------------------------ Schleife
    async def _loop(self) -> None:
        max_min = float(os.environ.get("VISION_LIVE_MAX_MIN", "60") or 60)
        try:
            while self.on:
                await asyncio.sleep(self.interval)
                if time.time() - self.started > max_min * 60:
                    await self.stop("Zeitlimit erreicht")
                    await scheduler.notify({"type": "live", "title": t("live_ended"),
                                            "text": t("live_ended_text", m=int(max_min))})
                    return
                await self.tick()
        except asyncio.CancelledError:
            pass
        except Exception as exc:  # noqa: BLE001
            log.error("Live-Modus-Fehler: %s", exc)
            await self.stop(str(exc))

    async def tick(self, now: float | None = None) -> str | None:
        """Ein Durchgang. Gibt den gemeldeten Hinweis zurück (oder None)."""
        now = now or time.time()
        thumb = await self._get_thumb()
        changed = _diff(thumb, self._last_thumb) > 0.02
        stale = now - self._last_analysis > 90
        if not changed and not stale:
            return None
        while self.calls and now - self.calls[0] > 3600:
            self.calls.popleft()
        if len(self.calls) >= MAX_CALLS_PER_HOUR:
            return None
        self._last_thumb = thumb
        self._last_analysis = now
        self.calls.append(now)
        result = await self.analyze()
        if not result:
            return None
        if result.get("zusammenfassung"):
            self.summary = str(result["zusammenfassung"])[:400]
            self.summary_at = now
        msg = str(result.get("nachricht") or "").strip()
        if result.get("melden") and msg and not self._duplicate(msg):
            self.hints.append(msg)
            urgent = result.get("dringend")
            if isinstance(urgent, str):
                urgent = urgent.lower() in {"true", "ja", "yes"}
            await scheduler.notify({"type": "live", "title": t("live_title"), "text": msg, "urgent": bool(urgent)})
            return msg
        return None

    async def _get_thumb(self) -> list[int] | None:
        from .remote import hub, role
        if role() == "server" and self.thumb is _thumb_default:
            return await hub.call("_thumb", timeout=20)
        return await asyncio.to_thread(self.thumb)

    async def _get_screenshot(self) -> str:
        from .remote import hub, role
        if self.capture:
            return await asyncio.to_thread(self.capture)
        if role() == "server":
            return await hub.call("_screenshot", {"max_side": 1280}, timeout=30)
        from .tools.pc import screenshot_b64
        return await asyncio.to_thread(screenshot_b64, 1280)

    def _duplicate(self, msg: str) -> bool:
        words = set(re.findall(r"\w{4,}", msg.lower()))
        for old in self.hints:
            ow = set(re.findall(r"\w{4,}", old.lower()))
            if words and ow and len(words & ow) / len(words | ow) > 0.5:
                return True
        return False

    async def analyze(self) -> dict[str, Any] | None:
        img = await self._get_screenshot()
        earlier = "\n".join(f"- {h}" for h in self.hints) or "(noch keine)"
        prompt = (
            "Du bist Vision und schaust als hilfsbereiter Assistent auf den Bildschirm des Nutzers.\n"
            f"Worauf der Nutzer Wert legt: {self.goal or 'allgemein hilfreich sein'}.\n"
            f"Zuletzt gesehen: {self.summary or '(nichts)'}\n"
            f"Bereits gegebene Hinweise (NICHT wiederholen):\n{earlier}\n\n"
            "Melde dich NUR, wenn es dem Nutzer jetzt wirklich hilft, zum Beispiel: eine sichtbare "
            "Fehlermeldung oder Warnung, ein offensichtlicher Fehler im sichtbaren Code oder Text, etwas, "
            "das direkt zu seinem Ziel passt (z. B. ein besserer Zug, eine Lösung), ein Sicherheitsrisiko "
            "(Phishing, verdächtiger Link), eine Frist. Bei normalem Arbeiten, Lesen, Videos: melden=false.\n"
            f"Antworte NUR mit JSON, Texte auf {t('live_lang')}:\n"
            '{"zusammenfassung": "1 Satz: was gerade zu sehen ist", "melden": true|false, '
            '"nachricht": "max. 2 kurze Sätze, direkt und konkret", '
            '"dringend": true|false}\n'
            "dringend=true NUR bei echter Gefahr oder Eile: Sicherheitsrisiko (Phishing, Betrug), Datenverlust droht, "
            "kritischer Fehler bei laufender wichtiger Arbeit, Frist in den nächsten Minuten."
        )
        msgs = [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img}"}}]}]
        try:
            raw = await llm.complete(msgs, tier="vision", max_tokens=300, temperature=0.2)
        except llm.LLMError as exc:
            log.warning("Live-Analyse nicht möglich: %s", exc)
            return None
        m = re.search(r"\{.*\}", raw or "", re.S)
        if not m:
            return None
        try:
            data = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
        if isinstance(data.get("melden"), str):
            data["melden"] = data["melden"].lower() in {"true", "ja", "yes"}
        return data

    def context_line(self) -> str:
        """Für den System-Prompt: was der Nutzer gerade sieht."""
        if not self.on or not self.summary or time.time() - self.summary_at > 180:
            return ""
        return t("live_ctx", v=self.summary)


watcher = LiveWatcher()


# ---------------------------------------------------------------------------- Werkzeuge
@tool(summary=lambda a: f"{L('Live-Modus an', 'Live mode on')}: {a.get('goal') or L('allgemein', 'general')}")
async def start_live_mode(goal: str = "", interval_seconds: int = 8) -> str:
    """Startet den Live-Modus: Vision schaut regelmäßig auf den Bildschirm und meldet sich von selbst mit Hinweisen.
    Nutzen, wenn der Nutzer sagt „schau mit“, „pass auf meinen Bildschirm auf“, „hilf mir beim Spielen/Programmieren“.

    Args:
        goal: Worauf Vision achten soll, z. B. "Fehler in meinem Python-Code", "Schach – sag mir bessere Züge", "Phishing-Mails"
        interval_seconds: wie oft geschaut wird (mind. 4 Sekunden)
    """
    try:
        st = await watcher.start(goal, interval_seconds)
    except RuntimeError as exc:
        return f"Fehler: {exc}"
    return (f"Live-Modus läuft (alle {st['interval']} s, Ziel: {st['goal'] or 'allgemein'}). "
            "Sag „Live-Modus aus“ zum Beenden. Schaltet sich nach einer Stunde selbst ab.")


@tool
async def stop_live_mode() -> str:
    """Beendet den Live-Modus (Vision schaut nicht mehr mit)."""
    await watcher.stop("vom Nutzer")
    return "Live-Modus ist aus."
