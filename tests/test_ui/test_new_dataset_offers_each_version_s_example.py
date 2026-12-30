"""Each version on a New Dataset card offers its own example, or none.

metaseed-hub listed the standards with code of its own and showed With Example
for whichever version was chosen when only the latest had one. Both pages now
draw the versions with one macro, which tells each version's buttons whether
that version ships an example. See docs/architecture/ui-helpers.md,
*Choosing a standard*.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient
from jinja2 import Environment, FileSystemLoader

from metaseed.examples import example_exists
from metaseed.session.state import AppState
from metaseed.ui.app import TEMPLATES_DIR, create_app

_CALL = """{% from "components/version_choices.html" import version_choices %}
{%- call(version, has_example, is_latest) version_choices(profile) -%}
[{{ version }} example={{ has_example }} latest={{ is_latest }}]
{%- endcall %}"""


def test_each_version_is_told_whether_it_has_an_example() -> None:
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=True)
    profile = {
        "name": "test-standard",
        "versions": ["2.0", "1.1", "1.0"],
        "latest_version": "2.0",
        "example_versions": ["1.1"],
    }

    html = env.from_string(_CALL).render(profile=profile)

    latest, older = html.split('<details class="profile-older-versions">')
    assert "[2.0 example=False latest=True]" in latest
    assert "[1.1 example=True latest=False]" in older
    assert "[1.0 example=False latest=False]" in older


def test_the_page_offers_an_example_exactly_where_a_version_has_one() -> None:
    page = TestClient(create_app(AppState())).get("/new-dataset").text
    offered = set(re.findall(r'data-testid="example-([\w-]+)-v([\d.]+)"', page))
    started = set(re.findall(r'data-testid="profile-([\w-]+)-v([\d.]+)"', page))

    assert started, "the page offers no version"
    assert offered == {(p, v) for p, v in started if example_exists(p, v)}
