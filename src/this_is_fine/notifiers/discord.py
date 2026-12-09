"""Sends notifications to a Discord channel through a webhook."""

import json
import urllib.request

from this_is_fine import __version__
from this_is_fine.notifiers import Event

TIMEOUT_SECONDS = 10


class DiscordNotifier:
    def __init__(self, webhook_url: str) -> None:
        self._webhook_url = webhook_url

    def send(self, event: Event) -> None:
        """Post the event's message. Raises OSError if Discord can't be reached or returns an error."""
        body = {
            "content": event.message,
            # Don't let a source name ping anyone
            "allowed_mentions": {"parse": []},
        }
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
        # urlopen raises HTTPError, an OSError, for error responses. We don't need the response, but close it to free
        # the connection.
        urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS).close()  # noqa: S310
