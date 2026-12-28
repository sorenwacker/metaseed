"""A nested row is edited in its own form, at two depths, and the edits are kept.

A row added to a record's inline table has no record of its own yet: its Edit
button opens the nested row form (``/nested/...``), and that form can open a
row of its own. Opening, saving, going back and resuming are one flow across
``edit_nested_item``, ``save_nested_item`` and the edit stack; the route tests
check each request, this walks the flow in a browser, as a person does, and
reads what reached the disk (#629 split both handlers).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from selenium import webdriver
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    NoSuchElementException,
    StaleElementReferenceException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

INVESTIGATION_ID = "INV-2024-WHEAT-001"
"""The example's Investigation, which a new Study names as its parent."""
STUDY_ID = "test-nested-study-1"
STUDY_TITLE = "test-nested-study-title"
UNIT_ID = "test-nested-unit-1"


@pytest.fixture
def investigation(tmp_path):
    """The MIAPPE 1.2 example's Investigation form, and the server's data directory."""
    port = free_port()
    with ui_server(port, tmp_path):
        options = Options()
        for arg in ("--headless=new", "--window-size=1920,1200", "--no-sandbox"):
            options.add_argument(arg)
        driver = webdriver.Chrome(options=options)
        try:
            post(driver, f"http://127.0.0.1:{port}/load-example/miappe/1.2")
            _click(
                driver,
                (
                    By.XPATH,
                    "//button[contains(@class,'btn-entity')]"
                    "[.//span[text()='Investigation']]",
                ),
            )
            yield driver, tmp_path
        finally:
            driver.quit()


_SWAPPED = (NoSuchElementException, StaleElementReferenceException)
"""Raised while htmx replaces the part of the page an element was in."""


def _visible(driver, css: str):
    return WebDriverWait(driver, 15).until(
        ec.visibility_of_element_located((By.CSS_SELECTOR, css))
    )


def _click(driver, locator) -> None:
    """Click ``locator`` once it is shown, finding it again after an htmx swap."""

    def clicked(d) -> bool:
        element = d.find_element(*locator)
        if not element.is_displayed() or not element.is_enabled():
            return False
        d.execute_script(
            "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});",
            element,
        )
        element.click()
        return True

    WebDriverWait(
        driver, 15, ignored_exceptions=(*_SWAPPED, ElementClickInterceptedException)
    ).until(clicked, f"{locator[1]} was never shown and clickable")


def _click_testid(driver, testid: str) -> None:
    _click(driver, (By.CSS_SELECTOR, f'[data-testid="{testid}"]'))


def _heading_is(driver, text: str) -> None:
    """Wait for ``#main``'s heading to read ``text``; htmx replaces it on each swap."""
    WebDriverWait(driver, 15, ignored_exceptions=_SWAPPED).until(
        lambda d: d.find_element(By.CSS_SELECTOR, "#main h2").text == text
    )


def _shows(driver, text: str) -> None:
    WebDriverWait(driver, 15, ignored_exceptions=_SWAPPED).until(
        lambda d: text in d.find_element(By.ID, "main").text
    )


def _open_new_row(driver, field: str) -> None:
    """Add a row to ``field``'s inline table and open its nested form.

    A row without a record of its own has an Edit button (``inline-edit-``);
    the new row is the last of them once the table holds one more.
    """
    edits = f'[data-testid^="inline-edit-{field}-"]'
    _visible(driver, f'[data-testid="inline-add-row-{field}"]')
    before = len(driver.find_elements(By.CSS_SELECTOR, edits))
    _click_testid(driver, f"inline-add-row-{field}")
    new_row = WebDriverWait(driver, 15, ignored_exceptions=_SWAPPED).until(
        lambda d: (
            (found := d.find_elements(By.CSS_SELECTOR, edits))[before:]
            and found[-1].get_attribute("data-testid")
        )
    )
    _click_testid(driver, new_row)
    _visible(driver, '[data-testid="form-entity"]')


def _type(driver, values: dict[str, str]) -> None:
    """Type each value into its field of the open form, replacing what is there."""

    def typed(d, field: str, value: str) -> bool:
        box = d.find_element(
            By.CSS_SELECTOR, f'[data-testid="form-entity"] [name="{field}"]'
        )
        box.clear()
        box.send_keys(value)
        return box.get_attribute("value") == value

    for field, value in values.items():
        WebDriverWait(driver, 15, ignored_exceptions=_SWAPPED).until(
            lambda d, f=field, v=value: typed(d, f, v)
        )


def _saved_text(data_dir: Path) -> str:
    """Every dataset file the server wrote, as text."""
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in (data_dir / "datasets").rglob("*")
        if path.is_file()
    )


def test_a_row_saved_in_its_form_is_shown_and_written(investigation) -> None:
    driver, data_dir = investigation
    _open_new_row(driver, "studies")
    _heading_is(driver, "Edit Study")

    _type(
        driver,
        {"unique_id": STUDY_ID, "title": STUDY_TITLE},
    )
    # The parent link is the Investigation's, shown and not typed (#879).
    link = _visible(driver, '[name="investigation_id"]')
    assert link.get_attribute("readonly") is not None
    assert link.get_attribute("value") == INVESTIGATION_ID
    _click_testid(driver, "btn-save")

    assert _visible(driver, ".notification").text == "Saved"
    assert _visible(driver, '[name="title"]').get_attribute("value") == STUDY_TITLE
    assert STUDY_TITLE in _saved_text(data_dir)

    _click_testid(driver, "btn-save-back")
    _shows(driver, STUDY_TITLE)


def test_a_row_inside_a_row_is_saved_and_its_parent_form_resumes(investigation) -> None:
    driver, data_dir = investigation
    _open_new_row(driver, "studies")
    _heading_is(driver, "Edit Study")
    _type(
        driver,
        {"unique_id": STUDY_ID, "title": STUDY_TITLE},
    )
    # Saved first: what is typed and not saved is lost on opening a row (#845).
    _click_testid(driver, "btn-save")
    assert _visible(driver, ".notification").text == "Saved"
    _open_new_row(driver, "observation_units")
    _heading_is(driver, "Edit ObservationUnit")
    crumbs = _visible(driver, '[data-testid="breadcrumb"]').text
    assert "Investigation" in crumbs and "Study" in crumbs, crumbs

    _type(driver, {"unique_id": UNIT_ID})
    _click_testid(driver, "btn-save-back")

    # The Study's table of observation units, holding the saved row.
    _shows(driver, UNIT_ID)
    _click_testid(driver, "table-back")

    # Resumed: the Study form again, its title as typed, its unit listed.
    _heading_is(driver, "Edit Study")
    assert _visible(driver, '[name="title"]').get_attribute("value") == STUDY_TITLE
    _shows(driver, UNIT_ID)

    _click_testid(driver, "btn-save")
    assert _visible(driver, ".notification").text == "Saved"
    saved = _saved_text(data_dir)
    assert STUDY_TITLE in saved
    assert UNIT_ID in saved


LEAVE_QUESTION = "This form has changes that are not saved. Leave it and lose them?"


def _add_row(driver, field: str) -> str:
    """Add a row to ``field``'s inline table; the testid of its Edit button."""
    edits = f'[data-testid^="inline-edit-{field}-"]'
    _visible(driver, f'[data-testid="inline-add-row-{field}"]')
    before = len(driver.find_elements(By.CSS_SELECTOR, edits))
    _click_testid(driver, f"inline-add-row-{field}")
    return WebDriverWait(driver, 15, ignored_exceptions=_SWAPPED).until(
        lambda d: (
            (found := d.find_elements(By.CSS_SELECTOR, edits))[before:]
            and found[-1].get_attribute("data-testid")
        )
    )


def test_leaving_a_form_with_typed_values_asks_first(investigation) -> None:
    """#845: opening a row of a form replaced it and lost what was typed."""
    driver, _ = investigation
    _open_new_row(driver, "studies")
    _type(driver, {"title": STUDY_TITLE})

    # + Add replaces only its table, so it does not ask.
    unit = _add_row(driver, "observation_units")
    _click_testid(driver, unit)
    alert = WebDriverWait(driver, 10).until(ec.alert_is_present())
    assert alert.text == LEAVE_QUESTION

    alert.dismiss()
    _heading_is(driver, "Edit Study")
    assert _visible(driver, '[name="title"]').get_attribute("value") == STUDY_TITLE

    _click_testid(driver, unit)
    WebDriverWait(driver, 10).until(ec.alert_is_present()).accept()
    _heading_is(driver, "Edit ObservationUnit")


def test_a_saved_form_is_left_without_asking(investigation) -> None:
    driver, _ = investigation
    _open_new_row(driver, "studies")
    _type(
        driver,
        {"unique_id": STUDY_ID, "title": STUDY_TITLE},
    )
    _click_testid(driver, "btn-save")
    assert _visible(driver, ".notification").text == "Saved"

    _click_testid(driver, _add_row(driver, "observation_units"))

    _heading_is(driver, "Edit ObservationUnit")
