# Threat model

Yesgate is meant for one person, on one computer, with an assistant that is useful but can be wrong or can be
misled by what it reads. This page says what it protects, and what it does not.

## The two services

<img src="images/two-services.svg" width="640" alt="On your computer, two containers. Your browser talks to the authority on port 8765. The authority shows requests, checks passkeys, decides and records, and holds the passkeys, the signing key, the audit log and the stop state. The assistant talks to the server on port 8766 with a token. The server reads your folders, asks, and runs what was approved. Between them, one Unix socket: ask, claim, report, never approve. They have separate users and networks.">

| Service | Holds | Does |
|---|---|---|
| `authority` | passkeys (public part), signing key, audit log, stop state | shows requests, checks passkeys, decides |
| `server` | the token that the assistant uses | reads declared folders, forwards requests, runs approved commands |

They run as different users in different containers, on different networks. They share one Unix socket. The authority
asks the kernel who is calling, and only answers the server's user. The socket can ask, claim and report. It cannot
approve, lift a stop, or touch passkeys.

```mermaid
sequenceDiagram
    participant A as Assistant
    participant S as Server
    participant Y as Authority
    participant H as You
    A->>S: request_action("deploy-site")
    S->>Y: may I run "deploy-site"?
    Y->>H: shows the exact command
    H->>Y: approves with a passkey
    A->>S: run_action
    S->>Y: claims the approval, once
    Y->>S: the command to run
    S->>A: the output
    S->>Y: the result, for the log
```

## What is protected

**The assistant asks for something harmful.** It can only name an action that you declared. The command is fixed in
`config.toml`: no parameter, no shell. It waits for your passkey.

**The page shows one thing and another runs.** The authority reads the command from its own copy of the configuration,
shows it, and later hands that same definition to the server. The passkey ceremony is tied to the request that was on
your screen: if the page is out of date, it is refused.

**An approval is reused.** Each approval is for one request, can be claimed once, and expires after 5 minutes. A request
expires after an hour. The clock of the day is read too, so that the time a computer spends asleep also counts.
Restarting the authority forgets all of them.

**A web site attacks the page in your browser.** The page checks the `Host` and `Origin` of every operation, cannot be
framed, and only accepts passkeys used on its own address, port included.

**The assistant leaves its folders.** Paths are opened step by step without following links. Files whose names usually
hold secrets are not read.

**The log is edited afterwards.** Each line is chained to the previous one and signed. A changed, removed, added or moved
line is found by `verify-log`.

**The log cannot be written.** Then nothing is approved and nothing runs.

## What is not protected

**An assistant with another way in.** If it has a terminal on the same computer, as coding agents usually do, it can do
without Yesgate. It may even change `config.toml`, use Docker, or read the setup code. Yesgate only controls what
goes through it. Give the assistant no other access to what you want to protect:
[close the other doors](secure-your-project.md#3-close-the-other-doors) explains how.

**An assistant that controls your browser.** It can open the page, refuse, press stop, and even press *Approve*. Your
passkey is then asked, and the assistant cannot answer for you. If this question appears and you did not press the
button yourself, cancel it.

**What an approved command does.** You approve exact words, not the content of a script or program they start. If the
assistant can change that script by another way, your approval covers the changed script. An approved command also runs
as the server's user: it can read the server's environment, its token included, and reach the network. Do not declare a
command you would not run yourself.

**A compromised server.** It still cannot approve, but it can read the declared folders, run commands in its own
container without asking, or report a false result. The authority proves what was *approved*. The result in the log is
what the server says.

**Someone who controls the computer or Docker.** They can read the signing key, rewrite the log, or replace the software.

**A cut log.** Removing lines from the *end* of the log leaves a valid, shorter log. `verify-log` prints the number of
lines and the last hash: keep them somewhere else and compare.

**Secrets in ordinary files.** Hiding lines that look like secrets relies on known patterns. It will miss some. Do not
declare a folder that contains secrets.

**Reading.** Reading a declared folder needs no approval and is not in the log. What is read goes to your assistant's
provider.

**People who can open the page.** Everyone using this computer can see requests on `http://localhost:8765`, refuse them,
and press stop. They cannot approve or lift a stop without a passkey. Do not put this page behind a public address: this
version is not made for that.
