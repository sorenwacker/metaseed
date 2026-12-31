"""The tutorial *Build your own standard, then use it*, followed in a browser.

docs/tutorials/your-own-standard.md, step by step: every action is a click or
a keystroke a reader makes, and nothing is sent behind the page. The tests the
Spec Builder had sent their requests with ``fetch``, so a name field that ate
its hyphens, a rule form that lost its field and a rule type no validator ran
all passed them.

With ``METASEED_TUTORIAL_SCREENSHOTS`` naming a directory, the test saves the
tutorial's screenshots there; ``make tutorial-screenshots`` writes them into
``docs/images/tutorials``. ``tests/test_docs/test_tutorials_run.py``
checks that the tutorial shows exactly the screenshots listed in ``SHOTS``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import Select, WebDriverWait

from tests.test_ui.ui_server import free_port, ui_server

pytestmark = pytest.mark.selenium

SLUG = "your-own-standard"

#: The screenshots the tutorial shows, in the order the test takes them.
SHOTS = (
    "01-start",
    "02-profile",
    "03-survey",
    "04-samples",
    "05-date-rule",
    "06-saved",
    "07-new-dataset",
    "08-date-rule-fires",
    "09-sample-rules-fire",
    "10-valid",
)

#: The dataset the tutorial names ``north-field-2026``; a test's datasets are
#: named ``test-...``. The screenshots crop to the form or the panel, which
#: do not show the name.
DATASET = "test-north-field-2026"

# Each rule of step 7: name, Rule Type label, Applies To, settings, message.
# One per type the dialog offers: tests/test_docs/test_tutorials_run.py
# fails when the dialog offers a type no rule here has.
# A setting is (CSS selector inside the dialog's form, value); a select is
# chosen by its visible text.
RULES = (
    (
        "dates_in_order",
        "Date Range",
        "Survey",
        (
            ("#fields-date_range input[name=start_field]", "start_date"),
            ("#fields-date_range input[name=end_field]", "end_date"),
        ),
        "The survey ends before it starts.",
    ),
    (
        "has_a_date",
        "Auto-detect from fields",
        "Survey",
        (("#fields-condition input[name=condition]", "start_date OR end_date"),),
        "Give at least one of the dates.",
    ),
    (
        "at_least_one_sample",
        "List Cardinality",
        "Survey",
        (
            ("#fields-target input[name=field]", "samples"),
            ("#fields-cardinality input[name=min_items]", "1"),
        ),
        "A survey needs at least one sample.",
    ),
    (
        "coordinates_together",
        "Coordinate Pair",
        "Sample",
        (
            ("#fields-coordinate_pair input[name=lat_field]", "latitude"),
            ("#fields-coordinate_pair input[name=lon_field]", "longitude"),
        ),
        "Give both latitude and longitude, or neither.",
    ),
    (
        "unique_sample_ids",
        "Uniqueness",
        "Sample",
        (
            ("#fields-target input[name=field]", "sample_id"),
            ("#fields-uniqueness select[name=unique_within]", "Parent"),
        ),
        "Two samples in this survey share an ID.",
    ),
    (
        "core_needs_depth",
        "Conditional (A OR B, A AND B)",
        "Sample",
        (("[data-testid=rule-require]", "depth_cm"),),
        "A core sample needs its depth.",
    ),
    (
        "repeat_names_a_sample",
        "Reference Integrity",
        "Sample",
        (
            ("#fields-target input[name=field]", "repeat_of"),
            ("#fields-reference input[name=reference]", "Sample.sample_id"),
        ),
        "A repeat must name a sample of this dataset.",
    ),
)

#: core_needs_depth's condition, set with **Add condition**: field, operator, value.
WHEN = ("method", "==", "core")

# Step 11's rows and step 12's corrections: column -> value.
ROWS = (
    {"sample_id": "S1", "latitude": "52.1", "depth_cm": "5", "method": "auger"},
    {"sample_id": "S1", "latitude": "52.2", "longitude": "4.4", "method": "core"},
    {
        "sample_id": "S3",
        "latitude": "52.3",
        "longitude": "4.5",
        "depth_cm": "10",
        "method": "auger",
        "repeat_of": "S9",
    },
)
CORRECTIONS = (
    {"longitude": "4.4"},
    {"sample_id": "S2", "depth_cm": "30"},
    {"repeat_of": "S1"},
)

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


@pytest.fixture
def driver():
    options = Options()
    for arg in (
        "--headless=new",
        "--window-size=1400,900",
        "--no-sandbox",
        "--lang=en-GB",
    ):
        options.add_argument(arg)
    browser = webdriver.Chrome(options=options)
    yield browser
    browser.quit()


class Reader:
    """A reader working through the tutorial: clicks, keystrokes and screenshots."""

    def __init__(self, driver: webdriver.Chrome) -> None:
        self.driver = driver
        self.shots: list[str] = []
        self._date_order: tuple[str, ...] | None = None
        folder = os.environ.get("METASEED_TUTORIAL_SCREENSHOTS")
        self.folder = Path(folder) / SLUG if folder else None

    def visible(self, by: str, selector: str, timeout: float = 15):
        return WebDriverWait(self.driver, timeout).until(
            ec.visibility_of_element_located((by, selector))
        )

    def css(self, selector: str, timeout: float = 15):
        return self.visible(By.CSS_SELECTOR, selector, timeout)

    def button(self, text: str, timeout: float = 15):
        return self.visible(By.XPATH, f"//button[normalize-space()='{text}']", timeout)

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
        """Click the entity's box on the canvas, as a reader does."""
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
        form = self.css("#editor-content form.add-field-inline")
        self.type(form.find_element(By.NAME, "name"), name)
        Select(form.find_element(By.NAME, "field_type")).select_by_value(field_type)
        self.click(form.find_element(By.CSS_SELECTOR, "button[type=submit]"))
        self.field_row(name)

    def open_field(self, name: str):
        self.click(self.field_row(name))
        return self.button("Save Field")

    def save_field(self, save_button) -> None:
        self.click(save_button)
        WebDriverWait(self.driver, 10).until(ec.invisibility_of_element(save_button))

    def add_rule(self, name, type_label, applies_to, settings, message) -> None:
        self.click(self.css("button[data-tab=rules]"))
        add = self.css("form.add-rule-form")
        self.type(add.find_element(By.NAME, "name"), name)
        self.click(add.find_element(By.CSS_SELECTOR, "button[type=submit]"))
        # The rule opens in the dialog, as the tutorial says.
        form = self.css("#validation-rule-modal form.rule-form")
        Select(form.find_element(By.ID, "rule-type-select")).select_by_visible_text(
            type_label
        )
        self.type(form.find_element(By.NAME, "applies_to"), applies_to)
        self.type(form.find_element(By.NAME, "message"), message)
        for selector, value in settings:
            control = form.find_element(By.CSS_SELECTOR, selector)
            if control.tag_name == "select":
                Select(control).select_by_visible_text(value)
            else:
                self.type(control, value)
        if name == "core_needs_depth":
            self.click(form.find_element(By.CSS_SELECTOR, "[data-testid=add-when-row]"))
            row = form.find_elements(By.CSS_SELECTOR, "#when-rows .predicate-row")[-1]
            field, op, value = WHEN
            self.type(row.find_element(By.NAME, "when_field"), field)
            Select(row.find_element(By.NAME, "when_op")).select_by_value(op)
            self.type(row.find_element(By.NAME, "when_value"), value)
        if name == "dates_in_order":
            self.shot("05-date-rule", self.css("#validation-rule-modal .modal-dialog"))
        self.click(
            form.find_element(By.XPATH, ".//button[normalize-space()='Save Rule']")
        )
        WebDriverWait(self.driver, 10).until(
            ec.invisibility_of_element_located((By.ID, "validation-rule-modal"))
        )
        self.text_appears("#validation-rules-panel", name)

    # -- The dataset -------------------------------------------------------

    def cell(self, row: int, column: str):
        """Click a table cell, as a reader does, and return its input."""
        self.click(self.css(f"#row-samples-{row} td[data-col={column}]"))
        return self.css(f"#row-samples-{row} td[data-col={column}] input.cell-input")

    def fill_row(self, row: int, values: dict[str, str]) -> None:
        for column, value in values.items():
            cell = self.cell(row, column)
            cell.clear()
            cell.send_keys(value, Keys.TAB)

    def marked_fields(self, form) -> list[str]:
        """The names of the form's fields marked as failing a check."""
        return [
            field.get_attribute("name")
            for field in form.find_elements(
                By.CSS_SELECTOR,
                "input.field-error, select.field-error, textarea.field-error",
            )
        ]

    def validate_dataset(self):
        self.click(self.css("[data-testid=btn-validate-dataset]"))
        return self.css("#validation-panel")


def test_a_reader_can_follow_the_tutorial(driver, base_url) -> None:
    reader = Reader(driver)
    driver.get(f"{base_url}/")

    # 1. Start a new specification.
    reader.click(reader.visible(By.XPATH, "//header//a[normalize-space()='Builder']"))
    start = reader.visible(By.XPATH, "//*[normalize-space()='Start from Scratch']")
    reader.shot("01-start", start.find_element(By.XPATH, "./ancestor::a[1]"))
    reader.click(start)

    # 2. Name it. The name is typed with its hyphen, as a reader types it.
    profile = reader.css("#tab-profile")
    reader.type(profile.find_element(By.NAME, "name"), "soil-survey")
    reader.type(profile.find_element(By.NAME, "version"), "1.0")
    reader.type(profile.find_element(By.NAME, "display_name"), "Soil Survey")
    reader.type(
        profile.find_element(By.NAME, "description"),
        "Soil samples taken during a field survey.",
    )
    assert profile.find_element(By.NAME, "name").get_attribute("value") == "soil-survey"
    reader.shot("02-profile", profile)
    reader.click(profile.find_element(By.XPATH, ".//button[normalize-space()='Apply']"))

    # 3-4. The Survey and its fields; the title is required.
    reader.add_entity("Survey")
    reader.open_entity("Survey")
    for name, field_type in (
        ("title", "string"),
        ("start_date", "date"),
        ("end_date", "date"),
    ):
        reader.add_field(name, field_type)
    save = reader.open_field("title")
    reader.click(reader.css("#editor-content input[name=required]"))
    reader.save_field(save)
    reader.shot("03-survey")

    # 5. The Sample, its identifier and the depth's minimum.
    reader.add_entity("Sample")
    reader.open_entity("Sample")
    for name, field_type in (
        ("sample_id", "string"),
        ("latitude", "float"),
        ("longitude", "float"),
        ("depth_cm", "integer"),
        ("method", "string"),
        ("repeat_of", "string"),
    ):
        reader.add_field(name, field_type)
    save = reader.open_field("sample_id")
    reader.click(reader.css("#editor-content input[name=is_identifier]"))
    reader.save_field(save)
    save = reader.open_field("depth_cm")
    reader.type(reader.css("#editor-content input[name=minimum]"), "0")
    reader.save_field(save)

    # 6. The samples in the survey.
    reader.open_entity("Survey")
    reader.add_field("samples", "list")
    save = reader.open_field("samples")
    reader.type(reader.css("#editor-content input[name=items]"), "Sample")
    reader.save_field(save)
    reader.shot("04-samples")

    # 7. One rule of each type.
    for rule in RULES:
        reader.add_rule(*rule)

    # 8. Save; nothing is left unsaved.
    reader.click(reader.button("Save"))
    reader.text_appears("#notification-container", "Saved to")
    WebDriverWait(driver, 10).until(
        ec.invisibility_of_element_located((By.CSS_SELECTOR, ".unsaved-indicator"))
    )
    # The notice names the file, which is under this machine's temporary
    # folder: not for the docs. It fades after five seconds.
    WebDriverWait(driver, 15).until(
        ec.invisibility_of_element_located(
            (By.CSS_SELECTOR, "#notification-container .notification")
        )
    )
    reader.click(reader.css("[aria-label='Close the editor']"))
    reader.shot("06-saved")

    # 9. A dataset with it.
    reader.click(reader.visible(By.XPATH, "//header//a[normalize-space()='Datasets']"))
    reader.click(reader.button("+ New Dataset"))
    start = reader.css("[data-testid='profile-soil-survey-v1.0']")
    card = start.find_element(
        By.XPATH, "./ancestor::div[@class='profile-option-container']"
    )
    reader.shot("07-new-dataset", card)
    reader.click(start)
    reader.type(reader.css("#new-dataset-name"), DATASET)
    reader.click(reader.css("[data-testid=btn-create-dataset]"))
    form = reader.css("[data-testid=form-entity]")
    # The page is the new dataset's: its tab names it.
    WebDriverWait(driver, 10).until(ec.title_is(f"{DATASET} - Metaseed"))

    # 10. The survey: no date, then the dates the wrong way round.
    reader.type(form.find_element(By.NAME, "title"), "North field soil survey")
    reader.click(reader.css("[data-testid=btn-validate]"))
    reader.text_appears("#record-validation-results", "Give at least one of the dates.")
    reader.click(reader.css("[data-testid=section-optional-toggle]"))
    reader.type_date(reader.css("input[name=start_date]"), "2026-06-10")
    reader.type_date(reader.css("input[name=end_date]"), "2026-06-01")
    reader.click(reader.css("[data-testid=btn-validate]"))
    reader.text_appears(
        "#record-validation-results", "The survey ends before it starts."
    )
    # The form marks the field the failed check is listed under, and only it:
    # the first Validate's mark has given way.
    assert reader.marked_fields(form) == ["end_date"]
    reader.shot("08-date-rule-fires", reader.css("#record-validation-results"))
    reader.type_date(reader.css("input[name=end_date]"), "2026-06-20")
    reader.click(reader.css("[data-testid=btn-create]"))
    reader.css("[data-testid=inline-add-row-samples]")
    # With its first record the dataset gets its bar.
    reader.text_appears("[data-testid=dataset-bar]", DATASET)
    reader.validate_dataset()
    reader.text_appears("#validation-results", "A survey needs at least one sample.")

    # 11. Three samples, each breaking a rule.
    reader.click(reader.css("[aria-label='Close the validation panel']"))
    for row, values in enumerate(ROWS):
        reader.click(reader.css("[data-testid=inline-add-row-samples]"))
        reader.fill_row(row, values)
    reader.click(reader.css("[data-testid=btn-update]"))
    reader.css("[data-testid=form-success], [data-testid=form-warning]")
    panel = reader.validate_dataset()
    for message in (
        "Give both latitude and longitude, or neither.",
        "Two samples in this survey share an ID.",
        "A core sample needs its depth.",
        "A repeat must name a sample of this dataset.",
    ):
        reader.text_appears("#validation-results", message)
    reader.shot("09-sample-rules-fire", panel)

    # 12. Corrected, every record is valid.
    reader.click(reader.css("[aria-label='Close the validation panel']"))
    for row, values in enumerate(CORRECTIONS):
        reader.fill_row(row, values)
    reader.click(reader.css("[data-testid=btn-update]"))
    reader.css("[data-testid=form-success]")
    panel = reader.validate_dataset()
    reader.text_appears("#validation-results", "All entities are valid")
    reader.shot("10-valid", panel)

    assert tuple(reader.shots) == SHOTS
