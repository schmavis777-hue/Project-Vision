"""Sofort-Befehle ohne KI-Aufruf (~5 ms): Uhrzeit, Datum, Timer, Lautstärke, Medien, Apps öffnen.

Greift nur bei kurzen, eindeutigen Sätzen – alles andere geht an den Agenten.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Callable


_NUM = {"eine": 1, "einen": 1, "ein": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "zehn": 10, "fünfzehn": 15,
        "zwanzig": 20, "dreißig": 30, "halbe": 0.5, "one": 1, "two": 2, "three": 3, "five": 5, "ten": 10,
        "fifteen": 15, "twenty": 20, "thirty": 30}


def _clean(text: str) -> str:
    t = text.lower().strip()
    t = re.sub(r"^(hey |hallo |hello |hi |ok |okay )?(vision)[,!.]?\s*", "", t)
    return re.sub(r"[?!.,]+$", "", t).strip()


def _time(_: re.Match[str]) -> str:
    from .i18n import lang, t
    n = datetime.now()
    return t("time", v=f"{n:%H:%M}" if lang() == "de" else f"{n:%I:%M %p}".lstrip("0"))


def _date(_: re.Match[str]) -> str:
    from .i18n import DAYS, MONTHS, lang, t
    n, lg = datetime.now(), lang()
    if lg == "en":
        return t("date", v=f"{DAYS['en'][n.weekday()]}, {MONTHS['en'][n.month - 1]} {n.day}, {n.year}")
    return t("date", v=f"{DAYS['de'][n.weekday()]}, der {n.day}. {MONTHS['de'][n.month - 1]} {n.year}")


def _timer(m: re.Match[str]) -> str:
    from .memory import store
    import time
    raw = m.group("n")
    n = float(raw.replace(",", ".")) if re.match(r"[\d,.]+$", raw) else _NUM.get(raw, 0)
    unit = m.group("u")
    minutes = n * (60 if unit.startswith(("stund", "hour")) else 1 / 60 if unit.startswith(("sek", "sec")) else 1)
    if minutes <= 0:
        return ""
    from .i18n import t
    store().add_reminder(t("timer_done"), time.time() + minutes * 60)
    return t("timer", v=f"{raw} {unit}")


def _media(action: str, steps: int = 1) -> Callable[[re.Match[str]], str]:
    def run(_: re.Match[str]) -> str:
        from .tools.pc import media_control
        try:
            media_control(action, steps)  # type: ignore[arg-type]
        except Exception:  # noqa: BLE001
            return ""
        from .i18n import t
        return t({"play_pause": "play", "next": "next", "previous": "prev", "volume_up": "vol_up",
                  "volume_down": "vol_down", "mute": "mute"}[action])
    return run


def _open(m: re.Match[str]) -> str:
    from .tools.pc import open_app
    name = m.group("app").strip()
    if len(name.split()) > 3:
        return ""
    open_app(name)
    from .i18n import t
    return t("opening", v=name)


_RULES: list[tuple[re.Pattern[str], Callable[[re.Match[str]], str]]] = [
    (re.compile(r"^(wie ?viel uhr (ist es|haben wir)( gerade| jetzt)?|wie spät ist es( gerade| jetzt)?|uhrzeit|"
                r"what time is it|what'?s the time)$"), _time),
    (re.compile(r"^(welcher tag ist (heute|es)|welches datum (ist )?heute|was ist heute für ein tag|datum|"
                r"den wievielten haben wir( heute)?|what'?s the date( today)?|what day is it( today)?)$"), _date),
    (re.compile(r"^(stell(e)? (einen |mir einen )?)?timer (auf |für |for )?(?P<n>[\d,.]+|\w+) "
                r"(?P<u>sekunden?|minuten?|min|stunden?|seconds?|minutes?|hours?)$"), _timer),
    (re.compile(r"^(set a )?timer (for )?(?P<n>[\d.]+|\w+) (?P<u>seconds?|minutes?|hours?)$"), _timer),
    (re.compile(r"^(lauter|mach lauter|volume up|louder|turn it up)$"), _media("volume_up", 5)),
    (re.compile(r"^(leiser|mach leiser|volume down|quieter|turn it down)$"), _media("volume_down", 5)),
    (re.compile(r"^(stumm|ton aus|mute|unmute)$"), _media("mute")),
    (re.compile(r"^(pause|pausieren|stopp? die musik|weiter ?spielen|play|resume|abspielen|pause (the )?music|stop (the )?music)$"), _media("play_pause")),
    (re.compile(r"^(nächster (song|titel)|nächstes lied|skip|next( song| track)?)$"), _media("next")),
    (re.compile(r"^(vorheriger (song|titel)|letztes lied|previous( song| track)?)$"), _media("previous")),
    (re.compile(r"^(öffne|starte|open|launch) (?P<app>[\w .\-]+)$"), _open),
]


def try_instant(text: str) -> str | None:
    t = _clean(text)
    if not t or len(t.split()) > 8:
        return None
    for pattern, handler in _RULES:
        m = pattern.match(t)
        if m:
            reply = handler(m)
            return reply or None
    return None
