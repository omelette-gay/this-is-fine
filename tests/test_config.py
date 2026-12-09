import pytest

from this_is_fine.config import Config, ConfigError

REQUIRED = {"SOURCE_NAME": "coven", "NOTIFIER": "discord", "DISCORD_WEBHOOK_URL": "https://discord.example/webhook"}


def test_defaults() -> None:
    config = Config.from_env(REQUIRED)

    assert config.source_name == "coven"
    assert config.timeout == 300
    assert config.repeat_interval is None
    assert config.webhook_token is None
    assert config.port == 8080
    assert config.alert_name == "Watchdog"


def test_settings_are_read_from_the_environment() -> None:
    config = Config.from_env(
        REQUIRED
        | {
            "TIMEOUT": "1h30m",
            "REPEAT_INTERVAL": "6h",
            "WEBHOOK_TOKEN": "fake-token",
            "PORT": "9000",
            "ALERT_NAME": "DeadMansSwitch",
        }
    )

    assert config.timeout == 5400
    assert config.repeat_interval == 21600
    assert config.webhook_token == "fake-token"
    assert config.port == 9000
    assert config.alert_name == "DeadMansSwitch"


@pytest.mark.parametrize(
    ("env", "problem"),
    [
        ({"SOURCE_NAME": ""}, "SOURCE_NAME"),
        ({"NOTIFIER": ""}, "NOTIFIER"),
        ({"NOTIFIER": "carrier-pigeon"}, "carrier-pigeon"),
        ({"DISCORD_WEBHOOK_URL": ""}, "DISCORD_WEBHOOK_URL"),
        ({"TIMEOUT": "5 minutes"}, "TIMEOUT"),
        ({"TIMEOUT": "0s"}, "TIMEOUT"),
        ({"REPEAT_INTERVAL": "often"}, "REPEAT_INTERVAL"),
        ({"PORT": "http"}, "PORT"),
        ({"PORT": "99999"}, "PORT"),
        ({"PORT": "0"}, "PORT"),
        ({"PORT": "\u00b2"}, "PORT"),
    ],
)
def test_invalid_configuration_says_what_is_wrong(env: dict[str, str], problem: str) -> None:
    with pytest.raises(ConfigError, match=problem):
        Config.from_env(REQUIRED | env)


@pytest.mark.parametrize(
    "url",
    [
        "discord.example/api/webhooks/123/secret-token",
        "ftp://discord.example/api/webhooks/123/secret-token",
        "https:///api/webhooks/123/secret-token",
        "https://discord.example:notaport/api/webhooks/123/secret-token",
    ],
)
def test_an_invalid_webhook_url_is_rejected_without_revealing_it(url: str) -> None:
    with pytest.raises(ConfigError, match="DISCORD_WEBHOOK_URL") as error:
        Config.from_env(REQUIRED | {"DISCORD_WEBHOOK_URL": url})

    assert "secret-token" not in str(error.value)
