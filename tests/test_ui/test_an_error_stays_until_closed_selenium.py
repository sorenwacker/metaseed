"""An error stays until it is closed on the Explorer and in the Spec Builder too.

Both pages drew their notifications with code of their own, which removed an
error after five seconds, where the dataset pages keep it until it is closed.
See docs/architecture/ui-helpers.md, and test_notifications_have_one_script.py
for the gate that keeps a second copy out.
"""

from __future__ import annotations

import time

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

#: Longer than the five seconds after which a success or an info fades.
PAST_THE_FADE = 6.5


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    port = free_port()
    with ui_server(port, tmp_path_factory.mktemp("errors-stay")):
        yield f"http://127.0.0.1:{port}"


@pytest.fixture
def driver():
    options = Options()
    for arg in ("--headless=new", "--window-size=1600,1000", "--no-sandbox"):
        options.add_argument(arg)
    browser = webdriver.Chrome(options=options)
    yield browser
    browser.quit()


def _error_stays_until_closed(driver, text: str) -> None:
    error = WebDriverWait(driver, 10).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, "#notification-container .notification-error")
        )
    )
    assert text in error.text
    time.sleep(PAST_THE_FADE)

    assert error.is_displayed(), "the error went before it was closed"
    error.find_element(By.CSS_SELECTOR, ".notification-close").click()
    WebDriverWait(driver, 5).until(ec.staleness_of(error))


def test_an_explorer_error_stays_until_closed(driver, base_url) -> None:
    driver.get(f"{base_url}/explore/")
    WebDriverWait(driver, 10).until(
        ec.element_to_be_clickable((By.ID, "compare-btn"))
    ).click()

    _error_stays_until_closed(driver, "profile")


def test_a_refused_save_in_the_builder_stays_until_closed(driver, base_url) -> None:
    post(driver, f"{base_url}/spec-builder/new")
    driver.execute_script(
        "document.querySelectorAll('[name=\"name\"]').forEach(i => { i.value = ''; });"
    )
    WebDriverWait(driver, 10).until(
        ec.element_to_be_clickable((By.XPATH, "//button[normalize-space()='Save']"))
    ).click()

    _error_stays_until_closed(driver, "name is required")
