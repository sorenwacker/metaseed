"""The hub profile exchange finds, checks and writes profiles as the loader does.

``metaseed.hub.profiles`` built its own path, ``<dir>/<name>/<version>/profile.yaml``
(review finding 11):

- a profile kept as ``profile.linkml.yaml`` was not listed for push, and a pull
  wrote ``profile.yaml`` beside it, after which the loader refused the
  directory and the profile no longer loaded;
- a name or version with ``..`` led out of the specs directory, where a pull
  wrote the hub's answer;
- the hub's answer was written without being read as a profile.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.test_hub.test_hub_profiles import PROFILE, _FakeHub

from metaseed.hub.profiles import (
    ProfileRef,
    local_hash,
    local_profiles,
    pull_profile,
    push_profile,
)
from metaseed.specs.linkml import to_linkml_yaml
from metaseed.specs.loader import SpecLoader
from metaseed.specs.schema import ProfileSpec
from metaseed.specs.spec_yaml import load_spec_yaml

REF = ProfileRef("test-pushed", "1.0")


@pytest.fixture
def linkml_dir(tmp_path: Path) -> Path:
    """A specs directory whose one profile is kept as a LinkML schema."""
    spec = ProfileSpec.model_validate(load_spec_yaml(PROFILE))
    path = tmp_path / "specs" / "test-pushed" / "1.0" / "profile.linkml.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(to_linkml_yaml(spec))
    return tmp_path / "specs"


def test_a_linkml_profile_is_listed_and_pushed(linkml_dir: Path) -> None:
    hub = _FakeHub()
    assert local_profiles(linkml_dir) == [REF]
    outcome = push_profile(hub, linkml_dir, REF)
    assert outcome.content_hash == local_hash(linkml_dir, REF)
    assert list(hub.drafts) == [("test-pushed", "1.0")]


def test_a_pull_never_writes_beside_a_linkml_profile(linkml_dir: Path) -> None:
    hub = _FakeHub()
    hub.push_spec(PROFILE.replace("A study.", "Another study."), publish=True)

    target = pull_profile(hub, linkml_dir, REF)

    assert target.kind == "differs"
    assert sorted(p.name for p in (linkml_dir / "test-pushed" / "1.0").iterdir()) == [
        "profile.linkml.yaml"
    ]
    loaded = SpecLoader(user_specs_dir=linkml_dir).load_profile("1.0", "test-pushed")
    assert loaded.name == "test-pushed"


@pytest.mark.parametrize(
    "ref",
    [ProfileRef("..", ".."), ProfileRef("test-pushed", "../../escaped")],
    ids=["dot-dot", "dot-dot in the version"],
)
def test_a_name_leading_out_of_the_specs_directory_is_refused(
    tmp_path: Path, ref: ProfileRef
) -> None:
    class _Serving(_FakeHub):
        """Answers any name with a profile, as a hub holding one would."""

        def get_spec(self, name: str, version: str) -> str:
            return PROFILE

    hub = _Serving()
    specs_dir = tmp_path / "deep" / "specs"
    specs_dir.mkdir(parents=True)

    with pytest.raises(ValueError, match="specs directory"):
        pull_profile(hub, specs_dir, ref)

    assert sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*")) == [
        Path("deep"),
        Path("deep/specs"),
    ]


def test_a_hub_answer_that_is_no_profile_is_not_written(tmp_path: Path) -> None:
    class _Broken(_FakeHub):
        def get_spec(self, name: str, version: str) -> str:
            return "<html>not a profile</html>"

    hub = _Broken()
    hub.push_spec(PROFILE, publish=True)
    specs_dir = tmp_path / "specs"

    with pytest.raises(ValueError, match="not a profile"):
        pull_profile(hub, specs_dir, REF)

    assert not (specs_dir / "test-pushed").exists()
