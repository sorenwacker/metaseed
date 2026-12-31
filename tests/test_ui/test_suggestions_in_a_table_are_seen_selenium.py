"""The suggestions for a lookup in a form's table can be seen (261231).

Walking the SEEK tutorial, *leaf* typed into the Input of an Assay's only
AssayMaterial showed no suggestions: the list of Samples was drawn below the
cell, inside the table, and the table's scroll box cut it off. In the last
row of any table a lookup offered nothing that could be seen or clicked
(docs/guides/ontology-lookup.md, *Record lookups*).
"""

from __future__ import annotations

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

# The first suggestion's middle, and what the window shows there.
_WHAT_IS_SEEN = """
const item = arguments[0];
const r = item.getBoundingClientRect();
const x = r.left + r.width / 2, y = r.top + r.height / 2;
const seen = document.elementFromPoint(x, y);
return [Math.round(y), window.innerHeight, !!seen && item.contains(seen)];
"""


@pytest.fixture
def driver(tmp_path):
    """A browser on a server holding the MIAPPE 1.2 example."""
    port = free_port()
    with ui_server(port, tmp_path):
        options = Options()
        for arg in ("--headless=new", "--window-size=1400,900", "--no-sandbox"):
            options.add_argument(arg)
        browser = webdriver.Chrome(options=options)
        try:
            post(browser, f"http://127.0.0.1:{port}/load-example/miappe/1.2")
            yield browser
        finally:
            browser.quit()


def test_the_last_rows_suggestions_are_in_sight(driver) -> None:
    study = (
        By.XPATH,
        "//button[contains(@class,'btn-entity')][.//span[text()='Study']]",
    )
    WebDriverWait(driver, 15).until(ec.element_to_be_clickable(study)).click()
    # The cells of the observation units naming their biological material.
    cells = (
        By.XPATH,
        "//div[contains(@class,'inline-table-content')]"
        "//td[.//input[@data-lookup='BiologicalMaterial']]",
    )

    def last_shown(d):
        shown = [e for e in d.find_elements(*cells) if e.is_displayed()]
        return shown[-1] if shown else False

    td = WebDriverWait(driver, 15).until(last_shown)
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'})", td
    )
    named = td.find_element(By.CSS_SELECTOR, ".cell-display").text
    assert named, "the example's last observation unit names no material"

    td.click()
    cell = td.find_element(By.CSS_SELECTOR, "input[data-lookup]")
    WebDriverWait(driver, 5).until(ec.visibility_of(cell))
    # The click selected the cell's text; typing replaces it.
    cell.send_keys(named[:-1])
    item = WebDriverWait(driver, 10).until(
        ec.presence_of_element_located(
            (By.CSS_SELECTOR, ".autocomplete-dropdown .autocomplete-item")
        )
    )

    middle, height, in_sight = driver.execute_script(_WHAT_IS_SEEN, item)
    assert 0 <= middle <= height, (middle, height)
    assert in_sight, f"the suggestion at {middle} px is hidden by the table"
