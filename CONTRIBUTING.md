# Contributing

Thank you for looking at Yesgate. It is a small project with one maintainer, so please keep changes small.

- **Security problem?** Do not open an issue. Follow [SECURITY.md](SECURITY.md).
- **Bug?** Open an issue with the version, what you did, what you expected and what happened. Remove host names,
  addresses, tokens and private paths from logs first.
- **New feature?** Open an issue before writing code. The scope is deliberately narrow: explicit permissions, human
  approval, and an audit log.

## Rules for changes

1. Every behaviour change and every fixed bug comes with a test.
2. A change must never add a way to run an action without an approval, or to approve one without a passkey.
3. New dependencies need a good reason. `requirements.lock` pins every package with its hashes.
4. Never put a real host name, address, token or personal path in code, tests, examples or commit messages.

## Running the checks

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
ruff check .
pytest
```

The tests also read the documentation: each configuration that it shows must be accepted, and each local link must lead
somewhere. The diagrams in `docs/images` are SVG files, edited by hand. Look at them in a light and in a dark theme after
a change.

The front page exists in French too, in `README.fr.md`, with its diagrams in `docs/images/fr`. A test compares the two
pages: when a command or a picture changes in one, change it in the other. The guides are in English only.

By contributing, you agree that your contribution is licensed under the [Apache License 2.0](LICENSE).

There is no promised response time. Security reports come first.
