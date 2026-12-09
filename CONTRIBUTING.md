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

## Pull requests

Keep each pull request to one change, and describe what it changes and why. CI has to pass before it can be merged.
