"""Starting a dataset in the browser: the page, the name and the first form (261229).

Found walking through New Dataset as a researcher would:

- the Datasets page and the name step sat below an empty band as tall as the
  free space, because the empty dataset-bar slot took the grid row that fills
  the screen (docs/architecture/ui-helpers.md);
- a name written as text ("Wheat drought trial") was refused by a script of
  its own, in a message that disagreed with the hint and with the server's;
- every empty required field of a new form was red before anything was typed;
- a row added under Related Entities left the count at its old number and
  "No items yet" beside the row;
- on a record's form, Validate in the dataset bar left its panel empty: the
  form's own result shared the panel's id and took the result.

See docs/getting-started/quickstart.md, *Web UI*.
"""

from __future__ import annotations

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

PORT = free_port()
BASE_URL = f"http://127.0.0.1:{PORT}"


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    with ui_server(PORT, tmp_path_factory.mktemp("starting")) as proc:
        yield proc


@pytest.fixture
def driver(server):
    _ = server
    options = Options()
    for arg in ("--headless=new", "--window-size=1600,1000", "--no-sandbox"):
        options.add_argument(arg)
    browser = webdriver.Chrome(options=options)
    yield browser
    browser.quit()


def _visible(driver, css: str):
    return WebDriverWait(driver, 30).until(
        ec.visibility_of_element_located((By.CSS_SELECTOR, css))
    )


def test_the_datasets_page_starts_under_the_header(driver) -> None:
    driver.get(f"{BASE_URL}/")
    _visible(driver, "#datasets-page")
    header = driver.find_element(By.CSS_SELECTOR, ".layout > .header").rect
    workspace = driver.find_element(By.ID, "workspace").rect

    assert workspace["y"] - (header["y"] + header["height"]) < 1


def _name_step(driver):
    driver.get(f"{BASE_URL}/")
    _visible(driver, "[data-testid='btn-new-dataset']").click()
    version = _visible(driver, "[data-testid='profile-miappe-v1.2']")
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'})", version
    )
    version.click()
    return _visible(driver, "[data-testid='new-dataset-name']")


def test_a_name_written_as_text_becomes_the_dataset_s_name(driver) -> None:
    name = _name_step(driver)
    name.send_keys("Test wheat trial", Keys.RETURN)
    # The toolbar naming the dataset arrives with its first record.
    _visible(driver, "#field-unique_id").send_keys("INV-1")
    driver.find_element(By.ID, "field-title").send_keys("Wheat trial", Keys.RETURN)

    title = _visible(driver, "[data-testid='dataset-bar'] .entity-overview-title h2")
    assert title.text.strip() == "test-wheat-trial"


def test_a_required_field_turns_red_only_once_left_empty(driver) -> None:
    name = _name_step(driver)
    name.send_keys("test-red-marking", Keys.RETURN)
    field = _visible(driver, "#field-unique_id")
    error_border = driver.execute_script(
        "return getComputedStyle(document.documentElement).getPropertyValue('--clr-error').trim()"
    )

    def border() -> str:
        return driver.execute_script(
            "var c = document.createElement('div'); c.style.color = arguments[1];"
            "document.body.appendChild(c); var want = getComputedStyle(c).color; c.remove();"
            "return getComputedStyle(arguments[0]).borderTopColor === want ? 'error' : 'plain';",
            field,
            error_border,
        )

    assert border() == "plain"
    field.send_keys("x", Keys.BACKSPACE, Keys.TAB)
    # The border colour eases in (--transition-fast).
    WebDriverWait(driver, 5).until(lambda _: border() == "error")


def _first_record(driver, name: str) -> None:
    _name_step(driver).send_keys(name, Keys.RETURN)
    _visible(driver, "#field-unique_id").send_keys("INV-1")
    driver.find_element(By.ID, "field-title").send_keys("Wheat trial", Keys.RETURN)
    _visible(driver, "[data-testid='inline-table-contacts']")


def test_a_row_added_to_a_table_is_counted_at_once(driver) -> None:
    _first_record(driver, "test-row-count")
    table = driver.find_element(
        By.CSS_SELECTOR, "[data-testid='inline-table-contacts']"
    )
    add = table.find_element(By.CSS_SELECTOR, "[data-testid='inline-add-row-contacts']")
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'})", add
    )

    add.click()

    count = table.find_element(By.CSS_SELECTOR, ".inline-table-count")
    WebDriverWait(driver, 10).until(lambda _: count.text == "(1 item)")
    assert not table.find_element(By.CSS_SELECTOR, ".inline-table-empty").is_displayed()


def test_validate_in_the_dataset_bar_fills_its_panel_from_a_record_form(driver) -> None:
    _first_record(driver, "test-validate-panel")

    driver.find_element(By.ID, "validate-btn").click()

    panel = _visible(driver, "#validation-panel #validation-results")
    WebDriverWait(driver, 10).until(lambda _: panel.text.strip())
    assert "Investigation: INV-1" in panel.text


def test_a_record_in_the_validation_panel_opens_its_form(driver) -> None:
    _first_record(driver, "test-panel-link")
    driver.find_element(By.LINK_TEXT, "Entities").click()
    _visible(driver, ".entity-list")
    driver.find_element(By.ID, "validate-btn").click()

    record = _visible(driver, "#validation-panel .validation-item button")
    assert record.text == "Investigation: INV-1"
    record.click()

    field = _visible(driver, "#main #field-unique_id")
    assert field.get_attribute("value") == "INV-1"
