"""A word typed in an ontology field is what the search dialog looks for.

An ontology field suggests nothing as you type; Tab or its search button opens
the search dialog. The dialog took the word typed in the field for a chosen
term: *leaf* appeared as a chip beside an empty search box, so the reader
typed it a second time. A term identifier already in the field is still shown
as the chosen term. See docs/guides/ontology-lookup.md, *Searching for a term*.

``fetch`` is stubbed so the answer does not depend on OLS.
"""

from __future__ import annotations

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

_RECORD_SEARCHES = """
window.searched = [];
window.fetch = function(url) {
    window.searched.push(String(url));
    return Promise.resolve(new Response(JSON.stringify({results: [
        {value: 'PO:0025034', label: 'leaf', ontology: 'po', description: 'A phyllome.'}
    ], not_asked: []}), {headers: {'Content-Type': 'application/json'}}));
};
"""

FIELD = "[data-testid=input-trait-entity-accession-number]"


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    """MIAPPE's example open at the observed variable VAR-PLANT-HEIGHT's form."""
    port = free_port()
    with ui_server(port, tmp_path_factory.mktemp("ontology-word")):
        options = Options()
        for arg in ("--headless=new", "--window-size=1600,1000", "--no-sandbox"):
            options.add_argument(arg)
        driver = webdriver.Chrome(options=options)
        try:
            base = f"http://127.0.0.1:{port}"
            post(driver, f"{base}/load-example/miappe/1.2")
            driver.get(f"{base}/dataset/miappe-1_2-example/edit")
            row = WebDriverWait(driver, 15).until(
                ec.element_to_be_clickable(
                    (
                        By.XPATH,
                        "//button[contains(normalize-space(), 'VAR-PLANT-HEIGHT')]",
                    )
                )
            )
            driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});",
                row,
            )
            row.click()
            WebDriverWait(driver, 15).until(
                ec.visibility_of_element_located((By.CSS_SELECTOR, FIELD))
            )
            driver.execute_script(_RECORD_SEARCHES)
            yield driver
        finally:
            driver.quit()


def _tab_out_of(driver, text: str):
    field = driver.find_element(By.CSS_SELECTOR, FIELD)
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});", field
    )
    field.click()
    field.send_keys(Keys.COMMAND, "a")
    field.send_keys(text)
    field.send_keys(Keys.TAB)
    return WebDriverWait(driver, 10).until(
        ec.visibility_of_element_located((By.ID, "ontology-modal-search"))
    )


def _chips(driver) -> list[str]:
    return [
        chip.text.rstrip("-").strip()
        for chip in driver.find_elements(
            By.CSS_SELECTOR, "#ontology-modal-selected .ontology-chip"
        )
    ]


@pytest.fixture(autouse=True)
def _dialog_closed_after(page):
    yield
    page.execute_script("closeOntologyModal()")


def test_the_field_says_how_it_is_searched(page) -> None:
    field = page.find_element(By.CSS_SELECTOR, FIELD)

    assert field.get_attribute("placeholder") == "Type a word, then Tab to search"


def test_a_word_in_the_field_is_searched_for(page) -> None:
    search = _tab_out_of(page, "leaf")

    assert search.get_attribute("value") == "leaf"
    assert _chips(page) == []
    WebDriverWait(page, 10).until(
        lambda d: "PO:0025034" in d.find_element(By.ID, "ontology-modal-results").text
    )
    assert any("q=leaf" in url for url in page.execute_script("return window.searched"))


def test_a_term_identifier_in_the_field_is_the_chosen_term(page) -> None:
    search = _tab_out_of(page, "PO:0000003")

    assert search.get_attribute("value") == ""
    assert _chips(page) == ["PO:0000003"]
