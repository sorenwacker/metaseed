"""Data reaches the web page as text, never as markup or code (#722).

The Validate panel concatenated a record's label and its messages into
``innerHTML``; a dataset whose identifier held ``<img onerror=...>`` ran script
in the user's session, which can call every route the user can. The same
shape sat in the dataset list, the graph legend, the notes preview, the
explorer's notifications and in templates that wrote a name into an inline
event handler. See docs/architecture/ui-helpers.md, "Data in the page".
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

import metaseed.ui as ui_package
from tests.test_ui.browser_page import post_json, wait_for

UI = Path(ui_package.__file__).parent
SCRIPTS = UI / "static" / "js"
TEMPLATES = UI / "templates"
ESCAPE_JS = SCRIPTS / "escape.js"

# The pages that load scripts of their own, each of which must load escape.js
# before any other script of metaseed's.
PAGES = [
    "base.html",
    "spec_builder/frame.html",
    "spec_builder/start.html",
    "explore/index.html",
]


def _sources() -> list[Path]:
    return sorted(SCRIPTS.glob("*.js")) + sorted(TEMPLATES.rglob("*.html"))


def test_escape_html_is_defined_once() -> None:
    definitions = [
        f"{path.relative_to(UI)}:{n}"
        for path in _sources()
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"function\s+escapeHtml\b|\bescapeHtml\s*=", line)
    ]

    assert len(definitions) == 1, definitions
    assert definitions[0].startswith("static/js/escape.js:"), definitions


@pytest.mark.parametrize("template", PAGES)
def test_every_page_loads_escape_js_before_its_scripts(template) -> None:
    text = (TEMPLATES / template).read_text(encoding="utf-8")
    ours = re.findall(
        r'src="\{\{ (?:base_url \}\}/static|static_url \}\})/js/([a-z-]+\.js)', text
    )

    assert ours and ours[0] == "escape.js", ours


def test_no_template_writes_a_value_into_an_event_handler() -> None:
    found = [
        f"{path.relative_to(TEMPLATES)}:{n}"
        for path in sorted(TEMPLATES.rglob("*.html"))
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"\son[a-z]+=\"[^\"]*\{\{", line)
    ]

    assert found == []


class _InlineScripts(HTMLParser):
    """The text of every ``<script>`` without ``src``, with its first line.

    The parser reads tags as a browser does (any case, any spacing), which a
    pattern over the text did not.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.scripts: list[tuple[int, str]] = []
        self._inline = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._inline = tag == "script" and not any(name == "src" for name, _ in attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._inline = False

    def handle_data(self, data: str) -> None:
        if self._inline:
            self.scripts.append((self.getpos()[0], data))


def test_a_value_in_an_inline_script_is_json() -> None:
    """``"{{ name }}"`` in a script is HTML-escaped, which a script never decodes."""
    found = []
    for path in sorted(TEMPLATES.rglob("*.html")):
        parser = _InlineScripts()
        parser.feed(path.read_text(encoding="utf-8"))
        found.extend(
            f"{path.relative_to(TEMPLATES)}:{line + body[: v.start()].count(chr(10))}"
            for line, body in parser.scripts
            for v in re.finditer(r"\{\{(.*?)\}\}", body)
            if "tojson" not in v.group(1)
        )

    assert found == []


def test_no_script_concatenates_a_value_into_an_event_handler() -> None:
    """``'onclick="f(\\'' + name + '\\')"'``: escaping cannot make that safe."""
    handler = re.compile(r"on[a-z]+=\\?[\"'][^\"']*\(\\?'\s*['\"]?\s*\+")
    found = [
        f"{path.relative_to(UI)}:{n}"
        for path in _sources()
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if handler.search(line)
    ]

    assert found == []


_NODE = shutil.which("node")


@pytest.mark.skipif(_NODE is None, reason="needs Node to run the page's script")
def test_escape_js_makes_values_safe_text_and_urls() -> None:
    script = (
        ESCAPE_JS.read_text(encoding="utf-8")
        + """
const out = {
    text: escapeHtml(`<img src=x onerror="a('b')">&`),
    none: escapeHtml(null),
    number: escapeHtml(3),
    https: safeUrl("https://example.org/a?b=1"),
    mailto: safeUrl("mailto:someone@example.org"),
    script: safeUrl("javascript:alert(1)"),
    spaced: safeUrl("  JavaScript:alert(1)"),
    data: safeUrl("data:text/html,x"),
    relative: safeUrl("notes.md"),
};
process.stdout.write(JSON.stringify(out));
"""
    )
    result = subprocess.run(
        [_NODE, "-e", script], capture_output=True, text=True, check=True
    )
    out = json.loads(result.stdout)

    assert out["text"] == "&lt;img src=x onerror=&quot;a(&#39;b&#39;)&quot;&gt;&amp;"
    assert out["none"] == ""
    assert out["number"] == "3"
    assert out["https"] == "https://example.org/a?b=1"
    assert out["mailto"] == "mailto:someone@example.org"
    assert out["script"] == "#"
    assert out["spaced"] == "#"
    assert out["data"] == "#"
    assert out["relative"] == "#"


PAYLOAD = "<img src=x onerror=\"document.title='INJECTED'\">"


@pytest.mark.selenium
def test_a_payload_in_a_record_shows_as_text_in_the_validate_panel(
    page, tmp_path
) -> None:
    driver, base = page
    (tmp_path / "datasets").mkdir(exist_ok=True)
    (tmp_path / "datasets" / "test-payload.json").write_text(
        json.dumps(
            {
                "name": "test-payload",
                "profile": "miappe",
                "version": "1.2",
                # The identifier is the record's label; it is also invalid, so
                # the record is listed with its messages.
                "entities": [
                    {"_type": "Investigation", "_node_id": "n1", "unique_id": PAYLOAD}
                ],
            }
        )
    )
    post_json(base + "/api/datasets/load", {"name": "test-payload"})
    driver.get(base + "/")
    wait_for(driver, "return typeof validateDataset === 'function'")

    driver.execute_script("validateDataset()")
    panel = wait_for(
        driver,
        "const r = document.getElementById('validation-results');"
        "return r && r.textContent.includes('Investigation') && r;",
    )

    assert driver.title != "INJECTED"
    assert panel.find_elements("css selector", "img") == []
    assert PAYLOAD in panel.text


@pytest.mark.selenium
def test_a_notes_link_cannot_carry_script(page) -> None:
    driver, base = page
    driver.get(base + "/spec-builder/")
    driver.execute_script(
        "return fetch(arguments[0], {method: 'POST'})", base + "/spec-builder/new"
    )
    driver.get(base + "/spec-builder/")
    notes = (
        "[run](javascript:document.title='INJECTED')\n\n"
        "[hover](https://example.org/\" onmouseover=\"document.title='INJECTED')"
    )
    # htmx inserts the notes panel's textarea before its script defines
    # updateNotesPreview; under load the test ran between the two.
    wait_for(
        driver,
        "return document.getElementById('notes-textarea')"
        " && typeof updateNotesPreview === 'function'",
    )
    driver.execute_script(
        "const t = document.getElementById('notes-textarea'); t.value = arguments[0];"
        "updateNotesPreview();",
        notes,
    )
    preview = driver.find_element("id", "notes-preview-content")

    hrefs = [a.get_attribute("href") for a in preview.find_elements("tag name", "a")]
    handlers = driver.execute_script(
        "return [...arguments[0].querySelectorAll('*')].flatMap("
        "e => [...e.attributes].map(a => a.name)).filter(n => n.startsWith('on'))",
        preview,
    )
    assert not any(h and h.lower().startswith("javascript:") for h in hrefs), hrefs
    assert handlers == []
