"""Das Team: Vision ist der Chef, Spezialisten erledigen Teilaufgaben.

Wie bei „Jarvis führt andere Agenten“: Vision bekommt eine Aufgabe, gibt sie
mit ``delegate`` an den passenden Spezialisten weiter und fasst das Ergebnis
zusammen. Alle teilen sich EIN Gedächtnis (dieselbe Datenbank).

Spezialisten haben nur ihre eigenen Werkzeuge und dürfen nichts Riskantes tun
(senden, löschen, Code ausführen …). Sie bereiten vor – Vision führt aus und
fragt dafür wie immer nach deinem „Ja“.

Eigene Spezialisten: eine Datei ``~/.vision/agents/<name>.md``::

    ---
    beschreibung: Kümmert sich um meine YouTube-Kommentare
    werkzeuge: web_search, read_webpage, remember, recall
    modell: smart
    ---
    Du bist der Community-Manager von … (Rollenbeschreibung, so lang wie nötig)
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from . import llm, tools
from .config import HOME
from .i18n import L
from .memory import store
from .tools import tool

log = logging.getLogger("vision.team")

MAX_STEPS = 6


@dataclass
class Specialist:
    name: str
    description: str
    role: str
    tools: list[str] = field(default_factory=list)
    tier: str = "fast"
    custom: bool = False


def _builtin() -> list[Specialist]:
    return [
        Specialist("recherche", L("Recherchiert im Internet, vergleicht Quellen, fasst zusammen (mit Links).",
                                  "Researches the web, compares sources, summarises (with links)."),
                   L("Du bist der Recherche-Spezialist. Suche gründlich (mehrere Suchen, Quellen lesen), "
                     "prüfe Fakten gegen mehrere Quellen und liefere eine knappe, belegte Zusammenfassung mit Links.",
                     "You are the research specialist. Search thoroughly (several searches, read sources), check "
                     "facts against several sources and deliver a concise, sourced summary with links."),
                   ["web_search", "read_webpage", "get_weather", "get_time", "calculate", "recall", "remember"],
                   "smart"),
        Specialist("post", L("Liest E-Mails und Kalender, sortiert nach Wichtigkeit, entwirft Antworten.",
                             "Reads e-mail and calendar, sorts by importance, drafts replies."),
                   L("Du bist der Post- und Termin-Spezialist. Lies Mails und Termine, erkenne was wichtig oder "
                     "dringend ist, und ENTWIRF Antworten (vollständiger Text, Empfänger, Betreff). Du sendest "
                     "nie selbst – Vision schickt nach Freigabe.",
                     "You are the mail and calendar specialist. Read mail and appointments, spot what is important "
                     "or urgent, and DRAFT replies (full text, recipient, subject). You never send yourself – "
                     "Vision sends after approval."),
                   ["check_email", "calendar_events", "get_time", "recall", "remember", "read_file"], "fast"),
        Specialist("schreiber", L("Schreibt Texte, Briefe, Berichte, Posts – und legt Word-Dokumente an.",
                                  "Writes texts, letters, reports, posts – and creates Word documents."),
                   L("Du bist der Schreib-Spezialist. Schreibe fertige, gut formulierte Texte im Stil des Nutzers "
                     "(nutze das Gedächtnis). Längere Dokumente als Word-Datei anlegen.",
                     "You are the writing specialist. Write finished, well-phrased texts in the user's style (use "
                     "memory). Create longer documents as a Word file."),
                   ["create_word_document", "recall", "remember", "read_file", "web_search", "read_webpage"],
                   "smart"),
        Specialist("analyst", L("Wertet Dateien und Zahlen aus (Excel, CSV, PDF), rechnet, findet Trends.",
                                "Analyses files and numbers (Excel, CSV, PDF), calculates, finds trends."),
                   L("Du bist der Analyse-Spezialist. Lies die Daten, rechne nach (calculate), nenne die wichtigsten "
                     "Zahlen, Trends und Auffälligkeiten – knapp und mit konkreten Werten.",
                     "You are the analysis specialist. Read the data, calculate (calculate), name the key numbers, "
                     "trends and anomalies – briefly and with concrete values."),
                   ["list_files", "search_files", "read_file", "calculate", "recall", "remember", "web_search"],
                   "smart"),
    ]


def _parse_md(path: Path) -> Specialist | None:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None
    meta: dict[str, str] = {}
    body = raw
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", raw, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, _, v = line.partition(":")
                meta[k.strip().lower()] = v.strip()
        body = m.group(2)
    names = meta.get("werkzeuge") or meta.get("tools") or ""
    tier = (meta.get("modell") or meta.get("model") or "fast").lower()
    return Specialist(
        name=re.sub(r"[^a-z0-9_-]", "", path.stem.lower()) or "agent",
        description=meta.get("beschreibung") or meta.get("description") or body.strip().split("\n")[0][:120],
        role=body.strip(),
        tools=[n.strip() for n in names.split(",") if n.strip()],
        tier=tier if tier in {"fast", "smart"} else "fast",
        custom=True)


def team() -> dict[str, Specialist]:
    out = {s.name: s for s in _builtin()}
    folder = HOME / "agents"
    if folder.is_dir():
        for p in sorted(folder.glob("*.md")):
            spec = _parse_md(p)
            if spec:
                out[spec.name] = spec
    return out


def _system(spec: Specialist, task: str) -> str:
    now = datetime.now().astimezone()
    lines: list[str] = []
    for f in store().search(task, limit=6) + store().core_facts(limit=6):
        if f"- {f['text']}" not in lines:
            lines.append(f"- {f['text']}")
    head = L(f"Du bist '{spec.name}', ein Spezialist im Team von Vision (dem persönlichen KI-Assistenten des "
             f"Nutzers). Jetzt: {now:%A %d.%m.%Y %H:%M}.",
             f"You are '{spec.name}', a specialist on the team of Vision (the user's personal AI assistant). "
             f"Now: {now:%A %d %B %Y %H:%M}.")
    rules = L("Regeln: Arbeite die Aufgabe selbstständig ab, nutze deine Werkzeuge. Riskante Aktionen (senden, "
              "löschen, ausführen) darfst du NICHT – beschreibe sie stattdessen genau als Vorschlag für Vision. "
              "Antworte am Ende mit dem fertigen Ergebnis, ohne Rückfragen. Antworte auf Deutsch.",
              "Rules: work through the task on your own, use your tools. You may NOT do risky actions (send, "
              "delete, execute) – describe them precisely as a proposal for Vision instead. End with the finished "
              "result, no follow-up questions. Answer in English.")
    out = [head, "", spec.role, "", rules]
    if lines:
        out += ["", L("Gemeinsames Gedächtnis (was das Team über den Nutzer weiss):",
                      "Shared memory (what the team knows about the user):"), *lines]
    return "\n".join(out)


async def run_specialist(name: str, task: str, context: str = "") -> str:
    spec = team().get(name.lower().strip())
    if not spec:
        return L(f"Fehler: Spezialist '{name}' gibt es nicht. Verfügbar: {', '.join(team())}",
                 f"Error: no specialist '{name}'. Available: {', '.join(team())}")
    allowed = {t.name: t for t in tools.active_tools()
               if t.name in spec.tools and not t.risky and t.name != "delegate"}
    schemas = [t.schema() for t in allowed.values()] or None
    msgs: list[dict[str, Any]] = [{"role": "system", "content": _system(spec, task)},
                                  {"role": "user", "content": task + (f"\n\n{context}" if context else "")}]
    log.info("Delegiere an %s: %s", spec.name, task[:80])
    for _ in range(MAX_STEPS):
        msg: dict[str, Any] | None = None
        async for ev in llm.stream_chat(msgs, tier=spec.tier, tools=schemas):
            if ev["type"] == "message":
                msg = ev["message"]
        if msg is None:
            break
        calls = msg.get("tool_calls") or []
        if not calls:
            return (msg.get("content") or "").strip() or L("(kein Ergebnis)", "(no result)")
        msgs.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})

        async def one(c: dict[str, Any]) -> str:
            tl = allowed.get(c["function"]["name"])
            if not tl:
                return L("Fehler: Dieses Werkzeug darfst du nicht benutzen – schlage es Vision vor.",
                         "Error: you may not use this tool – propose it to Vision.")
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
                return (await asyncio.wait_for(tl.run(args if isinstance(args, dict) else {}), timeout=120))[:6000]
            except Exception as exc:  # noqa: BLE001
                return f"Fehler: {type(exc).__name__}: {exc}"
        results = await asyncio.gather(*(one(c) for c in calls))
        for c, res in zip(calls, results):
            msgs.append({"role": "tool", "tool_call_id": c["id"], "name": c["function"]["name"], "content": res})
    msgs.append({"role": "user", "content": L("Fasse jetzt dein Ergebnis zusammen.", "Summarise your result now.")})
    try:
        return (await llm.complete(msgs, tier=spec.tier, max_tokens=900)).strip()
    except llm.LLMError as exc:
        return f"Fehler: {exc}"


def describe_team() -> str:
    return "; ".join(f"{s.name} = {s.description}" for s in team().values())



@tool(summary=lambda a: f"{L('Team', 'Team')}: {a.get('agent')} – {str(a.get('task', ''))[:60]}")
async def delegate(agent: str, task: str) -> str:
    """Gibt eine Teilaufgabe an einen Spezialisten im Team weiter und liefert sein Ergebnis zurück.
    Nutze das für grössere Aufgaben: Recherche, Post sichten und Antworten entwerfen, Texte schreiben,
    Daten auswerten. Mehrere Spezialisten können parallel arbeiten (mehrere Aufrufe gleichzeitig).
    Team: recherche (Web-Recherche), post (Mails & Termine sichten, Antworten entwerfen),
    schreiber (Texte, Word-Dokumente), analyst (Dateien & Zahlen auswerten) + eigene Spezialisten.

    Args:
        agent: Name des Spezialisten, z. B. "recherche", "post", "schreiber", "analyst"
        task: Die Aufgabe, vollständig und konkret beschrieben (der Spezialist kennt das Gespräch nicht)
    """
    return await run_specialist(agent, task)
