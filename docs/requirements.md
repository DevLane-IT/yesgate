# What you need

In short: a computer with Docker, a recent browser, a passkey, and an assistant that can use a local MCP server. Yesgate
is free. You need no account, no server, no domain name, and no port open on the internet.

## For Yesgate

| | You need | Details |
|---|---|---|
| Computer | Windows, macOS or Linux, on a 64-bit Intel, AMD or ARM processor | The page only opens on this computer, so it needs a screen and a browser. |
| Docker | [Docker Desktop](https://docs.docker.com/get-started/get-docker/), up to date, or [Docker Engine](https://docs.docker.com/engine/install/) 25 or later with Compose | Yesgate runs in two containers. |
| Memory | about 100 MB | Measured for the two containers, at rest. |
| Disk | about 250 MB | For the image. The log then takes about 2 KB per approved action. |
| Download | about 55 MB | Once, for the first build. |
| Browser | Chrome or Edge 129, Firefox 119, Safari 18.4, or later | Older ones lack the passkey functions that the page uses. |
| Passkey | Touch ID, Windows Hello, a phone, or a security key with a PIN | Plan two, on two devices, in case you lose one. |
| Assistant | One that runs on your computer and can use a local MCP server | For example Claude Code, Claude Desktop or VS Code. Not an assistant that only runs on the web. |
| Ports | 8765 and 8766 | Open for this computer only. |

## What it costs

- **Yesgate**: nothing. It is open source, under the Apache License 2.0. It never calls an AI model, so it needs no API
  key and it adds no cost per token.
- **Docker Engine**: nothing.
- **Docker Desktop**: nothing for personal use, education, non-commercial open source projects, and businesses with
  fewer than 250 employees and less than $10 million in annual revenue. Others need a paid plan: see
  [Docker's conditions](https://docs.docker.com/subscription-billing/desktop-license/).
- **Your assistant**: what you already pay for it. A subscription is enough. For example,
  [Claude Code works with a Claude Pro, Max or Ultra plan](https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-max-or-ultra-plan),
  and counts your use within the limits of that plan, not per token. What the assistant reads and asks through Yesgate
  counts like the rest of its work.

Two words can mislead here:

- **API key.** An assistant can also be paid per token, with a key from the developer platform of its maker. Claude Code
  does so when the variable `ANTHROPIC_API_KEY` is set in your terminal and you accept that key:
  [it then uses the key in place of your subscription](https://code.claude.com/docs/en/authentication#authentication-precedence),
  at the prices of the API. In Claude Code, `/status` shows which of the two is in use. Yesgate works in both cases, and
  never asks for such a key.
- **Token.** `YESGATE_TOKEN` is a password that Yesgate makes on your computer, so that only your assistant can talk to
  it. It is not an API key, and it has nothing to do with the *tokens* that an AI model counts.

## What you should know

- How to open a terminal and copy a command into it.
- How to edit a text file.
- For each action: the command that you would run yourself. If you do not know what a command does, do not list it.

## What your project should have

Yesgate asks before an action. It cannot undo one. Before you list your first action, the project should have:

- its history in Git, so that a bad change can be undone;
- a backup somewhere else, that you have already restored once;
- its passwords and keys outside of the folder that the assistant reads;
- if you can, a test copy where an action can be tried first.

[Manage and secure your project](secure-your-project.md) explains how, step by step.

## What has been tested

| | State |
|---|---|
| Linux, Intel or AMD | Installation and tests run for each change |
| The whole path in Chromium, with a simulated passkey | Tried for this version |
| A real passkey, from a Windows computer | Tried by the maintainer: approve, refuse, stop, start again |
| Claude Code, over HTTP | Tried by the maintainer |
| The connection with a command (stdio) | Tried with the official MCP client for Python |
| Docker Desktop on Windows and macOS, ARM processors, Firefox, Safari | Not tried yet |

If you try one of the last ones, [tell us](https://github.com/DevLane-IT/yesgate/issues) how it went.
