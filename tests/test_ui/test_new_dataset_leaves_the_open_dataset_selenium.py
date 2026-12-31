"""New Dataset is not drawn under the dataset open before (261231).

Walking a pull from ENA with a MetaboLights dataset open, **+ New Dataset**
showed the standards and the *From a repository* box under the open dataset's
name and toolbar, beside its **Import file**, which replaces that dataset's
records: a reader could take the pull for one into the open dataset. See
docs/specification/system-specification.md, *Pages in the web interface*.
"""

from __future__ import annotations

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post

pytestmark = pytest.mark.selenium

_BAR = (By.CSS_SELECTOR, "[data-testid=dataset-bar]")


def test_new_dataset_drops_the_open_dataset_s_bar(page) -> None:
    driver, base = page
    post(driver, f"{base}/load-example/ena/1.0")
    driver.get(f"{base}/")
    WebDriverWait(driver, 15).until(ec.visibility_of_element_located(_BAR))

    WebDriverWait(driver, 15).until(
        ec.element_to_be_clickable((By.CSS_SELECTOR, "[data-testid=btn-new-dataset]"))
    ).click()
    WebDriverWait(driver, 15).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, "[data-testid=import-new-values]")
        )
    )

    assert WebDriverWait(driver, 5).until(ec.invisibility_of_element_located(_BAR))
