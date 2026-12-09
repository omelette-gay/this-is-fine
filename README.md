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

It exposes Prometheus metrics, so the watcher can be watched too. Each instance watches one Alertmanager: to watch
several, run several instances, each with its own timeout.

It will be published as a container image and a Helm chart, configured with environment variables. Installation and
configuration instructions will be here with the first release.

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to set up, run the checks and send a pull
request, and [docs/design.md](docs/design.md) for why it works the way it does. Everyone taking part is expected to
follow the [Code of Conduct](CODE_OF_CONDUCT.md).

To report a security problem, see [SECURITY.md](SECURITY.md).

## Licence

[Apache License 2.0](LICENSE).
