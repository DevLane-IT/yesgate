"""The approval page. Everything it shows comes from the authority's own state."""

import json
import sqlite3
from importlib.resources import files

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from . import Refusal
from .authority import Authority

MAX_BODY = 65536
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                               "img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/style.css": ("style.css", "text/css"), "/icon.svg": ("icon.svg", "image/svg+xml")}


def _refused(reason: str, status: int = 409) -> JSONResponse:
    return JSONResponse({"error": reason}, status, HEADERS)


def create_app(authority: Authority, origin: str) -> Starlette:
    host = origin.removeprefix("http://")

    def static(name: str, media_type: str):
        content = files("yesgate").joinpath("web", name).read_bytes()

        async def endpoint(request: Request) -> Response:
            if request.headers.get("host") != host:
                return _refused("host-refused", 403)
            return Response(content, media_type=media_type, headers=HEADERS)
        return endpoint

    async def state(request: Request) -> Response:
        # The Host check stops a web site that points its own name at this computer (DNS rebinding).
        if request.headers.get("host") != host:
            return _refused("host-refused", 403)
        try:
            return JSONResponse(await run_in_threadpool(authority.overview), headers=HEADERS)
        except Refusal as refusal:
            return _refused(refusal.reason)
        except sqlite3.Error:
            return _refused("storage-unavailable", 500)

    def operation(function):
        async def endpoint(request: Request) -> Response:
            if request.headers.get("host") != host or request.headers.get("origin") != origin:
                return _refused("origin-refused", 403)
            if request.headers.get("content-type") != "application/json":
                return _refused("malformed-request", 415)
            body = b""
            async for chunk in request.stream():
                body += chunk
                if len(body) > MAX_BODY:
                    return _refused("request-too-large", 413)
            try:
                data = json.loads(body)
            except (ValueError, RecursionError):
                data = None
            if not isinstance(data, dict):
                return _refused("malformed-request", 400)
            try:
                return JSONResponse(await run_in_threadpool(function, data), headers=HEADERS)
            except Refusal as refusal:
                return _refused(refusal.reason)
            except sqlite3.Error:
                return _refused("storage-unavailable", 500)
        return endpoint

    operations = {
        "/api/begin": lambda data: authority.begin(data.get("kind"), data),
        "/api/complete": lambda data: authority.complete(data.get("ceremony"), data.get("credential")),
        "/api/refuse": lambda data: authority.refuse(data.get("request")),
        "/api/stop": lambda data: authority.stop(),
    }
    return Starlette(routes=[
        *(Route(path, static(*content), methods=["GET"]) for path, content in FILES.items()),
        Route("/api/state", state, methods=["GET"]),
        *(Route(path, operation(function), methods=["POST"]) for path, function in operations.items()),
    ])
