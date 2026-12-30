"""A field's note opens from the keyboard and from a touch screen, not only on hover.

The note opened only when the pointer rested on a label or a column heading,
which a keyboard cannot do, and a tap closed it again in its own mousedown. See
docs/architecture/ui-helpers.md, *Field notes*.
"""

from __future__ import annotations

import time

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

BOX = (By.CSS_SELECTOR, ".note-tooltip")


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    port = free_port()
    with ui_server(port, tmp_path_factory.mktemp("field-notes")):
        yield f"http://127.0.0.1:{port}"


@pytest.fixture
def form(base_url):
    """The example Investigation's form."""
    options = Options()
    for arg in ("--headless=new", "--window-size=1600,1200", "--no-sandbox"):
        options.add_argument(arg)
    driver = webdriver.Chrome(options=options)
    post(driver, f"{base_url}/load-example/miappe/1.2")
    WebDriverWait(driver, 10).until(
        ec.element_to_be_clickable(
            (
                By.XPATH,
                "//button[contains(@class,'btn-entity')]"
                "[.//span[text()='Investigation']]",
            )
        )
    ).click()
    WebDriverWait(driver, 10).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, "label.form-label[data-note]")
        )
    )
    yield driver
    driver.quit()


def _note_of_focused(driver) -> str:
    return driver.execute_script(
        "const el = document.activeElement;"
        "const label = el.labels && el.labels[0];"
        "return label && label.dataset.note ? label.dataset.note : '';"
    )


def _shown(driver):
    return WebDriverWait(driver, 5).until(ec.visibility_of_element_located(BOX))


def test_tab_to_a_field_opens_its_note_and_esc_closes_it(form) -> None:
    first = form.find_element(By.CSS_SELECTOR, "label.form-label[data-note]")
    form.execute_script(
        "document.getElementById(arguments[0]).focus();", first.get_attribute("for")
    )
    assert not form.find_elements(*BOX) or not form.find_element(*BOX).is_displayed()

    ActionChains(form).send_keys(Keys.TAB).perform()

    note = _note_of_focused(form)
    assert note, "Tab did not reach a field with a note"
    box = _shown(form)
    assert note.split("\n")[0][:30] in box.text
    described_by = form.execute_script(
        "return document.activeElement.getAttribute('aria-describedby') || '';"
    )
    assert box.get_attribute("id") in described_by.split()

    ActionChains(form).send_keys(Keys.ESCAPE).perform()
    WebDriverWait(form, 5).until(ec.invisibility_of_element_located(BOX))


def test_tab_to_a_table_cell_opens_its_column_s_note(form) -> None:
    heading = form.find_element(
        By.CSS_SELECTOR, '.inline-data-table th[data-col="title"][data-note]'
    )
    table = heading.find_element(By.XPATH, "ancestor::table")
    cell = table.find_element(By.CSS_SELECTOR, 'td[data-col="title"] .cell-display')
    form.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});", cell
    )
    previous = cell.find_element(
        By.XPATH,
        "ancestor::td/preceding-sibling::td[contains(@class,'editable-cell')][1]",
    )
    previous.find_element(By.CSS_SELECTOR, ".cell-display").click()

    ActionChains(form).send_keys(Keys.TAB).perform()

    box = _shown(form)
    assert heading.get_attribute("data-note").split("\n")[0][:30] in box.text


def test_a_tap_on_a_label_opens_its_note_and_it_stays(form) -> None:
    label = form.find_element(By.CSS_SELECTOR, "label.form-label[data-note]")
    form.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});", label
    )
    x, y = form.execute_script(
        "const r = arguments[0].getBoundingClientRect();"
        "return [r.left + r.width / 2, r.top + r.height / 2];",
        label,
    )

    form.execute_cdp_cmd(
        "Input.synthesizeTapGesture", {"x": x, "y": y, "gestureSourceType": "touch"}
    )
    time.sleep(0.5)  # past the tap's own mousedown and click

    box = _shown(form)
    assert label.get_attribute("data-note").split("\n")[0][:30] in box.text
