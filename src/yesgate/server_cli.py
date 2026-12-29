"""Command line of the MCP server."""

import argparse
import os
import secrets
import sys

import uvicorn

from . import VERSION
from .config import ConfigError, load
from .link import Link
from .server import build, http_app


def main() -> int:
    parser = argparse.ArgumentParser(prog="yesgate", description="Yesgate server")
    parser.add_argument("command", choices=["http", "stdio", "new-token"],
                        help="http: listen on the server port; stdio: talk on standard input and output; "
                             "new-token: print a random token for YESGATE_TOKEN")
    parser.add_argument("--config", default=os.environ.get("YESGATE_CONFIG", "/etc/yesgate/config.toml"))
    parser.add_argument("--socket", default=os.environ.get("YESGATE_SOCKET", "/run/yesgate/authority.sock"))
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on (0.0.0.0 inside a container)")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args()
    if args.command == "new-token":
        print(secrets.token_hex(32))
        return 0
    if os.geteuid() == 0:
        print("yesgate: refusing to run as root", file=sys.stderr)
        return 2
    # Taken out, so that naming it in an action's `env` has no effect.
    token = os.environ.pop("YESGATE_TOKEN", "")
    try:
        config = load(args.config)
        link = Link(args.socket)
        if args.command == "stdio":
            build(config, link).run("stdio")
            return 0
        app = http_app(config, link, token)
    except (ConfigError, ValueError) as error:
        print(f"yesgate: {error}", file=sys.stderr)
        return 2
    uvicorn.run(app, host=args.host, port=config.server_port, log_level="warning", server_header=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
