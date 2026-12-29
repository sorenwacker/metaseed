"""On New Dataset, a version button says it starts a dataset (quickstart.md).

The buttons read "v1.2 (latest)" and looked like tags, though a click started
a dataset of that version. A standard with several versions listed every one
as a full row; the SEEK-ready template's five took more room than any other
card. The latest is offered first; earlier ones are under "Older versions".
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def _card(html: str, profile: str) -> str:
    start = html.index(f'data-testid="profile-{profile}-v')
    card_start = html.rindex('<div class="profile-option-container">', 0, start)
    end = html.find('<div class="profile-option-container">', start)
    return html[card_start : end if end != -1 else len(html)]


def _new_dataset_page() -> str:
    return TestClient(create_app(AppState())).get("/new-dataset").text


def test_the_latest_version_button_says_it_starts_a_dataset() -> None:
    card = _card(_new_dataset_page(), "miappe")

    button = re.search(r'data-testid="profile-miappe-v1\.2">\s*([^<]+?)\s*<', card)
    assert button and button.group(1) == "Start v1.2"


def test_older_versions_are_under_a_disclosure() -> None:
    card = _card(_new_dataset_page(), "miappe")

    older = card.split('<details class="profile-older-versions">')[1].split(
        "</details>"
    )[0]
    assert "<summary>Older versions</summary>" in older
    assert 'data-testid="profile-miappe-v1.1"' in older
    assert 'data-testid="profile-miappe-v1.2"' not in older
