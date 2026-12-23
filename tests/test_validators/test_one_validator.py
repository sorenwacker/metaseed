"""``validate()`` and ``check`` are one validator.

``MetaseedClient.validate()`` ran only the per-entity checks: a reference to a
record that does not exist, or two records sharing an identifier declared
unique, went unreported -- while ``metaseed check`` on the same data reported
both. Every consumer built on ``validate()`` (the CLI's ``dataset validate``,
the hub's MCP and web validation) inherited the gap. These hold the two paths
to the same answer and pin that the dataset-level issues name their node.
"""

from __future__ import annotations

import copy
from pathlib import Path

import yaml

from metaseed import MetaseedClient
from metaseed.engine.children import data_with_children
from metaseed.validators import DatasetValidator


def _investigation(client: MetaseedClient):
    inv = client.create_entity("Investigation", {"unique_id": "INV-1", "title": "T"})
    study = client.create_entity(
        "Study",
        {"unique_id": "STU-1", "title": "S"},
        parent_id=inv.id,
        skip_validation=True,
    )
    return inv, study


def test_validate_reports_a_reference_to_a_record_that_does_not_exist() -> None:
    client = MetaseedClient("miappe", "1.2")
    _inv, study = _investigation(client)
    unit = client.create_entity(
        "ObservationUnit",
        {"unique_id": "OU-1", "study_id": "STU-1", "biological_material_id": "BM-9"},
        parent_id=study.id,
        skip_validation=True,
    )

    broken = [i for i in client.validate().issues if i.rule == "reference_integrity"]

    assert [(i.entity_id, i.field) for i in broken] == [
        (unit.id, "biological_material_id")
    ]
    assert "BM-9" in broken[0].message


def test_a_reference_that_resolves_is_not_reported() -> None:
    client = MetaseedClient("miappe", "1.2")
    _inv, study = _investigation(client)
    client.create_entity(
        "ObservationUnit",
        {"unique_id": "OU-1", "study_id": "STU-1"},
        parent_id=study.id,
        skip_validation=True,
    )

    assert not [i for i in client.validate().issues if i.rule == "reference_integrity"]


def test_validate_reports_two_records_sharing_a_unique_identifier() -> None:
    """MIAPPE declares observation-unit ids unique within their parent."""
    client = MetaseedClient("miappe", "1.2")
    _inv, study = _investigation(client)
    for _ in range(2):
        twin = client.create_entity(
            "ObservationUnit",
            {"unique_id": "OU-1", "study_id": "STU-1"},
            parent_id=study.id,
            skip_validation=True,
        )

    duplicates = [i for i in client.validate().issues if i.rule == "uniqueness"]

    assert [(i.entity_id, i.field) for i in duplicates] == [(twin.id, "unique_id")]


def test_a_client_built_from_a_supplied_spec_checks_references_too() -> None:
    """Nothing is re-resolved by name: the supplied spec is what is enforced."""
    spec = {
        "version": "1.0",
        "name": "reference_probe",
        "root_entity": "Sample",
        "entities": {
            "Sample": {
                "fields": [
                    {"name": "unique_id", "type": "string", "required": True},
                    {"name": "measurements", "type": "list", "items": "Measurement"},
                ]
            },
            "Measurement": {
                "fields": [
                    {"name": "unique_id", "type": "string", "required": True},
                    {
                        "name": "sample_ref",
                        "type": "string",
                        "reference": "Sample.unique_id",
                    },
                ]
            },
        },
    }
    client = MetaseedClient.from_spec(spec)
    client.create_entity("Sample", {"unique_id": "S1"})
    # Not placed under S1: under a Sample its sample_ref would be the parent's.
    measurement = client.create_entity(
        "Measurement", {"unique_id": "M1", "sample_ref": "S2"}
    )

    broken = [i for i in client.validate().issues if i.rule == "reference_integrity"]

    assert [(i.entity_id, i.field) for i in broken] == [(measurement.id, "sample_ref")]


def _strip_node_ids(data):
    if isinstance(data, dict):
        return {k: _strip_node_ids(v) for k, v in data.items() if k != "_node_id"}
    if isinstance(data, list):
        return [_strip_node_ids(v) for v in data]
    return data


def test_validate_and_check_report_the_same_issues(tmp_path: Path) -> None:
    """The same records, nested the same way, through both paths.

    Ontology-term checks are ``check``'s alone (they may need a network) and
    are left out of the comparison.
    """
    client = MetaseedClient("miappe", "1.2")
    inv = client.create_entity(
        "Investigation",
        {"unique_id": "INV-1", "title": "T", "submission_date": "15.03.2024"},
        skip_validation=True,
    )
    study = client.create_entity(
        "Study",
        {"unique_id": "STU-1", "title": "S"},
        parent_id=inv.id,
        skip_validation=True,
    )
    for unique_id in ("OU-1", "OU-1"):
        client.create_entity(
            "ObservationUnit",
            {"unique_id": unique_id, "study_id": "STU-1"},
            parent_id=study.id,
            skip_validation=True,
        )
    client.create_entity(
        "ObservationUnit",
        {"unique_id": "OU-1", "study_id": "STU-1", "biological_material_id": "BM-9"},
        parent_id=study.id,
        skip_validation=True,
    )
    client.create_entity(
        "ObservedVariable",
        {"unique_id": "VAR-1"},
        parent_id=study.id,
        skip_validation=True,
    )

    document = _strip_node_ids(
        copy.deepcopy(
            data_with_children(client._graph.get_roots()[0], client._graph, nested=True)
        )
    )
    path = tmp_path / "investigation.yaml"
    path.write_text(yaml.safe_dump(document, sort_keys=False))
    checked = DatasetValidator("miappe", "1.2").validate_file(path)

    validated = client.validate()

    def rules(items):
        return sorted(i.rule for i in items if not i.rule.startswith("ontology_term"))

    assert rules(validated.issues) == rules(checked.errors)
    assert {
        "constraint",
        "required_fields",
        "reference_integrity",
        "uniqueness",
    } <= set(rules(validated.issues))


def test_per_entity_issues_still_name_their_node() -> None:
    client = MetaseedClient("miappe", "1.2")
    inv, _study = _investigation(client)

    for issue in client.validate().issues:
        assert issue.entity_id is not None, issue
    assert inv.id in {i.entity_id for i in client.validate().issues}


class _CarriesTo:
    """Carries the TO ontology and none of the terms asked about."""

    def get_term_sync(self, term_id):
        return None

    def has_ontology_sync(self, ontology_id):
        return ontology_id.lower() == "to"


class _Down:
    """A term source nobody can reach."""

    def get_term_sync(self, term_id):
        from metaseed.services.term_check import TermSourceUnavailableError

        raise TermSourceUnavailableError("term endpoint unreachable")

    def has_ontology_sync(self, ontology_id):
        from metaseed.services.term_check import TermSourceUnavailableError

        raise TermSourceUnavailableError("term endpoint unreachable")


def _with_a_trait(client: MetaseedClient, term: str = "TO:9999999"):
    _inv, study = _investigation(client)
    return client.create_entity(
        "ObservedVariable",
        {"unique_id": "VAR-1", "name": "plant height", "trait_accession_number": term},
        parent_id=study.id,
        skip_validation=True,
    )


def _check(client: MetaseedClient, tmp_path: Path) -> list[tuple[str, str]]:
    """What ``metaseed check`` reports on the same records, as (field, rule)."""
    path = tmp_path / "dataset.yaml"
    (root,) = client._graph.get_roots()
    path.write_text(
        yaml.safe_dump(data_with_children(root, client._graph, nested=True))
    )
    result = DatasetValidator("miappe", "1.2").validate_file(path)
    return [(e.field.rsplit(".", 1)[-1], e.rule) for e in result.errors]


def test_validate_reports_a_term_no_source_knows_as_check_does(
    term_sources, tmp_path
) -> None:
    """``check`` reported TO:9999999; ``validate()``, and so the Validate
    button and ``datasets validate``, called the same record valid."""
    term_sources(_CarriesTo())
    client = MetaseedClient("miappe", "1.2")
    variable = _with_a_trait(client)

    found = [
        (i.entity_id, i.field)
        for i in client.validate().issues
        if i.rule == "ontology_term"
    ]

    assert ("trait_accession_number", "ontology_term") in _check(client, tmp_path)
    assert found == [(variable.id, "trait_accession_number")]


def test_a_term_nobody_could_look_up_is_a_warning_not_an_issue(term_sources) -> None:
    term_sources(_Down())
    client = MetaseedClient("miappe", "1.2")
    variable = _with_a_trait(client)

    result = client.validate()

    assert not [i for i in result.issues if i.rule == "ontology_term"]
    assert [(w.entity_id, w.field, w.kind) for w in result.warnings] == [
        (variable.id, "trait_accession_number", "not_checked")
    ]
