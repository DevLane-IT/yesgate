"""The command lines: what the owner reads when something is wrong."""

import sys

import pytest

from yesgate import authority_cli
from yesgate.journal import Journal
from yesgate.signing import load_or_create


def authority(monkeypatch, state, *words):
    monkeypatch.setattr(sys, "argv", ["yesgate-authority", "--state", str(state), *words])
    return authority_cli.main()


@pytest.fixture
def damaged(tmp_path):
    """A state folder whose log ends in the middle of a line."""
    (tmp_path / "config.toml").write_text("")
    (tmp_path / "audit.log").write_bytes(b'{"half')
    return tmp_path


def test_a_damaged_log_is_explained_in_one_sentence(damaged, monkeypatch, capsys):
    serve = ("serve", "--config", str(damaged / "config.toml"), "--socket", str(damaged / "s"), "--server-uid", "4242")
    for words in (serve, ("reset-passkeys",)):
        assert authority(monkeypatch, damaged, *words) == 2
        said = capsys.readouterr()
        assert "the audit log cannot be written" in said.err and "Traceback" not in said.err and not said.out


def test_checking_a_log_writes_nothing(tmp_path, monkeypatch, capsys):
    assert authority(monkeypatch, tmp_path, "verify-log") == 2
    assert list(tmp_path.iterdir()) == [] and "nothing to check" in capsys.readouterr().err


def test_a_mistyped_public_key_is_not_reported_as_a_changed_log(tmp_path, monkeypatch, capsys):
    signer = load_or_create(str(tmp_path / "signing.key"))
    Journal(str(tmp_path / "audit.log"), signer.sign).write("stopped")
    assert authority(monkeypatch, tmp_path, "verify-log") == 0
    assert "1 lines, chain and signatures good" in capsys.readouterr().out
    for mistyped in ("", "zz", signer.public_hex()[:-1], signer.public_hex() + "0", "g" * 64):
        assert authority(monkeypatch, tmp_path, "verify-log", "--public-key", mistyped) == 2
        said = capsys.readouterr()
        assert "64 hexadecimal characters" in said.err and "PROBLEM" not in said.out
    assert authority(monkeypatch, tmp_path, "verify-log", "--public-key", signer.public_hex().upper()) == 0
    assert authority(monkeypatch, tmp_path, "verify-log", "--public-key", "00" * 32) == 1
    assert "PROBLEM at line 1: wrong signature" in capsys.readouterr().out
    assert authority(monkeypatch, tmp_path, "verify-log", "--log", str(tmp_path / "none.log")) == 2
    assert "nothing to check" in capsys.readouterr().err
