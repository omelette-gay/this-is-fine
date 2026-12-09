import http.client
import json
import threading
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from this_is_fine.notifiers import Event
from this_is_fine.server import Server
from this_is_fine.watchdog import Watchdog

FIRING = {"version": "4", "status": "firing", "alerts": [{"status": "firing", "labels": {"alertname": "Watchdog"}}]}
RESOLVED = FIRING | {"status": "resolved", "alerts": [{"status": "resolved", "labels": {"alertname": "Watchdog"}}]}


class DiscardingNotifier:
    def send(self, event: Event) -> None:
        pass


class Client:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url

    def request(
        self, method: str, path: str, body: bytes | None = None, headers: dict[str, str] | None = None
    ) -> tuple[int, str]:
        request = urllib.request.Request(self.base_url + path, data=body, headers=headers or {}, method=method)
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, response.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()

    def post_webhook(self, payload: Any, token: str | None = None) -> int:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        status, _ = self.request("POST", "/webhook", json.dumps(payload).encode(), headers)
        return status


Serve = Callable[..., tuple[Client, Watchdog]]


@pytest.fixture
def serve() -> Iterator[Serve]:
    servers = []

    def start(webhook_token: str | None = None) -> tuple[Client, Watchdog]:
        watchdog = Watchdog(source="coven", timeout=300, repeat_interval=None, notifier=DiscardingNotifier())
        server = Server(("127.0.0.1", 0), watchdog, source="coven", webhook_token=webhook_token)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        servers.append(server)
        return Client(f"http://127.0.0.1:{server.server_port}"), watchdog

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def test_a_firing_alert_is_a_heartbeat(serve: Serve) -> None:
    client, watchdog = serve()

    assert client.post_webhook(FIRING) == 200
    assert watchdog.status().heartbeats_total == 1


def test_a_resolved_alert_is_accepted_but_is_not_a_heartbeat(serve: Serve) -> None:
    # Alertmanager sends this when Prometheus stops sending the Watchdog alert, so it mustn't count
    client, watchdog = serve()

    assert client.post_webhook(RESOLVED) == 200
    assert watchdog.status().heartbeats_total == 0


@pytest.mark.parametrize(
    ("body", "expected_status"),
    [
        (b"not json", 400),
        (b'["not", "an", "alertmanager", "payload"]', 400),
        (b'{"status": "firing"}', 400),
    ],
)
def test_invalid_payloads_are_rejected(serve: Serve, body: bytes, expected_status: int) -> None:
    client, watchdog = serve()

    status, _ = client.request("POST", "/webhook", body, {"Content-Type": "application/json"})

    assert status == expected_status
    assert watchdog.status().heartbeats_total == 0


@pytest.mark.parametrize(("content_length", "expected_status"), [(str(10 * 1024 * 1024), 413), ("lots", 400)])
def test_a_bad_content_length_is_refused_without_reading_the_body(
    serve: Serve, content_length: str, expected_status: int
) -> None:
    client, watchdog = serve()
    connection = http.client.HTTPConnection(client.base_url.removeprefix("http://"))
    connection.putrequest("POST", "/webhook")
    connection.putheader("Content-Length", content_length)
    connection.endheaders()

    assert connection.getresponse().status == expected_status
    assert watchdog.status().heartbeats_total == 0
    connection.close()


def test_with_a_token_set_only_requests_with_the_token_are_heartbeats(serve: Serve) -> None:
    client, watchdog = serve(webhook_token="right-token")

    assert client.post_webhook(FIRING) == 401
    assert client.post_webhook(FIRING, token="wrong-token") == 401
    assert watchdog.status().heartbeats_total == 0

    assert client.post_webhook(FIRING, token="right-token") == 200
    assert watchdog.status().heartbeats_total == 1


def test_health_check(serve: Serve) -> None:
    client, _ = serve()

    assert client.request("GET", "/healthz")[0] == 200


def test_metrics_are_in_prometheus_format_and_labelled_with_the_source(serve: Serve) -> None:
    client, _ = serve()
    client.post_webhook(FIRING)

    status, body = client.request("GET", "/metrics")

    assert status == 200
    samples = dict(line.rsplit(" ", 1) for line in body.splitlines() if not line.startswith("#"))
    assert samples['this_is_fine_heartbeat_missing{source="coven"}'] == "0"
    assert samples['this_is_fine_heartbeats_total{source="coven"}'] == "1"
    assert samples['this_is_fine_notification_failures_total{source="coven"}'] == "0"
    assert float(samples['this_is_fine_seconds_since_last_heartbeat{source="coven"}']) < 60


@pytest.mark.parametrize(("method", "path", "expected_status"), [("GET", "/", 404), ("GET", "/webhook", 405)])
def test_other_requests_are_rejected(serve: Serve, method: str, path: str, expected_status: int) -> None:
    client, _ = serve()

    assert client.request(method, path)[0] == expected_status
