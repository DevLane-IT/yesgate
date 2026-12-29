import os
import subprocess
import sys

import pytest

from yesgate import Refusal
from yesgate.config import Folder
from yesgate.folders import MAX_FILE, Folders
from yesgate.redact import HIDDEN_LINE, blocked, redact

FAKE_GITHUB = "ghp_" + "a1B2" * 9


@pytest.fixture
def folders(tmp_path):
    root, outside = tmp_path / "root", tmp_path / "outside"
    (root / "sub").mkdir(parents=True)
    outside.mkdir()
    (outside / "private.txt").write_text("outside")
    (root / "a.txt").write_text("one\ntwo Needle\nthree\n")
    (root / "sub" / "b.txt").write_text("needle again\n")
    (root / ".env").write_text("needle")
    (root / "link.txt").symlink_to(outside / "private.txt")
    (root / "linkdir").symlink_to(outside)
    os.mkfifo(root / "pipe")
    (root / "binary").write_bytes(b"needle\0")
    (root / "large").write_bytes(b"needle " * (MAX_FILE // 7 + 1))
    return Folders({"r": Folder("r", str(root))})


def refused(function, *args):
    with pytest.raises(Refusal) as caught:
        function(*args)
    return caught.value.reason


@pytest.mark.parametrize("path", ["../outside/private.txt", "/etc/passwd", "sub/../../outside/private.txt",
                                  "a.txt\0", "..\\outside", "link.txt", "linkdir/private.txt", ".env", "pipe",
                                  "binary", "large", "sub", "", "missing", "a.txt/x"])
def test_reading_elsewhere_is_refused(folders, path):
    refused(folders.read_file, "r", path)


def test_an_undeclared_folder_is_refused(folders):
    for name in ("other", "", None, "../r"):
        assert refused(folders.list_dir, name) == "unknown-folder"
    refused(folders.list_dir, "r", "linkdir")
    refused(folders.search, "r", "outside", "linkdir")


def test_reading_and_listing(folders):
    part = folders.read_file("r", "a.txt", 2, 1)
    assert part == {"text": "two Needle", "first_line": 2, "lines": 1, "total_lines": 3}
    kinds = {e["name"]: e["type"] for e in folders.list_dir("r")["entries"]}
    assert kinds["sub"] == "folder" and kinds["link.txt"] == "link" and kinds[".env"] == "blocked"


def test_search_ignores_links_blocked_and_binary_files(folders):
    found = folders.search("r", "NEEDLE")
    assert [(m["path"], m["line"]) for m in found["matches"]] == [("a.txt", 2), ("sub/b.txt", 1)]
    assert folders.search("r", "outside")["matches"] == []


@pytest.mark.parametrize("line", [
    f"token {FAKE_GITHUB}",
    "AWS = AKIA" + "ABCDEFGH12345678",
    'password: "correct-horse-battery"',
    "API_KEY=abcdef123456",
    "DB_PASSWORD = hunter2hunter2",
    "Authorization: Bearer abcdefghijkl",
    "postgres://user:s3cretpass@db/name",
    "HTTPS://admin:hunter22@example.com/",
    "jwt eyJhbGciOiJIUzI1NiJ9." + "eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefgh12345678",
    "client_secret_for_the_payment_provider = 'abcdefgh1234'",
])
def test_secret_lines_are_hidden(line):
    assert redact(f"before\n{line}\nafter") == f"before\n{HIDDEN_LINE}\nafter"


@pytest.mark.parametrize("line", [
    "token = get_token(request)", "def check_password(value):", "see https://example.com/a:b",
    "password = os.environ['X']", "The secret of good soup", "see https://example.com:8080/a@b",
    "git@github.com:owner/project.git", "eyJ is how a JSON object begins in base64"])
def test_ordinary_lines_stay(line):
    assert redact(line) == line


def test_a_private_key_is_hidden_as_a_whole(tmp_path):
    key = "x\n-----BEGIN " + "PRIVATE KEY-----\nabc\ndef\n-----END PRIVATE KEY-----\ny"
    assert redact(key).split("\n") == ["x", *[HIDDEN_LINE] * 4, "y"]
    (tmp_path / "f").write_text(key)
    folders = Folders({"r": Folder("r", str(tmp_path))})
    assert folders.read_file("r", "f", 3, 2)["text"] == f"{HIDDEN_LINE}\n{HIDDEN_LINE}"


def test_a_very_long_line_does_not_hold_the_server_up():
    """Half the largest file on one line. A pattern that starts again at each character would need hours."""
    code = (
        "from yesgate.folders import MAX_FILE\n"
        "from yesgate.redact import redact_lines\n"
        "for piece in ('token', 'ab12', '-eyJ', 'eyJ.', '://', 'a:', 'password ', 'authorization ', '-----BEGIN '):\n"
        "    redact_lines([piece * (MAX_FILE // 2 // len(piece))])\n")
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)


def test_the_end_of_a_key_is_hidden_when_its_beginning_is_missing():
    end = "abc\ndef\n-----END " + "PRIVATE KEY-----\nafter"
    assert redact(end, cut=True).split("\n") == [*[HIDDEN_LINE] * 3, "after"]
    assert redact(end).split("\n")[:2] == ["abc", "def"]
    whole = "-----BEGIN " + "PRIVATE KEY-----\n" + end
    assert redact("before\n" + whole, cut=True).split("\n") == ["before", *[HIDDEN_LINE] * 4, "after"]


def test_blocked_names():
    assert all(map(blocked, [".env", ".ENV.local", "id_rsa", "server.key", ".git", ".ssh", "secrets.yaml", ".envrc",
                             "prod.tfvars", ".my.cnf", ".vault-token", "kubeconfig"]))
    assert not any(map(blocked, [".env.example", "keyboard.py", "README.md", "environment.md",
                                 "prod.tfvars.example"]))
