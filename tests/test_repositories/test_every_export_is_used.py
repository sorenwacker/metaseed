"""Every name ``metaseed.repositories`` exports is used by production code (#813).

A file-backed entity repository, a spec-draft port with its in-memory adapter
and two helpers sat in the package for months with no caller outside their own
tests. Vulture never reported them because the package's ``__all__`` re-exports
them, and a re-export counts as a use.
"""

from __future__ import annotations

import re
from pathlib import Path

from metaseed import repositories

ROOT = Path(__file__).resolve().parents[2]

#: Exported for code outside this repository to implement, with the reason.
IMPLEMENTED_ELSEWHERE = {
    "AsyncDatasetRepository": "the port metaseed-hub's database storage implements",
}


def _production_sources() -> dict[Path, str]:
    """Every production module, without the package's ``__init__`` re-exports."""
    paths = [*ROOT.glob("src/metaseed/**/*.py"), *ROOT.glob("packages/*/src/**/*.py")]
    init = ROOT / "src" / "metaseed" / "repositories" / "__init__.py"
    return {path: path.read_text(encoding="utf-8") for path in paths if path != init}


def _used(name: str, sources: dict[Path, str]) -> bool:
    """Whether ``name`` appears in a module other than the one defining it.

    The defining module names its own class in docstrings, annotations and
    constructors, so it never counts as a caller.
    """
    definition = re.compile(rf"^(?:class|def) {re.escape(name)}\b", re.MULTILINE)
    reference = re.compile(rf"\b{re.escape(name)}\b")
    return any(
        reference.search(text) and not definition.search(text)
        for text in sources.values()
    )


def test_every_exported_name_has_a_production_caller() -> None:
    sources = _production_sources()
    unused = [
        name
        for name in repositories.__all__
        if name not in IMPLEMENTED_ELSEWHERE and not _used(name, sources)
    ]

    assert unused == [], (
        f"metaseed.repositories exports {unused}, which no production code uses: "
        "connect them or delete them"
    )


def test_the_check_sees_a_name_used_only_where_it_is_defined() -> None:
    sources = {
        Path(
            "a.py"
        ): 'class Lonely:\n    """A Lonely."""\n\n    def make(self) -> Lonely: ...\n',
        Path("b.py"): "x = 1\n",
    }

    assert not _used("Lonely", sources)
    assert _used("Lonely", {**sources, Path("c.py"): "Lonely()\n"})
