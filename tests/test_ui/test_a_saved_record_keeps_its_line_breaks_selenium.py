"""A record saved with one field changed keeps the line breaks of the others (#912).

Walking the hub's collaboration tutorial, a colleague changed only an
Investigation's title and saved; the history listed the save as changing its
description too. The form drew every text value in a one-line text box, whose
value the browser strips of line breaks, so the save stored the description
without them. A value that holds a line break is drawn in a box of several
lines, and the CRLF line breaks a browser submits from one are read back as LF
(docs/specification/system-specification.md, *Saving rows in the web
interface*).
"""

from __future__ import annotations

import json

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

_DATASET = "test-line-breaks"
_DESCRIPTION = (
    "Drought response of wheat.\n\nA second paragraph, and a trailing line break.\n"
)


@pytest.fixture
def opened(tmp_path):
    """A browser on the dataset page of an Investigation with a description of two paragraphs."""
    stored = tmp_path / "datasets" / f"{_DATASET}.json"
    stored.parent.mkdir(parents=True)
    stored.write_text(
        json.dumps(
            {
                "name": _DATASET,
                "profile": "miappe",
                "version": "1.2",
                "entities": [
                    {
                        "_type": "Investigation",
                        "_node_id": "inv",
                        "unique_id": "INV-1",
                        "title": "Drought",
                        "description": _DESCRIPTION,
                    }
                ],
            }
        )
    )
    port = free_port()
    with ui_server(port, tmp_path):
        options = Options()
        for arg in ("--headless=new", "--window-size=1400,900", "--no-sandbox"):
            options.add_argument(arg)
        browser = webdriver.Chrome(options=options)
        try:
            browser.get(f"http://127.0.0.1:{port}/dataset/{_DATASET}/edit")
            yield browser, stored
        finally:
            browser.quit()


def _visible(driver, css: str):
    return WebDriverWait(driver, 15).until(
        ec.visibility_of_element_located((By.CSS_SELECTOR, css))
    )


def test_a_description_keeps_its_line_breaks_when_the_title_is_saved(opened) -> None:
    driver, stored = opened
    investigation = (By.CSS_SELECTOR, ".entity-overview .btn-entity")
    WebDriverWait(driver, 15).until(ec.element_to_be_clickable(investigation)).click()
    title = _visible(driver, '[data-testid="input-title"]')
    title.clear()
    title.send_keys("Drought 2026")

    save = _visible(driver, '[data-testid="btn-update"]')
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'})", save
    )
    save.click()
    _visible(driver, '[data-testid="form-success"], [data-testid="form-warning"]')

    saved = json.loads(stored.read_text())["entities"][0]
    assert saved["title"] == "Drought 2026"
    assert saved["description"] == _DESCRIPTION
