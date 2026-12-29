# What you can do with it

Four examples, from the simplest to the most sensitive, with the complete files. Each one was run as written on Linux
with Docker, with a test server in place of `www.example.com` and `github.com`.

| Example | The assistant can | You approve |
|---|---|---|
| [Ask questions about a project](#ask-questions-about-a-project) | read and search one folder | nothing: no command is listed |
| [Back up before a change](#back-up-before-a-change) | ask for a backup | each backup |
| [Publish a web site](#publish-a-web-site) | ask to publish | each publication |
| [Send code to GitHub](#send-code-to-github) | ask to push | each push |

## Where things go

Everything goes in the folder where you cloned Yesgate. Git ignores these files, so an update does not touch them and a
key is not committed by accident.

| File | What it holds |
|---|---|
| `compose.override.yaml` | the folders of your computer that the server can see |
| `config.toml` | what the assistant may read and ask for |
| `scripts/` | the commands that you wrote |
| `keys/` | the keys that only these commands use |
| `.env` | the assistant's token, and the programs to add to the image |

After a change, apply it:

```sh
docker compose up -d --wait --force-recreate
```

Replace `/home/me/projects/site` with your own folder.

- **On Windows**, write it `C:/Users/me/projects/site`, and save the scripts with LF line endings.
- **On Linux**, if `id -u` does not answer 1000, set `YESGATE_UID` first: see
  [the README](../README.md#choose-what-is-allowed).

## Ask questions about a project

> *"Read the site project and tell me where the prices are written."*

This is the best way to begin. No command is listed, so nothing can run.

`compose.override.yaml`, where `:ro` means read only:

```yaml
services:
  server:
    volumes:
      - /home/me/projects/site:/workspace:ro
```

`config.toml`:

```toml
[[folders]]
name = "site"
path = "/workspace"
```

**Keep in mind.** What the assistant reads goes to its provider, and reading is not written in the log. Files such as
`.env` are blocked and lines that look like a secret are hidden, but this is only a safety net. Keep secrets out of the
folder.

## Back up before a change

> *"Make a backup of the site, then suggest changes to the prices page."*

`scripts/backup.sh`. Make it executable with `chmod +x scripts/backup.sh`:

```sh
#!/bin/sh
# Save the project in a dated archive that only you can read, then check that it opens.
set -eu
umask 077
archive="/backups/site-$(date +%Y-%m-%d-%H%M%S).tar.gz"
tar -czf "$archive" -C /workspace .
tar -tzf "$archive" > /dev/null
ls -lh "$archive"
```

`compose.override.yaml`. The backup folder is the only one of your folders where the server may write. The assistant
cannot read it, because it is not in `config.toml`:

```yaml
services:
  server:
    volumes:
      - /home/me/projects/site:/workspace:ro
      - /home/me/backups:/backups
      - ./scripts:/opt/scripts:ro
```

`config.toml`:

```toml
[[folders]]
name = "site"
path = "/workspace"

[[actions]]
name = "backup-site"
description = "Save the web site in a dated archive"
command = ["/opt/scripts/backup.sh"]
cwd = "/workspace"
timeout_s = 300
```

To open an archive later: `mkdir restored`, then `tar -xzf site-....tar.gz -C restored`.

**Keep in mind.** The archive contains the whole folder, hidden files included. Copy it to another disk or computer
too: a backup on the same disk is lost with it.

## Publish a web site

> *"Publish the new prices."*

The script copies the `public` folder to your web server with `rsync`. It uses a key that can do nothing else.

1. Add the programs that the script needs to `.env`, then build again with `docker compose build`:

   ```sh
   EXTRA_PACKAGES="rsync openssh-client"
   ```

2. Make a key for this action only. It has no passphrase, because nobody is there to type it. This is why the next step
   limits it.

   ```sh
   mkdir -p scripts keys
   ssh-keygen -t ed25519 -N "" -C yesgate -f keys/deploy
   ssh-keyscan -t ed25519 www.example.com > keys/known_hosts
   ssh-keygen -lf keys/known_hosts
   ```

   Compare the fingerprint that the last command prints with the one that your host gives you.

3. On the web server, add one line to `.ssh/authorized_keys` of the user `deploy`, with the content of `keys/deploy.pub`
   at the end. The key can then only write in this folder. [`rrsync`](https://download.samba.org/pub/rsync/rrsync.1)
   comes with rsync, and needs Python 3 on the server.

   ```
   restrict,command="/usr/bin/rrsync -wo /var/www/site" ssh-ed25519 AAAA... yesgate
   ```

`scripts/deploy.sh`. Make it executable with `chmod +x scripts/deploy.sh`:

```sh
#!/bin/sh
# Copy the public folder to the web server named in the command.
set -eu
rsync --archive --compress --itemize-changes \
  --rsh "ssh -i /opt/keys/deploy -o UserKnownHostsFile=/opt/keys/known_hosts -o BatchMode=yes" \
  /workspace/public/ "deploy@$1:"
echo "Published on $1"
```

`compose.override.yaml`:

```yaml
services:
  server:
    volumes:
      - /home/me/projects/site:/workspace:ro
      - ./scripts:/opt/scripts:ro
      - ./keys:/opt/keys:ro
```

`config.toml`. The name of the server is in the command, so that you see it before you say yes:

```toml
[[folders]]
name = "site"
path = "/workspace"

[[actions]]
name = "deploy-site"
description = "Publish the web site"
command = ["/opt/scripts/deploy.sh", "www.example.com"]
cwd = "/workspace"
timeout_s = 300
```

You see this:

<img src="images/approval.png" width="640" alt="The approval page. The request deploy-site shows its command, /opt/scripts/deploy.sh www.example.com, the folder where it runs, its time limit, when it was asked, and the assistant's reason: You asked me to publish the new prices. Two buttons: Approve with a passkey, and Refuse.">

After your yes, the assistant receives the output and nothing more:

```json
{
  "state": "finished",
  "outcome": "exited",
  "exit_code": 0,
  "duration_ms": 366,
  "output": ".d..t...... ./\n<f..t...... pricing.html\nPublished on www.example.com\n",
  "output_truncated": false
}
```

**Keep in mind.** You approve the words of the command, not the content of the folder. Look at the changes first, for
example with `git diff`. A page that you delete stays on the server: the option `--delete` of rsync removes it, together
with everything on the server that is not in your folder. If the key is ever stolen, it can replace the files of this
site, but it cannot read them, open a session, or reach the rest of the server.

## Send code to GitHub

> *"Push the new prices to GitHub."*

Useful when GitHub publishes your site or starts a build after each push: the push is then the moment that matters.

1. Set `EXTRA_PACKAGES="git openssh-client"` in `.env`, then run `docker compose build`.

2. Make a key, and add the content of `keys/github.pub` to the settings of the repository, as a
   [deploy key](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys) with write
   access. A deploy key opens one repository only.

   ```sh
   mkdir -p keys
   ssh-keygen -t ed25519 -N "" -C yesgate -f keys/github
   ssh-keyscan -t ed25519 github.com > keys/known_hosts
   ssh-keygen -lf keys/known_hosts
   ```

   Compare the fingerprint with
   [the ones that GitHub publishes](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints).

`compose.override.yaml`:

```yaml
services:
  server:
    environment:
      GIT_SSH_COMMAND: ssh -i /opt/keys/github -o UserKnownHostsFile=/opt/keys/known_hosts -o BatchMode=yes
    volumes:
      - /home/me/projects/site:/workspace:ro
      - ./keys:/opt/keys:ro
```

`config.toml`. A command receives almost no environment variable. `env` names the ones that it needs:

```toml
[[folders]]
name = "site"
path = "/workspace"

[[actions]]
name = "push-main"
description = "Send the main branch to GitHub"
command = ["/usr/bin/git", "-c", "safe.directory=/workspace", "push", "git@github.com:me/site.git", "main"]
cwd = "/workspace"
timeout_s = 120
env = ["GIT_SSH_COMMAND"]
```

**Keep in mind.** The push sends every commit that is on `main` at that moment. Read them before you say yes:
`git fetch`, then `git log -p origin/main..main`. Never add `--force` to an action like this one.

After the push, your project still says that it is ahead of GitHub. Run `git fetch` to update it.

## Other ideas

The same pattern works with any command-line program that exists as a Debian package:

- **Restart a service** on a server, with a key limited to this in `authorized_keys`:
  `restrict,command="sudo systemctl restart my-app" ssh-ed25519 AAAA... yesgate`
- **Save a database**, with a database user that can only read.
- **Send a newsletter** that is ready, from a script that checks the list first.

## What not to list

- **A script that the assistant can change**, such as `["/bin/sh", "/workspace/run.sh"]`. Your yes would cover
  whatever is written in it at that moment.
- **The Docker socket.** Whoever can use it controls the whole computer.
- **The folder where Yesgate is installed.** It holds the token and your keys.
- **A command that you have never run by hand**, or that you could not undo.

Next: [manage and secure your project](secure-your-project.md).
