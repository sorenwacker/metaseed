"""The tutorial *Build your own standard, then use it*, followed in a browser.

docs/tutorials/your-own-standard.md, step by step: every action is a click or
a keystroke a reader makes, and nothing is sent behind the page. The tests the
Spec Builder had sent their requests with ``fetch``, so a name field that ate
its hyphens, a rule form that lost its field and a rule type no validator ran
all passed them.

The reader and the screenshots are ``tests/test_ui/tutorial_reader.py``'s.
"""

from __future__ import annotations

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import Select, WebDriverWait

from tests.test_ui.tutorial_reader import (  # noqa: F401 - the fixtures
    Reader,
    base_url,
    driver,
)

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
# A setting is (its label in the dialog, value); a select is chosen by its
# visible text.
RULES = (
    (
        "dates_in_order",
        "Date Range",
        "Survey",
        (
            ("Start Field", "start_date"),
            ("End Field", "end_date"),
        ),
        "The survey ends before it starts.",
    ),
    (
        "has_a_date",
        "Auto-detect from fields",
        "Survey",
        (("Condition", "start_date OR end_date"),),
        "Give at least one of the dates.",
    ),
    (
        "at_least_one_sample",
        "List Cardinality",
        "Survey",
        (
            ("Field", "samples"),
            ("Min Items", "1"),
        ),
        "A survey needs at least one sample.",
    ),
    (
        "coordinates_together",
        "Coordinate Pair",
        "Sample",
        (
            ("Latitude Field", "latitude"),
            ("Longitude Field", "longitude"),
        ),
        "Give both latitude and longitude, or neither.",
    ),
    (
        "unique_sample_ids",
        "Uniqueness",
        "Sample",
        (
            ("Field", "sample_id"),
            ("Unique Within", "Parent"),
        ),
        "Two samples in this survey share an ID.",
    ),
    (
        "core_needs_depth",
        "Conditional (A OR B, A AND B)",
        "Sample",
        (("Require these fields", "depth_cm"),),
        "A core sample needs its depth.",
    ),
    (
        "repeat_names_a_sample",
        "Reference Integrity",
        "Sample",
        (
            ("Field", "repeat_of"),
            ("Reference", "Sample.sample_id"),
        ),
        "A repeat must name a sample of this dataset.",
    ),
)

#: What the page names and the walk does not reach, with the reason.
UNWALKED = {
    "Global": "the rule keeps Parent; Global is named as its other choice",
    "Your Specifications": "What next: where to open the standard later, not a step",
}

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


class StandardReader(Reader):
    """The reader of this tutorial, who also adds rules."""

    def __init__(self, browser) -> None:
        super().__init__(browser, SLUG)

    def add_rule(self, name, type_label, applies_to, settings, message) -> None:
        self.click(self.named("button[data-tab=rules]", "Rules"))
        add = self.css("form.add-rule-form")
        self.type(add.find_element(By.NAME, "name"), name)
        self.click(self.named("form.add-rule-form button[type=submit]", "+ Add"))
        # The rule opens in the dialog, as the tutorial says.
        form = self.css("#validation-rule-modal form.rule-form")
        Select(self.labelled(form, "Rule Type")).select_by_visible_text(type_label)
        self.type(self.labelled(form, "Applies To"), applies_to)
        self.type(self.labelled(form, "Custom Error Message"), message)
        for label, value in settings:
            control = self.labelled(form, label)
            if control.tag_name == "select":
                Select(control).select_by_visible_text(value)
            else:
                self.type(control, value)
        if name == "core_needs_depth":
            self.click(
                self.named(
                    "#validation-rule-modal [data-testid=add-when-row]", "Add condition"
                )
            )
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


def test_a_reader_can_follow_the_tutorial(driver, base_url) -> None:  # noqa: F811 - the imported fixtures
    reader = StandardReader(driver)
    driver.get(f"{base_url}/")

    # 1. Start a new specification.
    reader.click(reader.visible(By.XPATH, "//header//a[normalize-space()='Builder']"))
    start = reader.visible(By.XPATH, "//*[normalize-space()='Start from Scratch']")
    reader.shot("01-start", start.find_element(By.XPATH, "./ancestor::a[1]"))
    reader.click(start)

    # 2. Name it. The name is typed with its hyphen, as a reader types it.
    reader.named("button[data-tab=profile]", "Profile")
    profile = reader.css("#tab-profile")
    reader.type(reader.labelled(profile, "Name"), "soil-survey")
    reader.type(reader.labelled(profile, "Version"), "1.0")
    reader.type(reader.labelled(profile, "Display Name"), "Soil Survey")
    reader.type(
        reader.labelled(profile, "Description"),
        "Soil samples taken during a field survey.",
    )
    assert reader.labelled(profile, "Name").get_attribute("value") == "soil-survey"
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
    reader.click(reader.labelled(reader.css("#editor-content"), "Required"))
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
    reader.click(reader.labelled(reader.css("#editor-content"), "Identifier"))
    reader.save_field(save)
    save = reader.open_field("depth_cm")
    reader.type(reader.labelled(reader.css("#editor-content"), "Minimum"), "0")
    reader.save_field(save)

    # 6. The samples in the survey.
    reader.open_entity("Survey")
    reader.add_field("samples", "list")
    save = reader.open_field("samples")
    reader.type(
        reader.labelled(reader.css("#editor-content"), "Items/Target Entity"), "Sample"
    )
    reader.save_field(save)
    reader.shot("04-samples")

    # 7. One rule of each type.
    for rule in RULES:
        reader.add_rule(*rule)

    # 8. Save; nothing is left unsaved.
    reader.click(reader.button("Save"))
    reader.text_appears("#notification-container", "Saved Soil Survey 1.0")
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
    start = reader.named("[data-testid='profile-soil-survey-v1.0']", "Start v1.0")
    card = start.find_element(
        By.XPATH, "./ancestor::div[@class='profile-option-container']"
    )
    assert "Soil Survey" in card.text, card.text
    reader.shot("07-new-dataset", card)
    reader.click(start)
    reader.type(reader.css("#new-dataset-name"), DATASET)
    reader.click(reader.named("[data-testid=btn-create-dataset]", "Create dataset"))
    form = reader.css("[data-testid=form-entity]")
    # The page is the new dataset's: its tab names it.
    WebDriverWait(driver, 10).until(ec.title_is(f"{DATASET} - Metaseed"))

    # 10. The survey: no date, then the dates the wrong way round.
    reader.type(reader.labelled(form, "Title"), "North field soil survey")
    reader.click(reader.named("[data-testid=btn-validate]", "Validate"))
    # Two rules answer: no date, and no sample yet.
    reader.text_appears("#record-validation-results", "Give at least one of the dates.")
    reader.text_appears(
        "#record-validation-results", "A survey needs at least one sample."
    )
    reader.click(
        reader.named("[data-testid=section-optional-toggle]", "Optional Fields")
    )
    reader.type_date(reader.css("input[name=start_date]"), "2026-06-10")
    reader.type_date(reader.css("input[name=end_date]"), "2026-06-01")
    reader.click(reader.named("[data-testid=btn-validate]", "Validate"))
    reader.text_appears(
        "#record-validation-results", "The survey ends before it starts."
    )
    # The form marks the field the failed check is listed under, and only it:
    # the first Validate's mark has given way.
    assert reader.marked_fields(form) == ["end_date"]
    reader.shot("08-date-rule-fires", reader.css("#record-validation-results"))
    reader.type_date(reader.css("input[name=end_date]"), "2026-06-20")
    reader.click(reader.named("[data-testid=btn-create]", "Create"))
    reader.css("[data-testid=inline-add-row-samples]")
    # With its first record the dataset gets its bar.
    reader.text_appears("[data-testid=dataset-bar]", DATASET)
    reader.validate_dataset()
    reader.text_appears("#validation-results", "A survey needs at least one sample.")

    # 11. Three samples, each breaking a rule.
    reader.click(reader.css("[aria-label='Close the validation panel']"))
    reader.shows("Related Entities")
    reader.shows("Samples")
    for row, values in enumerate(ROWS):
        reader.click(reader.named("[data-testid=inline-add-row-samples]", "+ Add"))
        reader.fill_row("samples", row, values)
    reader.click(reader.named("[data-testid=btn-update]", "Save"))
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
        reader.fill_row("samples", row, values)
    reader.click(reader.css("[data-testid=btn-update]"))
    reader.css("[data-testid=form-success]")
    panel = reader.validate_dataset()
    reader.text_appears("#validation-results", "All entities are valid")
    reader.shot("10-valid", panel)

    assert tuple(reader.shots) == SHOTS
