"""Run one approved command: exact words, no shell, a small environment, a time limit, and the stop button."""

import hashlib
import os
import signal
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from .redact import redact

KEPT_BYTES = 65536
CHECK_EVERY_S = 1.0


@dataclass(frozen=True)
class Result:
    outcome: str
    exit_code: int | None
    duration_ms: int
    output: str
    output_sha256: str
    output_bytes: int
    truncated: bool


def _kill(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        return


def run(action: dict, stopped: Callable[[], bool]) -> Result:
    env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": os.environ.get("HOME", "/tmp"),  # noqa: S108
           "LANG": "C.UTF-8"}
    env.update({name: os.environ[name] for name in action["env"] if name in os.environ})
    begin = time.monotonic()
    digest, tail, total = hashlib.sha256(), bytearray(), 0

    def result(outcome: str, code: int | None) -> Result:
        kept, cut = bytes(tail), total > len(tail)
        start = kept.find(b"\n") + 1
        if cut and 0 < start < len(kept):
            # What is kept begins in the middle of a line, perhaps in the middle of a secret: start at the next line.
            kept = kept[start:]
        text = redact(kept.decode("utf-8", errors="replace"), cut)
        return Result(outcome, code, int((time.monotonic() - begin) * 1000), text, digest.hexdigest(), total, cut)

    try:
        process = subprocess.Popen(
            action["command"], cwd=action["cwd"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, start_new_session=True, bufsize=0)
    except (OSError, ValueError):
        return result("not-started", None)

    def collect() -> None:
        nonlocal total
        while chunk := process.stdout.read(65536):
            digest.update(chunk)
            total += len(chunk)
            tail.extend(chunk)
            del tail[:-KEPT_BYTES]

    reader = threading.Thread(target=collect, daemon=True)
    reader.start()
    outcome = "exited"
    while True:
        left = begin + action["timeout_s"] - time.monotonic()
        try:
            process.wait(timeout=max(0.01, min(CHECK_EVERY_S, left)))
            break
        except subprocess.TimeoutExpired:
            if left <= 0:
                outcome = "timeout"
            elif stopped():
                outcome = "stopped"
            else:
                continue
            _kill(process)
            process.wait()
            break
    _kill(process)  # Children left behind by the command end with it.
    reader.join(timeout=5)
    return result(outcome, process.returncode if outcome == "exited" else None)
