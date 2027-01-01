"""The tutorial *Publish a pot trial to FAIRDOM-SEEK*, followed in a browser.

docs/tutorials/publish-to-seek.md, step by step, against the SEEK the
environment names (``make seek-tutorial-screenshots`` starts a throwaway one):
every action is a click or a keystroke a reader makes. The one step that is not
the reader's is the administrator's upload of the ISA Templates file the reader
downloaded, done through the endpoint SEEK's own admin form posts to.

What the push created is removed afterwards, so a later run finds no record of
this one by its title.

The reader and the screenshots are ``tests/test_ui/tutorial_reader.py``'s.
"""

from __future__ import annotations

import json
import os
import time
import warnings
from pathlib import Path

import pytest
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import Select, WebDriverWait

from tests.live_seek import CreatedInSeek, install_templates_file, seek_client
from tests.test_ui.tutorial_reader import (  # noqa: F401 - the fixture
    Reader,
    base_url,
    chrome,
)

pytestmark = pytest.mark.selenium

SLUG = "publish-to-seek"

#: The screenshots the tutorial shows, in the order the test takes them.
SHOTS = (
    "01-clone",
    "02-watering",
    "03-plugins",
    "04-templates",
    "05-vocabulary",
    "06-sources",
    "07-materials",
    "08-pushed",
    "09-upgrade",
)

#: The dataset the tutorial names ``pot-trial-2026``; a test's datasets are
#: named ``test-...``.
DATASET = "test-pot-trial-2026"

JERM_TRANSCRIPTOMICS = "http://jermontology.org/ontology/JERMOntology#Transcriptomics"
SOURCES = (
    {
        "source_name": "plant-01",
        "organism": "Hordeum vulgare",
        "genotype": "Golden Promise",
    },
    {
        "source_name": "plant-02",
        "organism": "Hordeum vulgare",
        "genotype": "Golden Promise",
    },
)
WATERING = ("well-watered", "drought")

#: What the page names and the walk does not reach, with the reason.
UNWALKED = {
    "Edit v1.0": "only after metaseed was restarted; the walk's Builder still holds 1.0",
    "Your Specifications": "only after metaseed was restarted, as Edit v1.0",
}
SAMPLES = (
    {
        "sample_name": "leaf-01",
        "Input": "plant-01",
        "Protocol": "Leaf disc punch, 4 mm",
        "organism_part": "leaf",
    },
    {
        "sample_name": "leaf-02",
        "Input": "plant-02",
        "Protocol": "Leaf disc punch, 4 mm",
        "organism_part": "leaf",
    },
)


@pytest.fixture
def seek():
    """The SEEK the tutorial publishes to; the reader's token is the environment's."""
    client = seek_client()
    if not os.environ.get("SEEK_API_KEY"):
        pytest.fail("the walk types an API key into the Plugins page: set SEEK_API_KEY")
    return client


@pytest.fixture
def pushed(seek):
    """What the walk pushed, removed from SEEK afterwards.

    Teardown warns rather than fails, as the live suite's does: a leftover is
    worth knowing about, but must not turn a passing walk red.
    """
    record = CreatedInSeek()
    yield record
    failures = record.remove_all()
    if failures:
        warnings.warn(
            "left behind in SEEK (delete by hand): " + "; ".join(failures),
            stacklevel=1,
        )


@pytest.fixture
def downloads(tmp_path) -> Path:
    folder = tmp_path / "downloads"
    folder.mkdir()
    return folder


@pytest.fixture
def driver(downloads):
    browser = chrome(downloads)
    yield browser
    browser.quit()


class SeekReader(Reader):
    """The reader of this tutorial, who also downloads and pushes."""

    def __init__(self, browser, downloads: Path) -> None:
        super().__init__(browser, SLUG)
        self.downloads = downloads

    def choose(self, table: str, row: int, column: str, value: str) -> None:
        """Choose ``value`` in a cell offering allowed values."""
        self.click(self.css(f"#row-{table}-{row} td[data-col={column}]"))
        Select(
            self.css(f"#row-{table}-{row} td[data-col={column}] select.cell-input")
        ).select_by_visible_text(value)

    def table(self, name: str):
        """The section of the form holding the table ``name``."""
        return self.css(f"#row-{name}-0").find_element(
            By.XPATH, "./ancestor::*[contains(@class, 'inline-table-section')]"
        )

    def record(self, label: str):
        """The button of a record in the dataset page's list of records."""
        return self.visible(
            By.XPATH,
            "//button[contains(@class, 'btn-entity')]"
            f"[.//span[@class='entity-label'][normalize-space()='{label}']]",
        )

    def save_record(self, saved: str) -> None:
        self.click(self.named("[data-testid=btn-update]", "Save"))
        self.text_appears("[data-testid=form-success]", saved)

    def add_row(self, table: str, title: str) -> None:
        """**+ Add** beside the table the page names ``title``."""
        self.shows(title)
        self.click(self.named(f"[data-testid=inline-add-row-{table}]", "+ Add"))

    def downloaded(self, before: set[Path]) -> Path:
        """The file the last click downloaded."""

        def finished(_driver) -> Path | bool:
            new = set(self.downloads.glob("*.json")) - before
            return next(iter(new)) if new else False

        return WebDriverWait(self.driver, 30).until(finished, "nothing downloaded")

    def open_seek_page(self) -> None:
        self.click(self.named("[data-testid=link-page-seek]", "FAIRDOM-SEEK →"))
        self.css("[data-testid=seek-provision-form]")

    def choose_profile(self, version: str) -> None:
        form = self.css("[data-testid=seek-provision-form]")
        Select(self.labelled(form, "Profile")).select_by_visible_text("Pot trial")
        Select(self.labelled(form, "Version")).select_by_visible_text(version)

    def have_templates_installed(self, seek, version: str) -> None:
        """Step 4: download, the administrator's upload, then Check SEEK.

        SEEK installs the Templates in a background job, and the page tells the
        reader to wait for it, so Check SEEK is pressed again until it names
        all four: once (261231) it read 3 of 4 just after the administrator's
        listing held all four. Past a minute, the failure names what that
        listing holds, to tell a passing lag from a Template SEEK keeps hidden.
        """
        self.choose_profile(version)
        before = set(self.downloads.glob("*.json"))
        self.shows("ISA Templates")
        self.click(
            self.named(
                "[data-testid=seek-isa-templates]", "Download ISA Templates (.json)"
            )
        )
        file = self.downloaded(before)
        install_templates_file(seek, json.loads(file.read_text()), file.name)
        result = "#seek-template-vocabularies"
        installed = "4 of 4 Templates installed on this SEEK."

        def shown() -> bool:
            try:
                WebDriverWait(self.driver, 10).until(
                    ec.text_to_be_present_in_element(
                        (By.CSS_SELECTOR, result), installed
                    )
                )
            except TimeoutException:
                return False
            return True

        deadline = time.monotonic() + 60
        while True:
            self.click(
                self.named("[data-testid=seek-template-vocabulary-check]", "Check SEEK")
            )
            if shown():
                return
            if time.monotonic() > deadline:
                listed = sorted(
                    row["attributes"]["title"]
                    for row in seek.get("/templates")["data"]
                    if row["attributes"]["title"].startswith("pot-trial")
                )
                pytest.fail(
                    f"{installed!r} not in {result}: {self.text_of(result)!r};"
                    f" SEEK lists to the administrator: {listed}"
                )

    def set_up_vocabularies(self, version: str) -> None:
        """Step 5."""
        self.click(
            self.named(
                "[data-testid=seek-provision-submit]", "Set up Controlled Vocabularies"
            )
        )
        self.text_appears(
            "[data-testid=seek-provision-result]",
            f"Model set up for Pot trial {version}.",
        )
        self.text_appears(
            "[data-testid=seek-provision-result]", "CV: pot-trial Source.watering"
        )

    def push(self, pushed: CreatedInSeek, seek) -> str:
        """Step 7: Sync to SEEK; the result's text, what it created tracked.

        The page shows the last push's result until the new one replaces it,
        so the new result is the one that appears after the old one went.
        """
        last = self.driver.find_elements(
            By.CSS_SELECTOR, "[data-testid=seek-sync-result]"
        )
        project = Select(
            self.css("[data-testid=seek-sync-form] [data-testid=seek-project-select]")
        ).first_selected_option.get_attribute("value")
        self.shows("2 · Push a dataset into SEEK")
        self.click(self.named("[data-testid=seek-sync-submit]", "Sync to SEEK"))
        if last:
            WebDriverWait(self.driver, 30).until(ec.staleness_of(last[0]))
        result = self.css("[data-testid=seek-sync-result]", timeout=900)
        links = result.find_elements(By.CSS_SELECTOR, "a[href*='/investigations/']")
        # It links to the Investigation on SEEK.
        assert links, result.text
        for link in links:
            pushed.track_investigation(
                seek, link.get_attribute("href").rsplit("/", 1)[1]
            )
        # The Sample Type that gets a new Study past SEEK's validation belongs
        # to the project, not to a record of the push.
        placeholder = seek.find_sample_type_id_by_title(
            "pot-trial ISA placeholder", project_id=project
        )
        if placeholder is not None:
            pushed.track_sample_type(seek, placeholder)
        return result.text


def test_a_reader_can_follow_the_tutorial(
    driver,
    base_url,  # noqa: F811 - the imported fixture
    downloads,
    seek,
    pushed,
) -> None:
    reader = SeekReader(driver, downloads)
    driver.get(f"{base_url}/")

    # 1. The SEEK-ready template, cloned and named.
    reader.click(reader.visible(By.XPATH, "//header//a[normalize-space()='Builder']"))
    reader.shows("Clone Template")
    clone = reader.named(
        "a[href$='/spec-builder/clone/seek-ready-template/5.0']", "v5.0"
    )
    template = clone.find_element(By.XPATH, "./ancestor::div[@class='template-item']")
    assert "SEEK-ready template (ISA)" in template.text, template.text
    reader.shot("01-clone", template)
    reader.click(clone)
    reader.named("button[data-tab=profile]", "Profile")
    profile = reader.css("#tab-profile")
    reader.type(reader.labelled(profile, "Name"), "pot-trial")
    reader.type(reader.labelled(profile, "Version"), "1.0")
    reader.type(reader.labelled(profile, "Display Name"), "Pot trial")
    reader.click(profile.find_element(By.XPATH, ".//button[normalize-space()='Apply']"))

    # 2. The plants' genotype and watering, the watering with two values.
    reader.open_entity("Source")
    reader.add_field("genotype", "string")
    reader.add_field("watering", "string")
    save = reader.open_field("watering")
    # The page draws the heading in capitals; its name is its own text.
    reader.shows("Constraints")
    constraints = reader.css("#constraints-section")
    reader.type(
        reader.labelled(constraints, "Allowed Values"),
        "well-watered\ndrought",
    )
    reader.shot("02-watering", reader.css("#constraints-section"))
    reader.save_field(save)
    reader.click(reader.button("Save"))
    reader.text_appears("#notification-container", "Saved Pot trial 1.0")

    # 3. metaseed connected to SEEK, with the project chosen.
    reader.click(reader.named("[data-testid=nav-plugins]", "Plugins"))
    row = reader.css("[data-testid=adapter-seek]")
    assert "FAIRDOM-SEEK" in row.text, row.text
    config = reader.css("[data-testid=config-seek]")
    reader.type(reader.labelled(config, "SEEK URL"), os.environ["SEEK_URL"])
    reader.type(reader.labelled(config, "API key"), os.environ["SEEK_API_KEY"])
    reader.click(
        reader.css("[data-testid=config-seek]").find_element(
            By.XPATH, ".//button[normalize-space()='Save config']"
        )
    )
    reader.css("[data-testid=config-seek-saved]")
    reader.click(reader.named("[data-testid=check-seek]", "Check connection"))
    reader.text_appears("[data-testid=check-seek-ok]", "Connected as ")
    # The project the throwaway SEEK's bootstrap makes (seek_instance/).
    config = reader.css("[data-testid=config-seek]")
    Select(reader.labelled(config, "Project")).select_by_visible_text("test-project")
    reader.click(
        reader.css("[data-testid=config-seek]").find_element(
            By.XPATH, ".//button[normalize-space()='Save config']"
        )
    )
    reader.css("[data-testid=config-seek-saved]")
    reader.shot("03-plugins", reader.css("[data-testid=adapter-seek]"))
    reader.click(
        reader.named("[data-testid=link-seek-action]", "Open “FAIRDOM-SEEK” →")
    )

    # 4. The ISA Templates of 1.0, installed by the administrator.
    reader.have_templates_installed(seek, "1.0")
    reader.shot(
        "04-templates", reader.css("[data-testid=seek-template-install-states]")
    )

    # 5. The watering's vocabulary.
    reader.set_up_vocabularies("1.0")
    reader.shot("05-vocabulary", reader.css("[data-testid=seek-provision-result]"))

    # 6. The trial: the Investigation, its Study, the plants, leaves and RNA.
    reader.click(reader.visible(By.XPATH, "//header//a[normalize-space()='Datasets']"))
    reader.click(reader.button("+ New Dataset"))
    start = reader.named("[data-testid='profile-pot-trial-v1.0']", "Start v1.0")
    card = start.find_element(
        By.XPATH, "./ancestor::div[@class='profile-option-container']"
    )
    assert "Pot trial" in card.text, card.text
    reader.click(start)
    reader.type(reader.css("#new-dataset-name"), DATASET)
    reader.click(reader.named("[data-testid=btn-create-dataset]", "Create dataset"))
    WebDriverWait(driver, 10).until(ec.title_is(f"{DATASET} - Metaseed"))
    form = reader.css("[data-testid=form-entity]")
    reader.type(reader.labelled(form, "Title"), "Pot trial 2026")
    reader.click(reader.named("[data-testid=btn-create]", "Create"))
    reader.shows("Related Entities")
    reader.add_row("studies", "Studies")
    reader.fill_row("studies", 0, {"title": "Greenhouse pot trial"})
    reader.save_record("Saved Investigation: Pot trial 2026")
    reader.click(reader.named("[data-testid=inline-open-studies-0]", "Edit"))
    for row, values in enumerate(SOURCES):
        reader.add_row("sources", "Sources")
        reader.fill_row("sources", row, values)
        reader.choose("sources", row, "watering", WATERING[row])
    reader.shot("06-sources", reader.table("sources"))
    for row, values in enumerate(SAMPLES):
        reader.add_row("samples", "Samples")
        reader.fill_row("samples", row, values)
    reader.add_row("assays", "Assays")
    reader.shows("Assay class")
    reader.fill_row(
        "assays", 0, {"title": "Leaf RNA-seq", "assay_type": JERM_TRANSCRIPTOMICS}
    )
    reader.choose("assays", 0, "assay_class", "EXP")
    reader.save_record("Saved Study: Greenhouse pot trial")
    reader.click(reader.named("[data-testid=inline-open-assays-0]", "Edit"))
    for row in range(2):
        reader.add_row("assay_materials", "Assay materials")
        reader.fill_row("assay_materials", row, {"material_name": f"rna-0{row + 1}"})
    # The leaves are offered as the reader types.
    lookup = reader.cell("assay_materials", 0, "Input")
    lookup.send_keys("leaf-0")
    reader.css(".autocomplete-item")
    reader.shot("07-materials")
    lookup.send_keys("1", Keys.TAB)
    reader.fill_row("assay_materials", 1, {"Input": "leaf-02"})
    reader.save_record("Saved Assay: Leaf RNA-seq")

    # 7. The push, and a second one that reuses what the first created.
    reader.open_seek_page()
    first = reader.push(pushed, seek)
    assert first.startswith(f"{DATASET}: Created 11 resources in SEEK."), first
    assert (
        "1 investigation, 1 study, 1 assay, 6 samples, 0 data files, 0 SOPs; "
        "SEEK also needed 1 assay stream and 1 Sample Type."
    ) in first, first
    reader.shot("08-pushed", reader.css("[data-testid=seek-sync-result]"))
    again = reader.push(pushed, seek)
    assert again.startswith(
        f"{DATASET}: Created 0 resources in SEEK, 9 already on SEEK."
    ), again

    # 8. Version 1.1 with the pot volume; the dataset upgraded and pushed.
    reader.click(reader.visible(By.XPATH, "//header//a[normalize-space()='Builder']"))
    reader.open_entity("Source")
    reader.add_field("pot_volume", "string")
    reader.click(reader.css("[aria-label='Close the editor']"))
    profile = reader.css("#tab-profile")
    reader.type(reader.labelled(profile, "Version"), "1.1")
    reader.click(profile.find_element(By.XPATH, ".//button[normalize-space()='Apply']"))
    reader.click(reader.button("Save"))
    reader.text_appears("#notification-container", "Saved Pot trial 1.1")

    reader.click(reader.visible(By.XPATH, "//header//a[normalize-space()='Datasets']"))
    reader.click(reader.css(f"a.dataset-card[data-name='{DATASET}']"))
    upgrade = reader.named("[data-testid=btn-upgrade]", "Upgrade to v1.1")
    reader.click(upgrade)
    dialog = reader.css("[data-testid=upgrade-dialog] .dialog")
    reader.text_appears(
        "[data-testid=upgrade-dialog]",
        "Every value has a field in Pot trial 1.1, and every record passes its checks.",
    )
    reader.shot("09-upgrade", dialog)
    reader.click(reader.named("[data-testid=btn-upgrade-confirm]", "Upgrade"))
    # The page is drawn again on the new version.
    WebDriverWait(driver, 30).until(ec.staleness_of(upgrade))
    reader.text_appears(
        "#notification-container", f"Upgraded {DATASET} to Pot trial 1.1"
    )

    # The page lists the dataset's records, of the types the page names; the
    # Study is one of them.
    study = reader.record("Greenhouse pot trial")
    types = {
        badge.text
        for badge in driver.find_elements(By.CSS_SELECTOR, ".btn-entity .entity-type")
        if badge.is_displayed()
    }
    assert {
        "Investigation",
        "Study",
        "Source",
        "Sample",
        "Assay",
        "AssayMaterial",
    } <= types, types
    reader.click(study)
    for row in range(2):
        reader.fill_row("sources", row, {"pot_volume": "5 L"})
    reader.save_record("Saved Study: Greenhouse pot trial")
    reader.open_seek_page()
    reader.have_templates_installed(seek, "1.1")
    reader.set_up_vocabularies("1.1")
    # The plants are on SEEK in the Sample Type of 1.0, without a pot volume.
    upgraded = reader.push(pushed, seek)
    assert upgraded.startswith(
        f"{DATASET}: Created 0 resources in SEEK, 3 already on SEEK, "
        "but 6 entities were not uploaded."
    ), upgraded
    assert "pot_volume: None there, '5 L' here" in upgraded, upgraded
    assert "Not created: " in upgraded, upgraded

    # Under 1.1, as an Investigation of its own.
    reader.click(reader.visible(By.XPATH, "//header//a[normalize-space()='Datasets']"))
    reader.click(reader.css(f"a.dataset-card[data-name='{DATASET}']"))
    reader.click(reader.record("Pot trial 2026"))
    form = reader.css("[data-testid=form-entity]")
    reader.type(reader.labelled(form, "Title"), "Pot trial 2026 (1.1)")
    reader.save_record("Saved Investigation: Pot trial 2026 (1.1)")
    reader.open_seek_page()
    second = reader.push(pushed, seek)
    assert second.startswith(f"{DATASET}: Created "), second
    assert "1 investigation, 1 study, 1 assay, 6 samples" in second, second
    assert "already on SEEK" not in second, second
