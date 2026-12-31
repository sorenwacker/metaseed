"""Tab in a lookup naming a record keeps the typed name and moves on (261231).

Walking the SEEK tutorial, *plant-02* typed into a Sample's *Input* and Tab
pressed before the suggestions appeared (they wait 300 ms) opened the search
dialog instead: the keys that followed went into the dialog, and the row's
next cells stayed empty. Tab opens the dialog from an empty cell, as its
placeholder says (docs/guides/ontology-lookup.md, *Keyboard Shortcuts*).
"""

from __future__ import annotations

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

PORT = free_port()
BASE_URL = f"http://127.0.0.1:{PORT}"

_ADD_INPUTS = """
var lookup = document.createElement('input');
lookup.className = 'lookup-input';
lookup.dataset.lookup = 'Study';
lookup.setAttribute('data-testid', 'probe-lookup');
var next = document.createElement('input');
next.setAttribute('data-testid', 'probe-next');
document.body.prepend(next);
document.body.prepend(lookup);
initLookupInputs(document);
"""


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    """The metaseed UI on its own port and data directory."""
    with ui_server(PORT, tmp_path_factory.mktemp("tab-lookup")) as proc:
        yield proc


@pytest.fixture
def page(server):
    """A dataset page, which loads lookup.js and the lookup dialog."""
    _ = server
    options = Options()
    for arg in ("--headless=new", "--window-size=1920,1200", "--no-sandbox"):
        options.add_argument(arg)
    driver = webdriver.Chrome(options=options)
    post(driver, f"{BASE_URL}/load-example/miappe/1.2")
    driver.get(f"{BASE_URL}/dataset/miappe-1_2-example/edit")
    WebDriverWait(driver, 10).until(
        lambda d: d.execute_script("return typeof initLookupInputs === 'function'")
    )
    driver.execute_script(_ADD_INPUTS)
    yield driver
    driver.quit()


def _dialog_shown(driver) -> bool:
    return driver.find_element(By.ID, "lookup-modal").is_displayed()


def _focused(driver) -> str:
    return driver.execute_script(
        "return document.activeElement.getAttribute('data-testid')"
    )


def test_tab_after_a_typed_name_moves_on_with_it(page) -> None:
    lookup = page.find_element(By.CSS_SELECTOR, '[data-testid="probe-lookup"]')
    lookup.click()
    # Typed and tabbed at once, before the suggestions' 300 ms wait is over.
    lookup.send_keys("plant-02" + Keys.TAB)

    assert _focused(page) == "probe-next"
    assert lookup.get_attribute("value") == "plant-02"
    assert not _dialog_shown(page)


def test_tab_in_an_empty_lookup_opens_the_search(page) -> None:
    lookup = page.find_element(By.CSS_SELECTOR, '[data-testid="probe-lookup"]')
    lookup.click()
    lookup.send_keys(Keys.TAB)

    assert WebDriverWait(page, 5).until(_dialog_shown)
