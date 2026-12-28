"""Reading inside the declared folders, and nowhere else.

Each path is opened one component at a time, relative to the folder above it and without following links. There is no
moment between a check and its use in which a link could be swapped in.
"""

import os
import stat
import time
from collections.abc import Iterator
from contextlib import contextmanager

from . import Refusal
from .config import Folder
from .redact import blocked, redact_lines

MAX_FILE = 2 * 1024 * 1024
MAX_LINES = 2000
MAX_LINE_CHARS = 2000
MAX_ENTRIES = 1000
MAX_MATCHES = 100
MAX_SEARCHED = 20000
MAX_DEPTH = 40
SEARCH_S = 10
_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC


def _parts(path: str) -> list[str]:
    if not isinstance(path, str) or len(path) > 4096 or "\0" in path or path.startswith("/") or "\\" in path:
        raise Refusal("path-refused")
    parts = [part for part in path.split("/") if part not in ("", ".")]
    if ".." in parts:
        raise Refusal("path-refused")
    if any(blocked(part) for part in parts):
        raise Refusal("path-blocked")
    return parts


class Folders:
    def __init__(self, folders: dict[str, Folder]):
        self._folders = folders

    def names(self) -> list[str]:
        return list(self._folders)

    @contextmanager
    def _directory(self, name: str, parts: list[str]) -> Iterator[int]:
        folder = self._folders.get(name) if isinstance(name, str) else None
        if folder is None:
            raise Refusal("unknown-folder")
        try:
            fd = os.open(folder.path, _DIR)
        except OSError:
            raise Refusal("folder-unavailable") from None
        try:
            for part in parts:
                try:
                    below = os.open(part, _DIR | os.O_NOFOLLOW, dir_fd=fd)
                except OSError:
                    raise Refusal("not-found") from None
                os.close(fd)
                fd = below
            yield fd
        finally:
            os.close(fd)

    @staticmethod
    def _read(directory: int, name: str) -> str:
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=directory)
        except OSError:
            raise Refusal("not-found") from None
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            raise Refusal("not-a-file")
        with os.fdopen(fd, "rb") as file:
            try:
                raw = file.read(MAX_FILE + 1)
            except OSError:
                raise Refusal("not-found") from None
        if len(raw) > MAX_FILE:
            raise Refusal("file-too-large")
        if b"\0" in raw:
            raise Refusal("not-text")
        return raw.decode("utf-8", errors="replace")

    def list_dir(self, folder: str, path: str = "") -> dict:
        entries = []
        with self._directory(folder, _parts(path)) as fd, os.scandir(fd) as found:
            for entry in found:
                if len(entries) >= MAX_ENTRIES:
                    return {"entries": sorted(entries, key=lambda e: e["name"]), "truncated": True}
                if blocked(entry.name):
                    kind = "blocked"
                elif entry.is_symlink():
                    kind = "link"
                else:
                    kind = "folder" if entry.is_dir(follow_symlinks=False) else "file"
                entries.append({"name": entry.name, "type": kind})
        return {"entries": sorted(entries, key=lambda e: e["name"]), "truncated": False}

    def read_file(self, folder: str, path: str, first_line: int = 1, max_lines: int = 500) -> dict:
        parts = _parts(path)
        if not parts:
            raise Refusal("not-a-file")
        if type(first_line) is not int or type(max_lines) is not int or first_line < 1 or max_lines < 1:
            raise Refusal("range-refused")
        with self._directory(folder, parts[:-1]) as fd:
            text = self._read(fd, parts[-1])
        # The whole file is filtered first, so that the middle of a key is still recognised.
        lines = redact_lines(text.splitlines())
        chosen = lines[first_line - 1 : first_line - 1 + min(max_lines, MAX_LINES)]
        return {
            "text": "\n".join(line[:MAX_LINE_CHARS] for line in chosen),
            "first_line": first_line,
            "lines": len(chosen),
            "total_lines": len(lines),
        }

    def search(self, folder: str, text: str, path: str = "") -> dict:
        """Find an exact text, ignoring case."""
        if not isinstance(text, str) or not 2 <= len(text) <= 200:
            raise Refusal("search-text-refused")
        needle, matches, searched = text.casefold(), [], 0
        end = time.monotonic() + SEARCH_S
        start = _parts(path)
        waiting = [start]
        while waiting:
            parts = waiting.pop()
            try:
                with self._directory(folder, parts) as fd, os.scandir(fd) as found:
                    entries = sorted(found, key=lambda e: e.name)
                    for entry in entries:
                        if searched >= MAX_SEARCHED or time.monotonic() > end:
                            return {"matches": matches, "truncated": True}
                        if blocked(entry.name) or entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if len(parts) < MAX_DEPTH:
                                waiting.append([*parts, entry.name])
                            continue
                        searched += 1
                        try:
                            lines = redact_lines(self._read(fd, entry.name).splitlines())
                        except Refusal:
                            continue
                        for number, line in enumerate(lines, 1):
                            if needle in line.casefold():
                                if len(matches) >= MAX_MATCHES:
                                    return {"matches": matches, "truncated": True}
                                matches.append({"path": "/".join([*parts, entry.name]), "line": number,
                                                "text": line.strip()[:300]})
            except Refusal:
                if parts is start:
                    raise
        return {"matches": matches, "truncated": False}
