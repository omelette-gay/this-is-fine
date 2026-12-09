from conftest import FakeClock

from this_is_fine.notifiers import Event, Kind
from this_is_fine.watchdog import Watchdog


class RecordingNotifier:
    def __init__(self) -> None:
        self.sent: list[Event] = []
        self.failing = False

    def send(self, event: Event) -> None:
        if self.failing:
            raise OSError("can't reach the notification service")
        self.sent.append(event)


def make_watchdog(
    timeout: float = 300, repeat_interval: float | None = None
) -> tuple[Watchdog, FakeClock, RecordingNotifier]:
    clock = FakeClock()
    notifier = RecordingNotifier()
    watchdog = Watchdog(
        source="coven", timeout=timeout, repeat_interval=repeat_interval, notifier=notifier, clock=clock
    )
    return watchdog, clock, notifier


def test_heartbeats_within_the_timeout_send_nothing() -> None:
    watchdog, clock, notifier = make_watchdog(timeout=300)

    for _ in range(10):
        clock.advance(299)
        watchdog.heartbeat()
        watchdog.check()

    assert notifier.sent == []


def test_silence_for_the_timeout_sends_a_missing_notification() -> None:
    watchdog, clock, notifier = make_watchdog(timeout=300)
    watchdog.heartbeat()

    clock.advance(300)
    watchdog.check()

    assert [event.kind for event in notifier.sent] == [Kind.MISSING]


def test_a_missing_notification_is_sent_once_while_heartbeats_stay_missing() -> None:
    watchdog, clock, notifier = make_watchdog(timeout=300)

    for _ in range(10):
        clock.advance(300)
        watchdog.check()

    assert [event.kind for event in notifier.sent] == [Kind.MISSING]


def test_a_heartbeat_after_a_missing_notification_sends_a_resumed_notification() -> None:
    watchdog, clock, notifier = make_watchdog(timeout=300)
    clock.advance(300)
    watchdog.check()

    watchdog.heartbeat()
    watchdog.check()
    watchdog.check()

    assert [event.kind for event in notifier.sent] == [Kind.MISSING, Kind.RESUMED]


def test_no_heartbeat_since_starting_counts_as_missing() -> None:
    watchdog, clock, notifier = make_watchdog(timeout=300)

    clock.advance(299)
    watchdog.check()
    assert notifier.sent == []

    clock.advance(1)
    watchdog.check()
    assert [event.kind for event in notifier.sent] == [Kind.MISSING]


def test_a_failed_notification_is_retried_on_the_next_check() -> None:
    watchdog, clock, notifier = make_watchdog(timeout=300)
    clock.advance(300)
    notifier.failing = True
    watchdog.check()

    notifier.failing = False
    watchdog.check()

    assert [event.kind for event in notifier.sent] == [Kind.MISSING]


def test_no_resumed_notification_if_the_missing_one_never_got_through() -> None:
    watchdog, clock, notifier = make_watchdog(timeout=300)
    clock.advance(300)
    notifier.failing = True
    watchdog.check()

    notifier.failing = False
    watchdog.heartbeat()
    watchdog.check()

    assert notifier.sent == []


def test_the_missing_notification_repeats_every_repeat_interval() -> None:
    watchdog, clock, notifier = make_watchdog(timeout=300, repeat_interval=3600)
    clock.advance(300)
    watchdog.check()

    clock.advance(3599)
    watchdog.check()
    assert [event.kind for event in notifier.sent] == [Kind.MISSING]

    clock.advance(1)
    watchdog.check()
    clock.advance(3600)
    watchdog.check()
    assert [event.kind for event in notifier.sent] == [Kind.MISSING] * 3


def test_events_say_which_source_and_how_long_it_has_been_silent() -> None:
    watchdog, clock, notifier = make_watchdog(timeout=300, repeat_interval=3600)
    watchdog.heartbeat()

    clock.advance(310)
    watchdog.check()
    clock.advance(3600)
    watchdog.check()
    clock.advance(90)
    watchdog.heartbeat()
    watchdog.check()

    assert [(event.kind, event.source, event.silent_for) for event in notifier.sent] == [
        (Kind.MISSING, "coven", 310),
        (Kind.MISSING, "coven", 3910),
        (Kind.RESUMED, "coven", 4000),
    ]


def test_status_reports_heartbeats_and_failed_notifications() -> None:
    watchdog, clock, notifier = make_watchdog(timeout=300)
    watchdog.heartbeat()
    watchdog.heartbeat()
    clock.advance(299)

    status = watchdog.status()
    assert (status.missing, status.seconds_since_last_heartbeat) == (False, 299)
    assert (status.heartbeats_total, status.notification_failures_total) == (2, 0)

    clock.advance(1)
    notifier.failing = True
    watchdog.check()
    watchdog.check()

    status = watchdog.status()
    assert (status.missing, status.seconds_since_last_heartbeat) == (True, 300)
    assert (status.heartbeats_total, status.notification_failures_total) == (2, 2)


def test_status_reports_how_long_since_the_last_check() -> None:
    watchdog, clock, _ = make_watchdog()
    clock.advance(30)
    assert watchdog.status().seconds_since_last_check == 30

    watchdog.check()
    clock.advance(5)
    assert watchdog.status().seconds_since_last_check == 5


def test_a_failed_resumed_notification_is_retried() -> None:
    watchdog, clock, notifier = make_watchdog(timeout=300)
    clock.advance(300)
    watchdog.check()
    watchdog.heartbeat()
    notifier.failing = True
    watchdog.check()

    notifier.failing = False
    watchdog.check()

    assert [event.kind for event in notifier.sent] == [Kind.MISSING, Kind.RESUMED]


def test_if_heartbeats_stop_again_before_resumed_got_through_they_are_still_missing() -> None:
    # Nobody was told they resumed, so there's nothing new to say until they really do
    watchdog, clock, notifier = make_watchdog(timeout=300)
    clock.advance(300)
    watchdog.check()
    watchdog.heartbeat()
    notifier.failing = True
    watchdog.check()

    notifier.failing = False
    clock.advance(300)
    watchdog.check()
    watchdog.heartbeat()
    watchdog.check()

    assert [event.kind for event in notifier.sent] == [Kind.MISSING, Kind.RESUMED]
