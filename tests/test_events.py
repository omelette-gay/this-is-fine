import pytest

from this_is_fine.notifiers import Event, Kind


@pytest.mark.parametrize(
    ("kind", "silent_for", "duration"),
    [
        (Kind.MISSING, 310, "5m10s"),
        (Kind.MISSING, 3600, "1h"),
        (Kind.RESUMED, 4000.4, "1h6m40s"),
        (Kind.RESUMED, 45, "45s"),
    ],
)
def test_the_message_says_which_source_and_for_how_long(kind: Kind, silent_for: float, duration: str) -> None:
    message = Event(kind, "coven", silent_for=silent_for).message

    assert "coven" in message
    assert duration in message


def test_missing_and_resumed_messages_differ() -> None:
    missing = Event(Kind.MISSING, "coven", silent_for=300).message
    resumed = Event(Kind.RESUMED, "coven", silent_for=300).message

    assert missing != resumed
