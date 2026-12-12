"""The docs credit no dataset storage class to metaseed-hub.

The dataset repository page presented a ``DatabaseDatasetRepository`` as the
hub's storage, in its diagram and in a class whose docstring named the hub. No
such class exists: the hub stores datasets on its own models (#479). A class
the docs show is credited to the hub only if the hub has it, and this
repository cannot see the hub's code, so it is credited to no one.
"""

from __future__ import annotations

import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / "docs"

#: A repository class whose docstring names the hub, or a diagram node that does.
_CREDITED = (
    re.compile(
        r'class \w*Repository\w*\([^)]*\):\s*\n\s*"""[^"]*metaseed-hub', re.IGNORECASE
    ),
    re.compile(r"\[\w*Repository\w*\s*-\s*Hub\]", re.IGNORECASE),
)


def test_no_page_credits_a_repository_class_to_the_hub() -> None:
    credited = [
        f"{page.relative_to(DOCS)}: {match.group(0).splitlines()[0]}"
        for page in sorted(DOCS.rglob("*.md"))
        for pattern in _CREDITED
        for match in pattern.finditer(page.read_text())
    ]
    assert not credited, credited
