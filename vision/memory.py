"""Langzeitgedächtnis + Gesprächsverlauf + Erinnerungen in einer SQLite-Datei.

* Volltextsuche (FTS5, BM25-Ranking) – keine Embedding-Modelle, keine GPU nötig.
* Vision merkt sich Fakten über dich automatisch (Name, Vorlieben, Projekte …)
  und holt vor jeder Antwort die relevantesten Erinnerungen in den Kontext.
* Lange Gespräche werden automatisch zusammengefasst statt abgeschnitten.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
import uuid
from typing import Any

from .config import settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY,
    text TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'fact',
    created REAL NOT NULL,
    last_used REAL,
    uses INTEGER NOT NULL DEFAULT 0
);
CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
    text, content='memories', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS mem_ai AFTER INSERT ON memories BEGIN
    INSERT INTO memories_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS mem_ad AFTER DELETE ON memories BEGIN
    INSERT INTO memories_fts(memories_fts, rowid, text) VALUES ('delete', old.id, old.text);
END;
CREATE TRIGGER IF NOT EXISTS mem_au AFTER UPDATE OF text ON memories BEGIN
    INSERT INTO memories_fts(memories_fts, rowid, text) VALUES ('delete', old.id, old.text);
    INSERT INTO memories_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    summarized_upto INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL,
    updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    conv_id TEXT NOT NULL,
    data TEXT NOT NULL,
    ts REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_conv ON messages(conv_id, id);
CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY,
    text TEXT NOT NULL,
    due REAL NOT NULL,
    repeat TEXT NOT NULL DEFAULT '',
    done INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS missions (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    task TEXT NOT NULL,
    schedule TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'mission',
    enabled INTEGER NOT NULL DEFAULT 1,
    next_run REAL NOT NULL DEFAULT 0,
    last_run REAL NOT NULL DEFAULT 0,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS worklog (
    id INTEGER PRIMARY KEY,
    ts REAL NOT NULL,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    text TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'report',
    conv TEXT
);
CREATE TABLE IF NOT EXISTS pending (
    conv_id TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    created REAL NOT NULL
);
"""

_STOP = set("""der die das und oder aber ein eine einer eines einem einen ich du er sie es wir ihr mein meine
mich mir dich dir was wie wo wer wann ist sind war bin bist hat habe haben nicht kein keine mit von zu zum zur
für auf aus bei nach über unter vor im in am an als auch noch schon nur so dann denn doch mal bitte vision
the a an and or but is are was were be i you he she it we they my your me to of in on at for with what how
who when where why do does did not no this that these those please can could would should""".split())


class Store:
    def __init__(self, path: str | None = None) -> None:
        self.path = str(path or settings.db_path)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(_SCHEMA)
        try:  # neuere Spalte: Erinnerung per Anruf
            self._db.execute("ALTER TABLE reminders ADD COLUMN call INTEGER NOT NULL DEFAULT 0")
        except sqlite3.OperationalError:
            pass
        self._db.commit()

    def _q(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            cur = self._db.execute(sql, args)
            rows = cur.fetchall()
            self._db.commit()
            return rows

    def _x(self, sql: str, args: tuple = ()) -> tuple[int, int]:
        """Schreibender Befehl → (lastrowid, rowcount). Ohne RETURNING, läuft auch mit alten SQLite-Versionen."""
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur.lastrowid or 0, cur.rowcount

    # ------------------------------------------------------------------ Gedächtnis
    @staticmethod
    def _fts_query(text: str) -> str:
        words = [w for w in re.findall(r"\w{3,}", text.lower()) if w not in _STOP]
        uniq = list(dict.fromkeys(words))[:12]
        return " OR ".join(f'"{w}"*' for w in uniq)

    def remember(self, text: str, kind: str = "fact") -> dict[str, Any]:
        text = text.strip()
        if not text:
            return {"ok": False}
        # Duplikate / Aktualisierungen erkennen: sehr ähnliche Erinnerung ersetzen
        similar = self.search(text, limit=1, touch=False)
        if similar and _similar(similar[0]["text"], text) > 0.6:
            self._q("UPDATE memories SET text=?, created=? WHERE id=?", (text, time.time(), similar[0]["id"]))
            return {"ok": True, "id": similar[0]["id"], "updated": True}
        rid, _ = self._x("INSERT INTO memories(text, kind, created) VALUES (?,?,?)", (text, kind, time.time()))
        return {"ok": True, "id": rid, "updated": False}

    def search(self, text: str, limit: int = 6, touch: bool = True) -> list[dict[str, Any]]:
        q = self._fts_query(text)
        if not q:
            return []
        try:
            rows = self._q(
                "SELECT m.id, m.text, m.kind, m.created FROM memories_fts f JOIN memories m ON m.id=f.rowid "
                "WHERE memories_fts MATCH ? ORDER BY bm25(memories_fts) LIMIT ?", (q, limit))
        except sqlite3.OperationalError:
            return []
        if touch and rows:
            ids = ",".join(str(r["id"]) for r in rows)
            self._q(f"UPDATE memories SET uses=uses+1, last_used={time.time()} WHERE id IN ({ids})")
        return [dict(r) for r in rows]

    def core_facts(self, limit: int = 8) -> list[dict[str, Any]]:
        """Die meistgenutzten / neuesten Fakten – immer im Kontext."""
        rows = self._q("SELECT id, text, kind FROM memories ORDER BY uses DESC, created DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    def all_memories(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self._q("SELECT id, text, kind, created, uses FROM memories ORDER BY created DESC")]

    def forget(self, ident: int | str) -> int:
        if isinstance(ident, int) or str(ident).isdigit():
            return self._x("DELETE FROM memories WHERE id=?", (int(ident),))[1]
        n = 0
        for h in self.search(str(ident), limit=3, touch=False):
            if _similar(h["text"], str(ident)) > 0.3:
                n += self._x("DELETE FROM memories WHERE id=?", (h["id"],))[1]
        return n

    # ------------------------------------------------------------------ Gespräche
    def new_conversation(self, title: str = "") -> str:
        cid = uuid.uuid4().hex[:12]
        now = time.time()
        self._q("INSERT INTO conversations(id, title, created, updated) VALUES (?,?,?,?)", (cid, title, now, now))
        return cid

    def ensure_conversation(self, cid: str | None) -> str:
        if cid and self._q("SELECT 1 FROM conversations WHERE id=?", (cid,)):
            return cid
        if cid:
            now = time.time()
            self._q("INSERT INTO conversations(id, title, created, updated) VALUES (?,?,?,?)", (cid, "", now, now))
            return cid
        return self.new_conversation()

    def add_message(self, cid: str, msg: dict[str, Any]) -> None:
        now = time.time()
        self._q("INSERT INTO messages(conv_id, data, ts) VALUES (?,?,?)", (cid, json.dumps(msg, ensure_ascii=False), now))
        self._q("UPDATE conversations SET updated=? WHERE id=?", (now, cid))
        if msg.get("role") == "user":
            self._q("UPDATE conversations SET title=? WHERE id=? AND title=''",
                    (str(msg.get("content"))[:60] if isinstance(msg.get("content"), str) else "Bild", cid))

    def messages(self, cid: str, after_id: int = 0) -> list[tuple[int, dict[str, Any]]]:
        rows = self._q("SELECT id, data FROM messages WHERE conv_id=? AND id>? ORDER BY id", (cid, after_id))
        return [(r["id"], json.loads(r["data"])) for r in rows]

    def conversation(self, cid: str) -> dict[str, Any] | None:
        rows = self._q("SELECT * FROM conversations WHERE id=?", (cid,))
        return dict(rows[0]) if rows else None

    def set_summary(self, cid: str, summary: str, upto: int) -> None:
        self._q("UPDATE conversations SET summary=?, summarized_upto=? WHERE id=?", (summary, upto, cid))

    def conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        return [dict(r) for r in self._q(
            "SELECT id, title, updated FROM conversations WHERE id NOT LIKE 'mission-%' ORDER BY updated DESC LIMIT ?", (limit,))]

    def delete_conversation(self, cid: str) -> None:
        self._q("DELETE FROM messages WHERE conv_id=?", (cid,))
        self._q("DELETE FROM conversations WHERE id=?", (cid,))
        self._q("DELETE FROM pending WHERE conv_id=?", (cid,))

    # ------------------------------------------------------------------ Ausstehende Aktionen
    def set_pending(self, cid: str, data: dict[str, Any] | None) -> None:
        if data is None:
            self._q("DELETE FROM pending WHERE conv_id=?", (cid,))
        else:
            self._q("INSERT OR REPLACE INTO pending(conv_id, data, created) VALUES (?,?,?)",
                    (cid, json.dumps(data, ensure_ascii=False), time.time()))

    def get_pending(self, cid: str, max_age: float = 300) -> dict[str, Any] | None:
        rows = self._q("SELECT data, created FROM pending WHERE conv_id=?", (cid,))
        if not rows:
            return None
        if time.time() - rows[0]["created"] > max_age:
            self.set_pending(cid, None)
            return None
        return json.loads(rows[0]["data"])

    # ------------------------------------------------------------------ Erinnerungen
    # --------------------------------------------------------------- Aufträge
    def add_mission(self, title: str, task: str, schedule: str, next_run: float, kind: str = "mission") -> int:
        return self._x("INSERT INTO missions(title, task, schedule, kind, next_run, created) VALUES (?,?,?,?,?,?)",
                       (title, task, schedule, kind, next_run, time.time()))[0]

    def missions(self, enabled_only: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM missions" + (" WHERE enabled=1" if enabled_only else "") + " ORDER BY id"
        return [dict(r) for r in self._q(sql)]

    def mission(self, mid: int) -> dict[str, Any] | None:
        rows = self._q("SELECT * FROM missions WHERE id=?", (mid,))
        return dict(rows[0]) if rows else None

    def update_mission(self, mid: int, **fields: Any) -> None:
        allowed = {k: v for k, v in fields.items() if k in {"title", "task", "schedule", "enabled", "next_run", "last_run"}}
        if allowed:
            sets = ", ".join(f"{k}=?" for k in allowed)
            self._q(f"UPDATE missions SET {sets} WHERE id=?", (*allowed.values(), mid))

    def mission_ran(self, mid: int) -> None:
        self._q("UPDATE missions SET last_run=? WHERE id=?", (time.time(), mid))

    def delete_mission(self, mid: int) -> bool:
        return self._x("DELETE FROM missions WHERE id=?", (mid,))[1] > 0

    def log_work(self, source: str, title: str, text: str, level: str = "report", conv: str | None = None) -> int:
        return self._x("INSERT INTO worklog(ts, source, title, text, level, conv) VALUES (?,?,?,?,?,?)",
                       (time.time(), source, title, text, level, conv))[0]

    def worklog(self, source: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if source:
            rows = self._q("SELECT * FROM worklog WHERE source=? ORDER BY id DESC LIMIT ?", (source, limit))
        else:
            rows = self._q("SELECT * FROM worklog ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    def work_entry(self, eid: int) -> dict[str, Any] | None:
        rows = self._q("SELECT * FROM worklog WHERE id=?", (eid,))
        return dict(rows[0]) if rows else None

    def update_work(self, eid: int, level: str) -> None:
        self._q("UPDATE worklog SET level=? WHERE id=?", (level, eid))

    def set_title(self, cid: str, title: str) -> None:
        self._q("UPDATE conversations SET title=? WHERE id=?", (title, cid))

    def add_reminder(self, text: str, due: float, repeat: str = "", call: bool = False) -> int:
        return self._x("INSERT INTO reminders(text, due, repeat, created, call) VALUES (?,?,?,?,?)",
                       (text, due, repeat, time.time(), int(call)))[0]

    def due_reminders(self, now: float | None = None) -> list[dict[str, Any]]:
        now = now or time.time()
        return [dict(r) for r in self._q("SELECT * FROM reminders WHERE done=0 AND due<=? ORDER BY due", (now,))]

    def reminders(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self._q("SELECT * FROM reminders WHERE done=0 ORDER BY due")]

    def finish_reminder(self, rid: int, next_due: float | None = None) -> None:
        if next_due:
            self._q("UPDATE reminders SET due=? WHERE id=?", (next_due, rid))
        else:
            self._q("UPDATE reminders SET done=1 WHERE id=?", (rid,))

    def cancel_reminder(self, rid: int) -> bool:
        return self._x("UPDATE reminders SET done=1 WHERE id=? AND done=0", (rid,))[1] > 0


def _similar(a: str, b: str) -> float:
    wa = set(re.findall(r"\w{3,}", a.lower())) - _STOP
    wb = set(re.findall(r"\w{3,}", b.lower())) - _STOP
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


_store: Store | None = None


def store() -> Store:
    global _store
    if _store is None:
        _store = Store()
    return _store


def set_store(s: Store) -> None:
    global _store
    _store = s
