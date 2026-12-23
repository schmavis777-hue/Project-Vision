"""Aufträge: Vision arbeitet selbstständig – auch wenn du schläfst.

* Ein Auftrag ist eine Aufgabe mit Zeitplan: „Jeden Morgen um 7 meine Mails
  sichten und wichtige zusammenfassen“, „Jede Stunde prüfen, ob die Webseite
  läuft“, „Werktags um 17 Uhr einen Tagesbericht“.
* Herzschlag (optional): alle X Minuten geht Vision die Checkliste in
  ``~/.vision/HEARTBEAT.md`` durch und meldet sich nur, wenn etwas wichtig ist.
* Ergebnisse landen im Arbeitsprotokoll. Je nach Wichtigkeit bleibt Vision
  still, schickt eine Nachricht – oder ruft an.
* Will ein Auftrag etwas Riskantes tun (Mail senden, Datei schreiben …), fragt
  Vision dich zuerst: per Anruf („Soll ich …? Sag ja oder nein“), im HUD oder
  per Telegram („ja 7“). Ohne dein Ja passiert nichts.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from datetime import datetime, timedelta
from typing import Any

from . import scheduler
from .i18n import L, t
from .memory import store
from .tools import tool

log = logging.getLogger("vision.missions")

MIN_INTERVAL = 15  # Minuten
_running: dict[int, asyncio.Task[Any]] = {}
_runs_today: list[float] = []

_DAYS = {
    0: r"mo|mon|montag|montags|monday|mondays", 1: r"di|tue|dienstag|dienstags|tuesday|tuesdays",
    2: r"mi|wed|mittwoch|mittwochs|wednesday|wednesdays", 3: r"do|thu|donnerstag|donnerstags|thursday|thursdays",
    4: r"fr|fri|freitag|freitags|friday|fridays", 5: r"sa|sat|samstag|samstags|saturday|saturdays",
    6: r"so|sun|sonntag|sonntags|sunday|sundays"}


# ---------------------------------------------------------------------------- Zeitplan
def parse_schedule(text: str) -> str:
    """Freier Text → feste Form. Beispiele:
    'täglich 07:00' → 'daily 07:00' · 'werktags 8:30' → 'weekdays 08:30' · 'alle 2 stunden' → 'every 120'
    'stündlich' → 'every 60' · 'mo,mi 09:00' → 'days 0,2 09:00' · 'einmal 2026-12-24 10:00' → 'once 2026-12-24 10:00'
    """
    s = (text or "").strip().lower()
    hm = re.search(r"(\d{1,2})[:.h](\d{2})", s) or re.search(r"\b(\d{1,2})\s*uhr\b", s)
    clock = f"{int(hm.group(1)):02d}:{int(hm.group(2)) if hm.lastindex and hm.lastindex > 1 else 0:02d}" if hm else ""
    if re.search(r"\b(stündlich|hourly|jede stunde|every hour)\b", s):
        return "every 60"
    m = re.search(r"(?:alle|every)\s+(\d+)\s*(m|min|minuten|minutes|h|std|stunden|hours?)\b", s)
    if m:
        n = int(m.group(1)) * (60 if m.group(2).startswith(("h", "std", "stu")) else 1)
        return f"every {max(MIN_INTERVAL, n)}"
    m = re.match(r"every\s+(\d+)$", s)
    if m:
        return f"every {max(MIN_INTERVAL, int(m.group(1)))}"
    m = re.search(r"(\d{4}-\d{2}-\d{2})", s)
    if m and re.search(r"\b(once|einmal|am)\b", s) or (m and clock):
        return f"once {m.group(1)} {clock or '09:00'}"  # type: ignore[union-attr]
    if re.search(r"\b(werktags|weekdays|wochentags|mo-fr)\b", s):
        return f"weekdays {clock or '08:00'}"
    days = [d for d, rx in _DAYS.items() if re.search(rf"(?<![\w-])({rx})(?![\w-])", s)]
    if days and not re.search(r"\b(täglich|daily|jeden tag|every day)\b", s):
        default = "18:00" if re.search(r"abend|evening", s) else "09:00"
        return f"days {','.join(str(d) for d in sorted(set(days)))} {clock or default}"
    if clock or re.search(r"\b(täglich|daily|jeden tag|every day|morgens|abends)\b", s):
        if not clock:
            clock = "18:00" if "abend" in s else "07:00"
        return f"daily {clock}"
    raise ValueError(L(f"Zeitplan nicht verstanden: '{text}'. Beispiele: 'täglich 07:00', 'werktags 17:30', "
                       "'alle 2 Stunden', 'mo,do 09:00', 'einmal 2026-12-24 10:00'",
                       f"Schedule not understood: '{text}'. Examples: 'daily 07:00', 'weekdays 17:30', "
                       "'every 2 hours', 'mon,thu 09:00', 'once 2026-12-24 10:00'"))


def next_run(schedule: str, after: float) -> float | None:
    parts = schedule.split()
    kind = parts[0]
    now = datetime.fromtimestamp(after)
    if kind == "every":
        return after + int(parts[1]) * 60
    if kind == "once":
        ts = datetime.strptime(f"{parts[1]} {parts[2]}", "%Y-%m-%d %H:%M").timestamp()
        return ts if ts > after else None
    hh, mm = map(int, parts[-1].split(":"))
    days = {"daily": set(range(7)), "weekdays": {0, 1, 2, 3, 4}}.get(kind) or {int(d) for d in parts[1].split(",")}
    cand = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    for _ in range(9):
        if cand.timestamp() > after and cand.weekday() in days:
            return cand.timestamp()
        cand += timedelta(days=1)
    return None


def describe_schedule(schedule: str) -> str:
    p = schedule.split()
    names = L("Mo Di Mi Do Fr Sa So", "Mon Tue Wed Thu Fri Sat Sun").split()
    if p[0] == "every":
        n = int(p[1])
        return L(f"alle {n // 60} Std." if n % 60 == 0 else f"alle {n} Min.",
                 f"every {n // 60} h" if n % 60 == 0 else f"every {n} min")
    if p[0] == "daily":
        return L(f"täglich {p[1]}", f"daily {p[1]}")
    if p[0] == "weekdays":
        return L(f"werktags {p[1]}", f"weekdays {p[1]}")
    if p[0] == "days":
        return " ".join(names[int(d)] for d in p[1].split(",")) + f" {p[2]}"
    return L(f"einmal {p[1]} {p[2]}", f"once {p[1]} {p[2]}")


# ---------------------------------------------------------------------------- Ruhezeit, Grenzen
def quiet_now(now: datetime | None = None) -> bool:
    """VISION_QUIET_HOURS=22-7 → in dieser Zeit ruft Vision nicht von selbst an."""
    raw = os.environ.get("VISION_QUIET_HOURS", "22-7").strip()
    m = re.match(r"(\d{1,2})\s*-\s*(\d{1,2})$", raw)
    if not m:
        return False
    a, b = int(m.group(1)), int(m.group(2))
    h = (now or datetime.now()).hour
    return (a <= h < b) if a < b else (h >= a or h < b)


def _budget_ok() -> bool:
    limit = int(os.environ.get("VISION_MISSIONS_PER_DAY", "60") or 60)
    now = time.time()
    _runs_today[:] = [x for x in _runs_today if now - x < 86400]
    return len(_runs_today) < limit


# ---------------------------------------------------------------------------- Ausführen
_TAG = re.compile(r"\[(STILL|MELDEN|DRINGEND|QUIET|REPORT|URGENT)\]\s*$", re.I)


def split_tag(text: str) -> tuple[str, str]:
    text = (text or "").strip()
    m = _TAG.search(text)
    if not m:
        return text, "report"
    level = {"still": "quiet", "quiet": "quiet", "melden": "report", "report": "report",
             "dringend": "urgent", "urgent": "urgent"}[m.group(1).lower()]
    return text[:m.start()].strip(), level


def _mission_prompt(m: dict[str, Any]) -> str:
    task = m["task"]
    if m.get("kind") == "heartbeat":
        from .config import HOME
        try:
            task = (HOME / "HEARTBEAT.md").read_text(encoding="utf-8")
        except OSError:
            task = t("heartbeat_default")
    m = {**m, "task": task}
    prev = store().worklog(source=f"mission:{m['id']}", limit=3)
    earlier = "\n".join(f"- {datetime.fromtimestamp(e['ts']):%d.%m. %H:%M}: {e['text'][:300]}" for e in prev)
    return t("mission_run", title=m["title"], task=m["task"], earlier=earlier or "-")


async def run_mission(m: dict[str, Any]) -> dict[str, Any]:
    """Führt einen Auftrag einmal aus und entscheidet: still / melden / anrufen / Freigabe nötig."""
    from .agent import agent
    cid = f"mission-{m['id']}"
    s = store()
    s.ensure_conversation(cid)
    s.set_title(cid, f"⚙ {m['title']}")
    text, summaries, awaiting, error = "", [], False, ""
    async for ev in agent.run(cid, _mission_prompt(m), channel="mission"):
        if ev["type"] == "approval":
            summaries = ev.get("summaries", [])
        elif ev["type"] == "done":
            text, awaiting = ev.get("text", ""), bool(ev.get("awaiting_approval"))
        elif ev["type"] == "error":
            error = ev.get("text", "")
    s.mission_ran(m["id"])
    if error:
        eid = s.log_work(f"mission:{m['id']}", m["title"], error, "error")
        await scheduler.notify({"type": "mission", "title": m["title"], "text": "⚠ " + error, "silent": True})
        return {"level": "error", "text": error, "id": eid}
    if awaiting:
        return await request_approval(m["title"], cid, summaries, source=f"mission:{m['id']}")
    body, level = split_tag(text)
    eid = s.log_work(f"mission:{m['id']}", m["title"], body, level)
    if level != "quiet":
        await scheduler.notify({"type": "mission", "title": "⚙ " + m["title"], "text": body, "id": eid,
                                "urgent": level == "urgent"})
    return {"level": level, "text": body, "id": eid}


async def request_approval(title: str, cid: str, summaries: list[str], source: str = "") -> dict[str, Any]:
    """Ein Auftrag braucht dein Ja → Protokoll + Nachricht + (wenn eingerichtet) Anruf."""
    what = "; ".join(x.split("\n")[0] for x in summaries) or title
    s = store()
    eid = s.log_work(source or "approval", title, what, "approval", conv=cid)
    await scheduler.notify({"type": "approval", "title": t("approval_title", v=title), "id": eid, "conv": cid,
                            "text": t("approval_text", v=what, n=eid), "no_call": True})
    from . import telephony
    if telephony.configured() and os.environ.get("VISION_CALL_APPROVALS", "on") != "off" and not quiet_now():
        await telephony.call_owner(t("call_approval", m=title, v=what), conv_id=cid)
    return {"level": "approval", "text": what, "id": eid}


async def answer_approval(entry_id: int, yes: bool) -> str:
    """Antwort auf eine Freigabe-Anfrage (HUD-Knopf, Telegram „ja 7“)."""
    from .agent import ask
    s = store()
    e = s.work_entry(entry_id)
    if not e or e["level"] != "approval" or not e.get("conv"):
        return L("Diese Anfrage gibt es nicht (mehr).", "This request doesn't exist (any more).")
    s.update_work(entry_id, level="approved" if yes else "declined")
    if not s.get_pending(e["conv"], max_age=7 * 86400):
        return L("Die Anfrage ist abgelaufen.", "The request has expired.")
    reply, _ = await ask(L("Ja", "Yes") if yes else L("Nein", "No"), conv_id=e["conv"], channel="mission")
    body, level = split_tag(reply)
    s.log_work(e["source"], e["title"], body, "report" if yes else "quiet")
    return body


async def tick(now: float | None = None) -> int:
    now = now or time.time()
    started = 0
    for m in store().missions(enabled_only=True):
        if m["next_run"] and m["next_run"] <= now and m["id"] not in _running:
            if not _budget_ok():
                log.warning("Tageslimit für Aufträge erreicht (VISION_MISSIONS_PER_DAY)")
                break
            nxt = next_run(m["schedule"], now)
            store().update_mission(m["id"], next_run=nxt or 0, enabled=1 if nxt else 0)
            _runs_today.append(now)
            task = asyncio.create_task(_safe_run(m))
            _running[m["id"]] = task
            task.add_done_callback(lambda _t, i=m["id"]: _running.pop(i, None))
            started += 1
    return started


async def _safe_run(m: dict[str, Any]) -> None:
    try:
        await asyncio.wait_for(run_mission(m), timeout=600)
    except Exception as exc:  # noqa: BLE001
        log.error("Auftrag %s fehlgeschlagen: %s", m["title"], exc)
        store().log_work(f"mission:{m['id']}", m["title"], str(exc)[:500], "error")


def ensure_heartbeat() -> None:
    """VISION_HEARTBEAT_MINUTES=30 → eingebauter Auftrag „Herzschlag“ mit HEARTBEAT.md."""
    from .config import HOME
    minutes = int(os.environ.get("VISION_HEARTBEAT_MINUTES", "0") or 0)
    s = store()
    hb = next((m for m in s.missions() if m["kind"] == "heartbeat"), None)
    if minutes <= 0:
        if hb and hb["enabled"]:
            s.update_mission(hb["id"], enabled=0)
        return
    path = HOME / "HEARTBEAT.md"
    if not path.exists():
        path.write_text(t("heartbeat_default"), encoding="utf-8")
    sched = f"every {max(MIN_INTERVAL, minutes)}"
    task = "HEARTBEAT.md"
    if hb:
        s.update_mission(hb["id"], schedule=sched, enabled=1, task=task)
    else:
        s.add_mission(L("Herzschlag", "Heartbeat"), task, sched, next_run(sched, time.time()) or 0, kind="heartbeat")


async def run_forever() -> None:
    ensure_heartbeat()
    while True:
        try:
            await tick()
        except Exception as exc:  # noqa: BLE001
            log.error("Auftrags-Fehler: %s", exc)
        await asyncio.sleep(20)


# ---------------------------------------------------------------------------- Werkzeuge
@tool(summary=lambda a: f"{L('Neuer Auftrag', 'New job')}: {a.get('title')} ({a.get('schedule')})")
def create_mission(title: str, task: str, schedule: str) -> str:
    """Legt einen AUFTRAG an, den Vision selbstständig nach Zeitplan erledigt (auch nachts, ohne Nachfrage) –
    z. B. „jeden Morgen um 7 meine Mails sichten“, „jede Stunde prüfen, ob meine Webseite erreichbar ist“,
    „werktags 17:30 Tagesbericht“. Für eine einmalige Erinnerung stattdessen set_reminder.

    Args:
        title: Kurzer Name, z. B. "Mails sichten"
        task: Genaue Anweisung, was Vision jedes Mal tun soll und wann es sich melden/anrufen soll
        schedule: Zeitplan, z. B. "täglich 07:00", "werktags 17:30", "alle 2 Stunden", "mo,do 09:00", "einmal 2026-12-24 10:00"
    """
    try:
        sched = parse_schedule(schedule)
    except ValueError as exc:
        return f"Fehler: {exc}"
    first = next_run(sched, time.time())
    if not first:
        return L("Fehler: Dieser Zeitpunkt liegt in der Vergangenheit.", "Error: that time is in the past.")
    mid = store().add_mission(title.strip()[:80], task.strip(), sched, first)
    return L(f"Auftrag #{mid} „{title}“ angelegt – {describe_schedule(sched)}, zuerst am "
             f"{datetime.fromtimestamp(first):%d.%m. um %H:%M}.",
             f"Job #{mid} “{title}” created – {describe_schedule(sched)}, first on "
             f"{datetime.fromtimestamp(first):%d %b at %H:%M}.")


@tool
def list_missions() -> list[str] | str:
    """Zeigt alle Aufträge (was Vision selbstständig erledigt) mit Zeitplan und nächster Ausführung."""
    out = []
    for m in store().missions():
        nxt = datetime.fromtimestamp(m["next_run"]).strftime("%d.%m. %H:%M") if m["next_run"] else "-"
        state = "" if m["enabled"] else L(" (pausiert)", " (paused)")
        out.append(f"#{m['id']} {m['title']} – {describe_schedule(m['schedule'])}, {L('nächster', 'next')}: {nxt}{state}")
    return out or L("Keine Aufträge.", "No jobs.")


@tool
def change_mission(mission_id: int, action: str) -> str:
    """Pausiert, startet, löscht oder führt einen Auftrag sofort aus.

    Args:
        mission_id: Nummer des Auftrags (siehe list_missions)
        action: "pause", "resume", "delete" oder "run_now"
    """
    s = store()
    m = s.mission(mission_id)
    if not m:
        return L("Fehler: Auftrag nicht gefunden.", "Error: job not found.")
    if action == "delete":
        s.delete_mission(mission_id)
        return L(f"Auftrag #{mission_id} gelöscht.", f"Job #{mission_id} deleted.")
    if action == "pause":
        s.update_mission(mission_id, enabled=0)
        return L(f"Auftrag #{mission_id} pausiert.", f"Job #{mission_id} paused.")
    if action in {"resume", "run_now"}:
        nxt = time.time() - 1 if action == "run_now" else next_run(m["schedule"], time.time())
        s.update_mission(mission_id, enabled=1, next_run=nxt or 0)
        return L(f"Auftrag #{mission_id} läuft gleich.", f"Job #{mission_id} will run shortly.") \
            if action == "run_now" else L(f"Auftrag #{mission_id} wieder aktiv.", f"Job #{mission_id} active again.")
    return L("Fehler: action muss pause, resume, delete oder run_now sein.",
             "Error: action must be pause, resume, delete or run_now.")


@tool
def work_report(hours: int = 24) -> list[str] | str:
    """Was Vision und sein Team in den letzten Stunden selbstständig erledigt haben (Arbeitsprotokoll).

    Args:
        hours: Zeitraum in Stunden (Standard 24)
    """
    since = time.time() - max(1, hours) * 3600
    rows = [e for e in store().worklog(limit=60) if e["ts"] >= since]
    icon = {"report": "•", "urgent": "‼", "approval": "?", "approved": "✓", "declined": "✕", "error": "⚠",
            "quiet": "·"}
    return [f"{icon.get(e['level'], '•')} {datetime.fromtimestamp(e['ts']):%d.%m. %H:%M} {e['title']}: {e['text'][:400]}"
            for e in reversed(rows)] or L("Nichts erledigt in diesem Zeitraum.", "Nothing done in this period.")
