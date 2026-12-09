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
def test_the_notification_says_which_source_and_for_how_long(kind: Kind, silent_for: float, duration: str) -> None:
    event = Event(kind, "coven", silent_for=silent_for)

    assert "coven" in event.title
    assert duration in event.details


def test_each_kind_of_notification_has_its_own_title() -> None:
    titles = {Event(kind, "coven", silent_for=300).title for kind in Kind}

    assert len(titles) == len(Kind)
