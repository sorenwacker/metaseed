"""A reader working through a tutorial in Chrome, for the tutorials' walks.

Every action is a click or a keystroke a reader makes; nothing is sent behind
the page. With ``METASEED_TUTORIAL_SCREENSHOTS`` naming a directory, a walk
saves its screenshots under ``<directory>/<slug>``; ``make
tutorial-screenshots`` writes them into ``docs/images/tutorials``.
``tests/test_docs/test_tutorials_run.py`` checks that each tutorial shows
exactly the screenshots its walk lists in ``SHOTS``.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from selenium import webdriver
from selenium.common.exceptions import (
    StaleElementReferenceException,
    TimeoutException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import Select, WebDriverWait

from tests.test_ui.ui_server import free_port, ui_server

#: What typing 05, 11 and 2003 into a date box gives, by the order the box
#: shows its parts in; Chrome takes that order from the system, not the page.
_DATE_ORDERS = {
    "2003-05-11": ("month", "day", "year"),
    "2003-11-05": ("day", "month", "year"),
}
#: No animation still running, other than one that never ends.
_SETTLED = (
    "return document.getAnimations().every(a => a.playState !== 'running'"
    " || a.effect.getComputedTiming().iterations === Infinity);"
)
_NODE_DRAWN = (
    "const n = window.getNetwork && getNetwork();"
    "return !!(n && n.body.data.nodes.get(arguments[0]));"
)
_NODE_PLACE = (
    "const p = getNetwork().getPositions([arguments[0]])[arguments[0]];"
    "return [Math.round(p.x), Math.round(p.y)];"
)
_NODE_POINT = (
    "const n = getNetwork();"
    "const p = n.canvasToDOM(n.getPositions([arguments[0]])[arguments[0]]);"
    "const box = n.body.container.getBoundingClientRect();"
    "return [n.body.container, p.x - box.width / 2, p.y - box.height / 2];"
)


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    port = free_port()
    with ui_server(port, tmp_path_factory.mktemp("tutorial")):
        yield f"http://127.0.0.1:{port}"


def chrome(download_dir: Path | None = None) -> webdriver.Chrome:
    """A headless Chrome the size of the tutorials' screenshots."""
    options = Options()
    for arg in (
        "--headless=new",
        "--window-size=1400,900",
        "--no-sandbox",
        "--lang=en-GB",
    ):
        options.add_argument(arg)
    if download_dir is not None:
        options.add_experimental_option(
            "prefs", {"download.default_directory": str(download_dir)}
        )
    return webdriver.Chrome(options=options)


@pytest.fixture
def driver():
    browser = chrome()
    yield browser
    browser.quit()


class Reader:
    """A reader working through a tutorial: clicks, keystrokes and screenshots."""

    def __init__(self, driver: webdriver.Chrome, slug: str) -> None:
        self.driver = driver
        self.shots: list[str] = []
        self._date_order: tuple[str, ...] | None = None
        folder = os.environ.get("METASEED_TUTORIAL_SCREENSHOTS")
        self.folder = Path(folder) / slug if folder else None

    def visible(self, by: str, selector: str, timeout: float = 15):
        return WebDriverWait(self.driver, timeout).until(
            ec.visibility_of_element_located((by, selector))
        )

    def css(self, selector: str, timeout: float = 15):
        return self.visible(By.CSS_SELECTOR, selector, timeout)

    def button(self, text: str, timeout: float = 15):
        return self.visible(By.XPATH, f"//button[normalize-space()='{text}']", timeout)

    def named(self, selector: str, name: str, timeout: float = 15):
        """The control ``selector`` finds, once it shows ``name``, as the page says.

        A control found by its test id alone passed while it read otherwise
        than the tutorial tells the reader to look for. The name stands as
        whole words in what the control shows, which may also hold an arrow or
        a count, as *Optional Fields (2)* does. A select shows its chosen
        option, an input its value. A control the page redraws after a click,
        as a plugin's switch is, is waited for until it shows the name.
        """
        pattern = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)")
        read: list[str] = []

        def showing(_driver):
            element = self.css(selector, timeout)
            if element.tag_name == "select":
                texts = [Select(element).first_selected_option.text]
            else:
                # As drawn, and as written: a style may draw it in capitals.
                texts = [
                    element.text or element.get_attribute("value") or "",
                    element.get_attribute("textContent") or "",
                ]
            read[:] = [" ".join(text.split()) for text in texts]
            return element if any(pattern.search(text) for text in read) else False

        try:
            return WebDriverWait(
                self.driver,
                timeout,
                ignored_exceptions=(StaleElementReferenceException,),
            ).until(showing)
        except TimeoutException:
            shown = read[0] if read else ""
            raise AssertionError(
                f"{selector} reads {shown!r}; the tutorial says {name!r}"
            ) from None

    def shows(self, text: str, timeout: float = 15):
        """The shown element whose own text is ``text``, such as a heading.

        Its own text, so a heading followed by a count badge is found by its
        name; the first shown one, since a page may hold a hidden copy.
        """
        xpath = f"//*[text()[normalize-space()='{text}']]"

        def shown(driver):
            return next(
                (e for e in driver.find_elements(By.XPATH, xpath) if e.is_displayed()),
                False,
            )

        # A page drawn again between the find and the look is looked at again.
        return WebDriverWait(
            self.driver, timeout, ignored_exceptions=(StaleElementReferenceException,)
        ).until(shown, f"{text!r} not shown")

    def labelled(self, scope, label: str):
        """The shown input, select or box in ``scope`` whose label reads ``label``.

        A label holds its control, as a checkbox's does, or stands beside it in
        one form group, as the Builder and the forms draw them; a mark such as the
        required field's ``*`` is not part of the name. A form that draws the
        settings of every choice and shows one has a control of the same
        label in each, so the shown one is meant.
        """
        named = f"label[text()[normalize-space()='{label}']]"
        controls = scope.find_elements(
            By.XPATH,
            f".//{named}//*[self::input or self::select or self::textarea]"
            " | .//*[contains(concat(' ', @class, ' '), ' form-group ')]"
            f"[{named}]//*[self::input or self::select or self::textarea]",
        )
        shown = [c for c in controls if c.is_displayed()]
        assert shown, f"no control labelled {label!r} is shown"
        return shown[0]

    def click(self, element) -> None:
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});",
            element,
        )
        WebDriverWait(self.driver, 10).until(ec.element_to_be_clickable(element))
        element.click()

    def type(self, element, text: str) -> None:
        self.click(element)
        element.clear()
        element.send_keys(text)

    def type_date(self, element, iso: str) -> None:
        """Type a date in the order the browser's date field shows its parts."""
        year, month, day = iso.split("-")
        parts = {"year": year, "month": month, "day": day}
        order = self.date_order()
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});",
            element,
        )
        element.clear()
        element.send_keys("".join(parts[part] for part in order))
        assert element.get_attribute("value") == iso

    def date_order(self) -> tuple[str, ...]:
        """The order this browser's date boxes take their parts in."""
        if self._date_order is None:
            self.driver.execute_script(
                "const box = document.createElement('input');"
                "box.type = 'date'; box.id = 'date-order-probe';"
                "document.body.prepend(box);"
            )
            probe = self.driver.find_element(By.ID, "date-order-probe")
            probe.send_keys("05112003")
            typed = probe.get_attribute("value")
            self.driver.execute_script("arguments[0].remove();", probe)
            self._date_order = _DATE_ORDERS.get(typed, ("year", "month", "day"))
        return self._date_order

    def shot(self, name: str, element=None) -> None:
        """Save the screenshot ``name``, of ``element`` or of the window.

        Taken once the page has stopped moving: a card still fading in came
        out as an empty frame.
        """
        self.shots.append(name)
        if self.folder is None:
            return
        if element is not None:
            self.driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});",
                element,
            )
        WebDriverWait(self.driver, 10).until(
            lambda d: d.execute_script(_SETTLED), "the page kept moving"
        )
        self.folder.mkdir(parents=True, exist_ok=True)
        target = str(self.folder / f"{name}.png")
        if element is None:
            self.driver.save_screenshot(target)
        else:
            element.screenshot(target)

    def text_appears(self, container: str, text: str, timeout: float = 15) -> None:
        try:
            WebDriverWait(self.driver, timeout).until(
                ec.text_to_be_present_in_element((By.CSS_SELECTOR, container), text)
            )
        except TimeoutException:
            pytest.fail(f"{text!r} not in {container}: {self.text_of(container)!r}")

    def text_of(self, container: str) -> str:
        found = self.driver.find_elements(By.CSS_SELECTOR, container)
        return found[0].text if found else "(not on the page)"

    # -- The Builder -------------------------------------------------------

    def add_entity(self, name: str) -> None:
        self.click(self.visible(By.XPATH, "//*[normalize-space()='New Entity']"))
        self.type(self.css("#new-entity-name"), name)
        self.click(self.button("Add Entity"))
        WebDriverWait(self.driver, 15).until(
            lambda d: d.execute_script(_NODE_DRAWN, name)
        )

    def open_entity(self, name: str) -> None:
        """Click the entity's box on the canvas, as a reader does.

        Clicked once its place has held for three reads, as a reader clicks a
        box that is still: a click sent as soon as the SEEK-ready template's
        seven boxes were drawn once opened no editor.
        """
        WebDriverWait(self.driver, 15).until(
            lambda d: d.execute_script(_NODE_DRAWN, name)
        )
        places: list[list[int]] = []

        def resting(driver) -> bool:
            places.append(driver.execute_script(_NODE_PLACE, name))
            return len(places) > 2 and places[-1] == places[-2] == places[-3]

        WebDriverWait(self.driver, 15, poll_frequency=0.2).until(
            resting, f"{name}'s box kept moving"
        )
        panel = self.driver.find_element(By.ID, "editor-panel")
        if panel.is_displayed():
            self.click(self.css("[aria-label='Close the editor']"))
            WebDriverWait(self.driver, 10).until(ec.invisibility_of_element(panel))
        container, dx, dy = self.driver.execute_script(_NODE_POINT, name)
        ActionChains(self.driver).move_to_element_with_offset(
            container, int(dx), int(dy)
        ).click().perform()
        self.text_appears("#editor-title", name)

    def field_row(self, name: str):
        return self.visible(
            By.XPATH,
            "//div[contains(@class, 'field-card-header')]"
            f"[starts-with(normalize-space(.), '{name} ')]",
        )

    def add_field(self, name: str, field_type: str) -> None:
        """Under **Fields**, a name, a type and **+**."""
        # The heading holds a count of the fields after its name.
        self.visible(
            By.XPATH,
            "//*[@id='editor-content']//h4[text()[normalize-space()='Fields']]",
        )
        form = self.css("#editor-content form.add-field-inline")
        self.type(form.find_element(By.NAME, "name"), name)
        Select(form.find_element(By.NAME, "field_type")).select_by_value(field_type)
        self.click(
            self.named("#editor-content form.add-field-inline button[type=submit]", "+")
        )
        self.field_row(name)

    def open_field(self, name: str):
        self.click(self.field_row(name))
        return self.button("Save Field")

    def save_field(self, save_button) -> None:
        self.click(save_button)
        WebDriverWait(self.driver, 10).until(ec.invisibility_of_element(save_button))

    # -- The dataset -------------------------------------------------------

    def cell(self, table: str, row: int, column: str):
        """Click a cell of the table of ``table``'s rows and return its input."""
        self.click(self.css(f"#row-{table}-{row} td[data-col={column}]"))
        return self.css(f"#row-{table}-{row} td[data-col={column}] input.cell-input")

    def fill_row(self, table: str, row: int, values: dict[str, str]) -> None:
        for column, value in values.items():
            # The click selected the cell's text; typing replaces it.
            self.cell(table, row, column).send_keys(value, Keys.TAB)

    def marked_fields(self, form) -> list[str]:
        """The names of the form's fields marked as failing a check."""
        return [
            field.get_attribute("name")
            for field in form.find_elements(
                By.CSS_SELECTOR,
                "input.field-error, select.field-error, textarea.field-error",
            )
        ]

    def validate_dataset(self, timeout: float = 180):
        """Click **Validate** and wait, as a reader does, until it has run.

        The button reads *Validating...* while the dataset is checked, and a
        check asks the Ontology Lookup Service for each term: up to 30 seconds
        a term while the service is slow, so the panel came after the 15
        seconds a control is waited for.
        """
        button = self.css("[data-testid=btn-validate-dataset]")
        self.click(button)
        WebDriverWait(self.driver, timeout).until(
            lambda _: button.text.strip() == "Validate", "Validate did not finish"
        )
        return self.css("#validation-panel")
