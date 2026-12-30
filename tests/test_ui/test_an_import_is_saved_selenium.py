"""Import from the toolbar and from the dataset list, in the browser (#672).

Since 261229 also what the import says: its message reloaded away with the page
it answered, and a refusal faded before it could be read.
See docs/architecture/ui-helpers.md, *Dataset toolbar* and *Notifications*.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.test_an_import_names_references_to_no_record import (
    _file as _file_with_a_reference,
)
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("import-saved")
    port = free_port()
    with ui_server(port, data_dir):
        yield f"http://127.0.0.1:{port}", data_dir / "datasets"


@pytest.fixture
def driver():
    options = Options()
    for arg in ("--headless=new", "--window-size=1920,1200", "--no-sandbox"):
        options.add_argument(arg)
    browser = webdriver.Chrome(options=options)
    yield browser
    browser.quit()


def _dataset_file(tmp_path: Path, name: str, title: str) -> Path:
    path = tmp_path / f"{name}.json"
    path.write_text(
        json.dumps(
            {
                "profile": "miappe",
                "version": "1.2",
                "entities": [
                    {"_type": "Investigation", "unique_id": "INV-B", "title": title}
                ],
            }
        )
    )
    return path


def _choose(driver, scope: str, path: Path) -> None:
    """Pick ``path`` in the Import control inside ``scope``, as the file dialog does."""
    # The input itself is hidden; wait until the control around it is shown, so
    # the page has finished rendering before the file is chosen (#826).
    WebDriverWait(driver, 15).until(
        ec.visibility_of_element_located((By.CSS_SELECTOR, scope))
    )
    field = driver.find_element(By.CSS_SELECTOR, f"{scope} input[type=file][name=file]")
    # The control is a styled label around a hidden input; the dialog fills the input.
    driver.execute_script("arguments[0].hidden = false;", field)
    field.send_keys(str(path))


def _shows_the_imported_record(driver) -> bool:
    text = driver.find_element(By.TAG_NAME, "body").text
    return "INV-B" in text and "1 root entity" in text


def _stored_titles(datasets: Path, name: str) -> list[str]:
    data = json.loads((datasets / f"{name}.json").read_text())
    return [
        e.get("title") for e in data["entities"] if e.get("_type") == "Investigation"
    ]


def test_the_toolbar_import_replaces_the_open_dataset(driver, server, tmp_path) -> None:
    base_url, datasets = server
    post(driver, f"{base_url}/load-example/miappe/1.2")
    WebDriverWait(driver, 15).until(ec.url_contains("/dataset/"))
    name = driver.current_url.split("/dataset/")[1].split("/")[0]

    _choose(
        driver,
        "[data-testid=dataset-bar]",
        _dataset_file(tmp_path, "edited", "From the toolbar"),
    )

    # The page reloads; its overview lists the records by identifier.
    # Both read from one rendering of the page: read apart, the second could
    # land on the page mid-reload (#826).
    WebDriverWait(driver, 15).until(_shows_the_imported_record)
    assert _stored_titles(datasets, name) == ["From the toolbar"]


def test_the_list_import_opens_a_new_dataset(driver, server, tmp_path) -> None:
    base_url, datasets = server
    driver.get(f"{base_url}/")

    _choose(
        driver, ".datasets-header", _dataset_file(tmp_path, "from-the-list", "Listed")
    )

    WebDriverWait(driver, 15).until(ec.url_contains("/dataset/from-the-list/edit"))
    assert _stored_titles(datasets, "from-the-list") == ["Listed"]


def test_the_toolbar_import_says_what_it_imported_on_the_page_it_reloads(
    driver, server, tmp_path
) -> None:
    base_url, _ = server
    post(driver, f"{base_url}/load-example/miappe/1.2")
    WebDriverWait(driver, 15).until(ec.url_contains("/dataset/"))

    _choose(
        driver, "[data-testid=dataset-bar]", _dataset_file(tmp_path, "said", "Said")
    )

    WebDriverWait(driver, 15).until(_shows_the_imported_record)
    notice = WebDriverWait(driver, 10).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, "#notification-container .notification-success")
        )
    )
    assert notice.text.startswith("Imported ")


def test_a_refused_import_stays_until_it_is_closed(driver, server, tmp_path) -> None:
    base_url, _ = server
    driver.get(f"{base_url}/")
    workbook = tmp_path / "workbook.xlsx"
    workbook.write_bytes(b"PK\x03\x04 not a real workbook")

    _choose(driver, "#datasets-page", workbook)

    error = WebDriverWait(driver, 10).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, "#notification-container .notification-error")
        )
    )
    time.sleep(6)  # past the five seconds after which other messages fade
    assert error.is_displayed()
    error.find_element(By.CSS_SELECTOR, "button[aria-label='Dismiss']").click()
    WebDriverWait(driver, 5).until(ec.staleness_of(error))


def test_a_refused_import_is_shown_above_the_open_validation_panel(
    driver, server, tmp_path
) -> None:
    # The panel and the notifications shared z-index 1000, and the panel, later
    # in the page, covered the error in the corner they share.
    base_url, _ = server
    post(driver, f"{base_url}/load-example/miappe/1.2")
    WebDriverWait(driver, 15).until(ec.url_contains("/dataset/"))
    WebDriverWait(driver, 15).until(
        ec.element_to_be_clickable(
            (By.CSS_SELECTOR, "[data-testid=btn-validate-dataset]")
        )
    ).click()
    WebDriverWait(driver, 15).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, ".validation-panel:not(.hidden)")
        )
    )
    workbook = tmp_path / "workbook.xlsx"
    workbook.write_bytes(b"PK\x03\x04 not a real workbook")

    _choose(driver, "[data-testid=dataset-bar]", workbook)

    error = WebDriverWait(driver, 10).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, "#notification-container .notification-error")
        )
    )
    on_top = driver.execute_script(
        "const r = arguments[0].getBoundingClientRect();"
        "const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);"
        "return arguments[0].contains(hit);",
        error,
    )
    assert on_top, "the open validation panel covers the import's error"


def test_an_import_naming_no_record_warns_until_it_is_closed(
    driver, server, tmp_path
) -> None:
    # A success fades after five seconds; the references to look into are a
    # warning, and a warning that faded as fast went unread.
    base_url, _ = server
    post(driver, f"{base_url}/load-example/miappe/1.2")
    WebDriverWait(driver, 15).until(ec.url_contains("/dataset/"))
    dangling = tmp_path / "dangling.json"
    dangling.write_text(_file_with_a_reference("BM-404"))

    _choose(driver, "[data-testid=dataset-bar]", dangling)

    warning = WebDriverWait(driver, 15).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, "#notification-container .notification-warning")
        )
    )
    assert "BM-404" in warning.text
    time.sleep(6)  # past the five seconds after which a success fades
    assert warning.is_displayed()
    warning.find_element(By.CSS_SELECTOR, "button[aria-label='Dismiss']").click()
    WebDriverWait(driver, 5).until(ec.staleness_of(warning))
