"""The Validate panel says which terms it could not look up, in a browser.

``validate()`` left ontology terms out, so the Validate button called a value
valid that ``metaseed check`` rejected. It now looks terms up; a term no source
could be asked about is listed under *Not checked*, apart from the errors, and
does not make its record invalid. See docs/specification/system-specification.md.
"""

from __future__ import annotations

import json

import pytest

from tests.test_ui.browser_page import post_json, wait_for, wait_visible
from tests.test_ui.ui_server import free_port

pytestmark = pytest.mark.selenium


@pytest.fixture
def ols_down(monkeypatch):
    """OLS at a port nothing listens on: every lookup is an outage."""
    monkeypatch.setenv("METASEED_OLS_BASE_URL", f"http://127.0.0.1:{free_port()}")
    monkeypatch.delenv("METASEED_VOCABULARIES", raising=False)


def test_a_term_nobody_could_look_up_is_listed_as_not_checked(
    ols_down, page, tmp_path
) -> None:
    driver, base = page
    (tmp_path / "datasets").mkdir(exist_ok=True)
    (tmp_path / "datasets" / "test-with-a-trait.json").write_text(
        json.dumps(
            {
                "name": "test-with-a-trait",
                "profile": "miappe",
                "version": "1.2",
                "entities": [
                    {
                        "_type": "ObservedVariable",
                        "_node_id": "v1",
                        "unique_id": "VAR-1",
                        "name": "plant height",
                        "trait_accession_number": "TO:0000207",
                    }
                ],
            }
        )
    )
    post_json(base + "/api/datasets/load", {"name": "test-with-a-trait"})
    driver.get(base + "/")
    wait_for(driver, "return typeof validateDataset === 'function'")

    driver.execute_script("validateDataset()")
    listed = wait_visible(driver, "[data-testid='validation-not-checked']")

    assert "VAR-1" in listed.text
    assert "trait_accession_number" in listed.text
    assert "could not be checked" in listed.text
    errors = driver.find_elements(
        "css selector", "[data-testid='validation-error-trait_accession_number']"
    )
    assert errors == []


def test_a_term_on_several_records_is_one_line_that_counts_them(
    ols_down, page, tmp_path
) -> None:
    """Listed per record, two species on 458 samples were 916 lines."""
    driver, base = page
    (tmp_path / "datasets").mkdir(exist_ok=True)
    variables = [
        {
            "_type": "ObservedVariable",
            "_node_id": f"v{n}",
            "unique_id": f"VAR-{n}",
            "name": f"plant height {n}",
            "trait_accession_number": "TO:0000207",
        }
        for n in range(1, 5)
    ]
    (tmp_path / "datasets" / "test-with-four-traits.json").write_text(
        json.dumps(
            {
                "name": "test-with-four-traits",
                "profile": "miappe",
                "version": "1.2",
                "entities": variables,
            }
        )
    )
    post_json(base + "/api/datasets/load", {"name": "test-with-four-traits"})
    driver.get(base + "/")
    wait_for(driver, "return typeof validateDataset === 'function'")

    driver.execute_script("validateDataset()")
    listed = wait_visible(driver, "[data-testid='validation-not-checked']")

    lines = listed.find_elements("css selector", "li")
    assert [line.text.split(":")[0] for line in lines] == [
        "ObservedVariable (4 records"
    ]
    assert "VAR-1, VAR-2, VAR-3 and 1 more), trait_accession_number" in lines[0].text
