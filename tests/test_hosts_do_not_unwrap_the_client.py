"""metaseed's own hosts do not unwrap a client to reach the engine (ADR 008, step 3).

`MetaseedClient.facade` and `MetaseedClient.from_facade` are deprecated: they
hand out, or wrap, the engine the client exists to hide. A host that reads a
helper or the profile through `client.facade` has bypassed every contract the
client states. The web UI still holds a facade in `AppState` and wraps it until
it moves to a client; its modules are listed here and leave the list as they
move. No new module may join it.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).parent.parent
SOURCES = [ROOT / "src" / "metaseed", *sorted((ROOT / "packages").glob("*/src"))]

#: The client itself, which defines both members.
DEFINES = {Path("src/metaseed/api/client.py")}

#: Hosts still unwrapping a client; each leaves as it moves to the client.
NOT_YET_MOVED = {
    Path("src/metaseed/session/datasets.py"),
    Path("src/metaseed/ui/routes/dcat.py"),
    Path("src/metaseed/ui/routes/import_export.py"),
    Path("packages/metaseed-seek/src/metaseed/seek/ui/routes.py"),
    Path("src/metaseed/workbook/export.py"),
}


def _unwraps_a_client(source: str) -> bool:
    """Whether the source calls ``from_facade`` or reads ``<client>.facade``."""
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Attribute):
            continue
        if node.attr == "from_facade":
            return True
        if node.attr == "facade" and "client" in ast.unparse(node.value).lower():
            return True
    return False


def _offenders() -> set[Path]:
    found = set()
    for source_root in SOURCES:
        for path in source_root.rglob("*.py"):
            relative = path.relative_to(ROOT)
            if relative not in DEFINES and _unwraps_a_client(path.read_text()):
                found.add(relative)
    return found


def test_no_host_outside_the_web_ui_unwraps_a_client() -> None:
    offenders = sorted(str(p) for p in _offenders() - NOT_YET_MOVED)
    assert not offenders, (
        f"{offenders} reach the engine through MetaseedClient.facade or "
        "from_facade. Ask the client: get_entity_schema, profile_spec, "
        "serialize (ADR 008)."
    )


def test_a_moved_host_leaves_the_list() -> None:
    stale = sorted(str(p) for p in NOT_YET_MOVED - _offenders())
    assert not stale, f"{stale} no longer unwrap a client; remove them from the list"
