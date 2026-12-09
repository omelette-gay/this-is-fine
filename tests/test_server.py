import http.client
import json
import socket
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from conftest import FakeClock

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

    def start(
        webhook_token: str | None = None, clock: FakeClock | None = None, host: str = "127.0.0.1", **options: Any
    ) -> tuple[Client, Watchdog]:
        watchdog = Watchdog(
            source="coven", timeout=300, repeat_interval=None, notifier=DiscardingNotifier(), clock=clock or FakeClock()
        )
        server = Server((host, 0), watchdog, source="coven", webhook_token=webhook_token, **options)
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


def alert(name: str, status: str = "firing") -> dict[str, Any]:
    return {"status": status, "labels": {"alertname": name}}


@pytest.mark.parametrize(
    "alerts",
    [
        pytest.param([], id="no alerts"),
        pytest.param([alert("SomethingElse")], id="another alert"),
        pytest.param([alert("Watchdog", "resolved"), alert("SomethingElse")], id="Watchdog resolved, another firing"),
    ],
)
def test_only_a_firing_watchdog_alert_is_a_heartbeat(serve: Serve, alerts: list[dict[str, Any]]) -> None:
    # Accepted, so Alertmanager doesn't retry, but a route sending the wrong alerts mustn't keep the switch quiet
    client, watchdog = serve()

    assert client.post_webhook({"version": "4", "status": "firing", "alerts": alerts}) == 200
    assert watchdog.status().heartbeats_total == 0


def test_a_firing_watchdog_among_other_alerts_is_a_heartbeat(serve: Serve) -> None:
    client, watchdog = serve()

    payload = {"version": "4", "status": "firing", "alerts": [alert("SomethingElse"), alert("Watchdog")]}
    assert client.post_webhook(payload) == 200
    assert watchdog.status().heartbeats_total == 1


def test_the_alert_name_can_be_changed(serve: Serve) -> None:
    client, watchdog = serve(alert_name="DeadMansSwitch")

    client.post_webhook(FIRING)
    client.post_webhook({"version": "4", "status": "firing", "alerts": [alert("DeadMansSwitch")]})

    assert watchdog.status().heartbeats_total == 1


@pytest.mark.parametrize(
    ("body", "expected_status"),
    [
        (b"not json", 400),
        (b'["not", "an", "alertmanager", "payload"]', 400),
        (b'{"status": "firing"}', 400),
        (b"[" * 64 * 1024, 400),  # nested as deeply as the size limit allows
    ],
)
def test_invalid_payloads_are_rejected(serve: Serve, body: bytes, expected_status: int) -> None:
    client, watchdog = serve()

    status, _ = client.request("POST", "/webhook", body, {"Content-Type": "application/json"})

    assert status == expected_status
    assert watchdog.status().heartbeats_total == 0


@pytest.mark.parametrize(
    ("content_length", "expected_status"), [(str(64 * 1024 + 1), 413), ("lots", 400), ("\u00b2", 400)]
)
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


def test_the_health_check_fails_if_checks_have_stopped(serve: Serve) -> None:
    # If the check loop is stuck, nothing would be noticed, so let Kubernetes restart it
    clock = FakeClock()
    client, watchdog = serve(clock=clock, unhealthy_after=90)

    clock.advance(90)
    assert client.request("GET", "/healthz")[0] == 200

    clock.advance(1)
    assert client.request("GET", "/healthz")[0] == 503

    watchdog.check()
    assert client.request("GET", "/healthz")[0] == 200


def ipv6_available() -> bool:
    try:
        with socket.socket(socket.AF_INET6) as sock:
            sock.bind(("::1", 0))
    except OSError:
        return False
    return True


@pytest.mark.skipif(not ipv6_available(), reason="IPv6 isn't available here")
def test_listening_on_all_addresses_includes_ipv4_and_ipv6(serve: Serve) -> None:
    client, _ = serve(host="")
    port = client.base_url.rsplit(":", 1)[1]

    for host in ("127.0.0.1", "[::1]"):
        with urllib.request.urlopen(f"http://{host}:{port}/healthz") as response:
            assert response.status == 200


def test_the_server_header_does_not_give_away_versions(serve: Serve) -> None:
    client, _ = serve()

    with urllib.request.urlopen(client.base_url + "/healthz") as response:
        assert response.headers["Server"] == "this-is-fine"


def connect(client: Client) -> socket.socket:
    host, port = client.base_url.removeprefix("http://").split(":")
    connection = socket.create_connection((host, int(port)), timeout=5)
    return connection


def is_closed_by_server(connection: socket.socket) -> bool:
    try:
        return connection.recv(1) == b""
    except ConnectionResetError:
        return True


def test_an_idle_connection_is_closed_after_the_request_timeout(serve: Serve) -> None:
    client, _ = serve(request_timeout=0.2)
    connection = connect(client)
    connection.sendall(b"POST /webhook HTTP/1.1\r\n")  # and then nothing more

    started = time.monotonic()
    assert is_closed_by_server(connection)
    assert time.monotonic() - started < 2
    connection.close()


def test_connections_over_the_limit_are_refused(serve: Serve) -> None:
    client, _ = serve(max_connections=2)
    idle = [connect(client), connect(client)]

    over_the_limit = connect(client)
    assert is_closed_by_server(over_the_limit)
    over_the_limit.close()

    idle.pop().close()
    for _ in range(50):  # the server notices the closed connection after a moment
        try:
            if client.request("GET", "/healthz")[0] == 200:
                break
        except ConnectionError, urllib.error.URLError:
            time.sleep(0.05)
    else:
        pytest.fail("the server didn't accept a connection once one was closed")
    for connection in idle:
        connection.close()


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
