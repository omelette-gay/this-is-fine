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

- `src/this_is_fine/` - the receiver. `watchdog.py` decides when to notify, `server.py` is the HTTP interface,
  `notifiers/` holds the notification text and one module for each notifier, `config.py` reads the environment and
  registers the notifiers, and `__main__.py` wires them together. The design doc's "Code" section says how each is
  tested.
- `tests/` - pytest tests, one file for each of those interfaces. `conftest.py` has a local stand-in for webhook
  services such as Discord.
- `charts/this-is-fine/` - the Helm chart. Its version and `appVersion` match `pyproject.toml`'s version.
- `Dockerfile` - the image.
- `scripts/` - scripts CI runs: the version check, the release plan and the chart tests. `tests/test_release_scripts.py`
  tests the first two against throwaway git repositories.
- `docs/` - design notes.
- `.github/workflows/` - `ci.yml` runs the checks below on every pull request and on `main`. `release.yml` runs CI on
  `main`, then publishes releases and rebuilds images, deciding what to do with `scripts/plan_release.py`.

## Checks

Run these before proposing a change. CI runs all of them:

```sh
uv run ruff check
uv run ruff format --check
uv run mypy src tests scripts
uv run pytest
```

If you change the chart, also run `scripts/chart-validation-test.sh` and `helm lint` (as `ci.yml` does). Don't run
`scripts/chart-smoke-test.sh` locally: it uses the current kube context, and creating a kind cluster changes it, which
can break other work using the same machine. CI runs it.

If you change anything in `.github/`, also run [actionlint](https://github.com/rhysd/actionlint) and
[zizmor](https://docs.zizmor.sh/) as `ci.yml` does, using the same pinned images.

## Rules for agents

- **Don't add runtime dependencies.** The receiver uses only the standard library (see the design doc). Dev
  dependencies are fine. If a runtime dependency seems worth it, stop and ask, explaining what it would replace.
- **Keep to the deliberate limits** in the design doc: one source per instance, state in memory, one replica. Ask
  before changing them.
- **Configuration is through environment variables.** Document every new variable in the README, and give it an
  explicit value in the chart, with its validation and a case in `scripts/chart-validation-test.sh`. Secret settings
  take `value` or `existingSecret`, like `thisIsFine.discord.webhookUrl`.
- **Bump the version for any change to what's released** (see "Versions and releases" in CONTRIBUTING.md), and never
  create tags or releases yourself: the release workflow does that.
- **Every change in behaviour has tests, written first.** Run the new test and see it fail for the right reason before
  making it pass. Test through the interfaces in the design doc's "Code" section, not private methods or attributes,
  and don't mock the standard library: use the fake clock and the local stand-in services. Don't test the same rule
  at two levels: timing rules belong in the watchdog tests, HTTP rules in the server tests.
- **Adding a notifier** follows the steps in CONTRIBUTING.md.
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
