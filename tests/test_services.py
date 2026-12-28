"""The two services together: the socket, the web page and the MCP endpoint."""

import asyncio
import json
import os
import socket
import threading

import pytest
from conftest import ORIGIN
from mcp import Client
from starlette.testclient import TestClient

from yesgate import Refusal
from yesgate.authority_web import create_app
from yesgate.link import Link, LinkServer
from yesgate.server import Actions, build, http_app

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


def test_a_tool_error_names_the_refusal(linked):
    world, link, _ = linked
    answer = call(build(world.config, link), "request_action", action="other")
    assert answer.is_error and "unknown-action" in str(answer.content)
