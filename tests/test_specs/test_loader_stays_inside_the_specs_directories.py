"""The loader reads profiles from the specs directories only, and cheaply.

Profile names and versions come from users -- the MCP tools, the API, the
command line -- so ``../`` in one, or a version directory that is a symlink,
must not reach a file outside the specs directories. That rule had no test.

A profile already loaded is served from the cache, but the file was located
again first, resolving every specs directory: about 1.6 ms per hit, 29 hits
per facade (#642). A cache hit resolves no path.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from metaseed.paths import get_user_specs_dir
from metaseed.specs.loader import SpecLoader, SpecLoadError

PROFILE = """\
name: {name}
version: "1.0"
description: A profile for the loader tests.
root_entity: Thing
entities:
  Thing:
    description: The one entity.
    fields:
      - name: title
        type: string
        description: A title.
        example: A thing
"""


def _write_profile(directory: Path, name: str) -> Path:
    directory.mkdir(parents=True)
    path = directory / "profile.yaml"
    path.write_text(PROFILE.format(name=name))
    return path


def test_a_profile_in_the_user_directory_loads() -> None:
    _write_profile(get_user_specs_dir() / "test-plain" / "1.0", "test-plain")

    assert SpecLoader().load_profile("1.0", "test-plain").name == "test-plain"


def test_a_profile_name_cannot_climb_out(tmp_path: Path) -> None:
    outside = tmp_path / "outside" / "test-escape"
    _write_profile(outside / "1.0", "test-escape")
    climb = os.path.relpath(outside, get_user_specs_dir())

    assert ".." in climb
    with pytest.raises(SpecLoadError):
        SpecLoader().load_profile("1.0", climb)


def test_a_version_cannot_climb_out(tmp_path: Path) -> None:
    outside = tmp_path / "outside-version"
    _write_profile(outside, "test-climb")
    (get_user_specs_dir() / "test-climb").mkdir(parents=True)
    climb = os.path.relpath(outside, get_user_specs_dir() / "test-climb")

    with pytest.raises(SpecLoadError):
        SpecLoader().load_profile(climb, "test-climb")


def test_a_symlinked_version_leading_out_is_not_followed(tmp_path: Path) -> None:
    outside = tmp_path / "elsewhere"
    _write_profile(outside, "test-link")
    profile_dir = get_user_specs_dir() / "test-link"
    profile_dir.mkdir(parents=True)
    (profile_dir / "1.0").symlink_to(outside, target_is_directory=True)

    with pytest.raises(SpecLoadError):
        SpecLoader().load_profile("1.0", "test-link")


def test_a_symlinked_profile_leading_out_is_not_followed(tmp_path: Path) -> None:
    outside = tmp_path / "elsewhere-profile"
    _write_profile(outside / "1.0", "test-linked")
    get_user_specs_dir().mkdir(parents=True, exist_ok=True)
    (get_user_specs_dir() / "test-linked").symlink_to(outside, target_is_directory=True)

    with pytest.raises(SpecLoadError):
        SpecLoader().load_profile("1.0", "test-linked")


def test_a_cache_hit_resolves_no_path(monkeypatch: pytest.MonkeyPatch) -> None:
    loader = SpecLoader()
    loader.load_profile("1.2", "miappe")
    resolved: list[Path] = []
    resolve = Path.resolve

    def counting(self: Path, strict: bool = False) -> Path:
        resolved.append(self)
        return resolve(self, strict=strict)

    monkeypatch.setattr(Path, "resolve", counting)
    loader.load_profile("1.2", "miappe")
    loader.load_entity("Study", "1.2", "miappe")
    monkeypatch.undo()

    assert not resolved, f"{len(resolved)} paths resolved, e.g. {resolved[:2]}"
