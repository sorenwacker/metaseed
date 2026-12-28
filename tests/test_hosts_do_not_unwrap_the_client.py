"""metaseed's own hosts do not unwrap a client to reach the engine (ADR 008, step 3).

`MetaseedClient.facade` and `MetaseedClient.from_facade` are deprecated: they
hand out, or wrap, the engine the client exists to hide. A host that reads a
helper or the profile through `client.facade` has bypassed every contract the
client states. Unlike tests/test_hosts_reach_the_engine_through_the_client.py,
this also covers `metaseed.facade`, which may use the engine but not unwrap a
client.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).parent.parent
SOURCES = [ROOT / "src" / "metaseed", *sorted((ROOT / "packages").glob("*/src"))]

#: The client itself, which defines both members.
DEFINES = {Path("src/metaseed/api/client.py")}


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


def test_no_host_unwraps_a_client() -> None:
    offenders = sorted(str(p) for p in _offenders())
    assert not offenders, (
        f"{offenders} reach the engine through MetaseedClient.facade or "
        "from_facade. Ask the client: get_entity_schema, profile_spec, "
        "serialize (ADR 008)."
    )
