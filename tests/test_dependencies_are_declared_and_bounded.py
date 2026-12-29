"""Dependencies are declared where they are imported, and bounded (260816).

Two project rules with no enforcement, so both had drifted:

- "Declare every package the code imports directly in pyproject; never rely on
  it arriving transitively." `httpx` is imported at module level by the MCP
  ontology tools — reached at import time — but appeared only under extras. It
  arrived through `mcp`, which pins `httpx>=0.27.1,<1.0.0`; the day `mcp` drops
  or vendors it, a base install cannot import its own MCP server.
- "Bound dependencies below the next major version." Only `mcp` was bounded.
  A lockfile-based suite stays green while a fresh install resolves pydantic 3
  and behaves differently — the exact failure the rule exists to prevent, and
  the one that already happened once with `mcp` 2.0 removing `mcp.server.fastmcp`.

The bound is asserted on runtime dependencies and the extras that ship with the
package. Dev-only tooling is exempt: it never reaches a user's environment.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"
#: Extras that exist for developing metaseed, not for running it.
DEV_ONLY_EXTRAS = frozenset({"dev", "docs"})

#: What caps a requirement from above: `<`, an exact pin, or a compatible
#: release. `>=2.0` alone is not a bound — an early version of this test looked
#: for "=" and passed on every requirement, which is why it says so here.
_UPPER_BOUND = re.compile(r"(<|==|~=)")


def _config() -> dict:
    return tomllib.loads(PYPROJECT.read_text())


def _shipped_requirements(pyproject: Path = PYPROJECT) -> dict[str, list[str]]:
    config = tomllib.loads(pyproject.read_text())
    project = config["project"]
    groups = {"dependencies": list(project.get("dependencies", []))}
    built = (
        config.get("tool", {})
        .get("hatch", {})
        .get("metadata", {})
        .get("hooks", {})
        .get("custom", {})
        .get("dependencies", [])
    )
    if built:
        groups["dependencies"] += built
    for extra, requirements in project.get("optional-dependencies", {}).items():
        if extra not in DEV_ONLY_EXTRAS:
            groups[extra] = list(requirements)
    return groups


def _requirement_name(requirement: str) -> str:
    return re.split(r"[<>=!~\[;\s]", requirement, maxsplit=1)[0]


def _names_this_package(requirement: str) -> bool:
    # An extra that points back at metaseed (`all`) resolves to the version
    # being installed, so a bound on it would mean nothing.
    return _requirement_name(requirement) == _config()["project"]["name"]


@pytest.mark.parametrize(
    "pyproject",
    [PYPROJECT, *sorted(PYPROJECT.parent.glob("packages/*/pyproject.toml"))],
    ids=lambda path: path.parent.name or "metaseed",
)
def test_every_shipped_requirement_is_bounded_below_the_next_major(pyproject) -> None:
    unbounded = {
        group: [
            r
            for r in requirements
            if not _UPPER_BOUND.search(r) and not _names_this_package(r)
        ]
        for group, requirements in _shipped_requirements(pyproject).items()
    }
    offenders = {group: rs for group, rs in unbounded.items() if rs}

    assert not offenders, (
        "requirements with no upper bound: "
        f"{offenders}. An unbounded minimum means a future major release "
        "breaks fresh installs while lockfile-based tests stay green."
    )


def _distributions() -> list[Path]:
    """The ``pyproject.toml`` of the core and of every plugin distribution."""
    return [PYPROJECT, *sorted(PYPROJECT.parent.glob("packages/*/pyproject.toml"))]


def _declared(pyproject: Path) -> set[str]:
    """The distributions ``pyproject`` names in what it ships, normalised.

    A plugin declares its own in ``[tool.hatch.metadata.hooks.custom]``, beside
    the metaseed pin ``hatch_build.py`` adds (ADR 007).
    """
    config = tomllib.loads(pyproject.read_text())
    project = config["project"]
    requirements = list(project.get("dependencies", []))
    requirements += (
        config.get("tool", {})
        .get("hatch", {})
        .get("metadata", {})
        .get("hooks", {})
        .get("custom", {})
        .get("dependencies", [])
    )
    for extra, listed in project.get("optional-dependencies", {}).items():
        if extra not in DEV_ONLY_EXTRAS:
            requirements += listed
    return {_normalised(_requirement_name(r)) for r in requirements}


def _normalised(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _first_party() -> set[str]:
    """The top-level modules this repository's distributions provide."""
    root = PYPROJECT.parent
    return {"metaseed", "tests"} | {
        path.name for path in root.glob("packages/*/src/*") if path.is_dir()
    }


def _undeclared_imports(pyproject: Path) -> dict[str, list[str]]:
    """Third-party modules the distribution's source imports but does not declare."""
    import ast
    import sys
    from importlib.metadata import packages_distributions

    installs = packages_distributions()
    declared = _declared(pyproject)
    first_party = _first_party()
    found: dict[str, list[str]] = {}
    for path in sorted((pyproject.parent / "src").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                modules = [node.module]
            else:
                continue
            for module in modules:
                top = module.split(".")[0]
                if top in sys.stdlib_module_names or top in first_party:
                    continue
                providers = {_normalised(d) for d in installs.get(top, [top])}
                if not providers & declared:
                    found.setdefault(top, []).append(
                        str(path.relative_to(PYPROJECT.parent))
                    )
    return found


@pytest.mark.parametrize(
    "pyproject", _distributions(), ids=lambda path: path.parent.name or "metaseed"
)
def test_every_imported_package_is_declared_by_its_distribution(pyproject) -> None:
    """A package that arrives through another one is gone the day that one drops it.

    ``httpx`` reached the MCP server only through ``mcp``'s pin, ``starlette``
    the web interface only through FastAPI's. A check of one name at a time
    caught the first and not the second.
    """
    assert _undeclared_imports(pyproject) == {}


def test_the_all_extra_installs_every_adapter() -> None:
    """`metaseed[all]` must name each adapter's extra, including ones added later.

    Before it existed, `uv tool install 'metaseed[all]'` installed no extras and
    printed only a warning, so SEEK and DCAT showed as unavailable.
    """
    from metaseed import adapters

    requirements = _config()["project"]["optional-dependencies"].get("all", [])
    named: set[str] = set()
    for requirement in requirements:
        if _names_this_package(requirement):
            listed = requirement.partition("[")[2].partition("]")[0]
            named |= {extra.strip() for extra in listed.split(",")}
    missing = {info.extra for info in adapters.ADAPTERS} - named

    assert requirements, "pyproject declares no `all` extra"
    assert not missing, f"`all` does not install the adapter extras {sorted(missing)}"


LOCKFILE = PYPROJECT.parent / "uv.lock"


def _declared_names() -> set[str]:
    """Every package a ``pyproject.toml`` here names, development extras included."""
    names: set[str] = set()
    for path in [
        PYPROJECT,
        *sorted(PYPROJECT.parent.glob("packages/*/pyproject.toml")),
    ]:
        config = tomllib.loads(path.read_text())
        project = config["project"]
        requirements = list(project.get("dependencies", []))
        for extra in project.get("optional-dependencies", {}).values():
            requirements += extra
        requirements += (
            config.get("tool", {})
            .get("hatch", {})
            .get("metadata", {})
            .get("hooks", {})
            .get("custom", {})
            .get("dependencies", [])
        )
        names |= {_canonical(_requirement_name(r)) for r in requirements}
    return names


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _declared_packages_locked_twice(lockfile: Path) -> dict[str, list[str]]:
    """Declared packages the lockfile resolves to more than one version."""
    versions: dict[str, set[str]] = {}
    for package in tomllib.loads(lockfile.read_text())["package"]:
        if "version" in package:  # workspace members carry none
            versions.setdefault(_canonical(package["name"]), set()).add(
                package["version"]
            )
    declared = _declared_names()
    return {
        name: sorted(found)
        for name, found in versions.items()
        if len(found) > 1 and name in declared
    }


def test_every_declared_package_is_locked_at_one_version() -> None:
    """A lower bound older than the code works with is reached on some Python.

    A docutils update left Python 3.11 and 3.12 unable to install the sphinx
    that linkml 1.11 needs, so the resolver gave them linkml 1.9.1, which
    ``linkml>=1.9`` allowed and which fails to import against the current
    linkml-runtime; Python 3.13 kept 1.11.1. Two locked versions of a declared
    package mean each Python runs one the others never tested. See
    docs/development/contributing.md, *Declaring a dependency*.
    """
    assert _declared_packages_locked_twice(LOCKFILE) == {}, "raise the lower bound"


def test_the_lock_holds_no_docutils_with_the_writer_injections() -> None:
    """Sphinx caps docutils below 0.23 on Python 3.11 and 3.12; an override lifts it.

    docutils 0.22.4, which those Pythons resolved, has an XSS in its HTML writer
    (GHSA-v94f-35v7-v735) and a TeX injection in its LaTeX writer
    (GHSA-c3cf-rq9c-2hg9), both fixed in 0.23.1. See
    docs/development/contributing.md, *Declaring a dependency*.
    """
    locked = [
        package["version"]
        for package in tomllib.loads(LOCKFILE.read_text())["package"]
        if package["name"] == "docutils"
    ]
    assert locked
    assert [v for v in locked if tuple(map(int, v.split(".")[:3])) < (0, 23, 1)] == []
