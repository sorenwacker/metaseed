"""A field of an entity opens from the keyboard (261231).

The rows of the entity panel's field list opened on a click and nothing else:
a row was a ``div``, which Tab passes over and Enter does not press.
"""

from __future__ import annotations

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from tests.test_ui.test_the_own_standard_tutorial_selenium import (  # noqa: F401 - the fixtures
    Reader,
    base_url,
    driver,
)

pytestmark = pytest.mark.selenium


def test_enter_on_a_field_opens_it(driver, base_url) -> None:  # noqa: F811 - the imported fixtures
    reader = Reader(driver)
    driver.get(f"{base_url}/spec-builder")
    reader.click(
        reader.visible(By.XPATH, "//*[normalize-space()='Start from Scratch']")
    )
    reader.add_entity("Survey")
    reader.open_entity("Survey")
    reader.add_field("title", "string")

    name = reader.css("#editor-content button.field-card-name")
    name.send_keys(Keys.ENTER)

    assert reader.button("Save Field").is_displayed()
