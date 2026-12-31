"""A table cell that holds the focus again stays open (261231).

Walking the SEEK tutorial, a cell clicked open closed again before the first
keystroke, in a lookup cell and in a dropdown cell alike: a cell's input that
loses the focus closes it 100 ms later, if the cell is still the active one,
and that also closed a cell whose input had the focus back by then. See
docs/specification/system-specification.md, *Saving rows*.
"""

from __future__ import annotations

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

PORT = free_port()
BASE_URL = f"http://127.0.0.1:{PORT}"

_ADD_TABLE = """
var table = document.createElement('table');
table.innerHTML = '<tbody><tr><td class="editable-cell" data-testid="probe-cell">'
    + '<span class="cell-display">a</span>'
    + '<input class="cell-input" style="display:none" value="a"></td></tr></tbody>';
document.body.prepend(table);
"""

#: Opened, the focus away and back within the 100 ms, as a click into the cell
#: just after another control had it can; open after the timer has run?
_FOCUSED_AGAIN = """
var done = arguments[arguments.length - 1];
var cell = document.querySelector('[data-testid=probe-cell]');
activateCell(cell);
cell.querySelector('.cell-input').blur();
cell.querySelector('.cell-input').focus();
setTimeout(function () { done(cell.classList.contains('editing')); }, 300);
"""

_LEFT = """
var done = arguments[arguments.length - 1];
var cell = document.querySelector('[data-testid=probe-cell]');
activateCell(cell);
cell.querySelector('.cell-input').blur();
setTimeout(function () { done(cell.classList.contains('editing')); }, 300);
"""


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    with ui_server(PORT, tmp_path_factory.mktemp("cell-focus")) as proc:
        yield proc


@pytest.fixture
def page(server):
    """A dataset page, which loads table-edit.js."""
    _ = server
    options = Options()
    for arg in ("--headless=new", "--window-size=1400,900", "--no-sandbox"):
        options.add_argument(arg)
    driver = webdriver.Chrome(options=options)
    post(driver, f"{BASE_URL}/load-example/miappe/1.2")
    driver.get(f"{BASE_URL}/dataset/miappe-1_2-example/edit")
    WebDriverWait(driver, 10).until(
        lambda d: d.execute_script("return typeof activateCell === 'function'")
    )
    driver.execute_script(_ADD_TABLE)
    yield driver
    driver.quit()


def test_a_cell_whose_input_has_the_focus_again_stays_open(page) -> None:
    assert page.execute_async_script(_FOCUSED_AGAIN) is True


def test_a_cell_the_focus_left_closes(page) -> None:
    assert page.execute_async_script(_LEFT) is False
