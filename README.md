# Yesgate

A self-hosted [MCP](https://modelcontextprotocol.io) server for one simple rule: **your AI assistant can read what you
allow, and every action waits for your passkey.**

- **Explicit permissions.** One file lists the folders it may read and the commands it may ask for. Everything else is
  refused.
- **Human approval.** A page shows the exact command. It runs once, after you confirm with Touch ID, Windows Hello, a phone
  or a security key.
- **A signed audit log.** Requests, decisions, the passkey that approved and results are kept in a chained, signed log.
- **A stop button.** It blocks everything at once. Lifting it needs a passkey.

<img src="docs/approval.png" width="640" alt="The approval page: a request named deploy-site, its exact command, the reason given by the assistant, and the buttons Approve with a passkey and Refuse.">

> **Early version (0.1).** It runs on one computer, for one person. Nobody outside the project has reviewed its security.
> Read [what it does not protect](docs/threat-model.md#what-is-not-protected) before relying on it. The main one: an
> assistant that also has a terminal on the same computer can go around it.

## How it works

```mermaid
sequenceDiagram
    participant A as Assistant
    participant S as Server
    participant Y as Authority
    participant H as You
    A->>S: request_action("disk-usage")
    S->>Y: may I run "disk-usage"?
    Y->>H: shows the exact command
    H->>Y: approves with a passkey
    A->>S: run_action
    S->>Y: claims the approval, once
    Y->>S: the command to run
    S->>A: the output
```

The authority and the server are two separate containers. The server never holds a key that could approve something.

## Install

You need Docker with Compose, and a recent browser with a passkey: this computer's own, a phone or a security key.

```sh
git clone https://github.com/DevLane-IT/yesgate.git
cd yesgate
cp config.example.toml config.toml
docker compose build
```

Create the token that your assistant will use:

```sh
echo "YESGATE_TOKEN=$(docker compose run --rm --no-deps server yesgate new-token)" > .env
```

In Windows PowerShell, write it this way instead, because `>` would save the file in an encoding that Docker cannot read:

```powershell
"YESGATE_TOKEN=$(docker compose run --rm --no-deps server yesgate new-token)" | Out-File -Encoding ascii .env
```

Start, and read the setup code:

```sh
docker compose up -d --wait
docker compose logs authority
```

Open <http://localhost:8765>, enter the code, and create your passkey. Use `localhost`: the page does not answer on
`127.0.0.1`. Add a second passkey as soon as you can, in case you lose the first one.

## Connect your assistant

**Over HTTP**, for example with Claude Code. The token is in `.env`:

```sh
claude mcp add --transport http yesgate http://localhost:8766/mcp --header "Authorization: Bearer YOUR_TOKEN"
```

**With a command**, for assistants that start their servers themselves. No token is needed. In a JSON configuration:

```json
{
  "mcpServers": {
    "yesgate": {
      "command": "docker",
      "args": ["compose", "-f", "/full/path/to/yesgate/compose.yaml", "exec", "-T", "server", "yesgate", "stdio"]
    }
  }
}
```

Assistants that only run on the web, such as claude.ai in a browser, cannot reach your computer. This version does not
support them.

Then ask your assistant: *"Use yesgate to show the size of the workspace."* The request appears on the approval page.

## Choose what is allowed

1. Give the server your folders in a new file, `compose.override.yaml`. Keep `:ro` (read only) unless an action must
   write there:

   ```yaml
   services:
     server:
       volumes:
         - /home/me/projects/site:/workspace:ro
   ```

2. Declare folders and actions in `config.toml`. [The example](config.example.toml) explains each setting.
3. Apply: `docker compose up -d --wait --force-recreate`

If an action needs a program that is not in the image, add its Debian package to `.env`, for example
`EXTRA_PACKAGES="git make"`, then run `docker compose build` again. On Linux, if your user is not number 1000, also add
`YESGATE_UID` and `YESGATE_GID` with the output of `id -u` and `id -g`.

| Tool | Needs approval |
|---|---|
| `list_folders`, `list_dir`, `read_file`, `search`, `list_actions` | no |
| `request_action` | asks for it |
| `run_action` | waits for it, runs once, returns the output |

## The audit log

```sh
docker compose exec authority yesgate-authority verify-log              # check it
docker compose exec authority cat /var/lib/yesgate/audit.log            # read it
```

`verify-log` finds a line that was changed, removed or added in the middle. It cannot know that lines are missing at the
*end*: keep the line count and the last hash it prints somewhere else, and compare later.

## If you lose every passkey

```sh
docker compose stop authority
docker compose run --rm authority yesgate-authority reset-passkeys
docker compose up -d --wait
docker compose logs authority
```

The reset is written in the log, and a new setup code is printed. If the stop button was on, it stays on.

## Uninstall

`docker compose down` keeps the passkeys and the log. `docker compose down --volumes` deletes them for good.

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md) for changes, and [SECURITY.md](SECURITY.md) to report a security problem in
private. This is a small project: issues are read, without a promised delay, and security comes first.

Licensed under the [Apache License 2.0](LICENSE).
