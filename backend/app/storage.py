"""SQLite repository for saved argument maps."""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .models import Analysis, Stored, Summary


def _path() -> str:
    return os.getenv("CARTOGRAPHER_DB", "cartographer.db")


@contextmanager
def _connect():
    conn = sqlite3.connect(_path())
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS analyses (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                     "created_at TEXT NOT NULL, body TEXT NOT NULL)")
        with conn:
            yield conn
    finally:
        conn.close()


def create(analysis: Analysis) -> Stored:
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _connect() as c:
        cur = c.execute("INSERT INTO analyses (created_at, body) VALUES (?, ?)", (created, analysis.model_dump_json()))
    return Stored(id=cur.lastrowid, created_at=created, **analysis.model_dump())


def get(analysis_id: int) -> Stored | None:
    with _connect() as c:
        row = c.execute("SELECT id, created_at, body FROM analyses WHERE id=?", (analysis_id,)).fetchone()
    return Stored(id=row[0], created_at=row[1], **Analysis.model_validate_json(row[2]).model_dump()) if row else None


def list_all() -> list[Summary]:
    with _connect() as c:
        rows = c.execute("SELECT id, created_at, body FROM analyses ORDER BY id DESC").fetchall()
    out = []
    for id_, created, body in rows:
        a = Analysis.model_validate_json(body)
        out.append(Summary(id=id_, title=a.title, created_at=created, claims=a.stats["claims"],
                           unanswered=a.stats["unanswered"]))
    return out


def delete(analysis_id: int) -> bool:
    with _connect() as c:
        return c.execute("DELETE FROM analyses WHERE id=?", (analysis_id,)).rowcount > 0
