"""The HTTP server: Alertmanager's webhook, a health check and Prometheus metrics."""

import hmac
import json
import logging
import socket
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from this_is_fine.watchdog import Watchdog

logger = logging.getLogger(__name__)

# Alertmanager sends a few kilobytes for one alert. A limit keeps a client from using up memory.
MAX_BODY_BYTES = 64 * 1024


class Server(ThreadingHTTPServer):
    """Each connection gets a thread, so connections are limited, and each must finish within request_timeout."""

    daemon_threads = True

    def __init__(
        self,
        address: tuple[str, int],
        watchdog: Watchdog,
        source: str,
        webhook_token: str | None,
        alert_name: str = "Watchdog",
        max_connections: int = 32,
        request_timeout: float = 10,
        unhealthy_after: float = 90,
    ) -> None:
        host, port = address
        if host == "":
            # All addresses: IPv6 and IPv4 together where IPv6 is available, so it works on IPv6-only clusters too
            try:
                self.address_family = socket.AF_INET6
                super().__init__(("::", port), Handler)
            except OSError:
                self.address_family = socket.AF_INET
                super().__init__(address, Handler)
        else:
            super().__init__(address, Handler)
        self.watchdog = watchdog
        self.source = source
        self.webhook_token = webhook_token
        self.alert_name = alert_name
        self.request_timeout = request_timeout
        self.unhealthy_after = unhealthy_after
        self._connections = threading.BoundedSemaphore(max_connections)

    def server_bind(self) -> None:
        if self.address_family == socket.AF_INET6:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()

    def process_request(self, request: socket.socket, client_address: Any) -> None:  # type: ignore[override]
        if not self._connections.acquire(blocking=False):
            logger.debug("Refused a connection from %s, as too many are open", client_address[0])
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._connections.release()
            raise

    def process_request_thread(self, request: socket.socket, client_address: Any) -> None:  # type: ignore[override]
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._connections.release()

    def handle_error(self, request: Any, client_address: Any) -> None:
        # Clients disconnecting or timing out are routine: don't fill the logs with tracebacks for them
        if isinstance(sys.exception(), (ConnectionError, TimeoutError)):
            logger.debug("Connection from %s ended early: %s", client_address[0], sys.exception())
        else:
            logger.exception("Error handling a request from %s", client_address[0])


class Handler(BaseHTTPRequestHandler):
    server: Server

    def setup(self) -> None:
        super().setup()
        # So a slow or idle client can't hold the connection, and its thread, open
        self.connection.settimeout(self.server.request_timeout)

    def version_string(self) -> str:
        # Not the default, which gives away the Python version
        return "this-is-fine"

    def do_GET(self) -> None:
        match self.path:
            case "/healthz":
                # Unhealthy if the watchdog has stopped checking, so Kubernetes restarts it rather than it silently
                # never notifying
                if self.server.watchdog.status().seconds_since_last_check > self.server.unhealthy_after:
                    self._respond(HTTPStatus.SERVICE_UNAVAILABLE, "the watchdog has stopped checking\n")
                else:
                    self._respond(HTTPStatus.OK, "ok\n")
            case "/metrics":
                self._respond(HTTPStatus.OK, self._metrics(), "text/plain; version=0.0.4; charset=utf-8")
            case "/webhook":
                self._respond(HTTPStatus.METHOD_NOT_ALLOWED, "use POST\n")
            case _:
                self._respond(HTTPStatus.NOT_FOUND, "not found\n")

    def do_POST(self) -> None:
        if self.path != "/webhook":
            self._respond(HTTPStatus.NOT_FOUND, "not found\n")
            return
        if not self._authorised():
            self._respond(HTTPStatus.UNAUTHORIZED, "unauthorised\n", headers={"WWW-Authenticate": "Bearer"})
            return

        length = self.headers.get("Content-Length", "0")
        if not (length.isascii() and length.isdigit()):
            self._respond(HTTPStatus.BAD_REQUEST, "invalid Content-Length\n")
            return
        if int(length) > MAX_BODY_BYTES:
            # Don't read the body, so close the connection rather than reuse it
            self.close_connection = True
            self._respond(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "too large\n")
            return
        try:
            payload = json.loads(self.rfile.read(int(length)))
        except ValueError, RecursionError:  # RecursionError for deeply nested JSON
            payload = None
        if not _is_alertmanager_payload(payload):
            self._respond(HTTPStatus.BAD_REQUEST, "expected an Alertmanager webhook payload\n")
            return

        # Only a firing alert with the right name counts. A resolved one means Prometheus stopped sending it, which is
        # what we're watching for, and other alerts mean the Alertmanager route is wrong. Either way, accept the
        # request so Alertmanager doesn't retry it.
        if _has_firing_alert(payload, self.server.alert_name):
            self.server.watchdog.heartbeat()
        elif payload["status"] == "firing":
            logger.warning(
                "Received alerts, but none was a firing %s alert: check the Alertmanager route", self.server.alert_name
            )
        self._respond(HTTPStatus.OK, "ok\n")

    def _authorised(self) -> bool:
        token = self.server.webhook_token
        if token is None:
            return True
        expected = f"Bearer {token}".encode()
        return hmac.compare_digest(self.headers.get("Authorization", "").encode(), expected)

    def _metrics(self) -> str:
        status = self.server.watchdog.status()
        label = '{source="%s"}' % _escape_label(self.server.source)  # noqa: UP031 - clearer than escaping braces
        metrics = [
            ("heartbeat_missing", "gauge", "Whether heartbeats are missing", int(status.missing)),
            (
                "seconds_since_last_heartbeat",
                "gauge",
                "Seconds since the last heartbeat, or since starting if none has arrived",
                round(status.seconds_since_last_heartbeat, 3),
            ),
            ("heartbeats_total", "counter", "Heartbeats received", status.heartbeats_total),
            (
                "notification_failures_total",
                "counter",
                "Notifications that failed to send",
                status.notification_failures_total,
            ),
        ]
        lines = []
        for name, metric_type, help_text, value in metrics:
            name = f"this_is_fine_{name}"
            lines += [f"# HELP {name} {help_text}", f"# TYPE {name} {metric_type}", f"{name}{label} {value}"]
        return "\n".join(lines) + "\n"

    def _respond(
        self,
        status: HTTPStatus,
        body: str,
        content_type: str = "text/plain; charset=utf-8",
        headers: dict[str, str] | None = None,
    ) -> None:
        encoded = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(encoded)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format: str, *args: Any) -> None:
        # Alertmanager, probes and scrapes call often, so only log requests when debugging
        logger.debug("%s - %s", self.address_string(), format % args)


def _is_alertmanager_payload(payload: Any) -> bool:
    return (
        isinstance(payload, dict)
        and payload.get("status") in ("firing", "resolved")
        and isinstance(payload.get("alerts"), list)
    )


def _has_firing_alert(payload: dict[str, Any], alert_name: str) -> bool:
    for alert in payload["alerts"]:
        if not isinstance(alert, dict) or alert.get("status") != "firing":
            continue
        labels = alert.get("labels")
        if isinstance(labels, dict) and labels.get("alertname") == alert_name:
            return True
    return False


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
