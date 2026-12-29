from pathlib import Path

import pytest

from yesgate.config import MAX_ACTION, ConfigError, load, parse

ACTION = '[[actions]]\nname="a"\ndescription="d"\ncommand=["/bin/true"]\ncwd="/tmp"\n'


def test_the_example_is_valid():
    config = load(str(Path(__file__).parent.parent / "config.example.toml"))
    assert config.folders and config.actions


def test_nothing_is_allowed_by_default():
    config = parse("")
    assert config.folders == {} and config.actions == {} and config.origin == "http://localhost:8765"


@pytest.mark.parametrize("text", [
    "not toml",
    "unknown = 1",
    "[authority]\npublic_url = 'https://x'",
    "[authority]\nport = 80",
    "[authority]\nport = '8765'",
    "[authority]\nport = 9000\n[server]\nport = 9000",
    "folders = 3",
    "[[folders]]\nname = 'a'",
    "[[folders]]\nname = 'A b'\npath = '/x'",
    "[[folders]]\nname = 'a'\npath = 'relative'",
    "[[folders]]\nname = 'a'\npath = '/x/../etc'",
    "[[folders]]\nname = 'a'\npath = '/x'\nwrite = true",
    "[[folders]]\nname = 'a'\npath = '/x'\n[[folders]]\nname = 'a'\npath = '/y'",
    ACTION + ACTION,
    ACTION.replace('["/bin/true"]', '"/bin/true"'),
    ACTION.replace('["/bin/true"]', "[]"),
    ACTION.replace("/bin/true", "true"),
    ACTION.replace('"d"', '"two\\nlines"'),
    ACTION.replace("/bin/true", "/bin/\\u202etrue"),
    ACTION + "timeout_s = 0",
    ACTION + "timeout_s = true",
    ACTION + "timeout_s = 99999",
    ACTION + "env = ['A=secret']",
    ACTION + "shell = true",
    ACTION.replace("/bin/true", "/bin/true" + '", "' + "é" * 2000 + '", "' + "é" * 2000),
])
def test_a_doubtful_configuration_is_refused(text):
    with pytest.raises(ConfigError):
        parse(text)


def test_a_file_saved_with_a_windows_mark_is_read(tmp_path):
    path = tmp_path / "config.toml"
    path.write_bytes(b"\xef\xbb\xbf" + ACTION.encode())
    assert list(load(str(path)).actions) == ["a"]


def test_the_longest_action_fits_in_the_log_with_the_longest_reason(tmp_path):
    """The whole action is written at each request. One that the log refuses must be refused here, at the start."""
    from conftest import World

    from yesgate.authority import MAX_REASON

    words = '", "'.join(["a" * 2000] * 8)
    extra = f'[[actions]]\nname = "long"\ndescription = "d"\ncommand = ["/bin/echo", "{words}"]\ncwd = "/"'
    world = World(tmp_path, actions=extra)
    assert MAX_ACTION - 500 < len(str(world.config.actions["long"].as_dict())) < MAX_ACTION
    world.authority.request("long", "\U0001f600" * MAX_REASON)
    assert world.events()[-1]["event"] == "request-received"


def test_an_error_never_repeats_a_value():
    with pytest.raises(ConfigError) as caught:
        parse(ACTION + "env = ['hunter2 secret']")
    assert "hunter2" not in str(caught.value)
