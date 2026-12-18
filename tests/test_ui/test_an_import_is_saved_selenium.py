"""Import from the toolbar and from the dataset list, in the browser (#672).

See docs/architecture/ui-helpers.md, *Dataset toolbar*.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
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
    return "INV-B" in text and "1 root entities" in text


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
