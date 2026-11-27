# Query history and favorites, kept in a local SQLite file

import sqlite3
from contextlib import contextmanager

import config


@contextmanager
def _db():
    config.HISTORY_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(config.HISTORY_PATH)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS history ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                "created_at TEXT DEFAULT (datetime('now','localtime')),"
                "question TEXT, sql TEXT, rows INTEGER, ms INTEGER, error TEXT,"
                "favorite INTEGER DEFAULT 0)"
            )
            yield conn
    finally:
        conn.close()


def add(question, sql, rows=None, ms=None, error=None) -> int:
    with _db() as c:
        return c.execute(
            "INSERT INTO history (question, sql, rows, ms, error) VALUES (?,?,?,?,?)",
            (question, sql, rows, ms, error),
        ).lastrowid


def list_entries(limit=100, favorites=False, search=""):
    where, args = ["1=1"], []
    if favorites:
        where.append("favorite = 1")
    if search:
        where.append("(question LIKE ? OR sql LIKE ?)")
        args += [f"%{search}%"] * 2
    with _db() as c:
        rows = c.execute(
            f"SELECT * FROM history WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?",
            (*args, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def toggle_favorite(entry_id: int):
    with _db() as c:
        c.execute("UPDATE history SET favorite = 1 - favorite WHERE id = ?", (entry_id,))


def clear():
    """Remove everything except favorites."""
    with _db() as c:
        c.execute("DELETE FROM history WHERE favorite = 0")
