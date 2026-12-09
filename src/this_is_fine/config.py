"""Configuration, read from environment variables."""

import urllib.parse
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from this_is_fine.durations import parse_duration
from this_is_fine.notifiers import Notifier
from this_is_fine.notifiers.discord import DiscordNotifier


class ConfigError(Exception):
    pass


def _require(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise ConfigError(f"{name} must be set")
    return value


def _duration(name: str, text: str) -> float:
    try:
        seconds = parse_duration(text)
    except ValueError:
        raise ConfigError(f"{name} must be a duration such as 30s, 5m or 1h30m, not {text!r}") from None
    if seconds <= 0:
        raise ConfigError(f"{name} must be longer than 0s")
    return seconds


def _url(env: Mapping[str, str], name: str) -> str:
    """A required http:// or https:// URL. Errors don't include it, as URLs such as webhooks contain secrets."""
    url = _require(env, name)
    try:
        parts = urllib.parse.urlsplit(url)
        valid = parts.scheme in ("http", "https") and bool(parts.hostname) and (parts.port is None or parts.port > 0)
    except ValueError:
        valid = False
    if not valid:
        raise ConfigError(f"{name} must be an http:// or https:// URL")
    return url


# Each notifier, by its NOTIFIER name, and how to make it from its own environment variables
NOTIFIERS: dict[str, Callable[[Mapping[str, str]], Notifier]] = {
    "discord": lambda env: DiscordNotifier(
        _url(env, "DISCORD_WEBHOOK_URL"), env.get("DISCORD_USERNAME", "").strip() or None
    ),
}


@dataclass(frozen=True)
class Config:
    source_name: str
    timeout: float
    repeat_interval: float | None
    webhook_token: str | None
    port: int
    alert_name: str
    notifier: Notifier

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Config:
        """Read the configuration, raising ConfigError with a message for the user if it's invalid."""
        port = env.get("PORT", "").strip() or "8080"
        if not (port.isascii() and port.isdigit() and 1 <= int(port) <= 65535):
            raise ConfigError(f"PORT must be a port number from 1 to 65535, not {port!r}")

        notifier_name = _require(env, "NOTIFIER")
        if notifier_name not in NOTIFIERS:
            raise ConfigError(f"NOTIFIER must be one of {', '.join(sorted(NOTIFIERS))}, not {notifier_name!r}")

        repeat_interval = env.get("REPEAT_INTERVAL", "").strip()
        return cls(
            source_name=_require(env, "SOURCE_NAME"),
            timeout=_duration("TIMEOUT", env.get("TIMEOUT", "").strip() or "5m"),
            repeat_interval=_duration("REPEAT_INTERVAL", repeat_interval) if repeat_interval else None,
            webhook_token=env.get("WEBHOOK_TOKEN", "").strip() or None,
            port=int(port),
            alert_name=env.get("ALERT_NAME", "").strip() or "Watchdog",
            notifier=NOTIFIERS[notifier_name](env),
        )
