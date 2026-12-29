# Yesgate

**English** · [Français](README.fr.md)

**Let an AI assistant work on your project, and keep the last word.**

Yesgate runs on your own computer, between your assistant and your project. The assistant reads the folders that you
listed, and asks for the commands that you listed. No command runs before you say yes with your passkey, and every
decision goes into a signed log.

It works with the assistant that you already use, within the plan that you already have. Yesgate never calls an AI
model itself: it needs no API key, and it adds no cost per token.

<img src="docs/images/approval.png" width="640" alt="The approval page. The request deploy-site shows its exact command, the folder where it runs, its time limit, when it was asked, and the reason given by the assistant. Two buttons: Approve with a passkey, and Refuse.">

> **Early version (0.1).** It runs on one computer, for one person. Nobody outside the project has reviewed its
> security. Read [what it does not protect](docs/threat-model.md#what-is-not-protected) before relying on it. The main
> one: an assistant that also has a terminal on the same computer can go around it.

**On this page:** [What it is for](#what-it-is-for) · [What your project gains](#what-your-project-gains) ·
[How one action goes](#how-one-action-goes) · [What you need](#what-you-need) · [Install](#install) ·
[Connect your assistant](#connect-your-assistant) · [Choose what is allowed](#choose-what-is-allowed) ·
[Keep your project safe](#keep-your-project-safe) · [Is it for you?](#is-it-for-you) ·
[Everyday commands](#everyday-commands) · [All the guides](#all-the-guides)

## What it is for

An assistant that only answers questions cannot touch your project. It becomes more useful, and more dangerous, once it
can act: read your files, publish your site, send your code.

**MCP**, the [Model Context Protocol](https://modelcontextprotocol.io/docs/getting-started/intro), is the open standard
that lets an assistant use such tools. A program that offers them is an *MCP server*. Yesgate is one of them.

<img src="docs/images/what-is-mcp.svg" width="640" alt="An AI assistant connects through one common plug, MCP, to several servers: a calendar, a database, and Yesgate, which gives access to your own project.">

Yesgate gives your assistant a way to act, and a limit that it cannot move:

<img src="docs/images/without-and-with.svg" width="640" alt="With direct access, the assistant can do anything your account can do, to files, secrets and production, and you find out afterwards. Through Yesgate, it reads the listed folders, you say yes to the listed commands, and everything else is refused. You decide with a passkey, and every decision is written down.">

Your assistant may already ask before it runs something. Keep that on, and see
[what Yesgate adds to it](docs/questions.md#my-assistant-already-asks-before-it-acts-why-add-this).

## What your project gains

- **You can hand over more.** The assistant prepares the work and asks. You only decide.
- **A mistake stops at the question.** An assistant that is wrong, or misled by a text that it has read, can ask and
  nothing more. It sends the name of an action and a reason. It cannot change a word of the command.
- **Your keys stay out of its hands.** The key that publishes your site can be given to the approved command only.
- **You can show what happened.** What was asked, which passkey said yes, when, and how it ended, in a log where a
  changed line is noticed.
- **You can stop everything.** One button blocks reading and running, and ends a command that is running. Lifting the
  stop needs a passkey.
- **You are not tied to anyone.** It is open source, with no account and no telemetry, and it works with more than one
  assistant.
- **You keep the plan that you have.** Yesgate never calls an AI model: it needs no API key, and it adds no bill per
  token. Your assistant does the work within its own plan, for example Claude Code signed in with a Claude
  subscription. See [what it costs](docs/requirements.md#what-it-costs).

Some examples. [What you can do with it](docs/use-cases.md) gives the complete files for each one.

| You want to | The assistant can | You approve |
|---|---|---|
| [Ask questions about a project](docs/use-cases.md#ask-questions-about-a-project) | read and search one folder | nothing: no command is listed |
| [Back up before a change](docs/use-cases.md#back-up-before-a-change) | ask for a backup | each backup |
| [Publish a web site](docs/use-cases.md#publish-a-web-site) | ask to publish | each publication |
| [Send code to GitHub](docs/use-cases.md#send-code-to-github) | ask to push | each push |

## How one action goes

<img src="docs/images/one-action.svg" width="640" alt="One: you ask, in your assistant, to publish the new prices. Two: Yesgate shows the exact command. Three: you decide on your own screen. With a yes and your passkey, four: the command runs once, and five: the request, the approval and the result are recorded in a signed log. With a no, nothing runs, the assistant is told, and the refusal is recorded too.">

A yes is for one request. It works once, and is lost if it is not used within 5 minutes. A request without an answer
expires after one hour. The page keeps the recent ones in view:

<img src="docs/images/history.png" width="640" alt="The list of recent requests, each with its time, its reason and its result: one refused, two finished and approved with the passkey named Laptop.">

## What you need

| You need | Details |
|---|---|
| A computer | Windows, macOS or Linux, with about 250 MB of disk and 100 MB of memory |
| [Docker](https://docs.docker.com/get-started/get-docker/) | A recent version, with Compose |
| A recent browser and a passkey | Touch ID, Windows Hello, a phone or a security key |
| An assistant that runs on your computer | For example Claude Code, Claude Desktop or VS Code |
| A project that you can restore | In Git, with a backup |

Yesgate is free, and it needs no API key. [What you need](docs/requirements.md) has the exact versions, what each part
costs, and what has been tested so far.

## Install

```sh
git clone https://github.com/DevLane-IT/yesgate.git
cd yesgate
cp config.example.toml config.toml
docker compose build
```

Create the token that your assistant will use. It is a password between the assistant and Yesgate, made on your
computer. It is not an API key, and it costs nothing:

```sh
echo "YESGATE_TOKEN=$(docker compose run --rm --no-deps server yesgate new-token)" > .env
```

In Windows PowerShell, write it this way instead, because `>` would save the file in an encoding that Docker cannot
read:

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

<img src="docs/images/setup.png" width="640" alt="The first page: Register your first passkey. Two fields, the setup code and the name of this passkey, and the button Create the passkey.">

## Connect your assistant

**Over HTTP**, for example with [Claude Code](https://code.claude.com/docs/en/mcp). The token is in `.env`:

```sh
claude mcp add --transport http yesgate http://localhost:8766/mcp --header "Authorization: Bearer YOUR_TOKEN"
```

Another assistant needs the same two things: the address `http://localhost:8766/mcp`, and the header `Authorization`
with the value `Bearer YOUR_TOKEN`.

**With a command**, for assistants that start their servers themselves, such as
[Claude Desktop](https://modelcontextprotocol.io/docs/develop/connect-local-servers). No token is needed. In a JSON
configuration:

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

2. List folders and actions in `config.toml`. [The example](config.example.toml) explains each setting, and
   [these four cases](docs/use-cases.md) are ready to copy.
3. Apply: `docker compose up -d --wait --force-recreate`

If an action needs a program that is not in the image, add its Debian package to `.env`, for example
`EXTRA_PACKAGES="git openssh-client"`. On Linux, if your user is not number 1000, also add `YESGATE_UID` and
`YESGATE_GID` with the output of `id -u` and `id -g`. After either change, run `docker compose build` again, then apply.

| Tool that the assistant sees | Needs your approval |
|---|---|
| `list_folders`, `list_dir`, `read_file`, `search`, `list_actions` | no |
| `request_action` | asks for it |
| `run_action` | waits for it, runs once, returns the output |

## Keep your project safe

Yesgate asks before an action. It cannot undo one, and it only controls what goes through it. So:

- **Be able to go back.** Keep the project in Git, and a backup somewhere else.
- **Keep secrets out** of the folders that the assistant reads.
- **Begin small**: one folder, read only, and no action. Then add actions one at a time.
- **Close the other doors.** A coding agent has a terminal: run it in another account or in a virtual machine, without
  your keys.
- **Use one key for each action**, limited to what this action does.
- **Read the command**, not only the reason, before you say yes.
- **Check the log** from time to time, and note somewhere else the line count and the last hash that it prints.

[Manage and secure your project](docs/secure-your-project.md) explains each point, with the commands, what to do once a
month, and what to do when something goes wrong.

## Is it for you?

**Yes, if** you look after a project alone, your assistant runs on your computer, and you want to hand it a few precise
actions.

**Not yet, if:**

- several people must approve, or use it together;
- your assistant only runs on the web;
- your assistant has a terminal in your own account, and you want to leave it there: Yesgate is then a habit, not a
  barrier;
- you need a product that comes with support, or that has passed an external security review.

## Everyday commands

Run them in the folder of Yesgate.

| To | Command |
|---|---|
| see if it runs | `docker compose ps` |
| apply a change of `config.toml` | `docker compose up -d --wait --force-recreate` |
| check the log | `docker compose exec authority yesgate-authority verify-log` |
| read the log | `docker compose exec authority cat /var/lib/yesgate/audit.log` |
| update | `git pull`, then `docker compose build`, then `docker compose up -d --wait` |
| turn it off, and keep the passkeys and the log | `docker compose down` |
| delete everything for good | `docker compose down --volumes` |

`verify-log` finds a line that was changed, removed or added in the middle. It cannot know that lines are missing at the
*end*: keep the line count and the last hash that it prints somewhere else, and compare later.

### If you lose every passkey

```sh
docker compose stop authority
docker compose run --rm authority yesgate-authority reset-passkeys
docker compose up -d --wait
docker compose logs authority
```

The reset is written in the log, and a new setup code is printed. If the stop button was on, it stays on.

## All the guides

| Guide | Read it to |
|---|---|
| [What you can do with it](docs/use-cases.md) | copy a complete example |
| [What you need](docs/requirements.md) | check your computer, the cost, and what has been tested |
| [Manage and secure your project](docs/secure-your-project.md) | prepare the project, and look after it |
| [Questions and words](docs/questions.md) | understand MCP, passkeys, and what Yesgate adds |
| [Threat model](docs/threat-model.md) | know what is protected, what is not, and how the two services work |

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md) for changes, and [SECURITY.md](SECURITY.md) to report a security problem in
private. This is a small project: issues are read, without a promised delay, and security comes first.

Licensed under the [Apache License 2.0](LICENSE).
