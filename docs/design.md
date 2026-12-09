# Design

This explains why this-is-fine works the way it does, and the limits it keeps on purpose. Read it before changing its
behaviour or adding features.

## The problem

Alertmanager can tell you about everything except itself. If the machine running Prometheus or Alertmanager dies, or
the path from them to your notification channel breaks, the alerts stop and nothing tells you. The usual answer is a
dead man's switch: an alert that always fires (the `Watchdog` alert in kube-prometheus-stack), sent to something
outside the alerting chain that complains when it stops arriving.

Hosted services do this well, but they add another third party. this-is-fine is a small receiver you can run yourself,
somewhere that doesn't share a failure with the thing it watches (another site, another node, another cluster).

## How it works

- Alertmanager sends the `Watchdog` alert to `POST /webhook` on a short repeat interval, using its standard webhook
  receiver. Which alerts reach this-is-fine is decided by the Alertmanager route, so it stays a plain receiver that's
  wired in only by an explicit route.
- A payload containing a firing alert named `ALERT_NAME` (`Watchdog` by default) is a heartbeat. Anything else is
  accepted, so Alertmanager doesn't retry it, but isn't a heartbeat. A `resolved` alert means Prometheus has stopped
  sending it, which is exactly the failure we're watching for, and other alerts mean the route is wrong, which is
  logged. Checking the name as well as the route means a misconfigured route can't keep the alarm quiet.
- It remembers when the last heartbeat arrived. If none has arrived within `TIMEOUT`, it sends a "missing"
  notification. When heartbeats come back, it sends a "resumed" one, saying how long they were missing.
- Optionally, it repeats the "missing" notification every `REPEAT_INTERVAL` while heartbeats are still missing, so a
  single message is harder to miss.
- If a notification fails to send, it tries again on the next check rather than losing it. If a "missing"
  notification never got through, there's no "resumed" one.
- It checks every tenth of `TIMEOUT`, but at least every 10 seconds, which is also how often failed notifications are
  retried.
- The clock starts when the process starts. If no heartbeat arrives within `TIMEOUT` of a restart, it alerts, which is
  what you want if it restarts while the thing it watches is down.
- `GET /healthz` is for liveness and readiness probes. It fails if checks have stopped, for example because sending a
  notification is stuck, so Kubernetes restarts it rather than it silently never notifying. `GET /metrics` tells
  Prometheus whether heartbeats are missing, how long it's been since the last one, and how many notifications failed,
  so the watcher can be watched too.
- Anything that can reach it could try to stop it accepting heartbeats, so it holds at most 32 connections at once,
  each must finish within 10 seconds, and request bodies are limited to 64 KiB. Without a `WEBHOOK_TOKEN`, anything
  that can reach it can also send heartbeats, so the docs recommend one.
- `this-is-fine test-notify` sends a test notification, to check the configuration without waiting for an outage.

## Code

The code is split along the lines the tests use, so each part is tested through its own small interface:

- `watchdog.py` decides when to notify. Its tests use a fake clock and a notifier that records what it's sent, and
  cover all the timing rules.
- `server.py` is the HTTP interface. Its tests use a real server and check only what HTTP adds: payload validation,
  auth, the health check and the metrics format.
- `notifiers/` has the `Event` every notifier is sent, with its title and details, so every notifier says the same
  thing, and one module for each notifier. Notifier tests use a local HTTP server standing in for the real service.
- `config.py` reads the environment variables listed in the [README](../README.md#configuration), and has the
  registry of notifiers.
- `__main__.py` wires them together. Its tests run the whole thing, sending notifications to a stand-in service.

Each notifier is a class with a `send(event)` method, which raises an `OSError` if the event couldn't be sent. Adding
one (Slack, ntfy, a generic webhook) should be one module, a line in the registry, its tests and its documentation:
see [CONTRIBUTING.md](../CONTRIBUTING.md#adding-a-notifier).

## Deliberate limits

- **One source per instance.** Each instance watches one Alertmanager. To watch several, run several instances (e.g.
  several Helm releases), which also lets each have its own timeout and repeat interval.
- **State is kept in memory only, and there's one replica.** A restart resets the clock, which is safe because of the
  startup behaviour above. There's no database, so nothing else has to keep working for it to work.
- **The standard library only at runtime.** It needs an HTTP server, an HTTP client and a timer, and the standard
  library has all three. Fewer dependencies means less to update, a smaller image and less to audit. Add a dependency
  only when we'd otherwise be reinventing the wheel or doing something non-trivial.

## Releases and images

- The version is in `pyproject.toml`, and follows semantic versioning. `main` always matches the latest release: a pull
  request that changes what the receiver or the Helm chart does bumps the version, and CI checks this. Changes to
  documentation, tests and CI don't need a bump.
- The release workflow only publishes from `main`, and only after CI passes there. It decides what to do from what's
  already published, not from the last push, so a run that's cancelled or fails is picked up by the next one.
- When `main` has a version with no tag, it publishes the image and the Helm chart, then tags the release and creates a
  GitHub release. The image and the chart share the version. The version must be higher than every earlier release.
- The image is tagged `X.Y.Z`, `X.Y`, `X` and `latest`, which always points at the latest release (never `main`).
  There's no `0` tag, as `0.x` minor versions can break things.
- The base image is pinned by digest, and Renovate updates it. When the image's inputs (the Dockerfile and
  `pyproject.toml`'s `[build-system]`) have changed since the published image was built (its
  `org.opencontainers.image.revision` label), the release workflow rebuilds it under the current version's tags, so
  security fixes in the base image reach users without a new version. A new Python minor version is the exception: it
  needs a new version, so an image's tags never quietly move to a new Python. The chart isn't republished, as published chart versions never change.
- If something released has changed since the current version was tagged, the release workflow refuses to publish
  anything, as a rebuild would otherwise ship unreleased changes under an existing version.
- Because tags are rebuilt, pin the image by `tag@digest` in production. Old digests stay pullable.
- Only the latest release is rebuilt.

## Alternatives we didn't choose

- **Self-hosted [Healthchecks](https://healthchecks.io/)** needs its own database, which has to keep working while the
  thing it watches is down.
- **[prommsd](https://github.com/dgl/prommsd)** configures heartbeats through annotations on the alerting rule. We
  wanted a plain receiver that's wired in only by an explicit Alertmanager route.
- **[pingcap/dead-mans-switch](https://github.com/pingcap/dead-mans-switch)** is the right shape, but it's archived.
