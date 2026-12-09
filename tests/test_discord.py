import pytest
from conftest import FakeWebhookService

from this_is_fine.notifiers import Event, Kind
from this_is_fine.notifiers.discord import DiscordNotifier

EVENT = Event(Kind.MISSING, "coven", silent_for=300)


def test_posts_the_message_to_the_webhook(fake_discord: FakeWebhookService) -> None:
    DiscordNotifier(fake_discord.url).send(EVENT)

    [request] = fake_discord.requests
    assert request.path == "/api/webhooks/123/fake-token"
    assert request.body["content"] == EVENT.message


def test_does_not_ping_anyone(fake_discord: FakeWebhookService) -> None:
    DiscordNotifier(fake_discord.url).send(EVENT)

    [request] = fake_discord.requests
    assert request.body["allowed_mentions"] == {"parse": []}


def test_identifies_itself(fake_discord: FakeWebhookService) -> None:
    # Discord rejects requests with Python's default User-Agent
    DiscordNotifier(fake_discord.url).send(EVENT)

    [request] = fake_discord.requests
    assert request.headers["User-Agent"].startswith("this-is-fine/")


def test_an_error_from_discord_raises_so_the_notification_is_retried(fake_discord: FakeWebhookService) -> None:
    fake_discord.status = 429

    with pytest.raises(OSError):
        DiscordNotifier(fake_discord.url).send(EVENT)
