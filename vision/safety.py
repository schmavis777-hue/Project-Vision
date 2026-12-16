"""Sicherheit: Geheimnisse schwärzen, Aktionsprotokoll, Bestätigungserkennung."""

from __future__ import annotations

import json
import re
import time
from typing import Any

from .config import settings

_PATTERNS = [
    (re.compile(r"\b(sk-[A-Za-z0-9_\-]{16,}|sk-or-[A-Za-z0-9\-]{16,}|nvapi-[A-Za-z0-9_\-]{16,}|"
                r"gsk_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_\-]{30,}|ghp_[A-Za-z0-9]{30,}|xox[abp]-[A-Za-z0-9\-]{10,})\b"),
     "[API-KEY]"),
    (re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b"), "[IBAN]"),
    (re.compile(r"(?i)\b(otp|code|pin|tan|verification code|bestätigungscode|passwort|password)\b"
                r"([^\d\n]{0,20})(\d{4,8})\b"), r"\1\2[CODE]"),
    (re.compile(r"(?i)(password|passwort|pwd)\s*[:=]\s*\S+"), r"\1: [GESCHWÄRZT]"),
]


_CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")


def _luhn(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
        alt = not alt
    return total % 10 == 0


def _card(m: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", m.group(0))
    return "[KARTENNUMMER]" if 13 <= len(digits) <= 19 and _luhn(digits) else m.group(0)


def redact(text: str) -> str:
    """Entfernt Geheimnisse aus Werkzeug-Ergebnissen, bevor sie ein Cloud-Modell sieht."""
    if not text:
        return text
    text = _CARD.sub(_card, text)
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


_YES = re.compile(
    r"^\s*(ja|jo|jap|klar|ok(ay)?|sicher|mach( es| das)?( bitte)?|los|bestätig\w*|senden|schick( es)?( ab)?|ausführen|tu es|"
    r"yes|yeah|yep|sure|go( ahead)?|do it|confirm\w*|send( it)?|haan?)\b[\s.!,]*(bitte|please|vision)?[\s.!]*$",
    re.I)
_NO = re.compile(r"^\s*(nein|nee|nö|stopp?|abbrechen|lass( es)?|nicht|no|nope|nah|cancel|don'?t)\b", re.I)


def is_yes(text: str) -> bool:
    return bool(_YES.match(text or ""))


def is_no(text: str) -> bool:
    return bool(_NO.match(text or ""))


def log_action(kind: str, detail: dict[str, Any]) -> None:
    path = settings.data_dir / "actions.jsonl"
    entry = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "kind": kind, **detail}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")


def recent_actions(limit: int = 50) -> list[dict[str, Any]]:
    path = settings.data_dir / "actions.jsonl"
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()[-limit:]
    out = []
    for line in reversed(lines):
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out
