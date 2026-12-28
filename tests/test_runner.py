import hashlib
import time

from yesgate.redact import HIDDEN_LINE
from yesgate.runner import KEPT_BYTES, run


def action(*command, timeout_s=10, env=(), cwd="/"):
    return {"command": list(command), "cwd": cwd, "timeout_s": timeout_s, "env": list(env)}


def never():
    return False


def test_words_are_passed_as_they_are_without_a_shell():
    result = run(action("/bin/echo", "$HOME; id", "*"), never)
    assert (result.outcome, result.exit_code, result.output) == ("exited", 0, "$HOME; id *\n")
    assert result.output_sha256 == hashlib.sha256(b"$HOME; id *\n").hexdigest()


def test_only_named_variables_are_given(monkeypatch):
    monkeypatch.setenv("YESGATE_TOKEN", "do-not-leak")
    monkeypatch.setenv("WANTED", "yes")
    output = run(action("/usr/bin/env", env=["WANTED", "MISSING"]), never).output
    assert "WANTED=yes" in output and "do-not-leak" not in output and "MISSING" not in output


def test_failure_and_missing_program():
    assert run(action("/bin/sh", "-c", "echo bad >&2; exit 3"), never).exit_code == 3
    assert run(action("/no/such/program"), never).outcome == "not-started"


def test_time_limit_and_stop_end_the_children_too():
    begin = time.monotonic()
    assert run(action("/bin/sh", "-c", "sleep 30 & sleep 30", timeout_s=1), never).outcome == "timeout"
    assert run(action("/bin/sh", "-c", "sleep 30 & sleep 30"), lambda: True).outcome == "stopped"
    assert run(action("/bin/sh", "-c", "sleep 30 & echo done"), never).output == "done\n"
    assert time.monotonic() - begin < 10


def test_long_output_keeps_the_end_and_hides_secrets():
    result = run(action("/bin/sh", "-c", "head -c 200000 /dev/zero | tr '\\0' x; echo; echo API_KEY=abcdef123456"),
                 never)
    assert result.truncated and len(result.output) <= KEPT_BYTES + 100
    assert result.output_bytes > 200000 and result.output.endswith(HIDDEN_LINE + "\n")
