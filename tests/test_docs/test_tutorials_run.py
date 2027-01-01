"""Every tutorial page runs as written (261126).

A tutorial of the library is a sequence of ``python`` blocks that build on each
other. The blocks of one page are executed in order in one namespace, so a
renamed method or a changed field fails here instead of on a reader's machine.

A tutorial of the web interface has no code to run. A browser test walks it
instead (``tests/test_ui/test_*_tutorial_selenium.py``, naming the page in
``SLUG``) and takes its screenshots (``SHOTS``); the page must show exactly
those, and they must exist (261231).

Each tutorial must also be in the site navigation, or MkDocs publishes it
unlinked.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
TUTORIALS = sorted((DOCS / "tutorials").glob("*.md"))
_FENCE = re.compile(r"```python\n(.*?)```", re.DOTALL)
_BOLD = re.compile(r"\*\*([^*]+)\*\*")
_IMAGE = re.compile(r"!\[[^\]]*\]\(\.\./images/tutorials/([^/)]+)/([^/)]+)\.png\)")


def _constants(path: Path) -> dict[str, object]:
    """The module-level literals of a test module, read without importing it."""
    found: dict[str, object] = {}
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id.isupper():
                try:
                    found[target.id] = ast.literal_eval(node.value)
                except ValueError:
                    continue
    return found


#: The browser walk of each web-interface tutorial, by the page it walks.
WALK_FILES = {
    str(constants["SLUG"]): walk
    for walk in sorted((ROOT / "tests/test_ui").glob("test_*_tutorial_selenium.py"))
    if "SLUG" in (constants := _constants(walk))
}
WALKS = {slug: _constants(walk) for slug, walk in WALK_FILES.items()}
CODE_TUTORIALS = [p for p in TUTORIALS if p.stem not in WALKS]


def test_there_are_tutorials() -> None:
    assert {p.name for p in TUTORIALS} >= {"client.md", "facade.md"}


def test_every_walk_names_a_tutorial() -> None:
    assert set(WALKS) <= {p.stem for p in TUTORIALS}, sorted(WALKS)


@pytest.mark.parametrize("slug", sorted(WALKS))
def test_a_walked_tutorial_shows_the_screenshots_its_walk_takes(slug: str) -> None:
    page = (DOCS / "tutorials" / f"{slug}.md").read_text()
    shown = [name for folder, name in _IMAGE.findall(page) if folder == slug]

    assert shown == list(WALKS[slug]["SHOTS"])
    missing = [
        name
        for name in shown
        if not (DOCS / "images/tutorials" / slug / f"{name}.png").is_file()
    ]
    assert not missing, f"run make tutorial-screenshots; missing: {missing}"


def _strings(path: Path) -> set[str]:
    """The string literals a module finds or checks things by.

    Its docstrings are left out, and so is its ``UNWALKED``, which names what
    the walk does not reach.
    """
    tree = ast.parse(path.read_text())
    ignored = {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "UNWALKED" for t in node.targets
        ):
            ignored |= {id(inner) for inner in ast.walk(node.value)}
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in ignored
    }


def _spelled(name: str, strings: set[str]) -> bool:
    """Whether a literal is ``name``, or quotes it, as an XPath does."""
    return any(s == name or f"'{name}'" in s or f'"{name}"' in s for s in strings)


@pytest.mark.parametrize("slug", sorted(WALKS))
def test_a_walk_finds_what_its_tutorial_names_by_that_name(slug: str) -> None:
    """Every name the page sets in bold is the walk's, or is said not to be walked.

    A walk that found a control by its test id passed while the control read
    otherwise than the page tells the reader to look for.
    """
    named = set(_BOLD.findall((DOCS / "tutorials" / f"{slug}.md").read_text()))
    strings = _strings(WALK_FILES[slug]) | _strings(
        ROOT / "tests/test_ui/tutorial_reader.py"
    )
    unwalked = dict(WALKS[slug].get("UNWALKED", {}))

    missing = sorted(n for n in named - set(unwalked) if not _spelled(n, strings))
    stale = sorted(n for n in unwalked if n not in named or _spelled(n, strings))
    assert not missing, (
        f"the walk of {slug} spells none of these names the page gives; find the "
        f"control by it (Reader.named, Reader.labelled) or list it in UNWALKED "
        f"with the reason: {missing}"
    )
    assert not stale, f"remove from UNWALKED, the page or the walk has moved: {stale}"


def test_the_rules_tutorial_has_a_rule_of_every_type() -> None:
    """The Builder's rule dialog offers no type the tutorial leaves out."""
    from fastapi.testclient import TestClient

    from metaseed.ui.app import create_app

    client = TestClient(create_app())
    client.post("/spec-builder/new")
    client.post("/spec-builder/validation-rule", data={"name": "probe"})
    form = client.get("/spec-builder/validation-rule/0").text
    select = form[form.index('id="rule-type-select"') :]
    offered = set(
        re.findall(
            r"<option[^>]*>([^<]+)</option>", select[: select.index("</select>")]
        )
    )

    walked = {rule[1] for rule in WALKS["your-own-standard"]["RULES"]}
    assert walked == offered


@pytest.mark.parametrize("page", CODE_TUTORIALS, ids=lambda p: p.name)
def test_tutorial_runs_in_order(
    page: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    blocks = _FENCE.findall(page.read_text())
    assert blocks, f"{page.name} has no python blocks"
    namespace: dict[str, object] = {"__name__": "__tutorial__"}
    for number, block in enumerate(blocks, start=1):
        try:
            exec(compile(block, f"{page.name}[block {number}]", "exec"), namespace)  # noqa: S102
        except Exception as exc:
            pytest.fail(f"{page.name}, block {number} failed: {exc!r}")


def test_every_tutorial_is_in_the_navigation() -> None:
    mkdocs = (DOCS.parent / "mkdocs.yml").read_text()
    missing = [
        f"tutorials/{p.name}"
        for p in TUTORIALS
        if not re.search(
            rf":\s*tutorials/{re.escape(p.name)}\s*$", mkdocs, re.MULTILINE
        )
    ]
    assert not missing, f"tutorials missing from the mkdocs nav: {missing}"
