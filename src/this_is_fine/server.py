"""The HTTP server: Alertmanager's webhook, a health check and Prometheus metrics."""

import hmac
import json
import logging
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from this_is_fine.watchdog import Watchdog

logger = logging.getLogger(__name__)

# Far more than Alertmanager sends for one alert
MAX_BODY_BYTES = 1024 * 1024


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], watchdog: Watchdog, source: str, webhook_token: str | None) -> None:
        super().__init__(address, Handler)
        self.watchdog = watchdog
        self.source = source
        self.webhook_token = webhook_token


class Handler(BaseHTTPRequestHandler):
    server: Server

    def do_GET(self) -> None:
        match self.path:
            case "/healthz":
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
        if not length.isdigit():
            self._respond(HTTPStatus.BAD_REQUEST, "invalid Content-Length\n")
            return
        if int(length) > MAX_BODY_BYTES:
            # Don't read the body, so close the connection rather than reuse it
            self.close_connection = True
            self._respond(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "too large\n")
            return
        try:
            payload = json.loads(self.rfile.read(int(length)))
        except ValueError:
            payload = None
        if not _is_alertmanager_payload(payload):
            self._respond(HTTPStatus.BAD_REQUEST, "expected an Alertmanager webhook payload\n")
            return

        # A resolved Watchdog means Prometheus stopped sending it, which is what we're watching for
        if payload["status"] == "firing":
            self.server.watchdog.heartbeat()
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


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
