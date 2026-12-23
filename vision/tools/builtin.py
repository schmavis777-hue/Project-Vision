"""Grundwerkzeuge: Zeit, Rechnen, Gedächtnis, Erinnerungen, Dateien, Code."""

from __future__ import annotations

import ast
import math
import operator
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from ..config import settings
from ..memory import store
from ..i18n import L
from . import tool


@tool
def get_time() -> str:
    """Aktuelles Datum, Uhrzeit, Wochentag und Kalenderwoche."""
    now = datetime.now().astimezone()
    days = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
    return (f"{days[now.weekday()]}, {now:%d.%m.%Y %H:%M} ({now.tzname()}), "
            f"KW {now.isocalendar().week}")


# ---------------------------------------------------------------- Rechnen (sicher, ohne eval)
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {k: getattr(math, k) for k in ("sqrt", "sin", "cos", "tan", "asin", "acos", "atan", "log", "log10",
                                         "log2", "exp", "floor", "ceil", "factorial", "radians", "degrees")}
_FUNCS.update(abs=abs, round=round, min=min, max=max)
_CONST = {"pi": math.pi, "e": math.e, "tau": math.tau}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.Name) and node.id in _CONST:
        return _CONST[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent zu groß")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise ValueError("Nicht erlaubter Ausdruck")


@tool
def calculate(expression: str) -> str:
    """Rechnet einen mathematischen Ausdruck exakt aus. Immer für Rechnungen benutzen statt Kopfrechnen.

    Args:
        expression: z. B. "(1299*0.81)+sqrt(16)" oder "15% von 80" als "80*0.15"
    """
    expr = expression.replace(",", ".").replace("^", "**").replace("×", "*").replace("÷", "/")
    try:
        value = _eval(ast.parse(expr, mode="eval"))
    except Exception as exc:  # noqa: BLE001
        return f"Fehler: {exc}"
    if isinstance(value, float):
        value = round(value, 10)
        if value.is_integer():
            value = int(value)
    return f"{expression} = {value}"


# ---------------------------------------------------------------- Gedächtnis
@tool
def remember(fact: str) -> str:
    """Speichert dauerhaft etwas über den Nutzer oder für später (Vorlieben, Personen, Projekte, Notizen).

    Args:
        fact: Ein vollständiger, eigenständiger Satz, z. B. "Der Nutzer ist Vegetarier."
    """
    res = store().remember(fact, kind="fact")
    return "Aktualisiert." if res.get("updated") else "Gemerkt."


@tool
def recall(query: str) -> list[str] | str:
    """Durchsucht das Langzeitgedächtnis nach gespeicherten Fakten und Notizen.

    Args:
        query: Stichworte, wonach gesucht wird
    """
    hits = store().search(query, limit=8)
    return [h["text"] for h in hits] or "Nichts dazu gespeichert."


@tool
def forget(what: str) -> str:
    """Löscht eine gespeicherte Erinnerung, wenn der Nutzer das möchte.

    Args:
        what: Beschreibung der zu löschenden Erinnerung
    """
    n = store().forget(what)
    return f"{n} Erinnerung(en) gelöscht." if n else "Dazu habe ich nichts gespeichert."


# ---------------------------------------------------------------- Erinnerungen / Timer
def _parse_when(when: str) -> float:
    when = when.strip().replace("T", " ").replace("Z", "")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d.%m.%Y %H:%M", "%Y-%m-%d", "%H:%M"):
        try:
            dt = datetime.strptime(when[:19], fmt)
        except ValueError:
            continue
        if fmt == "%H:%M":
            now = datetime.now()
            dt = now.replace(hour=dt.hour, minute=dt.minute, second=0, microsecond=0)
            if dt <= now:
                dt += timedelta(days=1)
        elif fmt == "%Y-%m-%d":
            dt = dt.replace(hour=9)
        return dt.timestamp()
    raise ValueError(f"Zeitangabe nicht verstanden: {when}")


@tool(summary=lambda a: f"{L('Erinnerung', 'Reminder')}: {a.get('text')}")
def set_reminder(text: str, when: str = "", in_minutes: float = 0,
                 repeat: Literal["", "daily", "weekdays", "weekly"] = "", call: bool = False) -> str:
    """Stellt eine Erinnerung oder einen Timer. Vision meldet sich zur Zeit per Sprache/HUD/Telegram.

    Args:
        text: Woran erinnert werden soll
        when: Lokale Zeit als "YYYY-MM-DD HH:MM" (berechne sie aus dem aktuellen Datum) oder "HH:MM"
        in_minutes: Alternativ: in wie vielen Minuten (für Timer)
        repeat: Wiederholung: "", "daily", "weekdays" oder "weekly"
        call: true, wenn der Nutzer dafür ANGERUFEN werden möchte ("ruf mich an", "weck mich per Anruf")
    """
    if in_minutes:
        due = time.time() + float(in_minutes) * 60
    elif when:
        due = _parse_when(when)
    else:
        return "Fehler: 'when' oder 'in_minutes' angeben."
    rid = store().add_reminder(text, due, repeat, call=call)
    return (f"Erinnerung #{rid} gestellt für {datetime.fromtimestamp(due):%a %d.%m. %H:%M}."
            + (" Vision ruft dann an." if call else ""))


@tool
def list_reminders() -> list[str] | str:
    """Zeigt alle offenen Erinnerungen und Timer."""
    rows = store().reminders()
    return [f"#{r['id']} {datetime.fromtimestamp(r['due']):%d.%m. %H:%M} – {r['text']}"
            + (f" ({r['repeat']})" if r["repeat"] else "") for r in rows] or "Keine offenen Erinnerungen."


@tool
def cancel_reminder(reminder_id: int) -> str:
    """Löscht eine Erinnerung anhand ihrer Nummer.

    Args:
        reminder_id: Nummer aus list_reminders
    """
    return "Gelöscht." if store().cancel_reminder(int(reminder_id)) else "Nicht gefunden."


# ---------------------------------------------------------------- Dateien (nur in freigegebenen Ordnern)
def _safe_path(path: str) -> Path:
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = settings.file_roots[0] / p
    p = p.resolve()
    from ..files import uploads_dir
    for root in [*settings.file_roots, uploads_dir()]:
        try:
            p.relative_to(root.resolve())
            return p
        except ValueError:
            continue
    raise PermissionError(f"Kein Zugriff außerhalb von: {', '.join(str(r) for r in settings.file_roots)}")


_TEXT_EXT = {".txt", ".md", ".csv", ".json", ".py", ".js", ".ts", ".html", ".css", ".xml", ".yaml", ".yml",
             ".toml", ".ini", ".log", ".sql", ".sh", ".bat", ".ps1", ".java", ".c", ".cpp", ".rs", ".go"}


@tool
def list_files(folder: str = "", pattern: str = "*") -> list[str] | str:
    """Listet Dateien in einem freigegebenen Ordner (Dokumente, Desktop, Downloads).

    Args:
        folder: Ordnerpfad, leer = erster freigegebener Ordner
        pattern: Glob-Muster, z. B. "*.pdf" oder "**/*.md"
    """
    base = _safe_path(folder) if folder else settings.file_roots[0]
    items = sorted(base.glob(pattern), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)[:60]
    return [f"{'📁' if p.is_dir() else '📄'} {p}" for p in items] or "Leer."


@tool
def search_files(query: str, folder: str = "") -> list[str] | str:
    """Findet Dateien nach Name und durchsucht Textdateien nach Inhalt.

    Args:
        query: Suchbegriff
        folder: optional einschränken
    """
    roots = [_safe_path(folder)] if folder else settings.file_roots
    q = query.lower()
    hits: list[str] = []
    deadline = time.monotonic() + 6
    for root in roots:
        for dirpath, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in {"node_modules", "__pycache__", "venv"}]
            for f in files:
                if time.monotonic() > deadline or len(hits) >= 30:
                    return hits or "Keine Treffer (Suche abgebrochen)."
                p = Path(dirpath) / f
                if q in f.lower():
                    hits.append(f"Name: {p}")
                elif p.suffix.lower() in _TEXT_EXT and p.stat().st_size < 2_000_000:
                    try:
                        text = p.read_text(encoding="utf-8", errors="ignore")
                    except OSError:
                        continue
                    i = text.lower().find(q)
                    if i >= 0:
                        snippet = text[max(0, i - 60): i + 80].replace("\n", " ")
                        hits.append(f"Inhalt: {p}: …{snippet}…")
    return hits or "Keine Treffer."


@tool
def read_file(path: str, max_chars: int = 12000) -> str:
    """Liest eine Datei (Text, Markdown, Code, CSV, PDF, DOCX).

    Args:
        path: Dateipfad
        max_chars: maximale Länge
    """
    p = _safe_path(path)
    suffix = p.suffix.lower()
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            return "Für PDFs bitte installieren: pip install pypdf"
        text = "\n".join((page.extract_text() or "") for page in PdfReader(str(p)).pages[:40])
    elif suffix == ".docx":
        try:
            import docx  # python-docx
        except ImportError:
            return "Für Word-Dateien bitte installieren: pip install python-docx"
        text = "\n".join(par.text for par in docx.Document(str(p)).paragraphs)
    else:
        text = p.read_text(encoding="utf-8", errors="replace")
    return text[:max_chars] + ("\n…(gekürzt)" if len(text) > max_chars else "")


@tool(risky=True, enabled=lambda: settings.allow_file_write,
      summary=lambda a: f"{L('Datei schreiben', 'Write file')}: {a.get('path')} ({len(a.get('content', ''))} {L('Zeichen', 'characters')})")
def write_file(path: str, content: str, append: bool = False) -> str:
    """Schreibt oder ergänzt eine Textdatei in einem freigegebenen Ordner. Braucht die Bestätigung des Nutzers.

    Args:
        path: Dateipfad
        content: Inhalt
        append: anhängen statt überschreiben
    """
    p = _safe_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a" if append else "w", encoding="utf-8") as f:
        f.write(content)
    return f"Gespeichert: {p}"


@tool(risky=True, enabled=lambda: settings.allow_shell,
      summary=lambda a: f"{L('Python ausführen', 'Run Python')}:\n{a.get('code', '')[:400]}")
def run_python(code: str) -> str:
    """Führt Python-Code aus (Datenanalyse, Umrechnungen, Dateien verarbeiten). Braucht Bestätigung.

    Args:
        code: Python-Code; Ergebnis mit print() ausgeben
    """
    proc = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60,
                          cwd=str(settings.file_roots[0]))
    out = (proc.stdout + proc.stderr).strip()
    return out[-6000:] or "(keine Ausgabe)"


@tool(risky=True, enabled=lambda: settings.allow_shell,
      summary=lambda a: f"{L('Befehl ausführen', 'Run command')}: {a.get('command')}")
def run_shell(command: str) -> str:
    """Führt einen Shell-Befehl auf dem PC aus. Braucht Bestätigung.

    Args:
        command: der Befehl
    """
    proc = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=120,  # noqa: S602
                          cwd=str(settings.file_roots[0]))
    out = (proc.stdout + proc.stderr).strip()
    return out[-6000:] or f"(fertig, Exit-Code {proc.returncode})"
