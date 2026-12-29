"""The authority: it alone decides whether an action may run.

Rules kept here:
- the command comes from the authority's own configuration, never from the MCP server;
- the log is written before a permission is given: no log, no permission;
- an approval is for one request and can be claimed once;
- stopping needs nothing, starting again needs a passkey.
"""

import hashlib
import hmac
import secrets
import shlex
import sqlite3
import threading
import time
from dataclasses import dataclass

from . import Refusal
from .config import Config
from .journal import Journal, JournalError, canonical
from .passkeys import Ceremony, Passkeys
from .storage import Storage

WAITING_S = 3600
APPROVED_S = 300
REPORT_MARGIN_S = 60
MAX_WAITING = 5
MAX_KEPT = 50
SETUP_S = 1800
SETUP_TRIES = 5
MAX_REASON = 300
MAX_LABEL = 40

WAITING, APPROVED, RUNNING, FINISHED = "waiting", "approved", "running", "finished"
REFUSED, EXPIRED, CANCELLED, LOST = "refused", "expired", "cancelled", "lost"
OPEN = (WAITING, APPROVED, RUNNING)
OUTCOMES = ("exited", "timeout", "stopped", "not-started")


@dataclass
class Request:
    id: str
    action: dict
    reason: str
    digest: str
    created: int
    deadline: float
    wall_deadline: float
    state: str = WAITING
    approved_by: str = ""
    claim: str = ""
    outcome: str = ""
    exit_code: int | None = None


def _clean(value: object, limit: int, refusal: str, empty: bool = False) -> str:
    if not isinstance(value, str) or len(value) > limit or not value.isprintable():
        raise Refusal(refusal)
    value = value.strip()
    if not value and not empty:
        raise Refusal(refusal)
    return value


class Authority:
    def __init__(self, config: Config, storage: Storage, journal: Journal, monotonic=time.monotonic, wall=time.time):
        self._config = config
        self._storage = storage
        self._journal = journal
        self._clock = monotonic
        self._wall = wall
        self._lock = threading.RLock()
        self._requests: dict[str, Request] = {}
        self._passkeys = Passkeys(storage, config.origin, monotonic)
        self._stopped = storage.stopped()
        self._setup_code = ""
        self._setup_tries = 0
        self._setup_until = 0.0
        self._log("authority-started", {"stopped": self._stopped})

    # --- small helpers ---------------------------------------------------------------------------------------------

    def _log(self, event: str, details: dict) -> None:
        try:
            self._journal.write(event, details)
        except (JournalError, OSError):
            raise Refusal("log-unavailable") from None

    def _get(self, ident: object) -> Request:
        request = self._requests.get(ident) if isinstance(ident, str) else None
        if request is None:
            raise Refusal("unknown-request")
        return request

    def _sweep(self) -> None:
        """Close what is out of time. The safe state is set first, then logged."""
        now, wall = self._clock(), self._wall()
        for request in self._requests.values():
            # The first clock stands still while the computer sleeps, so the clock of the day is read too. That one can
            # be set by hand: it may end a wait early, but it never touches an action that runs.
            late = request.deadline <= now or (request.state != RUNNING and request.wall_deadline <= wall)
            if request.state in OPEN and late:
                before, request.state = request.state, LOST if request.state == RUNNING else EXPIRED
                request.claim = ""
                self._log(f"request-{request.state}", {"request": request.id, "was": before})
        closed = [r.id for r in self._requests.values() if r.state not in OPEN]
        for ident in closed[: max(0, len(self._requests) - MAX_KEPT)]:
            del self._requests[ident]

    # --- for the MCP server (Unix socket) --------------------------------------------------------------------------

    def check(self) -> dict:
        with self._lock:
            if self._stopped:
                raise Refusal("stopped")
            return {}

    def request(self, action: object, reason: object = "") -> dict:
        with self._lock:
            self._sweep()
            self.check()
            known = self._config.actions.get(action) if isinstance(action, str) else None
            if known is None:
                raise Refusal("unknown-action")
            reason = _clean(reason, MAX_REASON, "reason-refused", empty=True)
            if not self._storage.passkeys():
                raise Refusal("no-passkey")
            if sum(r.state == WAITING for r in self._requests.values()) >= MAX_WAITING:
                raise Refusal("too-many-waiting")
            ident = secrets.token_hex(8)
            definition = known.as_dict()
            digest = hashlib.sha256(
                canonical({"request": ident, "action": definition, "reason": reason})).hexdigest()
            self._log("request-received", {
                "request": ident, "action": definition, "reason": reason, "digest": digest})
            self._requests[ident] = Request(
                ident, definition, reason, digest, int(self._wall()), self._clock() + WAITING_S,
                self._wall() + WAITING_S)
            return {"request": ident, "state": WAITING, "page": self._config.origin}

    def status(self, ident: object) -> dict:
        with self._lock:
            self._sweep()
            request = self._get(ident)
            return {"request": request.id, "state": request.state, "outcome": request.outcome,
                    "exit_code": request.exit_code}

    def claim(self, ident: object) -> dict:
        """Give the approved command, once."""
        with self._lock:
            self._sweep()
            self.check()
            request = self._get(ident)
            if request.state != APPROVED:
                raise Refusal(f"request-{request.state}")
            self._log("action-started", {"request": request.id, "digest": request.digest})
            request.state = RUNNING
            request.claim = secrets.token_urlsafe(32)
            request.deadline = self._clock() + request.action["timeout_s"] + REPORT_MARGIN_S
            return {"claim": request.claim, "action": request.action}

    def finish(self, ident: object, claim: object, outcome: object, exit_code: object, duration_ms: object,
               output_sha256: object, output_bytes: object) -> dict:
        with self._lock:
            self._sweep()
            request = self._get(ident)
            if request.state != RUNNING:
                raise Refusal(f"request-{request.state}")
            if not isinstance(claim, str) or not hmac.compare_digest(claim.encode(), request.claim.encode()):
                raise Refusal("claim-refused")
            if (
                outcome not in OUTCOMES
                or not (exit_code is None or type(exit_code) is int)
                or type(duration_ms) is not int
                or type(output_bytes) is not int
                or not isinstance(output_sha256, str)
                or len(output_sha256) != 64
                or not output_sha256.isalnum()
            ):
                raise Refusal("result-refused")
            request.state, request.claim = FINISHED, ""
            request.outcome, request.exit_code = outcome, exit_code
            self._log("action-finished", {
                "request": request.id, "outcome": outcome, "exit_code": exit_code, "duration_ms": duration_ms,
                "output_sha256": output_sha256, "output_bytes": output_bytes})
            return {}

    # --- for the owner (approval page) -----------------------------------------------------------------------------

    def new_setup_code(self) -> str | None:
        """A code to register the first passkey. None when a passkey already exists."""
        with self._lock:
            if self._storage.passkeys():
                return None
            self._setup_code = "-".join(secrets.token_hex(2) for _ in range(4))
            self._setup_tries = SETUP_TRIES
            self._setup_until = self._clock() + SETUP_S
            return self._setup_code

    def _check_setup_code(self, code: object) -> None:
        if self._storage.passkeys():
            raise Refusal("already-set-up")
        if not self._setup_code or self._setup_tries <= 0 or self._setup_until <= self._clock():
            raise Refusal("setup-code-expired")
        given = code.strip().lower().encode() if isinstance(code, str) else b""
        if not hmac.compare_digest(given, self._setup_code.encode()):
            # Only a wrong code uses up a try: cancelling the passkey window must not close the setup.
            self._setup_tries -= 1
            self._log("setup-code-refused", {"tries_left": self._setup_tries})
            raise Refusal("setup-code-wrong")

    def overview(self) -> dict:
        with self._lock:
            self._sweep()
            requests = [{
                "id": r.id, "state": r.state, "name": r.action["name"], "description": r.action["description"],
                "command": shlex.join(r.action["command"]), "cwd": r.action["cwd"],
                "timeout_s": r.action["timeout_s"], "env": r.action["env"], "reason": r.reason, "digest": r.digest,
                "created": r.created, "approved_by": r.approved_by, "outcome": r.outcome, "exit_code": r.exit_code,
            } for r in reversed(self._requests.values())]
            passkeys = [{"id": p.id, "label": p.label, "created": p.created} for p in self._storage.passkeys()]
            return {"stopped": self._stopped, "requests": requests, "passkeys": passkeys}

    def begin(self, kind: object, data: dict) -> dict:
        """Prepare a passkey ceremony."""
        with self._lock:
            self._sweep()
            if kind == "setup":
                label = _clean(data.get("label"), MAX_LABEL, "label-refused")
                self._check_setup_code(data.get("code"))
                ident, options = self._passkeys.begin_registration({"label": label, "first": True})
            elif kind == "register":
                grant = self._passkeys.take(str(data.get("grant")))
                if grant.purpose != "grant":
                    raise Refusal("ceremony-expired")
                ident, options = self._passkeys.begin_registration({**grant.subject, "first": False})
            elif kind == "add-passkey":
                label = _clean(data.get("label"), MAX_LABEL, "label-refused")
                ident, options = self._passkeys.begin_proof(kind, {"label": label})
            elif kind == "remove-passkey":
                target = data.get("passkey")
                if target not in [p.id for p in self._storage.passkeys()]:
                    raise Refusal("unknown-passkey")
                ident, options = self._passkeys.begin_proof(kind, {"passkey": target})
            elif kind == "approve":
                self.check()
                request = self._get(data.get("request"))
                if request.state != WAITING:
                    raise Refusal(f"request-{request.state}")
                if data.get("digest") != request.digest:
                    raise Refusal("page-out-of-date")
                ident, options = self._passkeys.begin_proof(kind, {"request": request.id, "digest": request.digest})
            elif kind == "resume":
                if not self._stopped:
                    raise Refusal("not-stopped")
                ident, options = self._passkeys.begin_proof(kind, {})
            else:
                raise Refusal("unknown-operation")
            return {"ceremony": ident, "options": options}

    def complete(self, ident: object, response: object) -> dict:
        """Check the passkey's answer, then do what the ceremony was prepared for."""
        with self._lock:
            self._sweep()
            ceremony = self._passkeys.take(ident if isinstance(ident, str) else "")
            if ceremony.purpose == "register":
                return self._register(ceremony, response)
            if ceremony.purpose == "grant":
                raise Refusal("ceremony-expired")
            try:
                passkey, counter = self._passkeys.finish_proof(ceremony, response)
            except Refusal:
                self._log("passkey-refused", {"for": ceremony.purpose})
                raise
            self._storage.set_counter(passkey.id, counter)
            by = {"passkey": passkey.label, "passkey_id": passkey.id}
            subject = ceremony.subject
            if ceremony.purpose == "approve":
                self.check()
                request = self._get(subject["request"])
                if request.state != WAITING:
                    raise Refusal(f"request-{request.state}")
                self._log("request-approved", {"request": request.id, "digest": subject["digest"], **by})
                request.state, request.approved_by = APPROVED, passkey.label
                request.deadline, request.wall_deadline = self._clock() + APPROVED_S, self._wall() + APPROVED_S
            elif ceremony.purpose == "resume":
                self._log("resumed", by)
                self._storage.set_stopped(False)
                self._stopped = False
            elif ceremony.purpose == "add-passkey":
                return {"grant": self._passkeys.open("grant", {"label": subject["label"], "by": passkey.id}, None)}
            elif ceremony.purpose == "remove-passkey":
                if len(self._storage.passkeys()) < 2:
                    raise Refusal("last-passkey")
                self._log("passkey-removed", {"removed_id": subject["passkey"], **by})
                self._storage.remove(subject["passkey"])
            return {}

    def _register(self, ceremony: Ceremony, response: object) -> dict:
        first = ceremony.subject["first"]
        active = [p.id for p in self._storage.passkeys()]
        # The situation may have changed since the ceremony was prepared.
        if first and active:
            raise Refusal("already-set-up")
        if not first and ceremony.subject["by"] not in active:
            raise Refusal("passkey-refused")
        passkey = self._passkeys.finish_registration(
            ceremony, response, ceremony.subject["label"], int(self._wall()))
        self._log("passkey-added", {"passkey": passkey.label, "passkey_id": passkey.id,
                                    "added_by": "setup-code" if first else ceremony.subject["by"]})
        self._storage.add(passkey)
        self._setup_code = ""
        return {}

    def refuse(self, ident: object) -> dict:
        """Refusing needs no passkey: it can only prevent something."""
        with self._lock:
            self._sweep()
            request = self._get(ident)
            if request.state not in (WAITING, APPROVED):
                raise Refusal(f"request-{request.state}")
            request.state = REFUSED
            self._log("request-refused", {"request": request.id})
            return {}

    def stop(self) -> dict:
        """Block everything, first in memory, then on disk, then in the log."""
        with self._lock:
            self._stopped = True
            cancelled = [r for r in self._requests.values() if r.state in (WAITING, APPROVED)]
            for request in cancelled:
                request.state = CANCELLED
            try:
                self._storage.set_stopped(True)
            except sqlite3.Error:
                raise Refusal("storage-unavailable") from None
            self._log("stopped", {"cancelled": [r.id for r in cancelled]})
            return {}
