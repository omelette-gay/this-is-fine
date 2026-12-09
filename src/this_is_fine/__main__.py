"""Command-line entry point."""

import argparse
from collections.abc import Sequence

from this_is_fine import __version__


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="this-is-fine",
        description="Receive Alertmanager's Watchdog alert, and send a notification when it stops arriving.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.parse_args(argv)


if __name__ == "__main__":
    main()
