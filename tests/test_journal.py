import json
import os

import pytest

from yesgate.journal import Journal, JournalError, canonical, verify
from yesgate.signing import KeyFileError, check_with, load_or_create


@pytest.fixture
def log(tmp_path):
    signer = load_or_create(str(tmp_path / "key"))
    path = str(tmp_path / "audit.log")
    journal = Journal(path, signer.sign)
    for number in range(4):
        journal.write("tested", {"number": number})
    return path, journal, signer


def check(log):
    return verify(log[0], log[2].check)


def rewrite(path, change):
    with open(path, "rb") as file:
        lines = file.read().splitlines(keepends=True)
    with open(path, "wb") as file:
        file.writelines(change(lines))


def test_a_clean_log_is_accepted(log):
    verdict = check(log)
    assert verdict.ok and verdict.lines == 4 and len(verdict.last_hash) == 64
    assert os.stat(log[0]).st_mode & 0o777 == 0o600


@pytest.mark.parametrize("change", [
    lambda lines: [lines[0], lines[1].replace(b'"number":1', b'"number":7'), *lines[2:]],
    lambda lines: [lines[0], *lines[2:]],
    lambda lines: [lines[0], lines[2], lines[1], lines[3]],
    lambda lines: [lines[0], lines[1], lines[1], *lines[2:]],
    lambda lines: [lines[0], b"nonsense\n", *lines[1:]],
    lambda lines: [lines[0], lines[1][:-1] + b" \n", *lines[2:]],
])
def test_a_change_in_the_middle_is_found_at_its_line(log, change):
    rewrite(log[0], change)
    verdict = check(log)
    assert not verdict.ok and verdict.bad_line in (2, 3)


def test_a_line_rebuilt_without_the_key_is_found(log):
    import hashlib

    def forge(lines):
        line = json.loads(lines[-1])
        line["details"] = {"number": 99}
        body = {k: v for k, v in line.items() if k not in ("hash", "sig")}
        line["hash"] = hashlib.sha256(canonical(body)).hexdigest()
        return [*lines[:-1], canonical(line) + b"\n"]

    rewrite(log[0], forge)
    verdict = check(log)
    assert (verdict.ok, verdict.bad_line, verdict.reason) == (False, 4, "wrong signature")


def test_a_cut_end_is_only_visible_in_the_count(log):
    """The documented limit: this is why the count and last hash must be kept elsewhere."""
    before = check(log)
    rewrite(log[0], lambda lines: lines[:-1])
    after = check(log)
    assert after.ok and after.lines == before.lines - 1 and after.last_hash != before.last_hash


def test_writing_stops_after_a_damaged_last_line(log):
    with open(log[0], "ab") as file:
        file.write(b'{"half')
    with pytest.raises(JournalError):
        log[1].write("tested")


def test_a_write_that_fails_leaves_no_half_line(log, monkeypatch):
    """As when the disk is full: the next line must be accepted once there is room again."""
    real = os.write

    def half(fd, data):
        monkeypatch.setattr(os, "write", real)
        return real(fd, data[: len(data) // 2])

    monkeypatch.setattr(os, "write", half)
    with pytest.raises(JournalError):
        log[1].write("tested")
    assert log[1].write("tested") == 5 and check(log).ok

    def failing(fd):
        raise OSError

    monkeypatch.setattr(os, "fsync", failing)
    with pytest.raises(OSError):
        log[1].write("tested")
    monkeypatch.undo()
    assert log[1].write("tested") == 6 and check(log).ok


def test_a_link_in_place_of_the_log_is_refused(tmp_path):
    os.symlink("/dev/null", tmp_path / "log")
    with pytest.raises(OSError):
        Journal(str(tmp_path / "log"), lambda m: b"")


def test_the_key_is_private_and_stable(tmp_path):
    path = str(tmp_path / "key")
    signer = load_or_create(path)
    assert os.stat(path).st_mode & 0o777 == 0o600
    assert load_or_create(path).public_hex() == signer.public_hex()
    assert check_with(signer.public_hex(), signer.sign(b"m"), b"m")
    assert not check_with(signer.public_hex(), signer.sign(b"m"), b"n")
    os.chmod(path, 0o644)
    with pytest.raises(KeyFileError):
        load_or_create(path)
