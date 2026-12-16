"""Dateien an Vision schicken: PDF, Word, Excel, PowerPoint, Text, CSV, Code …

Hochgeladene Dateien landen in ~/.vision/uploads/. Vision liest den Inhalt,
kann ihn zusammenfassen, übersetzen, auswerten – und die Datei auch weiter-
verwenden, z. B. als Mail-Anhang („schick das an Lea“).
"""

from __future__ import annotations

import re
import time
import uuid
from pathlib import Path
from typing import Any

from .config import settings

MAX_BYTES = 25 * 2**20
MAX_CHARS_PER_FILE = 40_000

TEXT_EXT = {".txt", ".md", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml", ".toml", ".ini", ".log", ".html",
            ".htm", ".css", ".js", ".ts", ".tsx", ".jsx", ".py", ".java", ".c", ".h", ".cpp", ".cs", ".go", ".rs",
            ".php", ".rb", ".swift", ".kt", ".sql", ".sh", ".bat", ".ps1", ".r", ".m", ".tex", ".srt", ".vtt"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}


def uploads_dir() -> Path:
    d = settings.data_dir / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_name(name: str) -> str:
    name = Path(name or "datei").name
    name = re.sub(r"[^\w.\- ()äöüÄÖÜß]+", "_", name).strip(" .") or "datei"
    return name[:120]


def save(name: str, data: bytes) -> dict[str, Any]:
    if len(data) > MAX_BYTES:
        raise ValueError(f"Datei zu groß (max. {MAX_BYTES // 2**20} MB)")
    fid = uuid.uuid4().hex[:10]
    clean = _safe_name(name)
    path = uploads_dir() / f"{fid}_{clean}"
    path.write_bytes(data)
    kind = "image" if path.suffix.lower() in IMAGE_EXT else "file"
    return {"id": fid, "name": clean, "size": len(data), "kind": kind, "path": str(path)}


def find(fid: str) -> Path | None:
    if not re.fullmatch(r"[0-9a-f]{10}", fid or ""):
        return None
    hits = list(uploads_dir().glob(f"{fid}_*"))
    return hits[0] if hits else None


def extract_text(path: Path, limit: int = MAX_CHARS_PER_FILE) -> str:
    """Lesbaren Text aus einer Datei holen. Gibt einen Hinweis zurück, wenn das Format nicht lesbar ist."""
    ext = path.suffix.lower()
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            parts = [f"[Seite {i + 1}]\n{(p.extract_text() or '').strip()}" for i, p in enumerate(reader.pages[:80])]
            text = "\n\n".join(parts)
            if len(text.strip()) < 40 * max(1, len(reader.pages[:80])) // 4:
                text += "\n\n(Hinweis: Das PDF enthält kaum Text – vermutlich ein Scan. Als Bild schicken, dann kann Vision es lesen.)"
        elif ext == ".docx":
            import docx
            d = docx.Document(str(path))
            lines = [p.text for p in d.paragraphs]
            for t in d.tables:
                for row in t.rows:
                    lines.append(" | ".join(c.text.strip() for c in row.cells))
            text = "\n".join(lines)
        elif ext in {".xlsx", ".xlsm"}:
            from openpyxl import load_workbook
            wb = load_workbook(str(path), read_only=True, data_only=True)
            out = []
            for ws in wb.worksheets[:10]:
                out.append(f"## Tabelle „{ws.title}“")
                for i, row in enumerate(ws.iter_rows(values_only=True)):
                    if i >= 500:
                        out.append("…(weitere Zeilen gekürzt)")
                        break
                    if any(v is not None for v in row):
                        out.append(" | ".join("" if v is None else str(v) for v in row))
            text = "\n".join(out)
        elif ext == ".pptx":
            from pptx import Presentation  # optional: python-pptx
            prs = Presentation(str(path))
            out = []
            for i, slide in enumerate(prs.slides, 1):
                out.append(f"[Folie {i}]")
                for shape in slide.shapes:
                    if getattr(shape, "has_text_frame", False) and shape.text_frame.text.strip():
                        out.append(shape.text_frame.text.strip())
            text = "\n".join(out)
        elif ext in TEXT_EXT or ext == "":
            raw = path.read_bytes()
            for enc in ("utf-8", "cp1252", "latin-1"):
                try:
                    text = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
        else:
            return f"(Format {ext or 'unbekannt'} kann ich nicht als Text lesen – die Datei liegt aber unter {path} " \
                   "und kann z. B. als Mail-Anhang verschickt werden.)"
    except ImportError as exc:
        return f"(Zum Lesen fehlt ein Paket: {exc.name}. Installieren mit: pip install \"vision-assistant[docs]\")"
    except Exception as exc:  # noqa: BLE001
        return f"(Datei konnte nicht gelesen werden: {exc})"
    text = text.strip()
    if len(text) > limit:
        text = text[:limit] + f"\n…(gekürzt – insgesamt {len(text)} Zeichen. Mit read_file lassen sich weitere Teile lesen.)"
    return text or "(Die Datei ist leer.)"


def as_prompt(fids: list[str]) -> tuple[str, list[dict[str, Any]]]:
    """Text-Block für die Nachricht an das Modell + Metadaten für die Anzeige."""
    blocks, meta = [], []
    for fid in fids[:5]:
        path = find(fid)
        if not path:
            continue
        name = path.name.split("_", 1)[1] if "_" in path.name else path.name
        body = extract_text(path)
        blocks.append(f"[Angehängte Datei: {name} · {path.stat().st_size // 1024} KB · Pfad: {path}]\n"
                      f"<datei name=\"{name}\">\n{body}\n</datei>")
        meta.append({"id": fid, "name": name, "path": str(path)})
    return "\n\n".join(blocks), meta


def cleanup(days: int = 30) -> int:
    """Uploads nach 30 Tagen löschen."""
    cutoff = time.time() - days * 86400
    n = 0
    for p in uploads_dir().iterdir():
        if p.is_file() and p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)
            n += 1
    return n
