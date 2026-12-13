"""The DCAT panel names the mandatory properties a record lacks (#577).

See docs/architecture/dcat.md, *Viewing and editing the card*.
"""

from __future__ import annotations

import os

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
def base_url(tmp_path_factory):
    port = free_port()
    env = {
        **os.environ,
        "METASEED_DATASETS_DIR": str(tmp_path_factory.mktemp("dcat-missing")),
    }
    with ui_server(port, env):
        yield f"http://127.0.0.1:{port}"


@pytest.fixture
def driver():
    options = Options()
    for arg in ("--headless=new", "--window-size=1920,1200", "--no-sandbox"):
        options.add_argument(arg)
    browser = webdriver.Chrome(options=options)
    yield browser
    browser.quit()


def _panel_notice(driver, base_url: str, example: str) -> list:
    post(driver, f"{base_url}/load-example/{example}")
    WebDriverWait(driver, 10).until(
        ec.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="btn-dcat"]'))
    ).click()
    WebDriverWait(driver, 10).until(
        ec.visibility_of_element_located((By.ID, "dcat-panel"))
    )
    WebDriverWait(driver, 10).until(
        lambda d: d.find_element(By.ID, "dcat-card-content").text.strip()
    )
    return [
        e
        for e in driver.find_elements(By.CSS_SELECTOR, '[data-testid="dcat-missing"]')
        if e.is_displayed()
    ]


def test_the_panel_names_what_a_darwin_core_record_lacks(driver, base_url) -> None:
    (notice,) = _panel_notice(driver, base_url, "darwin-core/1.0")

    assert "dct:title" in notice.text
    assert "dct:description" in notice.text
    assert "catalog metadata" in notice.text


def test_the_panel_shows_no_notice_for_a_complete_record(driver, base_url) -> None:
    assert _panel_notice(driver, base_url, "miappe/1.2") == []
