"""A dropdown table cell is worked with the keyboard as a text cell is (#539).

The arrow keys change the choice in place, Tab moves on and sends the value,
Escape restores the value the cell had. See docs/architecture/ui-helpers.md.
"""

from __future__ import annotations

import os

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import Select, WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

CELL = '[data-testid="cell-0-growth_facility_type"]'
DISPLAY = '[data-testid="cell-display-0-growth_facility_type"]'


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    port = free_port()
    env = {
        **os.environ,
        "METASEED_DATASETS_DIR": str(tmp_path_factory.mktemp("dropdown-cell")),
    }
    with ui_server(port, env):
        yield f"http://127.0.0.1:{port}"


@pytest.fixture
def table(base_url):
    """The Investigation's Study table, as the nested-table view shows it."""
    options = Options()
    for arg in ("--headless=new", "--window-size=1920,1200", "--no-sandbox"):
        options.add_argument(arg)
    driver = webdriver.Chrome(options=options)
    wait = WebDriverWait(driver, 10)
    post(driver, f"{base_url}/load-example/miappe/1.2")
    wait.until(
        ec.element_to_be_clickable(
            (
                By.XPATH,
                "//button[contains(@class,'btn-entity')][.//span[text()='Investigation']]",
            )
        )
    ).click()
    wait.until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, '[data-testid="inline-table-studies"]')
        )
    )
    driver.execute_script(
        "htmx.ajax('GET', BASE_URL + '/table/Investigation/studies', "
        "{target: '#main', swap: 'innerHTML'});"
    )
    wait.until(ec.visibility_of_element_located((By.CSS_SELECTOR, DISPLAY)))
    yield driver
    driver.quit()


def _activate(driver) -> object:
    driver.find_element(By.CSS_SELECTOR, DISPLAY).click()
    return WebDriverWait(driver, 5).until(
        ec.visibility_of_element_located((By.CSS_SELECTOR, CELL))
    )


def test_the_arrow_keys_change_the_choice_and_tab_sends_it(table) -> None:
    cell = _activate(table)
    assert Select(cell).first_selected_option.get_attribute("value") == "field"

    cell.send_keys(Keys.ARROW_DOWN)
    assert Select(cell).first_selected_option.get_attribute("value") == "greenhouse"
    cell.send_keys(Keys.TAB)

    WebDriverWait(table, 5).until(
        lambda d: d.find_element(By.CSS_SELECTOR, DISPLAY).text == "greenhouse"
    )
    active = table.switch_to.active_element
    assert active.get_attribute("data-testid") != "cell-0-growth_facility_type"
    assert "cell-0-" in (active.get_attribute("data-testid") or "")

    # The value reached the server: the table rendered again shows it chosen.
    table.execute_script(
        "htmx.ajax('GET', BASE_URL + '/table/Investigation/studies', "
        "{target: '#main', swap: 'innerHTML'});"
    )
    WebDriverWait(table, 5).until(ec.staleness_of(active))
    stored = table.find_element(By.CSS_SELECTOR, CELL)
    assert Select(stored).first_selected_option.get_attribute("value") == "greenhouse"


def test_escape_restores_the_value_the_cell_had(table) -> None:
    cell = _activate(table)
    before = Select(cell).first_selected_option.get_attribute("value")

    cell.send_keys(Keys.ARROW_DOWN)
    cell.send_keys(Keys.ESCAPE)

    WebDriverWait(table, 5).until(
        lambda d: d.find_element(By.CSS_SELECTOR, DISPLAY).is_displayed()
    )
    assert table.find_element(By.CSS_SELECTOR, DISPLAY).text == before


_PASTE = """
var data = new DataTransfer();
data.setData('text', arguments[1]);
arguments[0].dispatchEvent(new ClipboardEvent('paste', {
    clipboardData: data, bubbles: true, cancelable: true
}));
"""


def test_a_pasted_value_outside_the_list_is_kept_and_marked(table) -> None:
    cell = _activate(table)

    table.execute_script(_PASTE, cell, "rooftop\tTest Study pasted\n")

    chosen = Select(table.find_element(By.CSS_SELECTOR, CELL)).first_selected_option
    assert chosen.get_attribute("value") == "rooftop"
    assert chosen.get_attribute("textContent") == "rooftop (not allowed)"
