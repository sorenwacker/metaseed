"""Every download names its file through one header function (#863).

A download's name holds the user's text: a profile name, a dataset name, a
record's ``unique_id``. Written into ``Content-Disposition`` unchanged, a quote
in it ended the ``filename`` parameter and let the text add a ``filename*`` of
its own, which a browser prefers.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from metaseed.facade import ProfileFacade
from metaseed.session.state import AppState
from metaseed.ui.app import create_app

EVIL = "x\"; filename*=UTF-8''evil.html"


@pytest.mark.parametrize(
    ("given", "named"),
    [
        (f"{EVIL}.md", "x-filename-UTF-8-evil.html.md"),
        ("a\r\nX-Injected: yes.yaml", "a-X-Injected-yes.yaml"),
        ("Müller study.xlsx", "M-ller-study.xlsx"),
        ("miappe-1-2.linkml.yaml", "miappe-1-2.linkml.yaml"),
        ('my "draft"-1.2.md', "my-draft-1.2.md"),
        ("a--b.yaml", "a--b.yaml"),
        ('"";', "download"),
    ],
)
def test_the_header_names_the_file_with_safe_characters_only(
    given: str, named: str
) -> None:
    from metaseed.web.downloads import attachment_headers

    assert attachment_headers(given) == {
        "Content-Disposition": f'attachment; filename="{named}"'
    }


def test_a_record_identifier_cannot_add_a_header_parameter() -> None:
    state = AppState()
    state.facade = ProfileFacade("miappe", "1.2")
    state.profile, state.version = state.facade.profile, state.facade.version
    state.add_node(
        "Investigation", {"unique_id": EVIL, "title": "T"}, skip_validation=True
    )

    response = TestClient(create_app(state), base_url="http://127.0.0.1").get("/export")

    disposition = response.headers["content-disposition"]
    assert "filename*" not in disposition
    assert disposition.count('"') == 2, disposition


ROOTS = [
    Path(__file__).resolve().parents[2] / "src" / "metaseed",
    *sorted((Path(__file__).resolve().parents[2] / "packages").glob("*/src")),
]
HEADER_MODULE = ROOTS[0] / "web" / "downloads.py"


def test_no_route_writes_the_download_header_itself() -> None:
    offenders = [
        f"{path}:{number}"
        for root in ROOTS
        for path in sorted(root.rglob("*.py"))
        if path != HEADER_MODULE
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if "Content-Disposition" in line
    ]

    assert offenders == [], (
        "use metaseed.web.downloads.attachment_headers: " + ", ".join(offenders)
    )
