"""A DCAT record lacking a mandatory property says so where it is shown (#577).

The Darwin Core and DiSSCo examples export without a title or description, as
did MIAPPE 1.1, REMBI 1.5 and the SEEK profiles, and nothing told the user the
record was incomplete. See docs/architecture/dcat.md, *Viewing and editing the
card*.
"""

from __future__ import annotations

import json

import pytest

pytest.importorskip("rdflib")

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from metaseed.cli import app as cli
from metaseed.dcat import DcatDataset, missing_mandatory
from metaseed.repositories.dataset_repository import DatasetData
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.ui.app import create_app
from tests.test_dcat.test_dcat_ap_3_conformance import DCAT, DCAT_AP_3, SH


class TestTheList:
    def test_a_card_without_title_or_description_lacks_both(self) -> None:
        assert missing_mandatory(DcatDataset()) == ["dct:title", "dct:description"]

    def test_a_card_with_a_title_lacks_the_description(self) -> None:
        assert missing_mandatory(DcatDataset(title="T")) == ["dct:description"]

    def test_a_complete_card_lacks_nothing(self) -> None:
        assert missing_mandatory(DcatDataset(title="T", description="D")) == []

    def test_the_list_is_what_the_dcat_ap_3_shapes_require(self) -> None:
        required = {
            str(DCAT_AP_3.value(prop, SH.path)).replace(
                "http://purl.org/dc/terms/", "dct:"
            )
            for shape in DCAT_AP_3.subjects(SH.targetClass, DCAT.Dataset)
            for prop in DCAT_AP_3.objects(shape, SH.property)
            if int(DCAT_AP_3.value(prop, SH.minCount) or 0) > 0
        }

        assert set(missing_mandatory(DcatDataset())) == required


class TestTheWebInterface:
    def test_the_card_api_names_what_a_record_rooted_example_lacks(self) -> None:
        client = TestClient(create_app())
        client.post("/load-example/darwin-core/1.0", follow_redirects=True)

        assert client.get("/api/dcat").json()["missing"] == [
            "dct:title",
            "dct:description",
        ]

    def test_a_record_without_a_title_goes_out_without_one(self) -> None:
        """The dataset name is no title; a harvester must see none (#600)."""
        client = TestClient(create_app())
        client.post("/load-example/darwin-core/1.0", follow_redirects=True)

        card = client.get("/api/dcat").json()

        assert card["title"] is None
        assert card["identifier"]
        assert "dct:title" not in card["turtle"]
        assert "dataset name" not in card["missing_notice"]

    def test_the_card_api_names_nothing_for_a_complete_record(self) -> None:
        client = TestClient(create_app())
        client.post("/load-example/miappe/1.2", follow_redirects=True)

        assert client.get("/api/dcat").json()["missing"] == []

    def test_the_card_page_names_the_missing_properties(self) -> None:
        client = TestClient(create_app())
        client.post("/load-example/darwin-core/1.0", follow_redirects=True)

        body = client.get("/dcat").text

        assert 'data-testid="dcat-missing"' in body
        assert "dct:title" in body.split('data-testid="dcat-missing"')[1]
        assert "dct:description" in body.split('data-testid="dcat-missing"')[1]


class TestTheCli:
    runner = CliRunner()

    def _dataset(self) -> str:
        FilesystemDatasetRepository().save(
            "test-cli-untitled-card",
            DatasetData(
                name="test-cli-untitled-card",
                profile="isa",
                version="1.0",
                entities=[
                    {"_type": "Investigation", "identifier": "I1", "title": "An inv"}
                ],
            ),
        )
        return "test-cli-untitled-card"

    def test_show_names_the_missing_property_on_stderr(self) -> None:
        name = self._dataset()

        result = self.runner.invoke(cli, ["dcat", "show", name])

        assert result.exit_code == 0, result.output
        assert "dct:description" in result.stderr
        assert "--description" in result.stderr
        json.loads(result.stdout)

    def test_show_is_quiet_once_the_record_is_complete(self) -> None:
        name = self._dataset()
        self.runner.invoke(cli, ["dcat", "set", name, "--description", "Test card"])

        result = self.runner.invoke(cli, ["dcat", "show", name])

        assert result.exit_code == 0, result.output
        assert "dct:" not in result.stderr
