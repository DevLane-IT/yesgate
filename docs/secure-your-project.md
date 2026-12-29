# Manage and secure your project

Yesgate protects one moment: when an assistant wants to act. The rest depends on how your project is kept. This guide
lists what to have in place, and how to check it.

**On this page:** [The checklist](#the-checklist) · [1. Prepare the project](#1-prepare-the-project) ·
[2. Give the minimum](#2-give-the-minimum) · [3. Close the other doors](#3-close-the-other-doors) ·
[4. Use keys that do one thing](#4-use-keys-that-do-one-thing) · [5. Before you say yes](#5-before-you-say-yes) ·
[6. Keep the proof](#6-keep-the-proof) · [7. Once a month](#7-once-a-month) ·
[8. When something goes wrong](#8-when-something-goes-wrong) · [Learn more](#learn-more)

## The checklist

- [ ] The project is in Git, and a backup is kept somewhere else.
- [ ] No password or key is in a folder that the assistant can read.
- [ ] The assistant reads one project, read only.
- [ ] The scripts and keys of the actions are where the assistant cannot change them.
- [ ] Each key opens one thing only.
- [ ] The assistant has no other way to do what an action does.
- [ ] Two passkeys are registered, on two devices.
- [ ] You have tried the stop button, and restored a backup.

## 1. Prepare the project

Do this before you list the first action. Everything here exists for free.

| Have | Why | For example |
|---|---|---|
| A history of the project | To see what changed, and to go back | Git, with a copy on GitHub, GitLab or your own server |
| A backup somewhere else | A mistake, a theft or a broken disk must not take everything | The [backup action](use-cases.md#back-up-before-a-change), copied to another disk. The [basic rules, by the French cybersecurity agency](https://messervices.cyber.gouv.fr/documents-guides/anssi_fundamentals_IT_backup_1.1.pdf) |
| A place for secrets | A secret in the project ends up in Git, in a backup, or in front of the assistant | A password manager, and variables given only to the program that needs them |
| A test copy | To try an action where it cannot hurt | A second folder, site or database |
| Alerts on known flaws | Your project uses the work of others | [GitHub's security settings](https://docs.github.com/en/code-security/getting-started/quickstart-for-securing-your-repository) |

## 2. Give the minimum

Begin with one folder, read only, and no action. Add an action when you need it, one at a time.

| Instead of | List |
|---|---|
| your home folder | the folder of one project, with `:ro` |
| a script that is inside the project | a script in `scripts/`, which the assistant cannot change through Yesgate |
| one action that does many things | one action for one result, such as `backup-site` and `deploy-site` |
| a target hidden in a script | the target in the command: `["/opt/scripts/deploy.sh", "www.example.com"]` |
| the Docker socket | a key limited to one command on the server. [Whoever controls Docker controls the computer](https://docs.docker.com/engine/security/) |

Run each command by hand once before you list it, and set a `timeout_s` a little longer than it needs.

## 3. Close the other doors

Yesgate only controls what goes through it. What it is worth depends on what else the assistant can do:

| Your assistant | Then Yesgate is |
|---|---|
| has no terminal | the only door |
| has a terminal, in another account or in a virtual machine, without your keys | the only door to production |
| has a terminal in your own account | a habit, not a barrier: it can go around it |

Coding agents usually have a terminal. For them, this is the setup to aim for:

<img src="images/separate-assistant.svg" width="640" alt="On the left, in another account or a virtual machine: the AI assistant with its own terminal, a copy of the code that it may change freely, and no deploy key. Its direct way to production is closed. On the right, in your account: Yesgate holds the key, asks you, and records it. You give one yes at a time. Only Yesgate reaches production.">

Publish from a copy that the assistant cannot change, for example your own clone, after you have read its changes.

**Another account on the same computer.** Create a normal user, without administrator rights and without access to
Docker. Run the assistant there, and give it the token. Then check from that account that both of these are refused:

```sh
cat /home/me/yesgate/.env
docker ps
```

On Linux, `chmod 700 /home/me` closes your home folder to the other accounts.

**A virtual machine.** Run the assistant there, and bring it only the port of the server. From your computer:

```sh
ssh -N -R 8766:localhost:8766 you@the-virtual-machine
```

In the virtual machine, the assistant uses `http://localhost:8766/mcp`, as usual. It cannot even open the approval page.

## 4. Use keys that do one thing

A stolen key can do what it was allowed to do, and nothing more. Make one for each action.

| Key | Limit it with |
|---|---|
| SSH key for a server | `restrict` and `command="..."` in [`authorized_keys`](https://man.openbsd.org/sshd.8#AUTHORIZED_KEYS_FILE_FORMAT), as in [this example](use-cases.md#publish-a-web-site) |
| Access to a repository | A [deploy key](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys), which opens one repository |
| Token of an online service | The fewest rights, and an end date |

To give a token to an action, write it in `.env`, which Git ignores:

```sh
DEPLOY_TOKEN=...
```

Pass it to the server in `compose.override.yaml`:

```yaml
services:
  server:
    environment:
      DEPLOY_TOKEN: "${DEPLOY_TOKEN}"
```

And name it in the action, in `config.toml`:

```toml
[[actions]]
name = "deploy-site"
description = "Publish the web site"
command = ["/opt/scripts/deploy.sh", "www.example.com"]
cwd = "/workspace"
timeout_s = 300
env = ["DEPLOY_TOKEN"]
```

The page shows the name of the variable, never its value. The assistant does not receive the value either, as long as
your script does not print it.

## 5. Before you say yes

1. **Did I ask for this, now?** If not, refuse.
2. **Is it the right command, and the right target?** Read the command, not only the reason. The assistant writes the
   reason.
3. **What will it act on?** Look at the changes first, for example with `git diff`.
4. **Can I go back?** If not, make a backup before.

If your passkey is asked and you did not press the button yourself, cancel. Refusing costs nothing: it needs no passkey,
nothing runs, and the assistant can ask again later.

## 6. Keep the proof

The log records each request, decision and result. Check it, and note the three values that it prints somewhere else:
the number of lines, the last hash and the public key.

```sh
docker compose exec authority yesgate-authority verify-log
```

Keep a copy too:

```sh
docker compose cp authority:/var/lib/yesgate/audit.log audit-copy.log
```

You can check a copy later, with the public key that you noted:

```sh
docker compose run --rm -T --no-deps authority yesgate-authority verify-log --log /dev/stdin --public-key PUBLIC_KEY < audit-copy.log
```

PowerShell has no `<`: there, run this command in `cmd`.

## 7. Once a month

- **Update** the computer, the browser and Docker, then Yesgate. Your settings, passkeys and log are kept:

  ```sh
  git pull
  docker compose build
  docker compose up -d --wait
  ```

- **Check the log**, and compare the number of lines and the last hash with your last note.
- **Remove** the actions, folders and keys that you no longer use.
- **Restore a backup** into another folder, and open it.
- **Renew** the tokens that are close to their end date.

## 8. When something goes wrong

| What happened | What to do |
|---|---|
| The assistant does something strange | Press **Stop everything**. Reading and running stop, and a command that is running is ended. Then read the log. |
| You approved by mistake | Press **Stop everything**, then undo with Git or your backup. |
| The assistant has read a secret | Consider it known, and [replace it where it was made](https://docs.github.com/en/code-security/tutorials/remediate-leaked-secrets/remediating-a-leaked-secret). Deleting the file is not enough. |
| The token of the assistant is known to others | `docker compose run --rm --no-deps server yesgate new-token` prints a new one. Put it in `.env`, run `docker compose up -d --wait`, and give it to your assistant. |
| You lost a passkey | Remove it on the page, with your other one. If you lost them all, see [the README](../README.md#if-you-lose-every-passkey). |
| `verify-log` prints `PROBLEM` | Do not delete anything. Compare with your last copy. Someone, or a broken disk, has changed the file. |
| Everything is refused, with `authority-unavailable` | See `docker compose ps` and `docker compose logs authority`. |
| The authority says that the audit log cannot be written | See [below](#if-the-audit-log-cannot-be-written). |

<img src="images/stopped.png" width="640" alt="The page after a stop: Everything is stopped. The assistant can neither read nor run anything. Requests that were waiting are cancelled. One button: Lift the stop with a passkey.">

### If the audit log cannot be written

Without its log, Yesgate approves nothing. The usual cause is a full disk: free some space, then run
`docker compose up -d --wait`.

If it still says so, the last line of the log is damaged. Keep that file as it is, under another name, and Yesgate
begins a new log:

```sh
docker compose stop authority
docker compose run --rm --no-deps authority mv /var/lib/yesgate/audit.log /var/lib/yesgate/audit-damaged.log
docker compose up -d --wait
```

Your passkeys are kept, and the new log begins again at line 1: write down the day and the reason. The old file stays
in the same volume. This command still tells how many of its lines are good:

```sh
docker compose exec authority yesgate-authority verify-log --log /var/lib/yesgate/audit-damaged.log
```

## Learn more

- [Run local MCP servers safely](https://modelcontextprotocol.io/docs/tutorials/security/local-server-security), by the
  authors of MCP. It applies to every MCP server that you install, this one included.
- [Risks of applications that use a language model](https://genai.owasp.org/top-10-for-llm-applications-2026/), by
  OWASP. Begin with *Prompt Injection* and *Excessive Agency*.
- [Passkeys](https://fidoalliance.org/passkeys/), by the FIDO Alliance.
- [Docker security](https://docs.docker.com/engine/security/), by Docker.
- [What Yesgate protects, and what it does not](threat-model.md).
