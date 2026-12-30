"""A stored name belongs to the value it was stored with.

A setting chosen from a plugin's connection check, such as the SEEK project,
is stored with the chosen value's name (``project_id_title``), so the Plugins
page can name it without running the check. A new value written without a
name, as ``metaseed plugins config seek --set project_id=5`` writes it, kept
the old one, and the page named the previous project for the new id.
"""

from __future__ import annotations

from metaseed.settings import Settings


def _seek(tmp_path) -> Settings:
    settings = Settings(tmp_path / "settings.json")
    settings.set_adapter_config(
        "seek",
        {"url": "http://seek.test", "project_id": "2", "project_id_title": "Soil"},
    )
    return settings


def test_a_new_choice_alone_drops_the_old_name(tmp_path) -> None:
    settings = _seek(tmp_path)

    settings.set_adapter_config("seek", {"project_id": "5"})

    assert settings.get_adapter_config("seek") == {
        "url": "http://seek.test",
        "project_id": "5",
    }


def test_the_same_choice_keeps_its_name(tmp_path) -> None:
    settings = _seek(tmp_path)

    settings.set_adapter_config("seek", {"url": "http://seek.test", "project_id": "2"})

    assert settings.get_adapter_config("seek")["project_id_title"] == "Soil"
