"""The audit log: one JSON object per line, append only, chained and signed.

Each line holds the hash of the line before it, its own hash, and an Ed25519 signature of that hash. Changing,
removing, adding or moving a line in the middle is therefore detected, and a new line cannot be made without the
authority's private key.

What it cannot detect on its own: the end of the file being cut off. `verify` returns the number of lines and the last
hash, so that they can be kept somewhere else and compared. Someone who holds the private key can also rewrite the log.
"""

import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass

VERSION = 1
GENESIS = "0" * 64
FIELDS = {"v", "n", "time", "event", "details", "prev", "hash", "sig"}
_EVENT = re.compile(r"[a-z][a-z0-9-]{0,63}\Z")
MAX_LINE = 32768


class JournalError(Exception):
    """The log is unusable or refused a line. The message never contains log content."""


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def _now() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _digest(body: dict) -> str:
    return hashlib.sha256(canonical(body)).hexdigest()


def parse_line(raw: bytes) -> dict:
    """Check the form and the hash of one line (without its newline)."""
    try:
        line = json.loads(raw.decode("ascii"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise JournalError("not a JSON line") from None
    if not isinstance(line, dict) or set(line) != FIELDS or line["v"] != VERSION:
        raise JournalError("unexpected fields")
    body = {key: value for key, value in line.items() if key not in ("hash", "sig")}
    if _digest(body) != line["hash"]:
        raise JournalError("wrong hash")
    if canonical(line) != raw:
        raise JournalError("not in canonical form")
    return line


class Journal:
    def __init__(self, path: str, sign: Callable[[bytes], bytes], now: Callable[[], str] = _now):
        self._path = path
        self._sign = sign
        self._now = now
        fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
        os.close(fd)

    def write(self, event: str, details: dict | None = None) -> int:
        """Append one line and force it to disk. Raises if it cannot: the caller must then refuse to go on."""
        if _EVENT.match(event) is None:
            raise JournalError("event name refused")
        fd = os.open(self._path, os.O_RDWR | os.O_APPEND | os.O_CLOEXEC | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            last = self._last(fd)
            number, prev = (1, GENESIS) if last is None else (last["n"] + 1, last["hash"])
            body = {"v": VERSION, "n": number, "time": self._now(), "event": event, "details": details or {},
                    "prev": prev}
            digest = _digest(body)
            raw = canonical({**body, "hash": digest, "sig": self._sign(bytes.fromhex(digest)).hex()}) + b"\n"
            if len(raw) > MAX_LINE:
                raise JournalError("line too long")
            size = os.fstat(fd).st_size
            try:
                if os.write(fd, raw) != len(raw):
                    raise JournalError("incomplete write")
                os.fsync(fd)
            except (JournalError, OSError):
                # Take back what was written. Half a line left here would make every later line refused, even once
                # the disk has room again.
                with contextlib.suppress(OSError):
                    os.ftruncate(fd, size)
                raise
            return number
        finally:
            os.close(fd)

    @staticmethod
    def _last(fd: int) -> dict | None:
        size = os.fstat(fd).st_size
        if size == 0:
            return None
        tail = os.pread(fd, min(size, MAX_LINE + 1), max(0, size - MAX_LINE - 1))
        if not tail.endswith(b"\n"):
            raise JournalError("the last line is incomplete")
        return parse_line(tail[:-1].rsplit(b"\n", 1)[-1])


@dataclass(frozen=True)
class Verdict:
    ok: bool
    lines: int
    last_hash: str
    bad_line: int = 0
    reason: str = ""


def verify(path: str, check: Callable[[bytes, bytes], bool]) -> Verdict:
    """Read the whole log. `check(signature, message)` tells whether a signature is good."""
    prev, count = GENESIS, 0
    with open(path, "rb") as file:
        for number, raw in enumerate(file, 1):
            try:
                if not raw.endswith(b"\n"):
                    raise JournalError("incomplete line")
                line = parse_line(raw[:-1])
                if line["n"] != number or line["prev"] != prev:
                    raise JournalError("broken chain")
                if not check(bytes.fromhex(line["sig"]), bytes.fromhex(line["hash"])):
                    raise JournalError("wrong signature")
            except (JournalError, ValueError, TypeError) as error:
                reason = str(error) if isinstance(error, JournalError) else "malformed line"
                return Verdict(False, count, prev, number, reason)
            prev, count = line["hash"], number
    return Verdict(True, count, prev)
