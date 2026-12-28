"""The link between the two services: a Unix socket, one JSON line for the question, one for the answer.

The kernel tells the authority which user is calling (SO_PEERCRED). Only the MCP server's user is answered.
"""

import json
import os
import socket
import socketserver
import struct

from . import Refusal

MAX_MESSAGE = 65536
TIMEOUT_S = 10
OPERATIONS = {
    "check": set(),
    "request": {"action", "reason"},
    "status": {"ident"},
    "claim": {"ident"},
    "finish": {"ident", "claim", "outcome", "exit_code", "duration_ms", "output_sha256", "output_bytes"},
}


class _Handler(socketserver.StreamRequestHandler):
    timeout = TIMEOUT_S

    def handle(self) -> None:
        try:
            self.wfile.write(json.dumps(self._answer()).encode() + b"\n")
        except OSError:
            return

    def _answer(self) -> dict:
        raw = self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        if struct.unpack("3i", raw)[1] != self.server.client_uid:
            return {"ok": False, "reason": "caller-refused"}
        try:
            line = self.rfile.readline(MAX_MESSAGE + 1)
            message = json.loads(line) if len(line) <= MAX_MESSAGE else None
        except (OSError, ValueError, RecursionError):
            message = None
        if not isinstance(message, dict) or not isinstance(message.get("args"), dict):
            return {"ok": False, "reason": "malformed-message"}
        name = message.get("op")
        if not isinstance(name, str) or OPERATIONS.get(name) != set(message["args"]):
            return {"ok": False, "reason": "malformed-message"}
        try:
            return {"ok": True, "data": getattr(self.server.authority, name)(**message["args"])}
        except Refusal as refusal:
            return {"ok": False, "reason": refusal.reason}
        except Exception:  # Nothing internal leaves through the socket.
            return {"ok": False, "reason": "internal-error"}


class LinkServer(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True

    def __init__(self, path: str, authority, client_uid: int):
        self.authority = authority
        self.client_uid = client_uid
        if os.path.lexists(path):
            os.unlink(path)
        super().__init__(path, _Handler)
        os.chmod(path, 0o666)  # noqa: S103 - the caller's identity is checked on every connection


class Link:
    """The MCP server's side. Any failure is a refusal."""

    def __init__(self, path: str):
        self._path = path

    def call(self, name: str, **args) -> dict:
        try:
            with socket.socket(socket.AF_UNIX) as sock:
                sock.settimeout(TIMEOUT_S)
                sock.connect(self._path)
                sock.sendall(json.dumps({"op": name, "args": args}).encode() + b"\n")
                with sock.makefile("rb") as file:
                    answer = json.loads(file.readline(MAX_MESSAGE * 2))
        except (OSError, ValueError):
            raise Refusal("authority-unavailable") from None
        if answer.get("ok") is not True:
            raise Refusal(str(answer.get("reason", "authority-unavailable")))
        return answer["data"]
