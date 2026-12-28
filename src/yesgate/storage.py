"""Passkeys on disk (SQLite). Only public keys are stored: this file holds no secret that could approve anything."""

import os
import secrets
import sqlite3
from dataclasses import dataclass

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS passkeys (
    id TEXT PRIMARY KEY,
    data BLOB NOT NULL,
    counter INTEGER NOT NULL,
    label TEXT NOT NULL,
    created INTEGER NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
"""


@dataclass(frozen=True)
class Passkey:
    id: str
    data: bytes
    counter: int
    label: str
    created: int


class Storage:
    """Called under the authority's lock."""

    def __init__(self, path: str):
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        os.close(fd)
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        self._db.close()

    def user_handle(self) -> bytes:
        self._db.execute("INSERT OR IGNORE INTO meta VALUES ('user', ?)", (secrets.token_hex(16),))
        return bytes.fromhex(self._db.execute("SELECT value FROM meta WHERE key = 'user'").fetchone()[0])

    def stopped(self) -> bool:
        row = self._db.execute("SELECT value FROM meta WHERE key = 'stopped'").fetchone()
        return row is not None and row[0] != "0"

    def set_stopped(self, value: bool) -> None:
        self._db.execute("INSERT OR REPLACE INTO meta VALUES ('stopped', ?)", ("1" if value else "0",))

    def passkeys(self) -> list[Passkey]:
        rows = self._db.execute(
            "SELECT id, data, counter, label, created FROM passkeys WHERE active = 1 ORDER BY created, id")
        return [Passkey(*row) for row in rows]

    def known(self, ident: str) -> bool:
        """True even for a removed passkey: a removed passkey never comes back."""
        return self._db.execute("SELECT 1 FROM passkeys WHERE id = ?", (ident,)).fetchone() is not None

    def add(self, passkey: Passkey) -> None:
        self._db.execute(
            "INSERT INTO passkeys (id, data, counter, label, created) VALUES (?, ?, ?, ?, ?)",
            (passkey.id, passkey.data, passkey.counter, passkey.label, passkey.created))

    def set_counter(self, ident: str, counter: int) -> None:
        self._db.execute("UPDATE passkeys SET counter = ? WHERE id = ?", (counter, ident))

    def remove(self, ident: str) -> None:
        self._db.execute("UPDATE passkeys SET active = 0 WHERE id = ?", (ident,))

    def remove_all(self) -> None:
        self._db.execute("UPDATE passkeys SET active = 0")
