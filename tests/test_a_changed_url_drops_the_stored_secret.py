"""A stored secret is only sent to the address it was entered for.

A blank secret in the Settings form means "keep the stored one", so changing
only the hub URL used to keep the token, and the next connection check sent it
to the new address (docs/guides/hub-sync.md).
"""

from __future__ import annotations

from metaseed.settings import Settings


def _hub(tmp_path) -> Settings:
    settings = Settings(tmp_path / "settings.json")
    settings.set_adapter_config(
        "hub", {"url": "https://hub.example.org", "token": "msh_x"}
    )
    return settings


def test_a_new_url_alone_drops_the_token(tmp_path) -> None:
    settings = _hub(tmp_path)

    settings.set_adapter_config("hub", {"url": "https://other.example.org"})

    assert settings.get_adapter_config("hub") == {"url": "https://other.example.org"}


def test_a_new_url_with_its_token_keeps_both(tmp_path) -> None:
    settings = _hub(tmp_path)

    settings.set_adapter_config(
        "hub", {"url": "https://other.example.org", "token": "msh_y"}
    )

    assert settings.get_adapter_config("hub") == {
        "url": "https://other.example.org",
        "token": "msh_y",
    }


def test_the_same_url_keeps_the_token(tmp_path) -> None:
    settings = _hub(tmp_path)

    settings.set_adapter_config("hub", {"url": "https://hub.example.org"})

    assert settings.get_adapter_config("hub")["token"] == "msh_x"  # noqa: S105


def test_a_new_seek_url_drops_the_api_key(tmp_path) -> None:
    settings = Settings(tmp_path / "settings.json")
    settings.set_adapter_config(
        "seek", {"url": "https://seek.example.org", "api_key": "k"}
    )

    settings.set_adapter_config("seek", {"url": "https://seek.example.net"})

    assert "api_key" not in settings.get_adapter_config("seek")
