# this-is-fine

A webhook receiver for Alertmanager's `Watchdog` alert that sends a notification when the heartbeat stops.

Alertmanager can tell you about everything except itself. If Prometheus or Alertmanager goes down, or the route from
them to your notification channel breaks, the alerts just stop. this-is-fine is a small dead man's switch you run
yourself: Alertmanager sends it the always-firing `Watchdog` alert, and if that stops arriving, this-is-fine tells you
directly. Run it somewhere that doesn't share a failure with what it watches, such as another site or another node.

Versions follow [semantic versioning](https://semver.org/): the configuration, the chart's values, the endpoints and
the metrics only change incompatibly in a new major version.

## How it works

1. Alertmanager sends the `Watchdog` alert to `POST /webhook` on a short repeat interval.
2. this-is-fine remembers when the last heartbeat arrived.
3. If none arrives within the timeout, it sends a notification (to Discord, for now), and optionally repeats it while
   heartbeats are still missing.
4. When heartbeats come back, it says so.

It exposes Prometheus metrics, so the watcher can be watched too.

## Installing

### With Helm

```sh
helm install this-is-fine oci://ghcr.io/omelette-gay/charts/this-is-fine \
  --set thisIsFine.sourceName=production \
  --set thisIsFine.discord.webhookUrl.existingSecret.name=discord-webhook \
  --set thisIsFine.discord.webhookUrl.existingSecret.key=url \
  --set thisIsFine.webhookToken.existingSecret.name=this-is-fine-token \
  --set thisIsFine.webhookToken.existingSecret.key=token
```

The [chart's README](charts/this-is-fine/README.md) lists its values. Set a token, so nothing else that can reach
this-is-fine can send heartbeats and keep the alarm quiet: see [Setting up Alertmanager](#setting-up-alertmanager).
If your cluster enforces NetworkPolicies, also turn on the chart's, to let in only Alertmanager and Prometheus.

### With Docker

```sh
docker run -p 8080:8080 \
  -e SOURCE_NAME=production -e NOTIFIER=discord -e DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/... \
  -e WEBHOOK_TOKEN="$(openssl rand -hex 32)" \
  ghcr.io/omelette-gay/this-is-fine:latest
```

`latest` is fine for trying it out. To run it for real, pin it: see [Image tags](#image-tags).

### Image tags

Images are published to `ghcr.io/omelette-gay/this-is-fine` for `linux/amd64` and `linux/arm64`, signed with
[cosign](https://docs.sigstore.dev/), and with an SBOM and provenance attestation.

| Tag | Points at |
|---|---|
| `1.2.3` | That version |
| `1.2` | The latest `1.2.x` |
| `1` | The latest `1.x.x` (not published for `0.x` versions) |
| `latest` | The latest release |

When the base image is updated, the latest release's image is rebuilt under the same tags, so you get security fixes
without a new version. That means a tag can point at a different image over time: in production, pin by digest, e.g.
`1.2.3@sha256:...`, and let a tool such as Renovate update it.

The Helm chart is signed too, from 1.0.0. To check a signature, with cosign 3 or later (earlier versions don't find
the signatures):

```sh
cosign verify ghcr.io/omelette-gay/this-is-fine:1.2.3 \
  --certificate-identity https://github.com/omelette-gay/this-is-fine/.github/workflows/release.yml@refs/heads/main \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
cosign verify ghcr.io/omelette-gay/charts/this-is-fine:1.2.3 \
  --certificate-identity https://github.com/omelette-gay/this-is-fine/.github/workflows/release.yml@refs/heads/main \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

This checks they were published by the release workflow from `main`, not just by something in this repository.

## Configuration

this-is-fine is configured with environment variables. With the Helm chart, set them through its
[values](charts/this-is-fine/README.md#values) instead. Durations are whole days, hours, minutes and seconds, in that
order, as in Alertmanager and Prometheus: such as `30s`, `5m`, `1h30m` or `1d`.

| Variable | Default | Meaning |
|---|---|---|
| `SOURCE_NAME` | (required) | The name of the system being watched, such as `production`. It's used in notifications and metric labels |
| `NOTIFIER` | (required) | Where to send notifications: `discord` |
| `TIMEOUT` | `5m` | How long without a heartbeat before sending a notification |
| `REPEAT_INTERVAL` | (off) | How often to repeat the notification while heartbeats are still missing, such as `6h` |
| `ALERT_NAME` | `Watchdog` | The alert that counts as a heartbeat, when it's firing. kube-prometheus-stack's is `Watchdog` |
| `WEBHOOK_TOKEN` | (off) | If set, `/webhook` only accepts requests with the header `Authorization: Bearer <token>`. Use a long random token, e.g. from `openssl rand -hex 32`. Without one, anything that can reach `/webhook` can send heartbeats and keep the alarm quiet, and a warning is logged at startup |
| `PORT` | `8080` | The port to listen on, on all IPv4 and IPv6 addresses |

Each notifier has its own settings:

| Notifier | Variable | Meaning |
|---|---|---|
| `discord` | `DISCORD_WEBHOOK_URL` | The URL of a [Discord webhook](https://support.discord.com/hc/en-us/articles/228383668) |
| `discord` | `DISCORD_USERNAME` | The name to post as, instead of the webhook's own name. Defaults to `this-is-fine` |

To check the configuration, run `this-is-fine test-notify`, which sends a test notification and exits.

### Watching more than one Alertmanager

Each instance watches one source. To watch several Alertmanagers, run one instance for each, which also lets each have
its own timeout and repeat interval. With the Helm chart, that means one release for each, e.g.
`helm install this-is-fine-production ...` and `helm install this-is-fine-staging ...`.

## Setting up Alertmanager

Send only the `Watchdog` alert to this-is-fine, on a short repeat interval, from a route of its own placed first so
the alert doesn't also go to your usual receivers. The timeout should allow for a few missed heartbeats: with
Alertmanager sending one every minute, the default timeout of 5 minutes is a good fit.

Alertmanager only repeats a notification at a `group_interval`, and only once `repeat_interval` has passed, so set
`repeat_interval` shorter than `group_interval`. If they're equal, each repeat falls just short and waits for the next
interval, so heartbeats come every 2 minutes instead.

```yaml
route:
  routes:
    - matchers:
        - alertname = "Watchdog"
      receiver: this-is-fine
      group_wait: 0s
      # A heartbeat every minute: see above
      group_interval: 1m
      repeat_interval: 30s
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
| `POST /webhook` | Receives Alertmanager's webhook. A firing alert named `ALERT_NAME` is a heartbeat. Anything else is accepted, so Alertmanager doesn't retry it, but isn't a heartbeat: a `resolved` alert means Prometheus has stopped sending it, and other alerts mean the route is wrong, which is logged |
| `GET /healthz` | For liveness and readiness probes. Fails if this-is-fine has stopped checking for missing heartbeats, so it's restarted |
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
