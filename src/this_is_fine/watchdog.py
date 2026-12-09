"""Tracks heartbeats, and decides when to send notifications."""

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from this_is_fine.notifiers import Event, Kind, Notifier

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Status:
    missing: bool
    seconds_since_last_heartbeat: float
    heartbeats_total: int
    notification_failures_total: int
    seconds_since_last_check: float


class Watchdog:
    def __init__(
        self,
        source: str,
        timeout: float,
        repeat_interval: float | None,
        notifier: Notifier,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._source = source
        self._timeout = timeout
        self._repeat_interval = repeat_interval
        self._notifier = notifier
        self._clock = clock
        # Heartbeats arrive on several threads. The lock is never held while sending a notification.
        self._lock = threading.Lock()
        self._last_heartbeat = clock()
        self._last_check = self._last_heartbeat
        self._heartbeats_total = 0
        self._notification_failures_total = 0
        # When the last missing notification was sent, while heartbeats are still missing
        self._alerted_at: float | None = None
        # When the last heartbeat before the missing notification arrived
        self._silent_since = self._last_heartbeat

    def heartbeat(self) -> None:
        with self._lock:
            self._last_heartbeat = self._clock()
            self._heartbeats_total += 1

    def status(self) -> Status:
        with self._lock:
            now = self._clock()
            seconds_since_last_heartbeat = now - self._last_heartbeat
            return Status(
                missing=self._is_missing(seconds_since_last_heartbeat),
                seconds_since_last_heartbeat=seconds_since_last_heartbeat,
                heartbeats_total=self._heartbeats_total,
                notification_failures_total=self._notification_failures_total,
                seconds_since_last_check=now - self._last_check,
            )

    def check(self) -> None:
        """Send a notification if one is due. Call this regularly, from one thread at a time."""
        now = self._clock()
        with self._lock:
            self._last_check = now
        last_heartbeat = self._last_heartbeat  # heartbeat() may change it while this runs
        if self._is_missing(now - last_heartbeat):
            if self._missing_notification_due(now):
                self._notify_missing(now, last_heartbeat)
        elif self._alerted_at is not None:
            self._notify_resumed(now)

    def _notify_missing(self, now: float, last_heartbeat: float) -> None:
        if self._send(Event(Kind.MISSING, self._source, silent_for=now - last_heartbeat)):
            self._alerted_at = now
            self._silent_since = last_heartbeat

    def _notify_resumed(self, now: float) -> None:
        if self._send(Event(Kind.RESUMED, self._source, silent_for=now - self._silent_since)):
            self._alerted_at = None

    def _is_missing(self, silent_for: float) -> bool:
        return silent_for >= self._timeout

    def _missing_notification_due(self, now: float) -> bool:
        if self._alerted_at is None:
            return True
        return self._repeat_interval is not None and now - self._alerted_at >= self._repeat_interval

    def _send(self, event: Event) -> bool:
        """Send the event, and return whether it was sent. If not, the next check tries again."""
        try:
            self._notifier.send(event)
        except Exception as error:
            # Network errors are expected now and then, so only show a traceback for anything else
            logger.error(
                "Couldn't send the %s notification, will try again: %s",
                event.kind.value,
                error,
                exc_info=not isinstance(error, OSError),
            )
            with self._lock:
                self._notification_failures_total += 1
            return False
        logger.info("Sent the %s notification", event.kind.value)
        return True
