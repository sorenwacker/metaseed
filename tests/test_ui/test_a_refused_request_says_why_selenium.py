"""A request the server refuses says why on the page.

htmx discards an answer with an error status, so a refusal with a reason said
nothing: **Import** on a page left open on another dataset answered 409 and
the page did not change. See docs/architecture/ui-helpers.md, *Notifications*,
and the rule in docs/specification/system-specification.md.
"""

from __future__ import annotations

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

REFUSAL = "That is not the open dataset; reload the page."


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    port = free_port()
    with ui_server(port, tmp_path_factory.mktemp("refused")):
        yield f"http://127.0.0.1:{port}"


@pytest.fixture
def driver():
    options = Options()
    for arg in ("--headless=new", "--window-size=1600,1000", "--no-sandbox"):
        options.add_argument(arg)
    browser = webdriver.Chrome(options=options)
    yield browser
    browser.quit()


def _import_from_the_toolbar(driver, path: Path) -> None:
    # The input is hidden inside a styled label; the bar around it is shown
    # once the page has rendered, and the file dialog fills the input.
    WebDriverWait(driver, 15).until(
        ec.visibility_of_element_located((By.CSS_SELECTOR, "[data-testid=dataset-bar]"))
    )
    field = driver.find_element(
        By.CSS_SELECTOR, "[data-testid=dataset-bar] input[type=file][name=file]"
    )
    driver.execute_script("arguments[0].hidden = false;", field)
    field.send_keys(str(path))


def test_an_import_from_a_page_left_on_another_dataset_says_why(
    driver, base_url, tmp_path
) -> None:
    post(driver, f"{base_url}/load-example/miappe/1.2")
    WebDriverWait(driver, 15).until(ec.url_contains("/dataset/"))
    # Another tab opens a second dataset; this page still shows the first.
    driver.execute_script(
        "return fetch(arguments[0], {method: 'POST'}).then(r => r.status);",
        f"{base_url}/load-example/miappe/1.1",
    )
    upload = tmp_path / "records.json"
    upload.write_text('{"entities": []}')

    _import_from_the_toolbar(driver, upload)

    error = WebDriverWait(driver, 10).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, "#notification-container .notification-error")
        )
    )
    assert error.text.startswith(REFUSAL)

    # The same refusal again is not stacked on the first.
    again = tmp_path / "again.json"
    again.write_text('{"entities": []}')
    _import_from_the_toolbar(driver, again)
    WebDriverWait(driver, 10).until(
        lambda d: (
            d.execute_script(
                "return performance.getEntriesByType('resource')"
                ".filter(e => e.name.endsWith('/import')).length"
            )
            >= 2
        )
    )
    shown = driver.find_elements(
        By.CSS_SELECTOR, "#notification-container .notification-error"
    )
    assert [n.text.startswith(REFUSAL) for n in shown] == [True]
