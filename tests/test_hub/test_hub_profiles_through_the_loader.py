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
def linkml_dir() -> Path:
    """The user specs directory (the test's own), holding one LinkML profile."""
    from metaseed.paths import get_user_specs_dir

    specs_dir = get_user_specs_dir()
    spec = ProfileSpec.model_validate(load_spec_yaml(PROFILE))
    path = specs_dir / "test-pushed" / "1.0" / "profile.linkml.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(to_linkml_yaml(spec))
    return specs_dir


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
    loaded = SpecLoader().load_profile("1.0", "test-pushed")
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


def test_a_name_stays_one_segment_of_the_hub_url() -> None:
    """A slash or ``..`` in a name went into the request path as it came."""
    import httpx
    from tests.test_hub.test_client_and_connection import _hub

    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.raw_path.decode())
        return httpx.Response(200, text=PROFILE)

    _hub(handler).get_spec("../admin", "1.0/x")

    assert paths == ["/api/specs/..%2Fadmin/1.0%2Fx"]


def test_a_hub_profile_whose_name_leads_out_is_listed_as_unusable(
    tmp_path: Path,
) -> None:
    """One such name must not cost the panel the rest of the list."""
    from metaseed.hub.profiles import profile_pull_target

    target = profile_pull_target(tmp_path, ProfileRef("..", "x"), None)

    assert target.kind == "unusable"
