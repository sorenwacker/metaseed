"""The tutorial *Pull a study from a public repository*, followed in a browser.

docs/tutorials/pull-from-a-repository.md, step by step: every action is a click
or a keystroke a reader makes, and nothing is sent behind the page. It pulls
real studies from ENA and MetaboLights and checks their species with the
public Ontology Lookup Service, so it needs the network. A service that does
not answer skips the walk: the page then reads *Not checked*, and an outside
service's outage is no fault of the application. An Ontology Lookup Service
that does not answer stops only the check that every record is valid; the walk
goes on and skips at its end.

The reader and the screenshots are ``tests/test_ui/tutorial_reader.py``'s.
"""

from __future__ import annotations

import pytest
from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from metaseed.services.ontology import DEFAULT_BASE_URL
from tests.test_ui.tutorial_reader import (  # noqa: F401 - the fixtures
    Reader,
    driver,
)
from tests.test_ui.ui_server import free_port, ui_server

pytestmark = [pytest.mark.selenium, pytest.mark.network]

SLUG = "pull-from-a-repository"

#: The screenshots the tutorial shows, in the order the test takes them.
SHOTS = (
    "01-accession",
    "02-imported",
    "03-records",
    "04-study",
    "05-valid",
    "06-metabolights",
)

ENA = "PRJEB1234"
TITLE = "A haplotype map of foxtail millet genome"
METABOLIGHTS = "MTBLS1"

#: What the page names and the walk does not reach, with the reason.
UNWALKED = {
    "Save": "PRJEB1234 lacks no required field, so no record is filled in and saved",
}

_ROW = "[data-testid=import-row]"
_BAR = (By.CSS_SELECTOR, "[data-testid=dataset-bar]")


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    """The tutorial's server, asking the public OLS as a reader's does.

    The browser tests' servers ask a port nothing listens on (#773), so every
    species in the study read *Not checked*, which is not what a reader sees.
    """
    with pytest.MonkeyPatch.context() as env:
        env.setenv("METASEED_OLS_BASE_URL", DEFAULT_BASE_URL)
        port = free_port()
        with ui_server(port, tmp_path_factory.mktemp("tutorial")):
            yield f"http://127.0.0.1:{port}"


class PullReader(Reader):
    """The reader of this tutorial: the repository box and its outcomes."""

    def new_dataset(self):
        """Datasets, then **+ New Dataset**; returns the identifiers box."""
        self.click(self.visible(By.XPATH, "//nav//a[normalize-space()='Datasets']"))
        self.click(self.named("[data-testid=btn-new-dataset]", "+ New Dataset"))
        self.named("[data-testid=import-new] h3", "From a repository")
        return self.css("[data-testid=import-new-values]")

    def pull(self, button: str, name: str, repository: str) -> str:
        """Press the repository's button, ``name``; returns the dataset's name."""
        self.click(self.named(f"[data-testid=btn-import-new-{button}]", name))
        # The row is drawn again when its outcome arrives, so one found
        # while it waited may be gone by the time its status is read.
        row = WebDriverWait(
            self.driver, 120, ignored_exceptions=(StaleElementReferenceException,)
        ).until(
            lambda d: next(
                (
                    r
                    for r in d.find_elements(By.CSS_SELECTOR, _ROW)
                    if r.get_attribute("data-status") != "waiting"
                ),
                False,
            ),
            f"{repository} gave no outcome",
        )
        if row.get_attribute("data-status") == "not_checked":
            pytest.skip(f"{repository} did not answer")
        assert row.get_attribute("data-status") == "imported", row.text
        assert "Imported" in row.text, row.text
        return row.find_element(
            By.CSS_SELECTOR, "[data-testid=import-dataset-link]"
        ).text

    def link(self, name: str):
        """The link or button the page names ``name``."""
        return self.visible(
            By.XPATH, f"//*[self::a or self::button][normalize-space()='{name}']"
        )

    def shown_types(self) -> set[str]:
        """The record types the dataset's list shows."""
        return {
            badge.text
            for badge in self.driver.find_elements(
                By.CSS_SELECTOR, ".btn-entity .entity-type"
            )
            if badge.is_displayed()
        }

    def record(self, label: str):
        """The record list's button for the record named ``label``."""
        return self.visible(
            By.XPATH,
            "//button[contains(@class,'btn-entity')]"
            f"[.//span[@class='entity-label'][normalize-space()='{label}']]",
        )


def test_a_reader_can_follow_the_tutorial(base_url, driver) -> None:  # noqa: F811
    reader = PullReader(driver, SLUG)
    driver.get(base_url)

    # 1. The repository box, with the accession typed in.
    reader.type(reader.new_dataset(), ENA)
    reader.shot("01-accession", reader.css("[data-testid=import-new]"))

    # 2. The outcome: imported, as a dataset named after the study.
    name = reader.pull("ena-import", "Import ENA accession", "ENA")
    assert name == TITLE.replace(" ", "_")
    reader.shot("02-imported", reader.css("[data-testid=import-results-table]"))

    # 3. The records: the Study, its Samples, Experiments and Runs, and an
    # attribute record for each column the profile has no field for.
    reader.click(reader.css("[data-testid=import-dataset-link]"))
    study = reader.record(ENA)
    shown = reader.shown_types()
    assert {"Study", "Sample", "Experiment", "Run"} <= shown, shown
    assert {"SampleAttribute", "ExperimentAttribute", "RunAttribute"} <= shown, shown
    reader.shot("03-records")

    # 4. The Study: its title from ENA, its accession as alias, and the
    # submitters' alias kept as an attribute.
    reader.click(study)
    form = reader.css("[data-testid=form-entity]")
    assert reader.labelled(form, "Title").get_attribute("value") == TITLE
    assert reader.labelled(form, "Description").get_attribute("value")
    assert reader.labelled(form, "Center name").get_attribute("value")
    assert reader.labelled(form, "Alias").get_attribute("value") == ENA
    # Below the form, among the Study's related records.
    reader.text_appears("#main", "Study attributes")
    reader.text_appears("#main", "study_alias")
    reader.text_appears("#main", "Foxtail millet sequencing")
    driver.execute_script("window.scrollTo(0, 0)")
    reader.shot("04-study")

    # 5. Validate: every record of the study passes the ENA profile.
    panel = reader.validate_dataset()
    reader.text_appears("#validation-panel", "All entities are valid!", timeout=60)
    # While OLS does not answer, the species read Not checked: the rest of
    # the walk needs no OLS, so it goes on and skips at the end.
    unchecked = "Not checked" in panel.text
    if not unchecked:
        reader.shot("05-valid", panel)
    # The toolbar's exports.
    for export in (
        "ENA XML",
        "DCAT record (Turtle)",
        "DCAT record (JSON-LD)",
        "Export Excel",
    ):
        reader.link(export)

    # 6. MetaboLights, from New Dataset, which leaves the open dataset's bar.
    box = reader.new_dataset()
    assert WebDriverWait(driver, 10).until(ec.invisibility_of_element_located(_BAR))
    reader.type(box, METABOLIGHTS)
    name = reader.pull(
        "metabolights-import", "Import MetaboLights study", "MetaboLights"
    )
    assert name.startswith("A_metabolomic_study"), name
    reader.shot("06-metabolights", reader.css("[data-testid=import-results-table]"))
    # PRIDE and BrAPI have their buttons beside it.
    reader.named("[data-testid=btn-import-new-pride-import]", "Import PRIDE project")
    reader.named("[data-testid=btn-import-new-brapi-import]", "Import from BrAPI")
    # The study, with its contacts as Person records.
    reader.click(reader.css("[data-testid=import-dataset-link]"))
    reader.record(METABOLIGHTS)
    shown = reader.shown_types()
    assert {"Investigation", "Study", "Assay", "Sample", "Protocol"} <= shown, shown
    assert "Person" in shown, shown

    # A repository's button goes when its plugin is turned off under Plugins.
    reader.click(reader.link("Plugins"))
    reader.click(reader.named("[data-testid=toggle-ena]", "Enabled"))
    reader.named("[data-testid=toggle-ena]", "Disabled")
    reader.new_dataset()
    assert not driver.find_elements(
        By.CSS_SELECTOR, "[data-testid=btn-import-new-ena-import]"
    )
    reader.named(
        "[data-testid=btn-import-new-metabolights-import]", "Import MetaboLights study"
    )

    if unchecked:
        pytest.skip(
            "the Ontology Lookup Service did not answer, so the species read Not "
            "checked; every step but that one was walked"
        )
    assert reader.shots == list(SHOTS)
