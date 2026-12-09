import pytest
from conftest import FakeWebhookService

from this_is_fine.notifiers import Event, Kind
from this_is_fine.notifiers.discord import DiscordNotifier

EVENT = Event(Kind.MISSING, "coven", silent_for=300)


def test_posts_the_notification_to_the_webhook_as_an_embed(fake_discord: FakeWebhookService) -> None:
    DiscordNotifier(fake_discord.url).send(EVENT)

    [request] = fake_discord.requests
    assert request.path == "/api/webhooks/123/fake-token"
    [embed] = request.body["embeds"]
    assert (embed["title"], embed["description"]) == (EVENT.title, EVENT.details)


def test_posts_as_this_is_fine_rather_than_the_webhook_name(fake_discord: FakeWebhookService) -> None:
    DiscordNotifier(fake_discord.url).send(EVENT)

    [request] = fake_discord.requests
    assert request.body["username"] == "this-is-fine"


def test_each_kind_of_notification_has_its_own_colour(fake_discord: FakeWebhookService) -> None:
    notifier = DiscordNotifier(fake_discord.url)
    for kind in Kind:
        notifier.send(Event(kind, "coven", silent_for=300))

    colours = {request.body["embeds"][0]["color"] for request in fake_discord.requests}
    assert len(colours) == len(Kind)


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


def test_an_unusable_url_raises_without_revealing_it() -> None:
    # Configuration checks the URL, but the error must never contain its token whatever happens
    with pytest.raises(OSError) as error:
        DiscordNotifier("https://discord.example:notaport/api/webhooks/123/secret-token").send(EVENT)

    assert "secret-token" not in str(error.value)
