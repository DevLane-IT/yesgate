"""The configuration file: the only place where permissions are given.

The file is read once, at start-up. Anything unknown, missing or malformed stops the service: a typing mistake must
never turn into a wider permission.
"""

import json
import os
import re
import tomllib
from dataclasses import dataclass, field

NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}\Z")
ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}\Z")
MAX_FILE = 256 * 1024
MAX_TIMEOUT_S = 3600
MAX_ACTION = 16384
DEFAULT_TIMEOUT_S = 60


class ConfigError(Exception):
    """The configuration is refused. The message names the place, never a value."""


@dataclass(frozen=True)
class Folder:
    name: str
    path: str


@dataclass(frozen=True)
class Action:
    name: str
    description: str
    command: tuple[str, ...]
    cwd: str
    timeout_s: int = DEFAULT_TIMEOUT_S
    env: tuple[str, ...] = ()

    def as_dict(self) -> dict:
        """The exact definition that is shown, approved, and run."""
        return {
            "name": self.name,
            "description": self.description,
            "command": list(self.command),
            "cwd": self.cwd,
            "timeout_s": self.timeout_s,
            "env": list(self.env),
        }


@dataclass(frozen=True)
class Config:
    authority_port: int = 8765
    server_port: int = 8766
    folders: dict[str, Folder] = field(default_factory=dict)
    actions: dict[str, Action] = field(default_factory=dict)

    @property
    def origin(self) -> str:
        """The only address the approval page answers on. Browsers accept passkeys on plain http for localhost only."""
        return f"http://localhost:{self.authority_port}"


def _only(table: dict, allowed: set[str], where: str) -> None:
    if not isinstance(table, dict):
        raise ConfigError(f"{where}: a table is expected")
    if set(table) - allowed:
        raise ConfigError(f"{where}: unknown setting (allowed: {', '.join(sorted(allowed))})")


def _text(value: object, where: str, limit: int = 500) -> str:
    if not isinstance(value, str) or not value or len(value) > limit or not value.isprintable():
        raise ConfigError(f"{where}: printable text of 1 to {limit} characters is expected")
    return value


def _absolute(value: object, where: str) -> str:
    path = _text(value, where, 4096)
    if not os.path.isabs(path) or os.path.normpath(path) != path:
        raise ConfigError(f"{where}: an absolute path without '..' is expected")
    return path


def _name(value: object, where: str, taken: dict) -> str:
    if not isinstance(value, str) or NAME.match(value) is None:
        raise ConfigError(f"{where}: lower-case letters, digits, '-' and '_' only")
    if value in taken:
        raise ConfigError(f"{where}: this name is used twice")
    return value


def _port(value: object, where: str) -> int:
    if type(value) is not int or not 1024 <= value <= 65535:
        raise ConfigError(f"{where}: a port from 1024 to 65535 is expected")
    return value


def parse(text: str) -> Config:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        raise ConfigError("the file is not valid TOML") from None
    _only(data, {"authority", "server", "folders", "actions"}, "file")
    ports = {}
    for section, default in (("authority", 8765), ("server", 8766)):
        table = data.get(section, {})
        _only(table, {"port"}, section)
        ports[section] = _port(table.get("port", default), f"{section}.port")
    if ports["authority"] == ports["server"]:
        raise ConfigError("server.port: must differ from authority.port")

    folders: dict[str, Folder] = {}
    tables = data.get("folders", [])
    if not isinstance(tables, list):
        raise ConfigError("folders: use [[folders]]")
    for index, table in enumerate(tables, 1):
        where = f"folders #{index}"
        _only(table, {"name", "path"}, where)
        name = _name(table.get("name"), f"{where}.name", folders)
        folders[name] = Folder(name, _absolute(table.get("path"), f"{where}.path"))

    actions: dict[str, Action] = {}
    tables = data.get("actions", [])
    if not isinstance(tables, list):
        raise ConfigError("actions: use [[actions]]")
    for index, table in enumerate(tables, 1):
        where = f"actions #{index}"
        _only(table, {"name", "description", "command", "cwd", "timeout_s", "env"}, where)
        name = _name(table.get("name"), f"{where}.name", actions)
        command = table.get("command")
        if not isinstance(command, list) or not 1 <= len(command) <= 64:
            raise ConfigError(f"{where}.command: a list of 1 to 64 texts is expected, not a shell line")
        words = tuple(_text(word, f"{where}.command", 2000) for word in command)
        if not os.path.isabs(words[0]):
            raise ConfigError(f"{where}.command: the program needs its absolute path")
        timeout = table.get("timeout_s", DEFAULT_TIMEOUT_S)
        if type(timeout) is not int or not 1 <= timeout <= MAX_TIMEOUT_S:
            raise ConfigError(f"{where}.timeout_s: a whole number from 1 to {MAX_TIMEOUT_S} is expected")
        env = table.get("env", [])
        if not isinstance(env, list) or not all(isinstance(e, str) and ENV_NAME.match(e) for e in env):
            raise ConfigError(f"{where}.env: a list of variable names is expected (names only, never values)")
        actions[name] = Action(
            name=name,
            description=_text(table.get("description"), f"{where}.description"),
            command=words,
            cwd=_absolute(table.get("cwd"), f"{where}.cwd"),
            timeout_s=timeout,
            env=tuple(env),
        )
        # The whole action is written in the audit log at each request, on one line of a limited length.
        if len(json.dumps(actions[name].as_dict())) > MAX_ACTION:
            raise ConfigError(f"{where}: the action is too long ({MAX_ACTION} bytes at most, as written in the log)")
    return Config(ports["authority"], ports["server"], folders, actions)


def load(path: str) -> Config:
    try:
        with open(path, "rb") as file:
            raw = file.read(MAX_FILE + 1)
        if len(raw) > MAX_FILE:
            raise ConfigError("the file is too large")
        return parse(raw.decode("utf-8-sig"))  # Some Windows editors put a mark at the start of the file.
    except OSError:
        raise ConfigError("the file cannot be read") from None
    except UnicodeDecodeError:
        raise ConfigError("the file is not UTF-8") from None
