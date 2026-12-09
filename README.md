# this-is-fine

A webhook receiver for Alertmanager's `Watchdog` alert that sends a notification when the heartbeat stops.

Alertmanager can tell you about everything except itself. If Prometheus or Alertmanager goes down, or the route from
them to your notification channel breaks, the alerts just stop. this-is-fine is a small dead man's switch you run
yourself: Alertmanager sends it the always-firing `Watchdog` alert, and if that stops arriving, this-is-fine tells you
directly. Run it somewhere that doesn't share a failure with what it watches, such as another site or another node.

> **Status:** in development, with no release yet. The plan is in [docs/design.md](docs/design.md).

## How it works

1. Alertmanager sends the `Watchdog` alert to `POST /webhook` on a short repeat interval.
2. this-is-fine remembers when the last heartbeat arrived.
3. If none arrives within the timeout, it sends a notification (to Discord, for now), and optionally repeats it while
   heartbeats are still missing.
4. When heartbeats come back, it says so.

It exposes Prometheus metrics, so the watcher can be watched too.

It will be published as a container image and a Helm chart. Installation instructions will be here with the first
release.

## Configuration

this-is-fine is configured with environment variables. Durations use the same format as Alertmanager and Prometheus,
such as `30s`, `5m` or `1h30m`.

| Variable | Default | Meaning |
|---|---|---|
| `SOURCE_NAME` | (required) | The name of the system being watched, such as `production`. It's used in notifications and metric labels |
| `NOTIFIER` | (required) | Where to send notifications: `discord` |
| `TIMEOUT` | `5m` | How long without a heartbeat before sending a notification |
| `REPEAT_INTERVAL` | (off) | How often to repeat the notification while heartbeats are still missing, such as `6h` |
| `WEBHOOK_TOKEN` | (off) | If set, `/webhook` only accepts requests with the header `Authorization: Bearer <token>`. Without it, anyone who can reach `/webhook` can send heartbeats, and a warning is logged at startup |
| `PORT` | `8080` | The port to listen on |

Each notifier has its own settings:

| Notifier | Variable | Meaning |
|---|---|---|
| `discord` | `DISCORD_WEBHOOK_URL` | The URL of a [Discord webhook](https://support.discord.com/hc/en-us/articles/228383668) |
| `discord` | `DISCORD_USERNAME` | The name to post as, instead of the webhook's own name. Defaults to `this-is-fine` |

To check the configuration, run `this-is-fine test-notify`, which sends a test notification and exits.

### Watching more than one Alertmanager

Each instance watches one source. To watch several Alertmanagers, run one instance for each, which also lets each have
its own timeout and repeat interval. With the Helm chart, that means one release for each.

## Setting up Alertmanager

Send only the `Watchdog` alert to this-is-fine, on a short repeat interval, from a route of its own placed first so
the alert doesn't also go to your usual receivers. The timeout should allow for a few missed heartbeats: with
Alertmanager repeating every minute, the default timeout of 5 minutes is a good fit.

```yaml
route:
  routes:
    - matchers:
        - alertname = "Watchdog"
      receiver: this-is-fine
      group_wait: 0s
      group_interval: 1m
      repeat_interval: 1m
    # ...your other routes
receivers:
  - name: this-is-fine
    webhook_configs:
      - url: http://this-is-fine:8080/webhook
        # Only needed with WEBHOOK_TOKEN set
        http_config:
          authorization:
            credentials_file: /etc/alertmanager/secrets/this-is-fine/token
```

Run this-is-fine somewhere that doesn't fail along with what it watches. If it runs on the same machine as
Alertmanager, both go down together and nothing tells you.

## Endpoints and metrics

| Endpoint | Purpose |
|---|---|
| `POST /webhook` | Receives Alertmanager's webhook. A `firing` alert is a heartbeat. A `resolved` one is accepted but isn't, as Alertmanager sends it when the alert stops |
| `GET /healthz` | For liveness and readiness probes |
| `GET /metrics` | Prometheus metrics |

Every metric is labelled with `source`:

| Metric | Type | Meaning |
|---|---|---|
| `this_is_fine_heartbeat_missing` | gauge | 1 if no heartbeat has arrived within the timeout, otherwise 0 |
| `this_is_fine_seconds_since_last_heartbeat` | gauge | Seconds since the last heartbeat, or since starting if none has arrived |
| `this_is_fine_heartbeats_total` | counter | Heartbeats received |
| `this_is_fine_notification_failures_total` | counter | Notifications that failed to send. Failed notifications are retried |

To watch the watcher, scrape it from the Prometheus it watches, and alert through Alertmanager if it's down
(`up == 0`) or failing to send notifications.

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to set up, run the checks and send a pull
request, and [docs/design.md](docs/design.md) for why it works the way it does. Everyone taking part is expected to
follow the [Code of Conduct](CODE_OF_CONDUCT.md).

To report a security problem, see [SECURITY.md](SECURITY.md).

## Licence

[Apache License 2.0](LICENSE).
