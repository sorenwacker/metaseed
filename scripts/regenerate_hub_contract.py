"""Regenerate the hub-contract inventory from metaseed-hub's main branch.

The hub is metaseed's sole external consumer, and the rule 'check the hub
before renaming a public symbol' was informal. This script freezes what the
hub imports into tests/hub_contract.py; the contract test resolves every
entry, so a rename that would break the hub turns metaseed's own CI red
before a release (#70).

The hub is read at a git ref, ``origin/main`` unless another is given, never
from the files checked out: a contract read from a local branch dropped names
the deployed hub still imported. Fetch the hub first.

Usage:
    uv run python scripts/regenerate_hub_contract.py [path-to-metaseed-hub] [ref]
"""

from __future__ import annotations

import argparse
import ast
import subprocess
from pathlib import Path

#: Where the hub's package lives inside its repository.
HUB_PACKAGE = "src/metaseed_hub"


def _git(hub: Path, *args: str) -> str:
    """Run git in the hub checkout and return its output."""
    return subprocess.run(  # noqa: S603 - git with arguments this script builds
        ["git", "-C", str(hub), *args],  # noqa: S607 - git from the developer's PATH
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _metaseed_imports(source: str, filename: str) -> dict[str, set[str]]:
    """Map metaseed module path -> symbols one hub module imports from it."""
    imports: dict[str, set[str]] = {}
    for node in ast.walk(ast.parse(source, filename=filename)):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module == "metaseed" or node.module.startswith("metaseed."):
                names = imports.setdefault(node.module, set())
                names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "metaseed" or alias.name.startswith("metaseed."):
                    imports.setdefault(alias.name, set())
    return imports


def hub_imports_at(hub: Path, ref: str) -> tuple[str, dict[str, set[str]]]:
    """The commit ``ref`` names in the hub, and what the hub imports from metaseed there.

    Args:
        hub: A metaseed-hub checkout.
        ref: The git ref to read, such as ``origin/main``.

    Returns:
        The full commit hash, and a map of metaseed module path to the
        symbols imported from it.
    """
    commit = _git(hub, "rev-parse", "--verify", f"{ref}^{{commit}}").strip()
    paths = _git(hub, "ls-tree", "-r", "--name-only", commit, "--", HUB_PACKAGE).split()
    imports: dict[str, set[str]] = {}
    for path in sorted(p for p in paths if p.endswith(".py")):
        found = _metaseed_imports(_git(hub, "show", f"{commit}:{path}"), path)
        for module, names in found.items():
            imports.setdefault(module, set()).update(names)
    return commit, imports


CONTRACT = Path(__file__).parent.parent / "tests" / "hub_contract.py"


def differences(
    committed: dict[str, list[str]], imports: dict[str, set[str]]
) -> list[str]:
    """What the contract lacks, then what it lists that the hub no longer imports.

    Args:
        committed: ``HUB_IMPORTS`` as the contract file holds it.
        imports: What the hub imports now, as :func:`hub_imports_at` reads it.

    Returns:
        One line per name, empty when the two agree.
    """
    listed = {
        f"{module}.{name}" for module, names in committed.items() for name in names
    }
    found = {f"{module}.{name}" for module, names in imports.items() for name in names}
    return [f"not in the contract: {name}" for name in sorted(found - listed)] + [
        f"no longer imported: {name}" for name in sorted(listed - found)
    ]


def _committed_imports() -> dict[str, list[str]]:
    """``HUB_IMPORTS`` from the committed contract file, without importing tests."""
    tree = ast.parse(CONTRACT.read_text(encoding="utf-8"))
    for node in tree.body:
        if (
            isinstance(node, ast.AnnAssign)
            and getattr(node.target, "id", "") == "HUB_IMPORTS"
        ):
            value: dict[str, list[str]] = ast.literal_eval(node.value)  # type: ignore[arg-type]
            return value
    raise SystemExit(f"{CONTRACT} holds no HUB_IMPORTS")


def main() -> None:
    """Write tests/hub_contract.py from the hub's ``origin/main`` (or the ref given).

    With ``--check``, write nothing: compare the hub's imports with the
    committed contract and exit 1, listing the names, when they differ. A
    release runs this (#699); the hub commit the file names may be older.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("hub", nargs="?", default="../metaseed-hub", type=Path)
    parser.add_argument("ref", nargs="?", default="origin/main")
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare with the committed contract, write nothing",
    )
    arguments = parser.parse_args()
    hub, ref = arguments.hub, arguments.ref
    if not (hub / ".git").exists():
        raise SystemExit(f"not a metaseed-hub checkout: {hub}")

    commit, imports = hub_imports_at(hub, ref)
    if arguments.check:
        stale = differences(_committed_imports(), imports)
        if stale:
            print(f"tests/hub_contract.py is stale against hub {commit[:12]}:")
            print("\n".join(f"  {line}" for line in stale))
            print("Run scripts/regenerate_hub_contract.py and commit the result.")
            raise SystemExit(1)
        print(f"tests/hub_contract.py matches hub {commit[:12]}")
        return
    out = CONTRACT
    lines = [
        '"""What metaseed-hub imports from metaseed — the frozen consumer contract.',
        "",
        "GENERATED by scripts/regenerate_hub_contract.py from the hub's main branch",
        "at HUB_COMMIT; do not edit by hand. Regenerate after the hub merges a change",
        "that adopts new metaseed surface. The contract test resolves every entry, so",
        "renaming or deleting any of these breaks metaseed's own CI rather than the",
        "hub's next upgrade (#70).",
        '"""',
        "",
        f'HUB_COMMIT = "{commit}"',
        "",
        "HUB_IMPORTS: dict[str, list[str]] = {",
    ]
    for module in sorted(imports):
        symbols = ", ".join(f'"{symbol}"' for symbol in sorted(imports[module]))
        lines.append(f'    "{module}": [{symbols}],')
    lines.append("}")
    out.write_text("\n".join(lines) + "\n")
    subprocess.run(["ruff", "format", "--quiet", str(out)], check=True)  # noqa: S603, S607 - the project's formatter on the file just written
    total = sum(len(v) for v in imports.values())
    print(f"{out}: hub {commit[:12]}, {len(imports)} modules, {total} symbols")


if __name__ == "__main__":
    main()
