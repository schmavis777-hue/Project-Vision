"""Das Gehirn von Vision.

Ablauf pro Nachricht:
1. Ausstehende Bestätigung? („Soll ich die Mail senden?“ → „Ja“) → ausführen.
2. Sofort-Befehl? (Uhrzeit, Timer, Lautstärke …) → lokale Antwort ohne KI.
3. Kontext bauen: Persönlichkeit, Datum, relevante Erinnerungen, Gesprächs-
   zusammenfassung, Verlauf.
4. Agenten-Schleife: Modell denkt → ruft Werkzeuge (parallel) → liest
   Ergebnisse → … bis zur fertigen Antwort. Schwierige Aufgaben eskalieren
   automatisch auf das „smart“-Modell.
5. Im Hintergrund: neue Fakten über dich lernen, lange Gespräche verdichten.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime
from typing import Any, AsyncIterator

from . import llm, tools
from .config import settings
from .instant import try_instant
from .memory import store
from .safety import is_no, is_yes, log_action, redact

log = logging.getLogger("vision.agent")

MAX_TOOL_CHARS = 8000
KEEP_RECENT = 16          # so viele Nachrichten bleiben wörtlich im Kontext
COMPACT_AFTER = 40        # ab so vielen unverdichteten Nachrichten wird zusammengefasst

_background: set[asyncio.Task[Any]] = set()


def _spawn(coro: Any) -> None:
    task = asyncio.create_task(coro)
    _background.add(task)
    task.add_done_callback(_background.discard)


# ---------------------------------------------------------------------------- Prompt
def system_prompt(user_text: str, channel: str, summary: str) -> str:
    now = datetime.now().astimezone()
    days = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
    s = store()
    relevant = s.search(user_text, limit=6) if user_text else []
    core = s.core_facts(limit=8)
    seen: set[int] = set()
    facts = []
    for m in relevant + core:
        if m["id"] not in seen:
            seen.add(m["id"])
            facts.append(f"- {m['text']}")

    lines = [
        f"Du bist {settings.name}, ein persönlicher KI-Assistent auf dem PC des Nutzers. "
        "Du bist klug, warmherzig, direkt und hast trockenen Humor. Du handelst selbstständig "
        "mit deinen Werkzeugen, statt nur zu erklären, wie man etwas macht.",
        f"Jetzt: {days[now.weekday()]}, {now:%d.%m.%Y %H:%M} ({now.tzname()}).",
    ]
    if settings.user_name:
        lines.append(f"Der Nutzer heißt {settings.user_name}.")
    if settings.home_city:
        lines.append(f"Wohnort des Nutzers: {settings.home_city}.")
    lang = settings.language
    lines.append("Antworte immer in der Sprache, in der der Nutzer schreibt." if lang == "auto"
                 else f"Antworte immer auf {lang}.")
    lines += [
        "",
        "Arbeitsweise:",
        "- Nutze Werkzeuge, wann immer sie die Antwort besser oder aktueller machen: web_search für alles "
        "Aktuelle (News, Preise, Personen, Öffnungszeiten), read_webpage um Quellen genau zu lesen, "
        "calculate statt Kopfrechnen, get_weather fürs Wetter.",
        "- Unabhängige Werkzeugaufrufe gleichzeitig in einem Schritt machen.",
        "- Bei komplexen Aufgaben: kurz planen, Schritt für Schritt abarbeiten, Ergebnis prüfen.",
        "- Erfinde keine Fakten, Zahlen, Adressen oder Quellen. Wenn du etwas nicht weißt: nachsehen oder ehrlich sagen.",
        "- Erfährst du etwas Dauerhaftes über den Nutzer (Vorlieben, Personen, Termine, Projekte), speichere es mit remember.",
        "- Aktionen mit Folgen (Mail senden, Dateien schreiben, PC herunterfahren …) rufst du einfach auf – "
        "das System fragt den Nutzer automatisch um Erlaubnis.",
        "- Nenne bei Web-Recherchen die wichtigsten Quellen kurz.",
        "- Angehängte Dateien stehen in <datei>-Blöcken in der Nachricht. Beziehe dich konkret darauf. "
        "Ihr Pfad kann für send_email (attachment) oder read_file benutzt werden.",
        "- Briefe, Bewerbungen, Berichte usw. als Datei → create_word_document mit vollständigem, fertigem Text. "
        "Zum Verschicken danach send_email mit attachment.",
    ]
    if channel == "voice":
        lines.append("- Deine Antwort wird VORGELESEN: kurz (1–3 Sätze), natürlich gesprochen, kein Markdown, "
                     "keine Listen, keine URLs, Zahlen ausschreiben wo sinnvoll.")
    else:
        lines.append("- Formatiere mit Markdown, wenn es hilft (Listen, Tabellen, Code). Kurze Fragen kurz beantworten.")
    if facts:
        lines += ["", "Was du über den Nutzer weißt (aus deinem Gedächtnis):", *facts]
    if summary:
        lines += ["", "Zusammenfassung des bisherigen Gesprächs:", summary]
    from .live import watcher
    live_line = watcher.context_line()
    if live_line:
        lines += ["", live_line, "Beziehe dich darauf, wenn der Nutzer „das hier“, „dieser Fehler“ o. Ä. sagt. "
                  "Für Details nutze look_at_screen."]
    return "\n".join(lines)


# ---------------------------------------------------------------------------- Hilfen
def _history(cid: str) -> tuple[list[dict[str, Any]], str]:
    s = store()
    conv = s.conversation(cid) or {}
    rows = s.messages(cid, after_id=conv.get("summarized_upto", 0))
    msgs = [m for _, m in rows]
    # Bilder aus älteren Nachrichten nicht erneut senden (spart Tokens)
    for m in msgs[:-1]:
        if isinstance(m.get("content"), list):
            m["content"] = " ".join(p.get("text", "") for p in m["content"] if p.get("type") == "text") + " [Bild]"
    return msgs, conv.get("summary", "")


_TEXT_CALL = re.compile(r"\{\s*\"(?:name|tool)\"\s*:\s*\"(\w+)\"\s*,\s*\"(?:arguments|parameters|args)\"\s*:\s*(\{.*?\})\s*\}",
                        re.S)


def _text_tool_calls(content: str) -> list[dict[str, Any]]:
    """Manche (lokale) Modelle schreiben Werkzeugaufrufe als JSON in den Text."""
    calls = []
    for i, m in enumerate(_TEXT_CALL.finditer(content or "")):
        if tools.get(m.group(1)):
            calls.append({"id": f"txt_{i}", "type": "function",
                          "function": {"name": m.group(1), "arguments": m.group(2)}})
    return calls


def _parse_args(raw: str) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        val = json.loads(raw)
        return val if isinstance(val, dict) else {}
    except json.JSONDecodeError:
        # häufige Fehler kleiner Modelle reparieren
        fixed = raw.strip().rstrip(",")
        if not fixed.endswith("}"):
            fixed += "}"
        try:
            return json.loads(fixed.replace("'", '"'))
        except json.JSONDecodeError:
            raise ValueError(f"Ungültige Argumente: {raw[:200]}") from None


async def _exec(call: dict[str, Any]) -> tuple[str, bool]:
    name = call["function"]["name"]
    t = tools.get(name)
    if not t:
        return f"Fehler: Werkzeug '{name}' gibt es nicht.", False
    try:
        args = _parse_args(call["function"].get("arguments", ""))
        result = await asyncio.wait_for(t.run(args), timeout=120)
        ok = not result.startswith("Fehler")
    except Exception as exc:  # noqa: BLE001
        result, ok = f"Fehler bei {name}: {type(exc).__name__}: {exc}", False
    if t.risky:
        log_action(name, {"args": call["function"].get("arguments", "")[:500], "ok": ok})
    result = redact(result)
    if len(result) > MAX_TOOL_CHARS:
        result = result[:MAX_TOOL_CHARS] + "\n…(gekürzt)"
    return result, ok


def _label(name: str) -> str:
    return {
        "web_search": "Suche im Web", "read_webpage": "Lese Webseite", "get_weather": "Hole Wetter",
        "calculate": "Rechne", "remember": "Merke mir das", "recall": "Durchsuche Gedächtnis",
        "set_reminder": "Stelle Erinnerung", "look_at_screen": "Schaue auf den Bildschirm",
        "check_email": "Lese E-Mails", "calendar_events": "Prüfe Kalender", "read_file": "Lese Datei",
        "search_files": "Durchsuche Dateien", "open_app": "Öffne", "run_python": "Führe Code aus",
        "get_time": "Prüfe Uhrzeit", "list_reminders": "Lese Termine", "cancel_reminder": "Lösche Erinnerung",
        "forget": "Lösche Erinnerung", "list_files": "Liste Dateien", "write_file": "Schreibe Datei",
        "media_control": "Steuere Medien", "read_clipboard": "Lese Zwischenablage",
        "write_clipboard": "Kopiere", "system_info": "Systemdiagnose", "lock_screen": "Sperre Bildschirm",
        "power": "Energieverwaltung", "send_email": "Sende E-Mail", "send_to_phone": "Sende ans Handy",
        "run_shell": "Führe Befehl aus", "create_word_document": "Erstelle Word-Dokument",
        "add_calendar_event": "Trage Termin ein", "start_live_mode": "Starte Live-Modus",
        "stop_live_mode": "Beende Live-Modus",
    }.get(name, name.replace("__", " › ").replace("_", " "))


# ---------------------------------------------------------------------------- Hauptschleife
class Agent:
    async def run(self, conv_id: str | None, text: str, *, images: list[str] | None = None,
                  files: list[str] | None = None, channel: str = "chat") -> AsyncIterator[dict[str, Any]]:
        s = store()
        cid = s.ensure_conversation(conv_id)
        yield {"type": "conv", "id": cid}
        text = (text or "").strip()

        # 1) Ausstehende Bestätigung
        pending = s.get_pending(cid)
        if pending:
            s.set_pending(cid, None)
            if is_yes(text):
                async for ev in self._resume(cid, pending, channel):
                    yield ev
                return
            await self._cancel_pending(cid, pending)
            if is_no(text) and len(text.split()) <= 3:
                msg = "Okay, abgebrochen."
                s.add_message(cid, {"role": "user", "content": text})
                s.add_message(cid, {"role": "assistant", "content": msg})
                yield {"type": "token", "text": msg}
                yield {"type": "done", "text": msg}
                return

        # 2) Sofort-Befehle (inkl. Live-Modus an/aus)
        live_reply = await _live_command(text) if not (images or files) else None
        if live_reply:
            s.add_message(cid, {"role": "user", "content": text})
            s.add_message(cid, {"role": "assistant", "content": live_reply})
            yield {"type": "meta", "provider": "lokal", "model": "sofort", "tier": "instant"}
            yield {"type": "token", "text": live_reply}
            yield {"type": "done", "text": live_reply}
            return
        if not images and not files:
            quick = await asyncio.to_thread(try_instant, text)
            if quick:
                s.add_message(cid, {"role": "user", "content": text})
                s.add_message(cid, {"role": "assistant", "content": quick})
                yield {"type": "meta", "provider": "lokal", "model": "sofort", "tier": "instant"}
                yield {"type": "token", "text": quick}
                yield {"type": "done", "text": quick}
                return

        # 3) Nachricht speichern (angehängte Dateien als Text dazu)
        if files:
            from .files import as_prompt
            block, meta = await asyncio.to_thread(as_prompt, files)
            if meta:
                yield {"type": "files", "files": [{"name": m["name"]} for m in meta]}
                text = (text or "Was steht in der Datei? Fasse das Wichtigste zusammen.") + "\n\n" + block
        if images:
            content: Any = [{"type": "text", "text": text or "Was siehst du?"}] + [
                {"type": "image_url", "image_url": {"url": img if img.startswith("data:") else
                                                    f"data:image/jpeg;base64,{img}"}} for img in images]
        else:
            content = text
        s.add_message(cid, {"role": "user", "content": content})
        tier = llm.choose_tier(text, has_images=bool(images))
        if files and tier == "fast":
            tier = "smart"  # lange Dokumente → stärkeres Modell

        async for ev in self._loop(cid, text, tier, channel):
            yield ev

        _spawn(self._learn(text))
        _spawn(self._compact(cid))

    async def _loop(self, cid: str, user_text: str, tier: str, channel: str,
                    start_step: int = 0) -> AsyncIterator[dict[str, Any]]:
        s = store()
        schemas = tools.schemas()
        final_text = ""
        bad_calls = 0
        for step in range(start_step, settings.max_agent_steps):
            history, summary = _history(cid)
            messages = [{"role": "system", "content": system_prompt(user_text, channel, summary)}, *history]
            use_tools = schemas if tier != "vision" else None
            msg: dict[str, Any] | None = None
            try:
                async for ev in llm.stream_chat(messages, tier=tier, tools=use_tools):
                    if ev["type"] == "meta":
                        yield {**ev, "tier": tier}
                    elif ev["type"] == "token":
                        yield ev
                    elif ev["type"] == "message":
                        msg = ev["message"]
            except llm.LLMError as exc:
                if use_tools:
                    try:  # letzter Versuch ohne Werkzeuge
                        async for ev in llm.stream_chat(messages, tier=tier):
                            if ev["type"] == "token":
                                yield ev
                            elif ev["type"] == "message":
                                msg = ev["message"]
                    except llm.LLMError:
                        pass
                if msg is None:
                    yield {"type": "error", "text": str(exc)}
                    return
            assert msg is not None

            calls = msg.get("tool_calls") or _text_tool_calls(msg.get("content", ""))
            if not calls:
                final_text = msg.get("content") or ""
                if not final_text.strip():
                    final_text = "Hmm, darauf habe ich gerade keine Antwort bekommen. Versuch es bitte nochmal."
                    yield {"type": "token", "text": final_text}
                s.add_message(cid, {"role": "assistant", "content": final_text})
                yield {"type": "done", "text": final_text}
                return

            if not msg.get("tool_calls"):  # Text-Aufrufe in echte umwandeln
                msg = {"role": "assistant", "content": "", "tool_calls": calls}
            s.add_message(cid, msg)
            if msg.get("content"):
                yield {"type": "token", "text": "\n\n"}

            safe = [c for c in calls if not (tools.get(c["function"]["name"]) or _NONE).risky]
            risky = [c for c in calls if c not in safe]

            for c in safe:
                yield {"type": "tool_start", "id": c["id"], "name": c["function"]["name"],
                       "label": _label(c["function"]["name"]), "args": c["function"].get("arguments", "")}
            results = await asyncio.gather(*(_exec(c) for c in safe))
            for c, (res, ok) in zip(safe, results):
                s.add_message(cid, {"role": "tool", "tool_call_id": c["id"], "name": c["function"]["name"],
                                    "content": res})
                yield {"type": "tool_end", "id": c["id"], "name": c["function"]["name"], "ok": ok,
                       "preview": res[:300]}
                bad_calls += 0 if ok else 1

            if risky:
                summaries = []
                for c in risky:
                    t = tools.get(c["function"]["name"])
                    try:
                        args = _parse_args(c["function"].get("arguments", ""))
                    except ValueError:
                        args = {}
                    summaries.append(t.describe_call(args) if t else c["function"]["name"])
                s.set_pending(cid, {"calls": risky, "tier": tier, "user_text": user_text, "step": step + 1})
                def quote(x: str) -> str:
                    lines = x.strip().split("\n")
                    head = f"> **{lines[0].strip()}**"
                    rest = [f"> {ln}" if ln.strip() else ">" for ln in lines[1:]]
                    return "\n".join([head, *rest])
                question = ("Soll ich das wirklich machen?\n\n" + "\n\n".join(quote(x) for x in summaries)
                            + "\n\nSag **Ja** oder **Nein**.")
                if channel == "voice":
                    question = "Soll ich das wirklich machen: " + "; ".join(x.split("\n")[0] for x in summaries) + "?"
                yield {"type": "approval", "summaries": summaries}
                yield {"type": "token", "text": question}
                yield {"type": "done", "text": question, "awaiting_approval": True}
                return

            # Eskalation: kleines Modell kommt nicht weiter → großes Modell
            if tier == "fast" and (bad_calls >= 2 or step >= 3):
                tier = "smart"
                yield {"type": "escalate", "tier": tier}

        final_text = "Ich habe die maximale Anzahl an Schritten erreicht. Soll ich weitermachen?"
        s.add_message(cid, {"role": "assistant", "content": final_text})
        yield {"type": "token", "text": final_text}
        yield {"type": "done", "text": final_text}

    async def _resume(self, cid: str, pending: dict[str, Any], channel: str) -> AsyncIterator[dict[str, Any]]:
        s = store()
        for c in pending["calls"]:
            yield {"type": "tool_start", "id": c["id"], "name": c["function"]["name"],
                   "label": _label(c["function"]["name"]), "args": c["function"].get("arguments", "")}
            res, ok = await _exec(c)
            s.add_message(cid, {"role": "tool", "tool_call_id": c["id"], "name": c["function"]["name"],
                                "content": res})
            yield {"type": "tool_end", "id": c["id"], "name": c["function"]["name"], "ok": ok, "preview": res[:300]}
        async for ev in self._loop(cid, pending.get("user_text", ""), pending.get("tier", "fast"), channel,
                                   start_step=pending.get("step", 0)):
            yield ev

    async def _cancel_pending(self, cid: str, pending: dict[str, Any]) -> None:
        for c in pending["calls"]:
            store().add_message(cid, {"role": "tool", "tool_call_id": c["id"], "name": c["function"]["name"],
                                      "content": "Vom Nutzer nicht bestätigt – nicht ausgeführt."})

    # ------------------------------------------------------------------ Lernen im Hintergrund
    async def _learn(self, user_text: str) -> None:
        if len(user_text) < 12 or not re.search(
                r"\b(ich|mein\w*|mir|mich|wir|unser\w*|i|my|me|i'm|i am|we|our)\b", user_text, re.I):
            return
        related = store().search(user_text, limit=5, touch=False)
        prompt = (
            "Extrahiere aus der Nachricht des Nutzers DAUERHAFTE persönliche Fakten, die für spätere "
            "Gespräche nützlich sind (Name, Wohnort, Beruf, Familie, Vorlieben, Abneigungen, Ziele, "
            "Gewohnheiten, Geräte, wichtige Termine). Keine flüchtigen Infos, keine Fragen, keine Passwörter "
            "oder Geheimnisse.\n"
            "Formuliere jeden Fakt als eigenständigen Satz in der dritten Person (\"Der Nutzer …\").\n"
            "Bestehende Erinnerungen (mit id):\n"
            + ("\n".join(f"{m['id']}: {m['text']}" for m in related) or "(keine)")
            + "\n\nAntworte NUR mit JSON: {\"add\": [\"…\"], \"update\": [{\"id\": 1, \"text\": \"…\"}], "
            "\"delete\": [ids]}. Wenn nichts Neues: {\"add\": [], \"update\": [], \"delete\": []}.\n\n"
            f"Nachricht: {user_text[:2000]}"
        )
        try:
            raw = await llm.complete([{"role": "user", "content": prompt}], tier="fast", max_tokens=400)
            data = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))  # type: ignore[union-attr]
        except Exception:  # noqa: BLE001
            return
        s = store()
        ids = {m["id"] for m in related}
        for fact in data.get("add", [])[:5]:
            if isinstance(fact, str) and 5 < len(fact) < 300:
                s.remember(redact(fact), kind="auto")
        for upd in data.get("update", [])[:5]:
            if isinstance(upd, dict) and upd.get("id") in ids and upd.get("text"):
                s.forget(int(upd["id"]))
                s.remember(redact(str(upd["text"])), kind="auto")
        for did in data.get("delete", [])[:5]:
            if did in ids:
                s.forget(int(did))

    async def _compact(self, cid: str) -> None:
        s = store()
        conv = s.conversation(cid) or {}
        rows = s.messages(cid, after_id=conv.get("summarized_upto", 0))
        if len(rows) < COMPACT_AFTER:
            return
        # Schnitt nur vor einer Nutzer-Nachricht, damit Werkzeugketten zusammenbleiben
        cut = len(rows) - KEEP_RECENT
        while cut > 0 and rows[cut][1].get("role") != "user":
            cut -= 1
        if cut <= 0:
            return
        old = rows[:cut]
        transcript = []
        for _, m in old:
            c = m.get("content")
            if isinstance(c, list):
                c = " ".join(p.get("text", "") for p in c if isinstance(p, dict))
            if m.get("role") in {"user", "assistant"} and c:
                transcript.append(f"{m['role']}: {str(c)[:1500]}")
            elif m.get("role") == "tool":
                transcript.append(f"tool {m.get('name')}: {str(c)[:300]}")
        prompt = ("Fasse dieses Gespräch knapp und vollständig zusammen (max. 250 Wörter): Ziele des Nutzers, "
                  "Entscheidungen, wichtige Fakten, offene Punkte.\n\n"
                  + (f"Bisherige Zusammenfassung:\n{conv.get('summary')}\n\n" if conv.get("summary") else "")
                  + "\n".join(transcript))
        try:
            summary = await llm.complete([{"role": "user", "content": prompt[:30000]}], tier="fast", max_tokens=600)
        except llm.LLMError:
            return
        if summary.strip():
            s.set_summary(cid, summary.strip(), old[-1][0])


_LIVE_ON = re.compile(r"^\W*(vision[,!.]?\s*)?(live[- ]?modus (an|ein|starten|aktivieren)|starte (den )?live[- ]?modus|"
                      r"schau (mal )?mit|guck mit|live mode on|start live mode|watch my screen)\W*$", re.I)
_LIVE_OFF = re.compile(r"^\W*(vision[,!.]?\s*)?(live[- ]?modus (aus|stopp|stoppen|beenden|deaktivieren)|"
                       r"(hör|hoer) auf (mit(zu)?schauen|zu ?schauen)|schau nicht mehr mit|live mode off|stop live mode)\W*$",
                       re.I)


async def _live_command(text: str) -> str | None:
    from .live import watcher
    if _LIVE_ON.match(text or ""):
        try:
            st = await watcher.start()
        except RuntimeError as exc:
            return f"Live-Modus geht gerade nicht: {exc}"
        return (f"👁 Live-Modus ist an – ich schaue alle {st['interval']} Sekunden mit und melde mich, wenn mir "
                "etwas auffällt. Sag mir gern, worauf ich achten soll (z. B. „achte auf Fehler in meinem Code“).")
    if _LIVE_OFF.match(text or ""):
        await watcher.stop("vom Nutzer")
        return "Live-Modus ist aus."
    return None


class _NoTool:
    risky = False


_NONE = _NoTool()

agent = Agent()


async def ask(text: str, conv_id: str | None = None, channel: str = "chat", *,
              images: list[str] | None = None, files: list[str] | None = None) -> tuple[str, str]:
    """Einfache Hilfsfunktion: komplette Antwort als Text."""
    out, cid = [], conv_id or ""
    async for ev in agent.run(conv_id, text, images=images, files=files, channel=channel):
        if ev["type"] == "conv":
            cid = ev["id"]
        elif ev["type"] == "token":
            out.append(ev["text"])
        elif ev["type"] == "error":
            out.append(ev["text"])
    return "".join(out).strip(), cid

