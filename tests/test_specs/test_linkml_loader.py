"""A profile stored as LinkML loads into the same ProfileSpec as its YAML form (#471, step 3).

See docs/architecture/linkml.md, *Reading a LinkML profile*.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

import metaseed.specs.loader as loader_module
from metaseed.specs.linkml import to_linkml
from metaseed.specs.loader import SpecLoader, SpecLoadError
from tests.builtin_specs import builtin_only_loader
from tests.test_specs.test_linkml import SHIPPED


@pytest.fixture
def user_specs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(loader_module, "get_user_specs_dir", lambda: tmp_path)
    return tmp_path


def _write_linkml(root: Path, name: str, version: str, spec) -> Path:
    directory = root / name / version
    directory.mkdir(parents=True)
    path = directory / "profile.linkml.yaml"
    path.write_text(
        yaml.safe_dump(to_linkml(spec), sort_keys=False, allow_unicode=True)
    )
    return path


@pytest.mark.parametrize(("profile", "version"), SHIPPED)
def test_every_shipped_profile_loads_the_same_from_linkml(
    profile: str, version: str, user_specs: Path
) -> None:
    """The same model whichever format: the 94 modules built on it see no change."""
    expected = builtin_only_loader(profile).load_profile(version, profile)
    name = f"from-linkml-{profile}"
    _write_linkml(user_specs, name, version, expected.model_copy(update={"name": name}))

    loaded = SpecLoader(profile=name).load_profile(version, name)

    assert loaded == expected.model_copy(update={"name": name})


def test_a_linkml_only_profile_is_listed_with_its_version(user_specs: Path) -> None:
    spec = builtin_only_loader("isa").load_profile("1.0", "isa")
    _write_linkml(
        user_specs,
        "test-linkml-only",
        "1.0",
        spec.model_copy(update={"name": "test-linkml-only"}),
    )

    loader = SpecLoader(profile="test-linkml-only")

    assert "test-linkml-only" in loader.list_profiles()
    assert loader.list_versions("test-linkml-only") == ["1.0"]


def test_a_directory_with_both_formats_is_refused(user_specs: Path) -> None:
    spec = (
        builtin_only_loader("isa")
        .load_profile("1.0", "isa")
        .model_copy(update={"name": "test-both"})
    )
    path = _write_linkml(user_specs, "test-both", "1.0", spec)
    (path.parent / "profile.yaml").write_text(
        yaml.safe_dump(spec.model_dump(mode="json"))
    )

    with pytest.raises(
        SpecLoadError,
        match=r"both profile\.linkml\.yaml and profile\.yaml",
    ):
        SpecLoader(profile="test-both").load_profile("1.0", "test-both")


def test_saving_keeps_the_linkml_format(
    user_specs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import metaseed.paths
    from metaseed.specs import persistence

    monkeypatch.setattr(metaseed.paths, "get_user_specs_dir", lambda: user_specs)
    spec = (
        builtin_only_loader("isa")
        .load_profile("1.0", "isa")
        .model_copy(update={"name": "test-kept", "description": "Before."})
    )
    path = _write_linkml(user_specs, "test-kept", "1.0", spec)

    persistence.save_spec(spec.model_copy(update={"description": "After."}))

    assert not (path.parent / "profile.yaml").exists()
    reloaded = SpecLoader(profile="test-kept").load_profile("1.0", "test-kept")
    assert reloaded.description == "After."


def test_a_name_cannot_reach_outside_the_specs_directories(
    user_specs: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Profile names and versions come from users (MCP, API); a path escape loads nothing."""
    outside = tmp_path_factory.mktemp("outside")
    spec = (
        builtin_only_loader("isa")
        .load_profile("1.0", "isa")
        .model_copy(update={"name": "test-outside"})
    )
    _write_linkml(outside, "test-outside", "1.0", spec)
    escape = f"../{outside.name}/test-outside"
    assert (user_specs / escape / "1.0" / "profile.linkml.yaml").resolve().exists()

    loader = SpecLoader(profile="isa")
    with pytest.raises(SpecLoadError, match="not found"):
        loader.load_profile("1.0", escape)
    assert loader.list_versions(escape) == []
    assert not loader.is_user_defined(escape, "1.0")
