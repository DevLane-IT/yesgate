from pathlib import Path

import pytest

from yesgate.config import ConfigError, load, parse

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
])
def test_a_doubtful_configuration_is_refused(text):
    with pytest.raises(ConfigError):
        parse(text)


def test_an_error_never_repeats_a_value():
    with pytest.raises(ConfigError) as caught:
        parse(ACTION + "env = ['hunter2 secret']")
    assert "hunter2" not in str(caught.value)
