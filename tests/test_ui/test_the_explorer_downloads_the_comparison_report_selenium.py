"""The explorer's MD, CSV and HTML buttons give the comparison report of #768.

The report routes are tested on their own; this checks the path a person
takes: choose two versions, Compare, press a download button. Each button
opens the report in a new tab, so the test records the address it opens and
reads what that address serves.
"""

from __future__ import annotations

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import Select, WebDriverWait

from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

_OPENED = """
window.openedReports = [];
window.open = function (url) { window.openedReports.push(url); return null; };
"""

_FETCH = """
const done = arguments[arguments.length - 1];
fetch(arguments[0]).then(r => r.text()).then(done, e => done('fetch failed: ' + e));
"""


@pytest.fixture(scope="module")
def comparison(tmp_path_factory):
    """The explorer comparing MIAPPE 1.1 with 1.2, its downloads recorded."""
    port = free_port()
    with ui_server(port, tmp_path_factory.mktemp("explorer-report")):
        options = Options()
        for arg in ("--headless=new", "--window-size=1600,1000", "--no-sandbox"):
            options.add_argument(arg)
        driver = webdriver.Chrome(options=options)
        try:
            driver.get(f"http://127.0.0.1:{port}/explore")
            wait = WebDriverWait(driver, 15)
            for side, version in (("base", "1.1"), ("compare", "1.2")):
                wait.until(ec.visibility_of_element_located((By.ID, f"{side}-profile")))
                Select(driver.find_element(By.ID, f"{side}-profile")).select_by_value(
                    "miappe"
                )
                wait.until(
                    lambda d, s=side, v=version: (
                        v
                        in [
                            o.get_attribute("value")
                            for o in Select(
                                d.find_element(By.ID, f"{s}-version")
                            ).options
                        ]
                    )
                )
                Select(driver.find_element(By.ID, f"{side}-version")).select_by_value(
                    version
                )
            wait.until(ec.element_to_be_clickable((By.ID, "compare-btn"))).click()
            wait.until(ec.visibility_of_element_located((By.ID, "export-section")))
            driver.execute_script(_OPENED)
            yield driver
        finally:
            driver.quit()


def _report(driver, label: str) -> tuple[str, str]:
    """Press the export button ``label``; the address it opened and what it serves."""
    button = driver.find_element(
        By.XPATH, f"//span[@id='export-section']/button[normalize-space()='{label}']"
    )
    WebDriverWait(driver, 10).until(ec.element_to_be_clickable(button)).click()
    (url,) = driver.execute_script("return window.openedReports.splice(0);")
    return url, driver.execute_async_script(_FETCH, url)


def test_the_md_button_gives_the_change_report(comparison) -> None:
    url, text = _report(comparison, "MD")

    assert url.endswith("/explore/report/markdown/miappe/1.1,miappe/1.2")
    assert "## Version bump" in text
    assert "## Breaking changes (" in text
    assert "## Compatible changes (" in text


def test_the_csv_button_gives_one_row_per_change(comparison) -> None:
    url, text = _report(comparison, "CSV")
    header, *rows = text.strip().splitlines()

    assert url.endswith("/explore/report/csv/miappe/1.1,miappe/1.2")
    assert header == "target,kind,compatibility,attribute,old,new"
    assert any(",breaking," in row for row in rows)


def test_the_html_button_gives_the_report_as_a_page(comparison) -> None:
    url, text = _report(comparison, "HTML")

    assert url.endswith("/explore/report/html/miappe/1.1,miappe/1.2")
    assert "<h2>Version bump</h2>" in text
    assert "Breaking changes (" in text
