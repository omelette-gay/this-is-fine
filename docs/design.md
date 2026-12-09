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
  receiver. this-is-fine treats any valid Alertmanager webhook payload as a heartbeat: which alerts reach it is decided
  by the Alertmanager route, so it stays a plain receiver that's wired in only by an explicit route.
- It remembers when the last heartbeat arrived. If none has arrived within `TIMEOUT`, it sends a "missing"
  notification. When heartbeats come back, it sends a "resumed" one.
- Optionally, it repeats the "missing" notification every `REPEAT_INTERVAL` while heartbeats are still missing, so a
  single message is harder to miss.
- If a notification fails to send, it tries again on the next check rather than losing it.
- The clock starts when the process starts. If no heartbeat arrives within `TIMEOUT` of a restart, it alerts, which is
  what you want if it restarts while the thing it watches is down.
- `GET /healthz` is for liveness and readiness probes, and `GET /metrics` gives Prometheus the time of the last
  heartbeat, whether heartbeats are missing, and how many notifications failed, so the watcher can be watched too.
- `this-is-fine test-notify` sends a test notification, to check the configuration without waiting for an outage.

## Configuration

Everything is configured with environment variables, so it fits containers and Helm charts. Durations use the same
format as Alertmanager and Prometheus (e.g. `30s`, `5m`, `1h`).

| Variable | Default | Meaning |
|---|---|---|
| `SOURCE_NAME` | (required) | The name of the watched system, e.g. `coven`. Used in notifications and metric labels |
| `TIMEOUT` | `5m` | How long without a heartbeat before notifying |
| `REPEAT_INTERVAL` | (off) | How often to repeat the "missing" notification while heartbeats are still missing |
| `WEBHOOK_TOKEN` | (off) | If set, `/webhook` requires `Authorization: Bearer <token>`. If unset, it's open, and a warning is logged at startup |
| `NOTIFIER` | (required) | Which notifier to use: `discord` |
| `DISCORD_WEBHOOK_URL` | | The Discord webhook to post to, for the `discord` notifier |
| `PORT` | `8080` | The port to listen on |

Each notifier is a small module with a single method, and reads its own environment variables. Adding one (Slack,
ntfy, a generic webhook) should be one module, its tests and its documentation.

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
- When the version changes on `main`, CI tags the release, creates a GitHub release, and publishes the image and the
  Helm chart. The image and the chart share the version.
- The image is tagged `X.Y.Z`, `X.Y`, `X` and `latest`, which always points at the latest release (never `main`).
- The base image is pinned by digest, and Renovate updates it. When only the image's inputs change on `main` (the base
  image, or the Python version), CI rebuilds the image under the current version's tags, so security fixes in the base
  image reach users without a new version. The chart isn't republished, as published chart versions never change.
- Because tags are rebuilt, pin the image by `tag@digest` in production. Old digests stay pullable.
- Only the latest release is rebuilt.

## Alternatives we didn't choose

- **Self-hosted [Healthchecks](https://healthchecks.io/)** needs its own database, which has to keep working while the
  thing it watches is down.
- **[prommsd](https://github.com/dgl/prommsd)** configures heartbeats through annotations on the alerting rule. We
  wanted a plain receiver that's wired in only by an explicit Alertmanager route.
- **[pingcap/dead-mans-switch](https://github.com/pingcap/dead-mans-switch)** is the right shape, but it's archived.
