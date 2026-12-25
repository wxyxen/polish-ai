"""What was polished in the last 30 days, in one file on this PC."""
import os
import sqlite3
import time
from dataclasses import dataclass
from typing import List

KEEP_DAYS = 30


@dataclass
class Entry:
    id: int
    created: float
    app: str
    kind: str   # action, command or write
    label: str  # The action's name, or what was typed
    original: str
    result: str


class History:
    def __init__(self, folder: str):
        self.path = os.path.join(folder, "history.db")
        self.notice = ""
        try:
            self._open()
        except sqlite3.DatabaseError:
            # Keep the damaged file, but don't let it stop the app
            if getattr(self, "_db", None):
                self._db.close()
            os.replace(self.path, os.path.join(folder, f"history.damaged-{int(time.time())}.db"))
            self.notice = "Your history file was damaged, so a new one was started."
            self._open()

    def _open(self):
        self._db = sqlite3.connect(self.path)
        self._db.execute("PRAGMA secure_delete = ON")  # Deleted text is overwritten, not just hidden
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS entries (id INTEGER PRIMARY KEY, created REAL, app TEXT, kind TEXT,"
            " label TEXT, original TEXT, result TEXT)")
        self.purge()

    def purge(self):
        with self._db:
            self._db.execute("DELETE FROM entries WHERE created < ?", (time.time() - KEEP_DAYS * 86400,))

    def add(self, app: str, kind: str, label: str, original: str, result: str):
        try:
            with self._db:
                self._db.execute(
                    "INSERT INTO entries (created, app, kind, label, original, result) VALUES (?, ?, ?, ?, ?, ?)",
                    (time.time(), app, kind, label, original, result))
            self.purge()
        except (sqlite3.Error, UnicodeEncodeError) as e:
            print(f"Could not save to history: {e}")  # Never a reason to stop the polish itself

    def search(self, text: str = "", limit: int = 200) -> List[Entry]:
        """Newest first. Every word has to appear somewhere in the entry."""
        where, values = [], []
        for word in text.split():
            word = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            where.append("(original || ' ' || result || ' ' || label || ' ' || app) LIKE ? ESCAPE '\\'")
            values.append(f"%{word}%")
        sql = "SELECT * FROM entries" + (" WHERE " + " AND ".join(where) if where else "")
        return [Entry(*row) for row in self._db.execute(sql + " ORDER BY id DESC LIMIT ?", (*values, limit))]

    def recent_commands(self, limit: int = 30) -> List[str]:
        rows = self._db.execute(
            "SELECT label FROM entries WHERE kind IN ('command', 'write') GROUP BY label ORDER BY MAX(id) DESC LIMIT ?",
            (limit,))
        return [row[0] for row in rows]

    def delete(self, entry_id: int):
        with self._db:
            self._db.execute("DELETE FROM entries WHERE id = ?", (entry_id,))

    def clear(self):
        with self._db:
            self._db.execute("DELETE FROM entries")
        self._db.execute("VACUUM")

    def close(self):
        self._db.close()
