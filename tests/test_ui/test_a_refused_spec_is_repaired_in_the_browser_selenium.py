"""A refused stored specification is repaired from the browser (#540).

From the dataset that cannot open, through the Repair button and the Repair
page, to the editor: the forms post through the interface's own origin check.
"""

from __future__ import annotations

import json

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.test_a_refused_spec_can_be_repaired import PROFILE
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

PORT = free_port()
BASE_URL = f"http://127.0.0.1:{PORT}"


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("refused-spec")
    spec = data_dir / "metaseed" / "specs" / "test-broken" / "1.0" / "profile.yaml"
    spec.parent.mkdir(parents=True)
    spec.write_text(PROFILE)
    (data_dir / "datasets").mkdir()
    (data_dir / "datasets" / "test-on-broken.json").write_text(
        json.dumps(
            {
                "name": "test-on-broken",
                "profile": "test-broken",
                "version": "1.0",
                "entities": [{"_type": "Agent", "name": "Ada", "_node_id": "a1"}],
            }
        )
    )
    with ui_server(PORT, data_dir):
        yield data_dir


@pytest.fixture
def browser(data_dir):
    options = Options()
    for arg in ("--headless=new", "--window-size=1600,1200", "--no-sandbox"):
        options.add_argument(arg)
    driver = webdriver.Chrome(options=options)
    yield driver
    driver.quit()


def _visible(driver, testid: str):
    return WebDriverWait(driver, 10).until(
        ec.visibility_of_element_located((By.CSS_SELECTOR, f"[data-testid='{testid}']"))
    )


def test_the_dataset_s_notice_leads_to_a_repair_that_opens_the_editor(
    browser, data_dir
) -> None:
    browser.get(f"{BASE_URL}/dataset/test-on-broken/edit")
    assert "holds no item type" in _visible(browser, "dataset-profile-refused").text

    _visible(browser, "dataset-profile-repair").click()
    assert "holds no item type" in _visible(browser, "spec-repair-problem").text

    text = _visible(browser, "spec-repair-text")
    repaired = PROFILE.replace(
        "        type: list\n", "        type: list\n        items: string\n"
    )
    browser.execute_script("arguments[0].value = arguments[1]", text, repaired)
    _visible(browser, "spec-repair-save").click()

    _visible(browser, "btn-tree-layout")
    stored = data_dir / "metaseed" / "specs" / "test-broken" / "1.0" / "profile.yaml"
    assert stored.read_text() == repaired
