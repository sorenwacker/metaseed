"""Every symbol the hub imports from metaseed still resolves (#70).

The hub is the sole external consumer, and 'check ../metaseed-hub before
renaming a public symbol' was an informal rule. This is that rule as a test:
the inventory in tests/hub_contract.py is generated from the hub's actual
imports (scripts/regenerate_hub_contract.py), and a rename or deletion of
anything on it turns metaseed's OWN CI red — before a release ships the
break to the hub.
"""

from __future__ import annotations

import importlib

import pytest

from tests.hub_contract import HUB_IMPORTS

_CASES = [
    (module, symbol)
    for module, symbols in sorted(HUB_IMPORTS.items())
    for symbol in symbols
] + [(module, None) for module, symbols in sorted(HUB_IMPORTS.items()) if not symbols]


def _resolves(module: str, symbol: str | None) -> bool:
    """Whether ``from module import symbol`` (or ``import module``) works."""
    imported = importlib.import_module(module)
    if symbol is None or hasattr(imported, symbol):
        return True
    # `from metaseed import adapters` imports a SUBMODULE, which is not an
    # attribute of the package until something imports it.
    try:
        importlib.import_module(f"{module}.{symbol}")
    except ModuleNotFoundError:
        return False
    return True


@pytest.mark.parametrize(
    ("module", "symbol"),
    _CASES,
    ids=[f"{m}.{s}" if s else m for m, s in _CASES],
)
def test_the_hub_used_symbol_resolves(module: str, symbol: str | None) -> None:
    assert _resolves(module, symbol), (
        f"metaseed-hub imports {symbol!r} from {module}; renaming or "
        "removing it breaks the hub. Change the hub first, then "
        "regenerate tests/hub_contract.py."
    )


def test_the_contract_names_the_hub_commit_it_was_read_from() -> None:
    """Read from a local hub branch, the contract dropped names the deployed
    hub still imported; it is read from the hub's ``origin/main`` and says
    which commit."""
    import re

    from tests import hub_contract

    assert re.fullmatch(r"[0-9a-f]{40}", getattr(hub_contract, "HUB_COMMIT", ""))


def test_the_script_reads_the_committed_hub_not_the_checked_out_files(tmp_path) -> None:
    import importlib.util
    import subprocess
    from pathlib import Path

    script = (
        Path(__file__).resolve().parents[1] / "scripts" / "regenerate_hub_contract.py"
    )
    spec = importlib.util.spec_from_file_location("regenerate_hub_contract", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    package = tmp_path / "src" / "metaseed_hub"
    package.mkdir(parents=True)
    source = package / "routes.py"
    source.write_text("from metaseed.specs import committed\n")

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(tmp_path), *args],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    git("init", "-q", "-b", "main")
    git("add", ".")
    git(
        "-c",
        "user.name=test",
        "-c",
        "user.email=test@example.org",
        "commit",
        "-qm",
        "c",
    )
    source.write_text("from metaseed.specs import on_a_branch\n")

    commit, imports = module.hub_imports_at(tmp_path, "main")

    assert imports == {"metaseed.specs": {"committed"}}
    assert commit == git("rev-parse", "main")


def test_the_check_names_what_the_committed_contract_misses() -> None:
    """A release compares the hub's imports with the contract (#699): any newer
    hub commit is fine, a missing or extra name is not."""
    import importlib.util
    from pathlib import Path

    script = (
        Path(__file__).resolve().parents[1] / "scripts" / "regenerate_hub_contract.py"
    )
    spec = importlib.util.spec_from_file_location("regenerate_hub_contract", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    committed = {"metaseed.specs": ["kept", "dropped"]}

    assert module.differences(committed, {"metaseed.specs": {"kept", "dropped"}}) == []
    assert module.differences(
        committed, {"metaseed.specs": {"kept", "added"}, "metaseed.dcat": {"new"}}
    ) == [
        "not in the contract: metaseed.dcat.new",
        "not in the contract: metaseed.specs.added",
        "no longer imported: metaseed.specs.dropped",
    ]
