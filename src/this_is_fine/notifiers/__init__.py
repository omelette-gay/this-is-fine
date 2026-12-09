"""Notifiers, and the events they're sent."""

import enum
from dataclasses import dataclass
from typing import Protocol

from this_is_fine.durations import format_duration


class Kind(enum.Enum):
    MISSING = "missing"
    RESUMED = "resumed"
    TEST = "test"


@dataclass(frozen=True)
class Event:
    kind: Kind
    source: str
    # How long the source has been silent, or for a resumed event, how long it was silent, in seconds
    silent_for: float

    @property
    def message(self) -> str:
        """The notification's text. Notifiers send this, so every notifier says the same thing."""
        silent_for = format_duration(self.silent_for)
        match self.kind:
            case Kind.MISSING:
                return f"🔥 No Watchdog heartbeat from {self.source} for {silent_for}. Its alerting may be down."
            case Kind.RESUMED:
                return f"✅ Watchdog heartbeats from {self.source} have resumed, after {silent_for} without one."
            case Kind.TEST:
                return f"👋 This is a test notification from this-is-fine, which is watching {self.source}."


class Notifier(Protocol):
    def send(self, event: Event) -> None:
        """Send the event, raising an exception if it couldn't be sent."""
