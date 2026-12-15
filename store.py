"""
Data store for the leaderboard bot.

While the bot runs, data lives in an in-memory SQLite database. Between runs it is
saved as a plain SQL text file (data/times.sql) that GitHub Actions commits back to
the repository. Text keeps every change readable in the commit history and keeps
the repository small, since each run only appends a few lines.

Discord user IDs are never written in the clear. Every user ID is encrypted with the
DATA_KEY secret before it reaches the database, and decrypted on the way out, so
the public file only holds tokens like "Fq3...". The encryption (AES-SIV) is
deterministic: one member always gets the same token, so "best time per member"
still works, but nobody without the key can turn a token back into an ID.

Make a new key with:   python store.py --new-key
"""

import base64
import binascii
import os
import secrets
import sqlite3
import sys
import time
from typing import Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESSIV

USER_FIELDS = ("user_id", "author_id")


class KeyError_(Exception):
    pass


class UserIdCipher:
    """Turns Discord user IDs into opaque tokens and back."""

    def __init__(self, key_text: str):
        try:
            key = base64.urlsafe_b64decode(key_text.strip().encode())
        except (binascii.Error, ValueError):
            raise KeyError_("DATA_KEY isn't valid. Make one with: python store.py --new-key")
        if len(key) != 64:
            raise KeyError_("DATA_KEY has the wrong length. Make one with: python store.py --new-key")
        self.aead = AESSIV(key)

    def encode(self, user_id) -> str:
        data = int(user_id).to_bytes(8, "big")
        return base64.urlsafe_b64encode(self.aead.encrypt(data, None)).decode().rstrip("=")

    def decode(self, token: str) -> int:
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
        try:
            return int.from_bytes(self.aead.decrypt(raw, None), "big")
        except InvalidTag:
            raise KeyError_("DATA_KEY doesn't match the saved data. The key was changed or lost.")


def new_key() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(64)).decode()

SCHEMA = """
CREATE TABLE IF NOT EXISTS stages (
    id        INTEGER PRIMARY KEY,
    rally     TEXT NOT NULL,
    stage     TEXT NOT NULL,
    surface   TEXT,
    aliases   TEXT,
    thread_id INTEGER NOT NULL,
    weather   TEXT
);
CREATE TABLE IF NOT EXISTS entries (
    id               INTEGER PRIMARY KEY,
    stage_id         INTEGER NOT NULL REFERENCES stages(id) ON DELETE CASCADE,
    user_id          TEXT NOT NULL,
    time_ms          INTEGER NOT NULL,
    car              TEXT NOT NULL,
    car_class        TEXT,
    conditions       TEXT NOT NULL,
    proof_channel_id INTEGER,
    proof_message_id INTEGER,
    proof_url        TEXT,
    created_at       INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_entries_stage ON entries (stage_id, user_id, time_ms);
CREATE TABLE IF NOT EXISTS submissions (
    id         INTEGER PRIMARY KEY,
    message_id INTEGER NOT NULL UNIQUE,
    author_id  TEXT NOT NULL,
    status     TEXT NOT NULL,
    card_id    INTEGER,
    card_hash  TEXT,
    note       TEXT,
    stage_id   INTEGER,
    rally      TEXT,
    stage      TEXT,
    time_ms    INTEGER,
    car        TEXT,
    car_class  TEXT,
    conditions TEXT,
    weather    TEXT,
    daytime    TEXT,
    ocr_notes  TEXT,
    entry_id   INTEGER,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""

SUBMISSION_FIELDS = {"status", "card_id", "card_hash", "note", "stage_id", "rally", "stage", "time_ms",
                     "car", "car_class", "conditions", "weather", "daytime", "ocr_notes", "entry_id"}
STAGE_FIELDS = {"rally", "stage", "surface", "aliases", "thread_id", "weather"}

# Columns added after the first release. Data saved by an older version gets them on load.
# To add a column later: add it to SCHEMA above and list it here too.
MIGRATIONS = [
    ("stages", "weather", "TEXT"),
    ("submissions", "weather", "TEXT"),
    ("submissions", "daytime", "TEXT"),
]


class Store:
    def __init__(self, dump_path: Optional[str] = None, key: Optional[str] = None):
        if not key:
            raise KeyError_("Missing DATA_KEY. Make one with: python store.py --new-key")
        self.cipher = UserIdCipher(key)
        self.dump_path = dump_path
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        if dump_path and os.path.exists(dump_path):
            with open(dump_path, encoding="utf-8") as f:
                self.conn.executescript(f.read())
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.commit()

    def _migrate(self):
        for table, column, kind in MIGRATIONS:
            existing = {row[1] for row in self.conn.execute(f"PRAGMA table_info({table})")}
            if column not in existing:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
        self.conn.commit()

    def save(self):
        if not self.dump_path:
            return
        os.makedirs(os.path.dirname(self.dump_path) or ".", exist_ok=True)
        tmp = self.dump_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for line in self.conn.iterdump():
                f.write(line + "\n")
        os.replace(tmp, self.dump_path)

    # ------------------------------------------------------------ basics
    def _decode(self, row):
        """Rows come out as dicts with user IDs decrypted back to plain integers."""
        if row is None:
            return None
        out = dict(row)
        for field in USER_FIELDS:
            if out.get(field) is not None:
                out[field] = self.cipher.decode(out[field])
        return out

    def _one(self, sql, *args):
        return self._decode(self.conn.execute(sql, args).fetchone())

    def _all(self, sql, *args):
        return [self._decode(r) for r in self.conn.execute(sql, args).fetchall()]

    def _uid(self, user_id) -> str:
        return self.cipher.encode(user_id)

    def encrypt_user(self, user_id) -> str:
        """For anything outside the tables that needs to remember a member (like meta values)."""
        return self.cipher.encode(user_id)

    def decrypt_user(self, token: str) -> int:
        return self.cipher.decode(token)

    def _write(self, sql, *args) -> int:
        cur = self.conn.execute(sql, args)
        self.conn.commit()
        return cur.lastrowid

    # ------------------------------------------------------------ meta
    def get_meta(self, key, default=None):
        row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_meta(self, key, value):
        self._write("INSERT INTO meta (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value", key, str(value))

    # ------------------------------------------------------------ stages
    def get_stage(self, stage_id):
        return self._one("SELECT * FROM stages WHERE id = ?", stage_id)

    def all_stages(self):
        return self._all("SELECT * FROM stages ORDER BY rally, stage")

    def add_stage(self, rally, stage, surface, aliases, thread_id, weather=None) -> int:
        return self._write("INSERT INTO stages (rally, stage, surface, aliases, thread_id, weather) "
                           "VALUES (?, ?, ?, ?, ?, ?)", rally, stage, surface, aliases, thread_id, weather)

    def update_stage(self, stage_id, **fields):
        bad = set(fields) - STAGE_FIELDS
        if bad:
            raise ValueError(f"Unknown stage fields: {bad}")
        if fields:
            sets = ", ".join(f"{k} = ?" for k in fields)
            self._write(f"UPDATE stages SET {sets} WHERE id = ?", *fields.values(), stage_id)

    def merge_stages(self, from_id, into_id) -> int:
        """Move every entry (and open submission) from one stage to another, then delete the first."""
        moved = self.conn.execute("UPDATE entries SET stage_id = ? WHERE stage_id = ?", (into_id, from_id)).rowcount
        self.conn.execute("UPDATE submissions SET stage_id = ? WHERE stage_id = ?", (into_id, from_id))
        self.conn.execute("DELETE FROM stages WHERE id = ?", (from_id,))
        self.conn.commit()
        return moved

    # ------------------------------------------------------------ entries
    def board(self, stage_id: int, limit: int = -1):
        """Each member's best entry on a stage, fastest first. Ties go to whoever set it first."""
        return self._all(
            """
            SELECT e.* FROM entries e
            WHERE e.stage_id = ? AND e.id = (
                SELECT e2.id FROM entries e2
                WHERE e2.stage_id = e.stage_id AND e2.user_id = e.user_id
                ORDER BY e2.time_ms, e2.created_at, e2.id LIMIT 1)
            ORDER BY e.time_ms, e.created_at, e.id
            LIMIT ?
            """, stage_id, limit)

    def user_best(self, stage_id: int, user_id: int):
        return self._one("SELECT * FROM entries WHERE stage_id = ? AND user_id = ? "
                         "ORDER BY time_ms, created_at, id LIMIT 1", stage_id, self._uid(user_id))

    def rank_of(self, stage_id: int, user_id: int):
        rows = self.board(stage_id)
        for i, row in enumerate(rows, 1):
            if row["user_id"] == user_id:
                return i, len(rows)
        return None, len(rows)

    def user_stage_ids(self, user_id: int):
        return [r["stage_id"] for r in self._all("SELECT DISTINCT stage_id FROM entries WHERE user_id = ?", self._uid(user_id))]

    def add_entry(self, stage_id, user_id, time_ms, car, car_class, conditions) -> int:
        return self._write(
            "INSERT INTO entries (stage_id, user_id, time_ms, car, car_class, conditions, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)", stage_id, self._uid(user_id), time_ms, car, car_class, conditions,
            int(time.time()))

    def set_proof(self, entry_id, channel_id, message_id, url):
        self._write("UPDATE entries SET proof_channel_id = ?, proof_message_id = ?, proof_url = ? WHERE id = ?",
                    channel_id, message_id, url, entry_id)

    def stages_with_times(self) -> int:
        return self.conn.execute("SELECT COUNT(DISTINCT stage_id) FROM entries").fetchone()[0]

    def get_entry(self, entry_id):
        return self._one("SELECT * FROM entries WHERE id = ?", entry_id)

    def delete_entry(self, entry_id):
        self._write("DELETE FROM entries WHERE id = ?", entry_id)

    def known_cars(self, limit: int = 500):
        return [r["car"] for r in self.conn.execute(
            "SELECT car FROM entries GROUP BY car ORDER BY COUNT(*) DESC LIMIT ?", (limit,)).fetchall()]

    # ------------------------------------------------------------ submissions
    def claim_submission(self, message_id, author_id) -> Optional[int]:
        """Claim a screenshot message. Returns its submission id if it still needs processing
        (new, or left half done by a run that crashed), else None."""
        now = int(time.time())
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO submissions (message_id, author_id, status, created_at, updated_at) "
            "VALUES (?, ?, 'processing', ?, ?)", (message_id, self._uid(author_id), now, now))
        self.conn.commit()
        if cur.rowcount:
            return cur.lastrowid
        row = self.conn.execute("SELECT id, status FROM submissions WHERE message_id = ?", (message_id,)).fetchone()
        return row["id"] if row["status"] == "processing" else None

    def get_submission(self, sid):
        return self._one("SELECT * FROM submissions WHERE id = ?", sid)

    def submission_by_card(self, card_id):
        return self._one("SELECT * FROM submissions WHERE card_id = ?", card_id)

    def stuck_submissions(self):
        return self._all("SELECT * FROM submissions WHERE status = 'processing' ORDER BY id")

    def open_submissions(self):
        return self._all("SELECT * FROM submissions WHERE status = 'pending' AND card_id IS NOT NULL ORDER BY id")

    def update_submission(self, sid, **fields):
        bad = set(fields) - SUBMISSION_FIELDS
        if bad:
            raise ValueError(f"Unknown submission fields: {bad}")
        if fields:
            sets = ", ".join(f"{k} = ?" for k in fields)
            self._write(f"UPDATE submissions SET {sets}, updated_at = ? WHERE id = ?",
                        *fields.values(), int(time.time()), sid)


if __name__ == "__main__":
    if "--new-key" in sys.argv:
        print(new_key())
    else:
        print("Usage: python store.py --new-key")
