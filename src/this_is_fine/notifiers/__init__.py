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

    # Notifiers send the title and details, so every notifier says the same thing

    @property
    def title(self) -> str:
        match self.kind:
            case Kind.MISSING:
                return f"🔥 No Watchdog heartbeat from {self.source}"
            case Kind.RESUMED:
                return f"✅ Watchdog heartbeats from {self.source} have resumed"
            case Kind.TEST:
                return f"👋 Test notification for {self.source}"

    @property
    def details(self) -> str:
        silent_for = format_duration(self.silent_for)
        match self.kind:
            case Kind.MISSING:
                return (
                    f"Nothing for {silent_for}. Prometheus, Alertmanager or the route between them may be down, so "
                    "other alerts may not be getting through."
                )
            case Kind.RESUMED:
                return f"They were missing for {silent_for}."
            case Kind.TEST:
                return f"this-is-fine is watching {self.source}, and can send notifications here."


class Notifier(Protocol):
    def send(self, event: Event) -> None:
        """Send the event, raising an exception if it couldn't be sent."""
