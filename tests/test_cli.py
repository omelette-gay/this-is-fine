import json
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest
from conftest import FakeWebhookService

from this_is_fine import __version__
from this_is_fine.__main__ import main, serve
from this_is_fine.config import Config


def env_for(fake_discord: FakeWebhookService, **overrides: str) -> dict[str, str]:
    return {"SOURCE_NAME": "coven", "NOTIFIER": "discord", "DISCORD_WEBHOOK_URL": fake_discord.url} | overrides


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out == f"this-is-fine {__version__}\n"


def test_test_notify_sends_a_test_notification(fake_discord: FakeWebhookService) -> None:
    main(["test-notify"], env_for(fake_discord))

    [request] = fake_discord.requests
    [embed] = request.body["embeds"]
    assert "test" in embed["title"].lower()
    assert "coven" in embed["title"] + embed["description"]


def test_the_discord_username_can_be_changed(fake_discord: FakeWebhookService) -> None:
    main(["test-notify"], env_for(fake_discord, DISCORD_USERNAME="Watchdog"))

    [request] = fake_discord.requests
    assert request.body["username"] == "Watchdog"


def test_test_notify_fails_if_the_notification_cannot_be_sent(
    fake_discord: FakeWebhookService, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_discord.status = 500

    with pytest.raises(SystemExit) as exit_info:
        main(["test-notify"], env_for(fake_discord))

    assert exit_info.value.code == 1
    assert "500" in capsys.readouterr().err


def test_invalid_configuration_exits_with_the_problem(
    fake_discord: FakeWebhookService, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["test-notify"], env_for(fake_discord, TIMEOUT="soon"))

    assert exit_info.value.code == 2
    assert "TIMEOUT" in capsys.readouterr().err
    assert fake_discord.requests == []


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


def test_serve_notifies_when_heartbeats_stop(fake_discord: FakeWebhookService) -> None:
    port = free_port()
    config = Config.from_env(env_for(fake_discord, TIMEOUT="1s", PORT=str(port)))
    stop = threading.Event()
    thread = threading.Thread(target=serve, args=(config, stop), daemon=True)
    thread.start()
    try:
        payload = {"status": "firing", "alerts": [{"status": "firing", "labels": {"alertname": "Watchdog"}}]}
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/webhook", data=json.dumps(payload).encode(), method="POST"
        )
        for _ in range(50):  # the server may take a moment to start
            try:
                urllib.request.urlopen(request).close()
                break
            except urllib.error.URLError:
                time.sleep(0.1)
        else:
            pytest.fail("couldn't send a heartbeat")

        deadline = time.monotonic() + 5
        while not fake_discord.requests and time.monotonic() < deadline:
            time.sleep(0.05)

        [notification] = fake_discord.requests
        assert "coven" in notification.body["embeds"][0]["title"]
    finally:
        stop.set()
        thread.join(timeout=5)
    assert not thread.is_alive()
