"""Tab, Enter and paste work in the inline tables of an entity form (#602).

``table-edit.js`` read its rows from ``#table-body`` and its table from
``#data-table``, which only the nested-list table has. In an inline table Tab
and Enter were cancelled and moved nowhere, and a pasted block was cancelled and
dropped. See docs/architecture/ui-helpers.md.
"""

from __future__ import annotations

import contextlib

import pytest
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    port = free_port()
    with ui_server(port, tmp_path_factory.mktemp("inline-keyboard")):
        yield f"http://127.0.0.1:{port}"


@pytest.fixture
def form(base_url):
    """The Investigation form, with its two-row studies table."""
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


def _activate(driver, row: int, col: str):
    display = driver.find_element(
        By.CSS_SELECTOR, f'[data-testid="cell-display-studies-{row}-{col}"]'
    )
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});", display
    )
    display.click()
    return WebDriverWait(driver, 5).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, f'[data-testid="inline-cell-studies-{row}-{col}"]')
        )
    )


def _active_testid(driver) -> str:
    return driver.switch_to.active_element.get_attribute("data-testid") or ""


def test_tab_moves_to_the_next_cell_of_the_row(form) -> None:
    cell = _activate(form, 0, "title")
    expected = form.execute_script(
        "var td = arguments[0].closest('td').nextElementSibling;"
        "while (td && !td.classList.contains('editable-cell')) {"
        "  td = td.nextElementSibling; }"
        "return td.querySelector('.cell-input').getAttribute('data-testid');",
        cell,
    )

    cell.send_keys(Keys.TAB)

    with contextlib.suppress(TimeoutException):
        WebDriverWait(form, 5).until(lambda d: _active_testid(d) == expected)
    assert _active_testid(form) == expected


def test_enter_moves_to_the_cell_below(form) -> None:
    _activate(form, 0, "title").send_keys(Keys.ENTER)

    below = "inline-cell-studies-1-title"
    with contextlib.suppress(TimeoutException):
        WebDriverWait(form, 5).until(lambda d: _active_testid(d) == below)
    assert _active_testid(form) == below


_PASTE = """
var data = new DataTransfer();
data.setData('text', arguments[1]);
arguments[0].dispatchEvent(new ClipboardEvent('paste', {
    clipboardData: data, bubbles: true, cancelable: true
}));
"""

_STORED = """
var done = arguments[arguments.length - 1];
fetch(BASE_URL + '/table/Investigation/studies')
    .then(function(r) { return r.text(); }).then(done);
"""


def test_a_pasted_block_fills_the_cells_of_the_table(form) -> None:
    cell = _activate(form, 0, "title")

    form.execute_script(_PASTE, cell, "Test Study pasted\nTest Study second\n")

    for row, value in ((0, "Test Study pasted"), (1, "Test Study second")):
        WebDriverWait(form, 5).until(
            lambda d, row=row, value=value: (
                d.find_element(
                    By.CSS_SELECTOR, f'[data-testid="cell-display-studies-{row}-title"]'
                ).text
                == value
            )
        )
    # The paste is sent in one request after the cells are filled.
    WebDriverWait(form, 5).until(
        lambda d: 'value="Test Study second"' in d.execute_async_script(_STORED)
    )
    assert 'value="Test Study pasted"' in form.execute_async_script(_STORED)
    # The server's answer is shown: it triggered an event nothing listened to.
    said = WebDriverWait(form, 5).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, "#notification-container .notification-success")
        )
    )
    assert said.text.strip() == "Pasted 2 cells"
