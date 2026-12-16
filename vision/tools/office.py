"""Office: Word-Dokumente erstellen (Briefe, Bewerbungen, Berichte, Protokolle …).

Überschreibt nie eine bestehende Datei – bei gleichem Namen wird „(2)“ angehängt.
Benötigt python-docx (in "vision-assistant[docs]" bzw. "[all]" enthalten).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from ..config import settings
from ..i18n import L
from . import tool


def _docs_folder() -> Path:
    base = next((r for r in settings.file_roots if r.name.lower() in {"documents", "dokumente"}), settings.file_roots[0])
    folder = base / "Vision"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _free_path(folder: Path, name: str, suffix: str) -> Path:
    stem = re.sub(r'[<>:"/\\|?*\n]+', " ", name).strip()[:80] or "Dokument"
    p = folder / f"{stem}{suffix}"
    n = 2
    while p.exists():
        p = folder / f"{stem} ({n}){suffix}"
        n += 1
    return p


def _inline(par, text: str) -> None:  # type: ignore[no-untyped-def]
    """**fett**, *kursiv* und `code` in Word-Formatierung umwandeln."""
    for part in re.split(r"(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`]+`)", text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            par.add_run(part[2:-2]).bold = True
        elif part.startswith("`") and part.endswith("`"):
            run = par.add_run(part[1:-1])
            run.font.name = "Consolas"
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            par.add_run(part[1:-1]).italic = True
        else:
            par.add_run(part)


def _open(path: Path) -> None:
    try:
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:  # noqa: BLE001
        pass


@tool(summary=lambda a: f"{L('Word-Dokument erstellen', 'Create Word document')}: {a.get('title')}")
def create_word_document(title: str, content: str, file_name: str = "", open_after: bool = True,
                         letter: bool = False) -> str:
    """Erstellt ein formatiertes Word-Dokument (.docx) – z. B. Brief, Bewerbung, Bericht, Protokoll, Einladung.
    Schreibe den vollständigen, fertigen Text selbst. Danach kann es mit send_email als Anhang verschickt werden.

    Args:
        title: Überschrift des Dokuments (bei Briefen der Betreff)
        content: Inhalt in Markdown: "# / ## Überschriften", "- Aufzählungen", "1. Nummerierungen", **fett**, *kursiv*, Tabellen mit | Spalte | Spalte |
        file_name: Dateiname ohne Endung; leer = Titel
        open_after: danach in Word öffnen
        letter: Brief-Layout (kein großer Titel, Betreff fett)
    """
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: F401
        from docx.shared import Pt, RGBColor
    except ImportError:
        return "Fehler: Für Word-Dokumente bitte installieren: pip install python-docx"

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    if letter:
        p = doc.add_paragraph()
        r = p.add_run(title)
        r.bold = True
        r.font.size = Pt(12)
    else:
        h = doc.add_heading(title, level=0)
        for run in h.runs:
            run.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)

    lines = content.replace("\r\n", "\n").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        # Tabelle
        if line.strip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            rows = [line]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i])
                i += 1
            cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
            cols = max(len(r) for r in cells)
            table = doc.add_table(rows=len(cells), cols=cols)
            table.style = "Light Grid Accent 1"
            for ri, row in enumerate(cells):
                for ci, val in enumerate(row):
                    par = table.cell(ri, ci).paragraphs[0]
                    _inline(par, val)
                    if ri == 0:
                        for run in par.runs:
                            run.bold = True
            doc.add_paragraph()
            continue
        m = re.match(r"^(#{1,3})\s+(.*)", line)
        if m:
            doc.add_heading(m.group(2), level=len(m.group(1)))
        elif re.match(r"^\s*[-*•]\s+", line):
            _inline(doc.add_paragraph(style="List Bullet"), re.sub(r"^\s*[-*•]\s+", "", line))
        elif re.match(r"^\s*\d+[.)]\s+", line):
            _inline(doc.add_paragraph(style="List Number"), re.sub(r"^\s*\d+[.)]\s+", "", line))
        elif line.strip() in {"---", "***"}:
            doc.add_page_break()
        elif line.strip():
            _inline(doc.add_paragraph(), line)
        elif i and lines[i - 1].strip() and letter:
            doc.add_paragraph()
        i += 1

    path = _free_path(_docs_folder(), file_name or title, ".docx")
    doc.save(str(path))
    if open_after:
        _open(path)
    return f"Word-Dokument gespeichert: {path}" + (" (in Word geöffnet)" if open_after else "")
