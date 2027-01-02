"""The Explorer names each profile with its version and filters by state.

Comparing MIAPPE 1.1 with 1.2, the *Show/Hide* switches and the entity panel's
field tags read *MIAPPE* twice, and a profile explored alone was headed
`miappe/1.1`. The third switch read *Common* and hid every entity both profiles
hold, the changed ones with them, so hiding the unchanged entities emptied the
canvas although every entity had changed.
"""

from __future__ import annotations

import contextlib

import pytest
from selenium import webdriver
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import Select, WebDriverWait

from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium


@pytest.fixture(scope="module")
def explorer(tmp_path_factory):
    """A browser on the Explorer of a server of its own."""
    port = free_port()
    with ui_server(port, tmp_path_factory.mktemp("explorer-names")):
        options = Options()
        for arg in ("--headless=new", "--window-size=1600,1000", "--no-sandbox"):
            options.add_argument(arg)
        driver = webdriver.Chrome(options=options)
        driver.base = f"http://127.0.0.1:{port}"
        try:
            yield driver
        finally:
            driver.quit()


def _choose(driver, side: str, profile: str, version: str) -> None:
    Select(driver.find_element(By.ID, f"{side}-profile")).select_by_value(profile)
    WebDriverWait(driver, 15).until(
        lambda d: (
            version
            in [
                o.get_attribute("value")
                for o in Select(d.find_element(By.ID, f"{side}-version")).options
            ]
        )
    )
    Select(driver.find_element(By.ID, f"{side}-version")).select_by_value(version)


def _open(
    driver, base: tuple[str, str], compare: tuple[str, str] | None = None
) -> None:
    driver.get(f"{driver.base}/explore/")
    WebDriverWait(driver, 15).until(
        ec.visibility_of_element_located((By.ID, "base-profile"))
    )
    _choose(driver, "base", *base)
    if compare:
        _choose(driver, "compare", *compare)
    driver.find_element(By.ID, "compare-btn").click()
    WebDriverWait(driver, 20).until(
        lambda d: d.execute_script(
            "return Boolean(typeof ERD !== 'undefined' && ERD.getNetwork() && ERD.getNodes().length)"
        )
    )


def _texts(driver, selector: str) -> list[str]:
    return [element.text for element in driver.find_elements(By.CSS_SELECTOR, selector)]


def _reads(driver, selector: str, expected: list[str]) -> None:
    """Wait until the first elements matching ``selector`` read ``expected``.

    The entity panel slides in; until it has, its text is clipped and reads
    empty, which failed the test under load.
    """
    shown: list[str] = []

    def reads(d) -> bool:
        shown[:] = _texts(d, selector)[: len(expected)]
        return shown == expected

    # On a timeout the assert below names what the panel read instead.
    with contextlib.suppress(TimeoutException):
        WebDriverWait(
            driver, 10, ignored_exceptions=(StaleElementReferenceException,)
        ).until(reads)
    assert shown == expected


def _switch(driver, label: str) -> None:
    toggle = driver.find_element(
        By.XPATH,
        f"//div[@id='filter-section']//label[.//span[normalize-space()='{label}']]//input",
    )
    toggle.click()


def _shown(driver) -> list[str]:
    return sorted(driver.execute_script("return ERD.getNodes().getIds().map(String)"))


def test_the_switches_and_the_panel_name_each_version(explorer) -> None:
    _open(explorer, ("miappe", "1.1"), ("miappe", "1.2"))

    assert _texts(explorer, "#filter-section .filter-label") == [
        "Only in MIAPPE 1.1",
        "Only in MIAPPE 1.2",
        "Unchanged",
    ]
    explorer.execute_script(
        "selectEntity(ERD.getNodes().get().find(n => n.data.name === 'Environment').id)"
    )
    WebDriverWait(explorer, 10).until(
        ec.visibility_of_element_located(
            (By.CSS_SELECTOR, "#editor-content .field-diff-list")
        )
    )
    _reads(
        explorer,
        "#editor-content .profile-tags .profile-tag",
        ["MIAPPE 1.1", "MIAPPE 1.2"],
    )
    _reads(
        explorer,
        "#editor-content .field-diff-list .profile-tag",
        ["MIAPPE 1.1", "MIAPPE 1.2"],
    )


def test_a_field_one_version_lacks_names_that_version(explorer) -> None:
    # Sample.assay_materials is new in SEEK-ready template 3.0.
    _open(explorer, ("seek-ready-template", "2.0"), ("seek-ready-template", "3.0"))
    explorer.execute_script(
        "selectEntity(ERD.getNodes().get().find(n => n.data.name === 'Sample').id)"
    )
    _reads(
        explorer,
        "#editor-content .field-side.absent",
        ["- not in SEEK-ready template (ISA) 2.0"],
    )


def test_a_profile_explored_alone_is_headed_with_its_version(explorer) -> None:
    _open(explorer, ("miappe", "1.1"))

    assert explorer.find_element(By.ID, "canvas-info").text.startswith(
        "Exploring MIAPPE 1.1"
    )


def test_each_switch_hides_the_entities_of_its_state(explorer) -> None:
    # SEEK-ready template 2.0 against 3.0: one entity unchanged, three changed,
    # two only in 3.0.
    _open(explorer, ("seek-ready-template", "2.0"), ("seek-ready-template", "3.0"))
    states = explorer.execute_script(
        "return Object.fromEntries(ERD.getNodes().get().map(n => [String(n.id), n.data.diff_type]))"
    )
    every = sorted(states)

    _switch(explorer, "Unchanged")
    assert _shown(explorer) == sorted(n for n in every if states[n] != "unchanged")

    _switch(explorer, "Unchanged")
    _switch(explorer, "Only in SEEK-ready template (ISA) 3.0")
    assert _shown(explorer) == sorted(n for n in every if states[n] != "added")
