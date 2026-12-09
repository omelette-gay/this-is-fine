# Agent instructions

this-is-fine is a small webhook receiver for Alertmanager's `Watchdog` alert. It sends a notification when the
heartbeat stops. It's published as a container image and a Helm chart for other people to run, so treat it as a
public open source project: keep it small, documented and easy to review.

## Where to look

| File | Read it when |
|---|---|
| [docs/design.md](docs/design.md) | Before changing behaviour or adding a feature. How it works, its configuration, its deliberate limits, how releases and images work, and the alternatives we rejected |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Setting up, running the checks, and the conventions for code, docs and commits |
| [README.md](README.md) | The user-facing description. Keep it in step with any change users will notice |
| [SECURITY.md](SECURITY.md) | Changing how releases are supported or rebuilt |

## Layout

- `src/this_is_fine/` - the receiver. `__main__.py` is the command-line entry point.
- `tests/` - pytest tests.
- `docs/` - design notes.
- `.github/workflows/` - CI. `ci.yml` runs the checks below on every pull request and on `main`.

## Checks

Run these before proposing a change. CI runs all of them:

```sh
uv run ruff check
uv run ruff format --check
uv run mypy src tests
uv run pytest
```

If you change anything in `.github/`, also run [actionlint](https://github.com/rhysd/actionlint) and
[zizmor](https://docs.zizmor.sh/) as `ci.yml` does, using the same pinned images.

## Rules for agents

- **Don't add runtime dependencies.** The receiver uses only the standard library (see the design doc). Dev
  dependencies are fine. If a runtime dependency seems worth it, stop and ask, explaining what it would replace.
- **Keep to the deliberate limits** in the design doc: one source per instance, state in memory, one replica. Ask
  before changing them.
- **Configuration is through environment variables.** Document every new variable in the README and the design doc.
- **Every change in behaviour has tests.** Use a fake clock rather than sleeping.
- **Never print, log or commit secrets**, such as webhook URLs and tokens, including in tests and examples. Use
  obviously fake values (e.g. `https://discord.example/webhook`).
- **Pin GitHub Actions to a full commit SHA** with the version in a comment, and container images in workflows by
  digest. zizmor enforces this.
- **Don't push to `main` or merge pull requests.** Changes go through a pull request that a human reviews.
- If something is ambiguous, stop and ask rather than guessing.

## Conventions

- Write docs and commit messages in British English, in a plain, direct style that matches the existing docs.
- Commit messages are a short sentence describing the change, with no type prefixes.
- Code is formatted by ruff and type-checked by mypy in strict mode. Prefer plain functions and small classes, and
  standard library types.
