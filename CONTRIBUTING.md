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
uv run mypy src tests scripts  # type checks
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

## The image and the chart

CI builds the image, checks the chart's validation with `scripts/chart-validation-test.sh`, and installs the chart in
a throwaway [kind](https://kind.sigs.k8s.io/) cluster with `scripts/chart-smoke-test.sh`. You can run the validation
test locally with only Helm installed:

```sh
scripts/chart-validation-test.sh
```

## Versions and releases

The image and the chart share a version, which follows [semantic versioning](https://semver.org/). `main` always
matches the latest release, so **a pull request that changes what's released bumps the version**: anything in `src/`
or the chart, apart from its README, `pyproject.toml`'s `[project]` table, or the Python minor version in
`.python-version`. Changes to docs, tests and CI don't need a bump. To bump it:

1. Change `version` in `pyproject.toml`, and `version` and `appVersion` in `charts/this-is-fine/Chart.yaml`.
2. Run `uv lock`, as `uv.lock` records the version too.

CI checks the versions match, and that a change to what's released has a version that hasn't been released yet (see
`scripts/check_versions.py`). When the pull request is merged, the release workflow runs CI on `main` and, if it
passes, tags the version, publishes the image and the chart, and creates a GitHub release with notes generated from
the pull requests, so give pull requests titles that make sense in release notes.

Updates to what builds the image (the Dockerfile's base image and uv, and `pyproject.toml`'s `[build-system]`) don't
need a bump: once merged, the release workflow sees the image's inputs have changed since the published image was
built, and rebuilds it under the existing tags (see `scripts/plan_release.py`).
A change to the Dockerfile that changes behaviour, such as its entrypoint or user, does need a bump: CI can't tell it
apart from a base image update. If released changes reach `main` without a new version, for example when two pull
requests bump to the same version, the release workflow refuses to publish until a new version is merged.

Don't create tags or releases by hand.

## Pull requests

Keep each pull request to one change, and describe what it changes and why. CI has to pass before it can be merged.

## Dependency updates

[Renovate](https://docs.renovatebot.com/) keeps dependencies up to date, configured in `renovate.json`. Every update
waits 3 days after its release, as a broken release is usually fixed or withdrawn by then. Updates come in these pull
requests:

| Pull request | Contains | When | Merged by |
|---|---|---|---|
| **Image (non-major)** | Patch, digest and 1.0+ minor updates to the base image, uv and `uv_build`. Merging rebuilds and republishes the image under the current version | Mondays before 6am | Renovate, once CI passes |
| **Tooling (non-major)** | Patch, digest and 1.0+ minor updates to GitHub Actions, dev dependencies, and the images and Helm CLI used in CI and releases. Merging publishes nothing | Mondays before 6am | Renovate, once CI passes |
| **Lock file maintenance** | Refreshes `uv.lock` | Mondays before 6am | Renovate, once CI passes |
| **Python (minor)** | A new Python minor version. This is a release, so CI fails until you push a version bump to the pull request | As soon as it's out | You |
| **uv (minor)** | A 0.x minor release of uv and `uv_build`, together | As soon as it's out | You |
| One per update | Major updates, and minor updates to anything else still 0.x, as those can break things | As soon as it's out | You |

The image and chart this project publishes are pinned by digest wherever they're used, so a rebuilt image only reaches
users when they update that digest.
