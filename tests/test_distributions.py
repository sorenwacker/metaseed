"""The plugin distributions published from this repository (ADR 007, #482).

The repository is a uv workspace: ``metaseed`` at the root and one plugin
distribution per directory under ``packages/``. Each plugin is installed by an
extra of the same name as its ``metaseed.plugins`` entry point, requires
``metaseed`` at exactly its own version, and publishes profiles no other
distribution publishes. The core names a plugin only by its extra, never by
importing it, and tells whoever asks for one of its profiles which extra to
install.
"""

from __future__ import annotations

import ast
import importlib.util
import re
import tomllib
from pathlib import Path

import pytest

from metaseed import adapters

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = sorted(
    p for p in (ROOT / "packages").iterdir() if (p / "pyproject.toml").exists()
)


def _config(directory: Path) -> dict:
    return tomllib.loads((directory / "pyproject.toml").read_text(encoding="utf-8"))


def _entry_points(directory: Path) -> dict[str, str]:
    return (
        _config(directory)["project"]
        .get("entry-points", {})
        .get("metaseed.plugins", {})
    )


def _package_dir(directory: Path) -> Path:
    (package,) = [
        p
        for p in (directory / "src").iterdir()
        if p.is_dir() and not p.name.endswith(".egg-info")
    ]
    return package


def _published(directory: Path) -> set[str]:
    return {
        p.parent.parent.name for p in (directory / "specs").glob("*/*/profile*.yaml")
    }


def test_the_workspace_has_the_profiles_distribution() -> None:
    assert [p.name for p in PACKAGES] == ["metaseed-profiles"]


@pytest.mark.parametrize("directory", PACKAGES, ids=lambda p: p.name)
def test_each_plugin_is_installed_by_the_extra_named_after_its_entry_point(
    directory: Path,
) -> None:
    name = _config(directory)["project"]["name"]
    points = _entry_points(directory)
    assert len(points) == 1, (
        f"{name} must declare exactly one metaseed.plugins entry point"
    )
    (extra,) = points
    extras = _config(ROOT)["project"]["optional-dependencies"]

    assert extra in extras, f"metaseed has no extra {extra!r} for {name}"
    assert any(re.match(rf"{name}>=[\d.]+,<\d", r) for r in extras[extra]), extras[
        extra
    ]
    assert extra in extras["all"][0], "metaseed[all] must install every plugin"


@pytest.mark.parametrize("directory", PACKAGES, ids=lambda p: p.name)
def test_each_plugin_requires_metaseed_at_exactly_its_own_version(
    directory: Path,
) -> None:
    config = _config(directory)
    assert "dependencies" in config["project"]["dynamic"]
    spec = importlib.util.spec_from_file_location(
        "hatch_build", directory / "hatch_build.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    hook = next(
        obj
        for obj in vars(module).values()
        if isinstance(obj, type)
        and hasattr(obj, "update")
        and obj.__module__ == "hatch_build"
    )
    metadata = {"version": "0.81.2"}

    hook.update(hook.__new__(hook), metadata)

    assert "metaseed==0.81.2" in metadata["dependencies"]


def test_no_profile_is_published_by_two_distributions() -> None:
    homes: dict[str, list[str]] = {}
    for directory in [ROOT / "src" / "metaseed", *(_package_dir(p) for p in PACKAGES)]:
        for profile in _published(directory):
            homes.setdefault(profile, []).append(directory.name)

    assert {p: d for p, d in homes.items() if len(d) > 1} == {}


def test_the_core_knows_which_extra_publishes_each_plugin_profile() -> None:
    expected = {
        profile: next(iter(_entry_points(directory)))
        for directory in PACKAGES
        for profile in _published(_package_dir(directory))
    }

    assert expected == adapters.PROFILE_EXTRAS


def test_the_core_never_imports_a_plugin() -> None:
    plugins = {_package_dir(p).name for p in PACKAGES}
    hits = []
    for path in sorted((ROOT / "src" / "metaseed").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            hits += [
                f"{path.relative_to(ROOT)}:{node.lineno}: {n}"
                for n in names
                if n.split(".")[0] in plugins
            ]

    assert hits == []


@pytest.fixture
def without_plugins(monkeypatch: pytest.MonkeyPatch):
    """metaseed as installed with no extra: no plugin entry point is announced."""
    monkeypatch.setattr(adapters, "_entry_points", lambda: [])
    adapters.reload()
    yield
    adapters.reload()


@pytest.mark.usefixtures("without_plugins")
def test_an_accessor_names_the_extra_its_profile_needs() -> None:
    import metaseed

    with pytest.raises(
        metaseed.ProfileNotFoundError, match=re.escape("metaseed[profiles]")
    ):
        metaseed.miappe()


@pytest.mark.usefixtures("without_plugins")
def test_the_client_names_the_extra_its_profile_needs() -> None:
    from metaseed import MetaseedClient, ProfileNotFoundError

    with pytest.raises(ProfileNotFoundError, match=re.escape("metaseed[profiles]")):
        MetaseedClient("isa", "1.0")


@pytest.mark.usefixtures("without_plugins")
def test_the_loader_names_the_extra_its_profile_needs() -> None:
    from metaseed.specs.loader import SpecLoader, SpecLoadError

    with pytest.raises(SpecLoadError, match=re.escape("metaseed[profiles]")):
        SpecLoader().load_profile("1.2", "miappe")


@pytest.mark.usefixtures("without_plugins")
def test_an_unknown_profile_names_no_extra() -> None:
    from metaseed import MetaseedClient, ProfileNotFoundError

    with pytest.raises(ProfileNotFoundError) as caught:
        MetaseedClient("test-no-such-profile")

    assert "metaseed[" not in str(caught.value)


def test_the_release_builds_and_smoke_tests_every_distribution() -> None:
    workflows = ROOT / ".github" / "workflows"
    release = (workflows / "release.yml").read_text(encoding="utf-8")
    smoke = (workflows / "fresh-install-smoke.yml").read_text(encoding="utf-8")

    assert "uv build --all-packages" in release
    assert "uv build --all-packages" in smoke
    # The bare wheel: no standard profile, and the accessor names the extra.
    assert "! grep -qw miappe profiles.txt" in smoke
    assert "'metaseed[profiles]' in str(e)" in smoke
    # The wheels together: every plugin profile loads.
    assert "--find-links dist" in smoke
    assert "for profile in adapters.PROFILE_EXTRAS:" in smoke
