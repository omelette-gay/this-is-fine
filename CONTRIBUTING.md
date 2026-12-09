# Contributing

Thanks for helping. this-is-fine is deliberately small, so before starting on a new feature, open an issue to talk
about it: [docs/design.md](docs/design.md) explains the limits it keeps on purpose. Bug fixes, documentation
improvements and new notifiers are always welcome.

Everyone taking part is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md). To report a security problem,
see [SECURITY.md](SECURITY.md) rather than opening an issue.

## Setting up

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs the right Python version for
you (see `.python-version`).

```sh
uv sync
```

## Checks

CI runs all of these on every pull request:

```sh
uv run ruff check           # lint
uv run ruff format --check  # formatting (run `uv run ruff format` to fix)
uv run mypy src tests       # type checks
uv run pytest               # tests
```

CI also lints the GitHub Actions workflows with [actionlint](https://github.com/rhysd/actionlint) and
[zizmor](https://docs.zizmor.sh/). Actions are pinned to a commit, with the version in a comment.

## Guidelines

- **Use only the standard library at runtime.** Dev tools are fine. If you think a runtime dependency is worth it,
  explain why in an issue first.
- **Add tests** for any change in behaviour.
- **Document what users see.** New or changed configuration goes in the README.
- **Write in British English**, in a plain, direct style that matches the existing docs.
- **Write commit messages as a short sentence describing the change**, such as "Repeat the missing notification while
  heartbeats are still missing", without type prefixes.

## Tests

Tests check behaviour through a small interface, not how the code works inside, so the code can be refactored without
rewriting them. [docs/design.md](docs/design.md#code) describes the interface each part is tested through. In short:

- Timing rules are tested on the `Watchdog`, with a fake clock. Don't sleep in tests.
- HTTP behaviour is tested against a real server on a random port.
- Notifiers are tested against a local HTTP server standing in for the real service (see `tests/conftest.py`), not by
  mocking `urllib`.
- Write the test first and watch it fail, so you know it tests something.

## Adding a notifier

1. Add a module in `src/this_is_fine/notifiers/`, with a class that has a `send(event)` method. It should send
   `event.title` and `event.details`, so every notifier says the same thing, and raise an `OSError` if it can't, so
   the notification is retried. `notifiers/discord.py` is an example.
2. Add it to `NOTIFIERS` in `src/this_is_fine/config.py`, reading its settings from its own environment variables,
   named after the notifier (e.g. `SLACK_WEBHOOK_URL`).
3. Test it against a local stand-in for the service, as `tests/test_discord.py` does.
4. Document its settings in the README's configuration section.

## Pull requests

Keep each pull request to one change, and describe what it changes and why. CI has to pass before it can be merged.
