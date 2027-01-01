"""A pressed view toggle keeps its label readable while the pointer rests on it.

The dataset toolbar's **List** and **Graph** toggles draw their pressed state in
light text on dark ink. The secondary buttons' hover rule is more specific and
gave a pressed toggle the light hover background, so under the pointer its
light label vanished: a blank button where *Graph* had been pressed.
"""

from __future__ import annotations

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

# WCAG's contrast ratio of the element's text colour against its background.
_CONTRAST = """
const style = getComputedStyle(arguments[0]);
const rgb = value => value.match(/[\\d.]+/g).slice(0, 3).map(Number);
const luminance = ([r, g, b]) => {
    const [R, G, B] = [r, g, b].map(c => {
        c /= 255;
        return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * R + 0.7152 * G + 0.0722 * B;
};
const a = luminance(rgb(style.color));
const b = luminance(rgb(style.backgroundColor));
return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
"""


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    """MIAPPE's example open at its dataset page."""
    port = free_port()
    with ui_server(port, tmp_path_factory.mktemp("pressed-toggle")):
        options = Options()
        for arg in ("--headless=new", "--window-size=1600,1000", "--no-sandbox"):
            options.add_argument(arg)
        driver = webdriver.Chrome(options=options)
        try:
            base = f"http://127.0.0.1:{port}"
            post(driver, f"{base}/load-example/miappe/1.2")
            driver.get(f"{base}/dataset/miappe-1_2-example/edit")
            yield driver
        finally:
            driver.quit()


def test_the_pressed_list_toggle_is_readable_under_the_pointer(page) -> None:
    toggle = WebDriverWait(page, 15).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, "[data-testid=btn-view-list][aria-pressed=true]")
        )
    )
    # Colours are read as the hover rule sets them, not halfway through a fade.
    page.execute_script(
        "const s = document.createElement('style');"
        " s.textContent = '* { transition: none !important; }';"
        " document.head.appendChild(s);"
    )
    ActionChains(page).move_to_element(toggle).perform()
    assert page.execute_script("return arguments[0].matches(':hover')", toggle)

    assert page.execute_script(_CONTRAST, toggle) >= 4.5
