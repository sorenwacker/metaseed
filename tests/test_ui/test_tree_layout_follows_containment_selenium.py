"""The hierarchical layout is the containment tree; references are drawn over it.

Laying out by every edge pulled a referenced node out of its subtree: vis.js's
directed sort ranks nodes by all edges, so a dashed reference from a Sample to
a Source decided the Source's row and column. Only parent-child edges place a
node now. The records a parent holds that hold nothing stand in one stack, five
to a column: side by side, the MIAPPE example's study was 28 records wide. See
docs/guides/embedding-the-graph.md.
"""

from __future__ import annotations

import math
import time

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

PORT = free_port()
BASE_URL = f"http://127.0.0.1:{PORT}"


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    """The metaseed UI on its own port and data directory."""
    with ui_server(PORT, tmp_path_factory.mktemp("tree-layout")) as proc:
        yield proc


@pytest.fixture
def browser(server):
    """Headless Chrome pointed at this module's server."""
    _ = server
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1920,1200")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    driver = webdriver.Chrome(options=options)
    driver.implicitly_wait(5)
    yield driver
    driver.quit()


#: Each node's position, tree depth and containment parent.
_LAYOUT = """
var out = {};
graphData.nodes.get().forEach(function(n) {
    var b = graphNetwork.body.nodes[n.id];
    out[String(n.id)] = {x: b.x, y: b.y, level: n.level, parent: null};
});
graphData.edges.get().forEach(function(e) {
    if (!e.dashes && out[String(e.to)]) out[String(e.to)].parent = String(e.from);
});
return out;
"""

#: The free layout's controls, which act on the physics simulation.
_PHYSICS_CONTROLS = (
    "graph-physics-btn",
    "graph-spacing",
    "graph-repulsion",
    "graph-gravity",
)


def _hierarchical(driver, example: str = "isa/1.0") -> dict:
    post(driver, f"{BASE_URL}/load-example/{example}")
    name = example.replace("/", "-").replace(".", "_")
    driver.get(f"{BASE_URL}/dataset/{name}-example/edit")
    if "hidden" in driver.find_element(By.ID, "graph-container").get_attribute("class"):
        driver.find_element(By.CSS_SELECTOR, "[data-testid='btn-view-graph']").click()
    WebDriverWait(driver, 10).until(
        lambda d: d.execute_script(
            "return typeof graphNetwork !== 'undefined' && graphNetwork"
            " && graphData.nodes.length > 0;"
        )
    )
    assert driver.execute_script(
        "return graphData.edges.get().some(function(e) { return e.dashes; });"
    ), "the example needs a reference edge for this test to mean anything"
    driver.find_element(By.ID, "graph-layout-btn").click()
    time.sleep(1)
    return driver.execute_script(_LAYOUT)


def _holders(layout: dict) -> set[str]:
    """The records that hold at least one record."""
    return {n["parent"] for n in layout.values() if n["parent"]}


def test_a_row_is_a_tree_depth(browser) -> None:
    layout = _hierarchical(browser)
    holders = _holders(layout)
    rows: dict[int, set[float]] = {}
    for i, node in layout.items():
        if i in holders:
            rows.setdefault(node["level"], set()).add(round(node["y"]))
    assert all(len(ys) == 1 for ys in rows.values()), rows
    ordered = [next(iter(rows[level])) for level in sorted(rows)]
    assert ordered == sorted(ordered), "a deeper record sits above a shallower one"
    above = [
        i
        for i, n in layout.items()
        if n["parent"] and n["y"] <= layout[n["parent"]]["y"]
    ]
    assert not above, f"records drawn level with or above their holder: {above[:3]}"


def test_a_subtree_keeps_its_own_columns(browser) -> None:
    layout = _hierarchical(browser)
    holders = _holders(layout)
    span = {i: [n["x"], n["x"]] for i, n in layout.items()}
    for i in sorted(layout, key=lambda i: -layout[i]["level"]):
        parent = layout[i]["parent"]
        if parent:
            span[parent][0] = min(span[parent][0], span[i][0])
            span[parent][1] = max(span[parent][1], span[i][1])
    # A parent's stack of records that hold nothing counts as one block.
    blocks: dict[str, list[list[float]]] = {}
    stacks: dict[str, list[float]] = {}
    for i, n in layout.items():
        if i in holders:
            blocks.setdefault(n["parent"] or "", []).append(span[i])
        elif n["parent"]:
            stack = stacks.setdefault(n["parent"], [n["x"], n["x"]])
            stack[0], stack[1] = min(stack[0], n["x"]), max(stack[1], n["x"])
    for parent, stack in stacks.items():
        blocks.setdefault(parent, []).append(stack)
    overlapping = [
        (a, b)
        for group in blocks.values()
        for k, a in enumerate(group)
        for b in group[k + 1 :]
        if a[0] <= b[1] and b[0] <= a[1]
    ]
    assert not overlapping, (
        f"a subtree shares columns with a sibling or the stack: {overlapping[:3]}"
    )


def test_records_that_hold_nothing_stack_five_to_a_column(browser) -> None:
    layout = _hierarchical(browser, "miappe/1.2")
    holders = _holders(layout)
    stacks: dict[str, list[dict]] = {}
    for i, n in layout.items():
        if n["parent"] and i not in holders:
            stacks.setdefault(n["parent"], []).append(n)
    assert max(len(s) for s in stacks.values()) > 5, (
        "the example needs a stack that wraps"
    )
    for parent, stack in stacks.items():
        columns: dict[float, int] = {}
        for n in stack:
            columns[round(n["x"])] = columns.get(round(n["x"]), 0) + 1
        assert len(columns) == math.ceil(len(stack) / 5), (parent, columns)
        assert max(columns.values()) <= 5, (parent, columns)


def _enabled(driver) -> dict[str, bool]:
    return {
        i: driver.find_element(By.ID, i).is_enabled()
        for i in (*_PHYSICS_CONTROLS, "graph-edge-width")
    }


def test_the_free_layouts_controls_rest_while_the_tree_is_shown(browser) -> None:
    _hierarchical(browser)
    assert _enabled(browser) == {
        **dict.fromkeys(_PHYSICS_CONTROLS, False),
        "graph-edge-width": True,
    }

    browser.find_element(By.ID, "graph-layout-btn").click()
    assert _enabled(browser) == {
        **dict.fromkeys(_PHYSICS_CONTROLS, True),
        "graph-edge-width": True,
    }
