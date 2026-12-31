"""An entity's type reads as its profile spells it (261231).

Walking a pull from ENA, the dataset's record list drew each type in capitals,
so *SampleAttribute* read *SAMPLEATTRIBUTE* and *ExperimentAttribute*
*EXPERIMENTATTRIBUTE*; the headings and the breadcrumb spell the type as the
profile does. See docs/specification/system-specification.md, *Pages in the web
interface*.
"""

from __future__ import annotations

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post

pytestmark = pytest.mark.selenium


def test_the_record_list_shows_each_type_as_spelled(page) -> None:
    driver, base = page
    post(driver, f"{base}/load-example/ena/1.0")

    def shown(d):
        badges = d.find_elements(By.CSS_SELECTOR, ".btn-entity .entity-type")
        return {b.text for b in badges if b.is_displayed()} or False

    types = WebDriverWait(driver, 15).until(shown)
    assert "SampleAttribute" in types, types
