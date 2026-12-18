"""An inline table's rows and its parent keep their own values (#604).

The inline tables sat inside their parent's ``<form>``. htmx adds the enclosing
form's inputs to a POST, so a cell's request held every row's inputs and the
server stored the last row's values in the edited row; saving the form stored
the last row's values in the parent. See docs/architecture/ui-helpers.md.
"""

from __future__ import annotations

import re

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

_STORED = """
var done = arguments[arguments.length - 1];
fetch(BASE_URL + '/table/Investigation/studies')
    .then(function(r) { return r.text(); }).then(done);
"""


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    port = free_port()
    with ui_server(port, tmp_path_factory.mktemp("inline-cell-value")):
        yield f"http://127.0.0.1:{port}"


@pytest.fixture
def form(base_url):
    """The Investigation form, with its studies table grown to two rows."""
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
                "//button[contains(@class,'btn-entity')]"
                "[.//span[text()='Investigation']]",
            )
        )
    ).click()
    add_row = wait.until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, '[data-testid="inline-add-row-studies"]')
        )
    )
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});", add_row
    )
    wait.until(ec.element_to_be_clickable(add_row)).click()
    wait.until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, '[data-testid="cell-display-studies-1-title"]')
        )
    )
    yield driver
    driver.quit()


def _stored(driver, column: str) -> list[str]:
    """Each stored row's value of ``column``, as the server renders the table."""
    html = driver.execute_async_script(_STORED)
    return re.findall(rf'name="{column}"\s+value="([^"]*)"', html)


def _edit(driver, row: int, column: str, value: str) -> None:
    located = (By.CSS_SELECTOR, f'[data-testid="cell-display-studies-{row}-{column}"]')
    display = WebDriverWait(driver, 10).until(ec.visibility_of_element_located(located))
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});", display
    )
    WebDriverWait(driver, 10).until(ec.element_to_be_clickable(located)).click()
    cell = WebDriverWait(driver, 5).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, f'[data-testid="inline-cell-studies-{row}-{column}"]')
        )
    )
    # Typed over the text the click selected, as a person replaces it. clear()
    # blurs the input, and the page closes the cell editor 100 ms after a blur
    # (table-edit.js), so under load send_keys found the input hidden (#826).
    cell.send_keys(value)
    driver.execute_script(
        "arguments[0].dispatchEvent(new Event('change', {bubbles: true}));", cell
    )
    WebDriverWait(driver, 5).until(lambda d: _stored(d, column)[row] == value)


def test_each_row_keeps_its_own_edited_value(form) -> None:
    _edit(form, 1, "title", "Test Study one")
    _edit(form, 0, "title", "Test Study zero")

    assert _stored(form, "title") == ["Test Study zero", "Test Study one"]


def test_an_edit_leaves_the_rows_other_fields_alone(form) -> None:
    before = _stored(form, "unique_id")

    _edit(form, 0, "title", "Test Study zero")

    assert _stored(form, "unique_id") == before


_VALIDATE = """
var done = arguments[arguments.length - 1];
fetch(BASE_URL + '/api/validate')
    .then(function(r) { return r.json(); }).then(done);
"""


def test_saving_the_form_keeps_the_parents_own_values(form) -> None:
    save = form.find_element(By.CSS_SELECTOR, '[data-testid="btn-update"]')
    form.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});", save
    )
    save.click()

    def investigation_errors(driver) -> list[str] | None:
        results = driver.execute_async_script(_VALIDATE)["results"]
        found = [r for r in results if r["entity_type"] == "Investigation"]
        return [e["field"] for e in found[0]["errors"]] if found else None

    WebDriverWait(form, 5).until(lambda d: investigation_errors(d) is not None)
    assert investigation_errors(form) == []
