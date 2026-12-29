"""Command line of the authority."""

import argparse
import os
import sqlite3
import string
import sys
import threading

import uvicorn

from . import VERSION, Refusal
from .authority import Authority
from .authority_web import create_app
from .config import ConfigError, load
from .journal import Journal, JournalError, verify
from .link import LinkServer
from .signing import KeyFileError, Signer, check_with, load_key, load_or_create
from .storage import Storage


def _open_state(folder: str) -> tuple[Signer, Storage, Journal]:
    signer = load_or_create(os.path.join(folder, "signing.key"))
    storage = Storage(os.path.join(folder, "authority.db"))
    return signer, storage, Journal(os.path.join(folder, "audit.log"), signer.sign)


def _serve(args: argparse.Namespace) -> int:
    config = load(args.config)
    if args.server_uid in (None, 0, os.geteuid()):
        print("yesgate-authority: --server-uid must be the MCP server's user, not root and not this user",
              file=sys.stderr)
        return 2
    _, storage, journal = _open_state(args.state)
    authority = Authority(config, storage, journal)
    link = LinkServer(args.socket, authority, args.server_uid)
    threading.Thread(target=link.serve_forever, daemon=True).start()
    code = authority.new_setup_code()
    if code:
        print(f"No passkey yet. Open {config.origin} and enter this setup code within 30 minutes: {code}", flush=True)
    else:
        print(f"Approval page: {config.origin}", flush=True)
    uvicorn.run(create_app(authority, config.origin), host=args.host, port=config.authority_port,
                log_level="warning", server_header=False)
    return 0


def _verify_log(args: argparse.Namespace) -> int:
    given = args.public_key
    if given is not None and (len(given) != 64 or any(letter not in string.hexdigits for letter in given)):
        # Said here: checked against a key that cannot exist, every line would be reported as a wrong signature.
        print("yesgate-authority: --public-key must be 64 hexadecimal characters", file=sys.stderr)
        return 2
    try:
        public = given or load_key(os.path.join(args.state, "signing.key")).public_hex()
        verdict = verify(args.log or os.path.join(args.state, "audit.log"), lambda s, m: check_with(public, s, m))
    except FileNotFoundError:
        print("yesgate-authority: nothing to check: the log, or the key in the state folder, is not there. Name them "
              "with --state, or with --log and --public-key.", file=sys.stderr)
        return 2
    if not verdict.ok:
        print(f"PROBLEM at line {verdict.bad_line}: {verdict.reason}. {verdict.lines} lines before it are good.")
        return 1
    print(f"{verdict.lines} lines, chain and signatures good.\nLast hash: {verdict.last_hash}\nPublic key: {public}")
    print("Keep the line count and the last hash elsewhere to notice later if the end of the log was cut off.")
    return 0


def _reset_passkeys(args: argparse.Namespace) -> int:
    _, storage, journal = _open_state(args.state)
    journal.write("passkeys-reset", {"removed": len(storage.passkeys())})
    storage.remove_all()
    print("All passkeys are removed. Start the authority again to get a new setup code.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="yesgate-authority", description="Yesgate approval service")
    parser.add_argument("--state", default=os.environ.get("YESGATE_STATE", "/var/lib/yesgate"))
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="run the approval service")
    serve.add_argument("--config", default=os.environ.get("YESGATE_CONFIG", "/etc/yesgate/config.toml"))
    serve.add_argument("--socket", default=os.environ.get("YESGATE_SOCKET", "/run/yesgate/authority.sock"))
    serve.add_argument("--server-uid", type=int, default=os.environ.get("YESGATE_SERVER_UID"))
    serve.add_argument("--host", default="127.0.0.1", help="address to listen on (0.0.0.0 inside a container)")
    serve.set_defaults(run=_serve)
    check = commands.add_parser("verify-log", help="check the audit log's chain and signatures")
    check.add_argument("--log", help="another copy of the log")
    check.add_argument("--public-key", help="the public key to check with, in hexadecimal")
    check.set_defaults(run=_verify_log)
    reset = commands.add_parser("reset-passkeys", help="remove every passkey, when they are all lost")
    reset.set_defaults(run=_reset_passkeys)
    args = parser.parse_args()
    try:
        return args.run(args)
    except (ConfigError, KeyFileError) as error:
        print(f"yesgate-authority: {error}", file=sys.stderr)
    except (Refusal, JournalError):
        print("yesgate-authority: the audit log cannot be written: its disk is full or read-only, or its last line is "
              "damaged. Nothing can be approved until then. See 'If the audit log cannot be written' in "
              "docs/secure-your-project.md.", file=sys.stderr)
    except (OSError, sqlite3.Error) as error:
        print(f"yesgate-authority: the state folder or the socket is not usable ({type(error).__name__})",
              file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
