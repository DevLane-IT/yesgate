"""The two services together: the socket, the web page and the MCP endpoint."""

import asyncio
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from conftest import ORIGIN
from mcp import Client
from starlette.testclient import TestClient

from yesgate import Refusal, server_cli
from yesgate.authority import OPEN
from yesgate.authority_web import create_app
from yesgate.link import Link, LinkServer
from yesgate.server import HELP, MEANING, Actions, build, http_app

SOURCE = Path(server_cli.__file__).parent

TOKEN = "t" * 32


@pytest.fixture
def linked(world, tmp_path):
    path = str(tmp_path / "s")
    server = LinkServer(path, world.authority, os.getuid())
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield world, Link(path), path
    server.shutdown()
    server.server_close()


def raw(path, data):
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(5)
        sock.connect(path)
        sock.sendall(data)
        return json.loads(sock.makefile("rb").readline())


def test_the_socket_only_answers_the_servers_user(world, tmp_path):
    path = str(tmp_path / "s")
    server = LinkServer(path, world.authority, os.getuid() + 1)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with pytest.raises(Refusal) as caught:
        Link(path).call("check")
    assert caught.value.reason == "caller-refused"
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("data", [
    b"nonsense\n", b"[]\n", b'{"op":"check"}\n', b'{"op":"check","args":{"x":1}}\n', b'{"op":["check"],"args":{}}\n',
    b'{"op":"stop","args":{}}\n', b'{"op":"complete","args":{"ident":"x","response":{}}}\n',
    b'{"op":"begin","args":{"kind":"setup","data":{}}}\n', b'{"op":"__init__","args":{}}\n'])
def test_the_socket_offers_nothing_else(linked, data):
    assert raw(linked[2], data) == {"ok": False, "reason": "malformed-message"}


def test_an_approved_action_runs_once_through_the_socket(linked):
    world, link, _ = linked
    actions = Actions(link)
    ident = link.call("request", action="hello", reason="")["request"]
    assert actions.follow(ident, 0)["state"] == "waiting"
    world.approve(ident)
    first = actions.follow(ident)
    assert first["output"] == "hello world\n" and first["exit_code"] == 0
    assert actions.follow(ident) == first
    assert [e["event"] for e in world.events()].count("action-started") == 1


def test_the_output_is_kept_when_the_assistant_was_not_listening(linked):
    world, link, _ = linked
    actions = Actions(link)
    ident = link.call("request", action="hello", reason="")["request"]
    listening = threading.Thread(target=actions.follow, args=(ident,))  # Its answer is lost, as after a disconnection.
    listening.start()
    world.approve(ident)
    listening.join(10)
    assert actions.follow(ident, 0)["output"] == "hello world\n"
    assert [e["event"] for e in world.events()].count("action-started") == 1


def test_a_refused_action_does_not_run(linked):
    world, link, _ = linked
    ident = link.call("request", action="hello", reason="")["request"]
    world.authority.refuse(ident)
    answer = Actions(link).follow(ident)
    assert answer["state"] == "refused" and "owner refused" in answer["meaning"]
    assert "action-started" not in [e["event"] for e in world.events()]


def test_the_assistant_is_told_that_a_stop_cancelled_its_request(linked):
    world, link, _ = linked
    ident = link.call("request", action="hello", reason="")["request"]
    world.authority.stop()
    answer = Actions(link).follow(ident)
    assert answer["state"] == "cancelled" and "stop button" in answer["meaning"]


class Between:
    """A link that lets something happen just after the status is read."""

    def __init__(self, link, then):
        self._link, self._then = link, then

    def call(self, name, **args):
        answer = self._link.call(name, **args)
        if name == "status":
            self._then()
        return answer


def test_two_calls_at_once_for_one_request_get_the_same_result(linked):
    world, link, _ = linked
    actions = Actions(Between(link, lambda: time.sleep(0.3)))
    ident = link.call("request", action="hello", reason="")["request"]
    world.approve(ident)
    answers = []
    calls = [threading.Thread(target=lambda: answers.append(actions.follow(ident))) for _ in range(2)]
    for thread in calls:
        thread.start()
    for thread in calls:
        thread.join(20)
    assert [answer["output"] for answer in answers] == ["hello world\n"] * 2
    assert [e["event"] for e in world.events()].count("action-started") == 1


def test_a_refusal_just_before_the_start_is_reported_as_a_refusal(linked):
    world, link, _ = linked
    ident = link.call("request", action="hello", reason="")["request"]
    world.approve(ident)
    answer = Actions(Between(link, lambda: world.state(ident) == "approved" and world.authority.refuse(ident))
                     ).follow(ident)
    assert answer["state"] == "refused" and "action-started" not in [e["event"] for e in world.events()]


def test_a_command_keeps_its_rules_when_the_assistant_leaves(tmp_path):
    """The child plays a server whose assistant has gone: it must end only after the command, and report it."""
    code = (
        "import sys\n"
        "from yesgate.server import Actions\n"
        "class Link:\n"
        "    def call(self, name, **args):\n"
        "        if name == 'status':\n"
        "            return {'state': 'approved'}\n"
        "        if name == 'claim':\n"
        "            return {'claim': 'c', 'action': {\n"
        "                'command': ['/bin/sleep', '1'], 'cwd': '/', 'timeout_s': 10, 'env': []}}\n"
        "        if name == 'finish':\n"
        "            open(sys.argv[1], 'w').write(args['outcome'])\n"
        "        return {}\n"
        "print(Actions(Link()).follow('r', 0)['state'])\n")
    done = subprocess.run([sys.executable, "-c", code, str(tmp_path / "report")], capture_output=True, text=True,
                          timeout=30, check=True)
    assert done.stdout == "running\n" and (tmp_path / "report").read_text() == "exited"


def test_the_token_is_never_given_to_a_command(monkeypatch, tmp_path):
    seen = []

    class Server:
        def run(self, transport):
            seen.append((transport, os.environ.get("YESGATE_TOKEN")))

    (tmp_path / "config.toml").write_text("")
    monkeypatch.setenv("YESGATE_TOKEN", TOKEN)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(server_cli, "build", lambda config, link: Server())
    monkeypatch.setattr(sys, "argv", ["yesgate", "stdio", "--config", str(tmp_path / "config.toml")])
    assert server_cli.main() == 0 and seen == [("stdio", None)]


def reasons(*files):
    """The refusals that these files can give, read from their text."""
    found = set()
    for name in files:
        text = (SOURCE / name).read_text()
        found |= set(re.findall(r'(?:Refusal\(|_refused\(|_clean\(.*, )"([a-z-]+)"', text))
        if 'f"request-{' in text:
            found |= {f"request-{state}" for state in (*OPEN, *MEANING)}
    return found


def test_every_refusal_has_its_sentence():
    """A bare word such as "range-refused" does not tell the assistant, or the owner, what to do."""
    asking = {"stopped", "unknown-action", "reason-refused", "no-passkey", "too-many-waiting", "log-unavailable",
              "unknown-request", "authority-unavailable"}
    assert reasons("folders.py") | asking <= set(HELP)
    page = (SOURCE / "web" / "app.js").read_text()
    sentences = set(re.findall(r'^  "([a-z-]+)": "', page, re.MULTILINE))
    # What only another program could cause, and what the page never asks for.
    never = {"host-refused", "origin-refused", "malformed-request", "request-too-large", "unknown-operation",
             "request-waiting", "unknown-action", "reason-refused", "too-many-waiting", "claim-refused",
             "result-refused"}
    assert reasons("authority.py", "passkeys.py", "authority_web.py") - never <= sentences


def call(server, tool, **arguments):
    async def go():
        async with Client(server) as client:
            return await client.call_tool(tool, arguments)
    return asyncio.run(go())


def test_the_assistant_only_gets_the_declared_tools(linked):
    world, link, _ = linked

    async def names():
        async with Client(build(world.config, link)) as client:
            return {tool.name for tool in (await client.list_tools()).tools}

    assert asyncio.run(names()) == {
        "list_folders", "list_dir", "read_file", "search", "list_actions", "request_action", "run_action"}


def test_reading_stops_with_the_stop_button_and_without_the_authority(linked, tmp_path):
    world, link, _ = linked
    (tmp_path / "notes" / "a.txt").write_text("hello")
    server = build(world.config, link)
    assert "hello" in str(call(server, "read_file", folder="notes", path="a.txt").content)
    world.authority.stop()
    answer = call(server, "read_file", folder="notes", path="a.txt")
    assert answer.is_error and "stopped" in str(answer.content)
    answer = call(build(world.config, Link(str(tmp_path / "nothing"))), "list_dir", folder="notes")
    assert answer.is_error and "authority-unavailable" in str(answer.content)


def test_http_needs_the_token_and_a_local_host(linked):
    world, link, _ = linked
    message = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
    good = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json, text/event-stream"}
    with TestClient(http_app(world.config, link, TOKEN), base_url="http://localhost:8766") as client:
        assert client.post("/mcp", json=message, headers=good).status_code == 200
        for value in ("", "Bearer", f"Bearer {TOKEN}x", f"Basic {TOKEN}", TOKEN):
            assert client.post("/mcp", json=message, headers={**good, "Authorization": value}).status_code == 401
        assert client.post("/mcp", json=message, headers={**good, "Host": "evil.example"}).status_code == 421
        assert client.post("/mcp", json=message, headers={**good, "Origin": "https://evil.example"}).status_code == 403
    for token in ("", "short"):
        with pytest.raises(ValueError, match="token"):
            http_app(world.config, link, token)


def test_the_page_refuses_other_origins_and_hosts(world):
    client = TestClient(create_app(world.authority, ORIGIN), base_url=ORIGIN)
    ident = world.ask()
    for headers in ({}, {"Origin": "https://evil.example"}, {"Origin": "null"},
                    {"Origin": ORIGIN, "Host": "evil.example:8765"}):
        assert client.post("/api/stop", json={}, headers=headers).status_code == 403
    assert client.post("/api/stop", content="{}", headers={"Origin": ORIGIN, "Content-Type": "text/plain"}
                       ).status_code == 415
    assert client.get("/api/state", headers={"Host": "evil.example"}).status_code == 403
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 403
    assert world.state(ident) == "waiting"
    assert client.get("/api/stop").status_code == 405


def test_the_page_approves_with_a_passkey(world):
    client = TestClient(create_app(world.authority, ORIGIN), base_url=ORIGIN, headers={"Origin": ORIGIN})
    ident = world.ask()
    begun = client.post("/api/begin", json={"kind": "approve", "request": ident, "digest": world.digest(ident)}).json()
    answer = client.post("/api/complete", json={
        "ceremony": begun["ceremony"], "credential": world.key.get(begun["options"])})
    assert answer.status_code == 200 and world.state(ident) == "approved"
    page = client.get("/")
    assert "default-src 'none'" in page.headers["content-security-policy"]
    for body in (b"[]", b"nonsense", b"[" * 60000):
        assert client.post("/api/begin", content=body, headers={"Content-Type": "application/json"}
                           ).status_code == 400
    assert client.post("/api/begin", content=b" " * 70000, headers={"Content-Type": "application/json"}
                       ).status_code == 413
    assert client.post("/api/begin", json={"kind": ["x"]}).json() == {"error": "unknown-operation"}


def test_the_page_says_when_the_state_cannot_be_read(world, monkeypatch):
    client = TestClient(create_app(world.authority, ORIGIN), base_url=ORIGIN, headers={"Origin": ORIGIN})

    def broken():
        raise sqlite3.OperationalError

    monkeypatch.setattr(world.storage, "passkeys", broken)
    for answer in (client.get("/api/state"), client.post("/api/begin", json={"kind": "add-passkey", "label": "x"})):
        assert (answer.status_code, answer.json()) == (500, {"error": "storage-unavailable"})


def test_a_tool_error_names_the_refusal(linked):
    world, link, _ = linked
    answer = call(build(world.config, link), "request_action", action="other")
    assert answer.is_error and "unknown-action" in str(answer.content)
