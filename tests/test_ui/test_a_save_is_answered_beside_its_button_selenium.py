"""A record's Save is answered where the button is (261231).

Walking the SEEK tutorial, the Study's **Save**, pressed below its fields and
above its tables, answered at the top of the form, 673 pixels above the
window: the Save looked like it did nothing, and a *Not saved* row went
unseen. The answer is drawn below the buttons, where **Validate** draws its
own (docs/specification/system-specification.md, *Saving rows in the web
interface*).
"""

from __future__ import annotations

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium


@pytest.fixture
def driver(tmp_path):
    """A browser on a server holding the MIAPPE 1.2 example, shorter than a Study's form."""
    port = free_port()
    with ui_server(port, tmp_path):
        options = Options()
        for arg in ("--headless=new", "--window-size=1400,800", "--no-sandbox"):
            options.add_argument(arg)
        browser = webdriver.Chrome(options=options)
        try:
            post(browser, f"http://127.0.0.1:{port}/load-example/miappe/1.2")
            yield browser
        finally:
            browser.quit()


def _visible(driver, css: str):
    return WebDriverWait(driver, 15).until(
        ec.visibility_of_element_located((By.CSS_SELECTOR, css))
    )


def test_the_answer_to_save_is_in_the_window(driver) -> None:
    study = (
        By.XPATH,
        "//button[contains(@class,'btn-entity')][.//span[text()='Study']]",
    )
    WebDriverWait(driver, 15).until(ec.element_to_be_clickable(study)).click()
    save = _visible(driver, '[data-testid="btn-update"]')
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'})", save
    )
    assert driver.execute_script("return window.scrollY") > 0, (
        "the form fits the window"
    )

    save.click()
    answer = _visible(
        driver, '[data-testid="form-success"], [data-testid="form-warning"]'
    )

    top, bottom = driver.execute_script(
        "const r = arguments[0].getBoundingClientRect(); return [r.top, r.bottom];",
        answer,
    )
    height = driver.execute_script("return window.innerHeight")
    assert top >= 0, (top, height, answer.text)
    assert bottom <= height, (bottom, height, answer.text)
