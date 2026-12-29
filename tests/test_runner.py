import hashlib
import sys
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


def printing(text):
    return run(action(sys.executable, "-c", f"import sys; sys.stdout.write({text!r})"), never)


def test_what_is_kept_of_a_long_output_starts_at_a_whole_line():
    """The cut falls ten characters after the start of the first line: the rest of that line is the secret."""
    line = "f" * 99 + "\n"
    result = printing("api_key=" + "S" * 40 + "\n" + line * 654 + line[3:])
    assert result.truncated and result.output_bytes == KEPT_BYTES + 10
    assert "SSS" not in result.output and result.output == line * 654 + line[3:]


def test_one_long_line_alone_is_still_shown():
    """Nothing comes after the cut line, so it is all there is to show. The patterns are still tried on it."""
    code = f"import sys; sys.stdout.write('x' * {KEPT_BYTES * 2} + '\\n')"
    alone = run(action(sys.executable, "-c", code), never)
    assert alone.truncated and alone.output == "x" * (KEPT_BYTES - 1) + "\n"
    code = f"import sys; sys.stdout.write('x' * {KEPT_BYTES * 2} + ' api_key=abcdef123456\\n')"
    assert run(action(sys.executable, "-c", code), never).output == HIDDEN_LINE + "\n"


def test_the_end_of_a_key_is_hidden_in_a_long_output():
    key = "-----BEGIN " + "PRIVATE KEY-----\n" + ("QUJD" * 16 + "\n") * 10 + "-----END PRIVATE KEY-----\n"
    result = printing(key + ("f" * 99 + "\n") * 660)
    assert result.truncated and "QUJD" not in result.output and "PRIVATE KEY" not in result.output
    assert result.output.endswith("f" * 99 + "\n")
