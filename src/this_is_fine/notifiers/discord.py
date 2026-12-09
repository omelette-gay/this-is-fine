"""Sends notifications to a Discord channel through a webhook."""

import http.client
import json
import urllib.request

from this_is_fine import __version__
from this_is_fine.notifiers import Event, Kind

TIMEOUT_SECONDS = 10

# The colours Alertmanager's Discord integration uses, so these look like the other alerts in the channel
COLOURS = {Kind.MISSING: 0x992D22, Kind.RESUMED: 0x2ECC71, Kind.TEST: 0x95A5A6}


class DiscordNotifier:
    def __init__(self, webhook_url: str, username: str | None = None) -> None:
        self._webhook_url = webhook_url
        self._username = username or "this-is-fine"

    def send(self, event: Event) -> None:
        """Post the event as an embed. Raises OSError if Discord can't be reached or returns an error."""
        body = {
            # Rather than the webhook's own name, which may belong to something else, such as Grafana
            "username": self._username,
            "embeds": [
                {
                    "title": event.title,
                    "description": event.details,
                    "color": COLOURS[event.kind],
                }
            ],
            # Don't let a source name ping anyone
            "allowed_mentions": {"parse": []},
        }
        try:
            request = urllib.request.Request(  # noqa: S310 - the URL is the user's own configuration
                self._webhook_url,
                data=json.dumps(body).encode(),
                headers={
                    "Content-Type": "application/json",
                    # Discord rejects requests with Python's default User-Agent
                    "User-Agent": f"this-is-fine/{__version__} (+https://github.com/omelette-gay/this-is-fine)",
                },
                method="POST",
            )
            # urlopen raises HTTPError, an OSError, for error responses. We don't need the response, but close it to
            # free the connection.
            urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS).close()  # noqa: S310
        except (ValueError, http.client.HTTPException) as error:
            # A bad URL or response. Raise an OSError, so it's retried, without urllib's message, which can include the
            # URL, and with it the webhook's token.
            raise OSError(f"couldn't send to the Discord webhook: {type(error).__name__}") from None
