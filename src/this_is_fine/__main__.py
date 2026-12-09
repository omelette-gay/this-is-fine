"""Command-line entry point."""

import argparse
import logging
import os
import signal
import sys
import threading
from collections.abc import Mapping, Sequence

from this_is_fine import __version__
from this_is_fine.config import Config, ConfigError
from this_is_fine.durations import format_duration
from this_is_fine.notifiers import Event, Kind
from this_is_fine.server import Server
from this_is_fine.watchdog import Watchdog

logger = logging.getLogger("this_is_fine")

# Check often enough to notice missing heartbeats within a tenth of the timeout, but no more often than this, which is
# also how often a failed notification is retried
MAX_CHECK_INTERVAL_SECONDS = 10


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="this-is-fine",
        description="Receive Alertmanager's Watchdog alert, and send a notification when it stops arriving. "
        "Configured with environment variables: see the README.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", title="commands")
    commands.add_parser("serve", help="receive heartbeats and send notifications (the default)")
    commands.add_parser("test-notify", help="send a test notification, to check the configuration")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        config = Config.from_env(os.environ if env is None else env)
    except ConfigError as error:
        parser.exit(2, f"this-is-fine: {error}\n")

    if args.command == "test-notify":
        test_notify(config)
    else:
        stop = threading.Event()
        for signal_number in (signal.SIGTERM, signal.SIGINT):
            signal.signal(signal_number, lambda *_: stop.set())
        serve(config, stop)


def test_notify(config: Config) -> None:
    try:
        config.notifier.send(Event(Kind.TEST, config.source_name, silent_for=0))
    except OSError as error:
        print(f"this-is-fine: couldn't send the test notification: {error}", file=sys.stderr)
        sys.exit(1)
    print("Sent a test notification.")


def serve(config: Config, stop: threading.Event) -> None:
    """Receive heartbeats and send notifications until stop is set."""
    watchdog = Watchdog(config.source_name, config.timeout, config.repeat_interval, config.notifier)
    check_interval = min(MAX_CHECK_INTERVAL_SECONDS, config.timeout / 10)
    server = Server(
        ("", config.port),
        watchdog,
        config.source_name,
        config.webhook_token,
        config.alert_name,
        # Allow for a few missed checks, and for a check spending a while sending a notification
        unhealthy_after=3 * check_interval + 60,
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()

    logger.info(
        "Watching for heartbeats from %s on port %d, with a timeout of %s",
        config.source_name,
        config.port,
        format_duration(config.timeout),
    )
    if config.webhook_token is None:
        logger.warning("WEBHOOK_TOKEN isn't set, so anyone who can reach /webhook can send heartbeats")

    try:
        while not stop.wait(check_interval):
            watchdog.check()
    finally:
        server.shutdown()
        server.server_close()
        logger.info("Stopped")


if __name__ == "__main__":
    main()
