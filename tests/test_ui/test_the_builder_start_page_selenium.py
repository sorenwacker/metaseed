"""The Builder's start page and a cloned specification read as written (261231).

Found walking the SEEK tutorial: the five version buttons of *SEEK-ready
template (ISA)* squeezed its card's name into a column one word wide, and the
note *Cloned from ...* beside the diagram's entity count was ivory on the
light toolbar.
"""

from __future__ import annotations

import pytest
from selenium.webdriver.common.by import By

from tests.test_ui.tutorial_reader import (  # noqa: F401 - the fixtures
    Reader,
    base_url,
    driver,
)

pytestmark = pytest.mark.selenium

_SEEK_READY_CARD = (
    "//div[contains(@class, 'template-item')]"
    "[.//span[normalize-space()='SEEK-ready template (ISA)']]"
)
_LINES = (
    "const s = getComputedStyle(arguments[0]);"
    "return arguments[0].getBoundingClientRect().height / parseFloat(s.lineHeight);"
)


def test_a_card_keeps_its_name_on_one_line(driver, base_url) -> None:  # noqa: F811 - the imported fixtures
    reader = Reader(driver, "start-page")
    driver.get(f"{base_url}/spec-builder")
    card = reader.visible(By.XPATH, _SEEK_READY_CARD)
    name = card.find_element(By.CSS_SELECTOR, ".template-name")
    reader.click(name)

    assert len(card.find_elements(By.CSS_SELECTOR, ".template-versions a")) >= 5
    assert round(driver.execute_script(_LINES, name)) == 1


def test_the_clone_note_is_written_like_the_entity_count(driver, base_url) -> None:  # noqa: F811 - the imported fixtures
    reader = Reader(driver, "start-page")
    driver.get(f"{base_url}/spec-builder")
    card = reader.visible(By.XPATH, _SEEK_READY_CARD)
    reader.click(card.find_element(By.XPATH, ".//a[normalize-space()='v5.0']"))

    note = reader.css(".template-badge")
    count = reader.css(".canvas-info")

    assert "Cloned from seek-ready-template v5.0" in note.text
    assert note.value_of_css_property("color") == count.value_of_css_property("color")
