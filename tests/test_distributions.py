"""The plugin distributions published from this repository (ADR 007, #482).

The repository is a uv workspace: ``metaseed`` at the root and one plugin
distribution per directory under ``packages/``. ``metaseed-<name>`` is
installed by the extra ``<name>``; a distribution with profiles also declares a
``metaseed.plugins`` entry point of that name. Each requires ``metaseed`` at
exactly its own version and publishes profiles no other distribution
publishes. The core names a plugin only by its extra and, for an adapter, by
the package its declaration requires; it never imports one.
"""

from __future__ import annotations

import ast
import importlib.util
import re
import tomllib
from pathlib import Path

import pytest

from metaseed import adapters
from tests.test_repo.test_plugins_are_published_only_when_proven import HELD_BACK

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = sorted(
    p for p in (ROOT / "packages").iterdir() if (p / "pyproject.toml").exists()
)
_UPPER_BOUND = re.compile(r"(<|==|~=)")


def _config(directory: Path) -> dict:
    return tomllib.loads((directory / "pyproject.toml").read_text(encoding="utf-8"))


def _name(directory: Path) -> str:
    return _config(directory)["project"]["name"]


def _extra(directory: Path) -> str:
    return _name(directory).removeprefix("metaseed-")


def _entry_points(directory: Path) -> dict[str, str]:
    return (
        _config(directory)["project"]
        .get("entry-points", {})
        .get("metaseed.plugins", {})
    )


def _hook_config(directory: Path) -> dict:
    return _config(directory)["tool"]["hatch"]["metadata"]["hooks"]["custom"]


def _importable(directory: Path) -> str:
    """The package a distribution installs: ``metaseed_profiles`` or ``metaseed.ena``."""
    src = directory / "src"
    if (src / "metaseed").is_dir():
        (portion,) = [p.name for p in (src / "metaseed").iterdir() if p.is_dir()]
        return f"metaseed.{portion}"
    (package,) = [p.name for p in src.iterdir() if (p / "__init__.py").exists()]
    return package


def _published(directory: Path) -> set[str]:
    return {p.parent.parent.name for p in directory.rglob("specs/*/*/profile*.yaml")}


def test_the_workspace_has_the_plugin_distributions() -> None:
    assert [_name(p) for p in PACKAGES] == [
        "metaseed-brapi",
        "metaseed-ena",
        "metaseed-metabolights",
        "metaseed-pride",
        "metaseed-profiles",
        "metaseed-seek",
    ]


@pytest.mark.parametrize("directory", PACKAGES, ids=lambda p: p.name)
def test_each_plugin_is_installed_by_the_extra_of_its_name(directory: Path) -> None:
    name, extra = _name(directory), _extra(directory)
    extras = _config(ROOT)["project"]["optional-dependencies"]

    assert extra in extras, f"metaseed has no extra {extra!r} for {name}"
    assert any(re.match(rf"{name}>=[\d.]+,<\d", r) for r in extras[extra]), extras[
        extra
    ]
    assert extra in extras["all"][0], "metaseed[all] must install every plugin"


@pytest.mark.parametrize("directory", PACKAGES, ids=lambda p: p.name)
def test_a_plugin_with_profiles_declares_the_entry_point_of_its_extra(
    directory: Path,
) -> None:
    points = _entry_points(directory)

    if _published(directory / "src"):
        assert list(points) == [_extra(directory)]
    else:
        assert points == {}


@pytest.mark.parametrize("directory", PACKAGES, ids=lambda p: p.name)
@pytest.mark.parametrize(
    ("version", "required"),
    [
        ("0.81.2", ">=0.81.2,<1"),
        ("0.92.1.dev4", ">=0.92.1.dev4,<1"),
        ("1.4.0", ">=1.4.0,<2"),
    ],
)
def test_each_plugin_requires_metaseed_from_its_own_version_below_the_next_major(
    directory: Path, version: str, required: str
) -> None:
    """A range, not an exact pin: a held-back plugin must not block metaseed[all] (#888)."""
    assert "dependencies" in _config(directory)["project"]["dynamic"]
    spec = importlib.util.spec_from_file_location(
        "hatch_build", directory / "hatch_build.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    config = _hook_config(directory)
    hook = module.PinToRelease(str(directory), config)
    metadata = {"version": version}

    hook.update(metadata)

    for name in config.get("pinned", ["metaseed"]):
        assert f"{name}{required}" in metadata["dependencies"]
    assert not [d for d in metadata["dependencies"] if "==" in d]
    assert [d for d in metadata["dependencies"] if not _UPPER_BOUND.search(d)] == []


def test_metaseed_brapi_installs_the_profiles_it_fills() -> None:
    hook = _hook_config(ROOT / "packages" / "metaseed-brapi")

    assert "metaseed-profiles" in hook["pinned"]


def test_every_plugin_builds_with_the_same_hook() -> None:
    hooks = {(p / "hatch_build.py").read_text(encoding="utf-8") for p in PACKAGES}

    assert len(hooks) == 1, "a plugin's hatch_build.py differs from the others"


def test_no_profile_is_published_by_two_distributions() -> None:
    homes: dict[str, list[str]] = {}
    core = {"metaseed": ROOT / "src" / "metaseed" / "specs"}
    for name, directory in {**core, **{_name(p): p / "src" for p in PACKAGES}}.items():
        for profile in _published(directory):
            homes.setdefault(profile, []).append(name)

    assert {p: d for p, d in homes.items() if len(d) > 1} == {}


def test_the_core_knows_which_extra_publishes_each_plugin_profile() -> None:
    expected = {
        profile: _extra(directory)
        for directory in PACKAGES
        for profile in _published(directory / "src")
    }

    assert expected == adapters.PROFILE_EXTRAS


@pytest.mark.parametrize(
    "directory",
    [p for p in PACKAGES if _importable(p).startswith("metaseed.")],
    ids=lambda p: p.name,
)
def test_an_adapter_is_available_only_with_its_distribution(directory: Path) -> None:
    info = adapters.get_adapter(_extra(directory))

    assert _importable(directory) in info.requires
    assert info.extra == _extra(directory)


def test_the_core_never_imports_a_plugin() -> None:
    plugins = {_importable(p) for p in PACKAGES}
    hits = []
    for path in sorted((ROOT / "src" / "metaseed").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            hits += [
                f"{path.relative_to(ROOT)}:{node.lineno}: {n}"
                for n in names
                if any(n == p or n.startswith(f"{p}.") for p in plugins)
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
    assert '! grep -qwE "miappe|ena|pride|metabolights|seek" profiles.txt' in smoke
    assert "core/bin/metaseed plugin list" in smoke
    assert "'metaseed[profiles]' in str(e)" in smoke
    # The wheels together: every plugin profile loads.
    assert '--find-links dist "metaseed[all] @' in smoke
    assert "for profile in adapters.PROFILE_EXTRAS:" in smoke
    # ...and every adapter action resolves from the installed wheels.
    assert "action.resolve()" in smoke


def test_mypy_checks_every_plugin_package() -> None:
    mypy = _config(ROOT)["tool"]["mypy"]

    for directory in PACKAGES:
        package = directory / "src" / _importable(directory).replace(".", "/")
        assert package.relative_to(ROOT).as_posix() in mypy["files"]
        assert (directory / "src").relative_to(ROOT).as_posix() in mypy["mypy_path"]


def test_every_distribution_is_published_from_its_environment() -> None:
    import yaml

    jobs = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    )["jobs"]
    adapters_job = jobs["publish-adapter"]
    adapters_published = adapters_job["strategy"]["matrix"]["adapter"]
    keep = "\n".join(step.get("run", "") for step in jobs["publish"]["steps"])

    assert jobs["publish"]["environment"] == "pypi"
    assert adapters_job["environment"] == "pypi-${{ matrix.adapter }}"
    assert adapters_job["strategy"]["fail-fast"] is False
    for directory in PACKAGES:
        if _importable(directory).startswith("metaseed."):
            # Held back until proven (#644), each with its issue.
            published = _extra(directory) in adapters_published
            assert published or _extra(directory) in HELD_BACK, _name(directory)
        else:
            wheel_prefix = _name(directory).replace("-", "_")
            assert f"{wheel_prefix}-" in keep, _name(directory)
