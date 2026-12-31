"""A browser on a web interface of the test's own, for tests that need one.

Each test gets a server on a free port whose data directory is the test's
``tmp_path``, started with the test's environment, so a test can configure it
(``METASEED_OLS_BASE_URL``) without touching the shared selenium server.
"""

from __future__ import annotations

import json

import pytest


@pytest.fixture
def page(tmp_path):
    """A browser on a server whose data directory holds ``tmp_path``'s files."""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    from tests.test_ui.ui_server import free_port, ui_server

    port = free_port()
    with ui_server(port, tmp_path):
        options = Options()
        options.add_argument("--headless=new")
        driver = webdriver.Chrome(options=options)
        try:
            yield driver, f"http://127.0.0.1:{port}"
        finally:
            driver.quit()


def post_json(url: str, body: dict) -> None:
    import urllib.request

    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        assert response.status == 200


def wait_for(driver, script: str):
    from selenium.webdriver.support.ui import WebDriverWait

    return WebDriverWait(driver, 10).until(lambda d: d.execute_script(script))


def wait_visible(driver, css: str):
    """The element ``css`` names, once it is shown, not only in the DOM.

    A panel the page fills and then reveals is in the DOM before it is
    visible; acting on it then fails under load only (#826).
    """
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as ec
    from selenium.webdriver.support.ui import WebDriverWait

    return WebDriverWait(driver, 10).until(
        ec.visibility_of_element_located((By.CSS_SELECTOR, css))
    )


def fill_inline_cell(driver, field_name: str, row_idx: int, col: str, value: str):
    """Fill an inline table cell as a person does: click it, then type.

    The click opens the cell's editor with its text selected, so typing
    replaces it. ``clear()`` is not used: it blurs the input, and the page
    closes the editor 100 ms after a blur.

    Args:
        driver: Selenium WebDriver.
        field_name: The field name (e.g., "contacts", "files").
        row_idx: Row index (0-based).
        col: Column name (e.g., "name", "filename").
        value: Value to fill.
    """
    import time

    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as ec
    from selenium.webdriver.support.ui import Select, WebDriverWait

    display = driver.find_element(
        By.CSS_SELECTOR, f"[data-testid='cell-display-{field_name}-{row_idx}-{col}']"
    )
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", display)
    display.click()
    element = WebDriverWait(driver, 10).until(
        ec.visibility_of_element_located(
            (
                By.CSS_SELECTOR,
                f"[data-testid='inline-cell-{field_name}-{row_idx}-{col}']",
            )
        )
    )
    # A column with allowed values is a dropdown (#539): choose, do not type.
    if element.tag_name == "select":
        Select(element).select_by_value(value)
    else:
        element.send_keys(value)
    # The change event saves the cell through HTMX.
    driver.execute_script(
        "arguments[0].dispatchEvent(new Event('change', {bubbles: true}))", element
    )
    time.sleep(0.5)
