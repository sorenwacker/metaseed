"""A taxon field stores an NCBI Taxonomy term and exports as its number.

As an ``integer`` a taxon got a number box and no lookup; as an ``ontology_term``
scoped to NCBITaxon it is chosen by name. ENA's TAXON_ID and a SEEK taxon
attribute hold the bare number, so every export writes that. See
docs/api/schema-specs.md#taxon-fields.
"""

from __future__ import annotations

import re

import pytest
from rdflib import Graph, Literal

from metaseed import MetaseedClient
from metaseed.ena.export import to_ena_xml
from metaseed.seek.attribute_types import attribute_type_title
from metaseed.seek.fairds import to_fair_data_station_rdf
from metaseed.specs.loader import SpecLoader
from metaseed.specs.schema import FieldSpec, FieldType
from metaseed.specs.taxon import export_values, is_taxon_field, taxon_number
from tests.test_specs.test_linkml import SHIPPED

TAXON = FieldSpec(
    name="taxon_id", type=FieldType.ONTOLOGY_TERM, ontologies=["ncbitaxon"]
)


@pytest.mark.parametrize(
    ("value", "number"),
    [
        ("NCBITaxon:3702", 3702),
        ("NCBITaxon_3702", 3702),
        ("http://purl.obolibrary.org/obo/NCBITaxon_3702", 3702),
        ("3702", 3702),
        (3702, 3702),
        ("Arabidopsis thaliana", None),
        ("GO:0008150", None),
        (0, None),
        (True, None),
    ],
)
def test_a_taxon_value_reads_as_its_ncbi_number(value, number) -> None:
    assert taxon_number(value) == number


def test_only_an_ontology_term_scoped_to_ncbitaxon_is_a_taxon_field() -> None:
    assert is_taxon_field(TAXON)
    assert not is_taxon_field(FieldSpec(name="taxon_id", type=FieldType.INTEGER))
    assert not is_taxon_field(
        FieldSpec(
            name="t", type=FieldType.ONTOLOGY_TERM, ontologies=["ncbitaxon", "go"]
        )
    )


def test_export_values_turn_a_taxon_term_into_its_number() -> None:
    other = FieldSpec(name="tissue", type=FieldType.ONTOLOGY_TERM, ontologies=["po"])
    values = {"taxon_id": "NCBITaxon:3702", "tissue": "PO:0025034"}

    assert export_values([TAXON, other], values) == {
        "taxon_id": 3702,
        "tissue": "PO:0025034",
    }
    assert export_values([TAXON], {"taxon_id": "Arabidopsis"}) == {}


def test_seek_provisions_a_taxon_field_as_an_integer() -> None:
    assert attribute_type_title(TAXON) == "Integer"


def _client() -> MetaseedClient:
    client = MetaseedClient(profile="ena", version="1.0")
    study = client.create_entity(
        "Study", {"alias": "S1", "title": "T"}, skip_validation=True
    )
    client.create_entity(
        "Sample",
        {
            "alias": "SA1",
            "taxon_id": "NCBITaxon:3702",
            "scientific_name": "A. thaliana",
        },
        parent_id=study.id,
        skip_validation=True,
    )
    return client


def test_ena_writes_the_ncbi_number() -> None:
    xml = to_ena_xml(_client())["sample.xml"]

    assert "<TAXON_ID>3702</TAXON_ID>" in xml


def test_the_fair_data_station_file_writes_the_ncbi_number() -> None:
    graph = Graph().parse(data=to_fair_data_station_rdf(_client()), format="turtle")

    values = {o for _, p, o in graph if str(p).endswith("taxon_id")}
    assert values == {Literal(3702)}


#: A description that says the field is an NCBI taxon id, not one that mentions
#: NCBI as an example (SEEK ``Organism.identifier``, a template's organism name).
_NAMES_AN_NCBI_TAXON = re.compile(r"NCBI Taxonomy (ID|identifier)\b", re.IGNORECASE)


def _ncbi_taxon_fields() -> list[tuple[str, str, str, str]]:
    """(profile, version, entity, field) for every shipped field holding an NCBI taxon id."""
    loader = SpecLoader()
    found = []
    for profile, version in SHIPPED:
        spec = loader.load_profile(version, profile)
        for entity, definition in spec.entities.items():
            found.extend(
                (profile, version, entity, field.name)
                for field in definition.fields
                if is_taxon_field(field)
                or _NAMES_AN_NCBI_TAXON.match(field.description or "")
            )
    return found


NCBI_TAXON_FIELDS = _ncbi_taxon_fields()


def test_the_shipped_ncbi_taxon_fields_are_found() -> None:
    assert {(p, e, f) for p, _v, e, f in NCBI_TAXON_FIELDS} == {
        ("ena", "Sample", "taxon_id"),
        ("metabolights", "Sample", "organism_term"),
        ("pride", "Sample", "ncbi_taxonomy_id"),
        ("pride", "Species", "ncbi_taxonomy_id"),
        ("rembi", "Biosample", "ncbi_taxon"),
        ("seek", "Organism", "ncbi_id"),
    }


@pytest.mark.parametrize(("profile", "version", "entity", "name"), NCBI_TAXON_FIELDS)
def test_a_shipped_ncbi_taxon_id_is_a_taxon_field(
    profile: str, version: str, entity: str, name: str
) -> None:
    """Chosen by name and checked against NCBI Taxonomy, not typed as a number."""
    spec = SpecLoader().load_profile(version, profile)
    field = next(f for f in spec.entities[entity].fields if f.name == name)

    assert is_taxon_field(field)
    assert field.example is None or taxon_number(field.example) is not None


@pytest.mark.parametrize(
    "value",
    [3702, "3702", "NCBITaxon_3702", "http://purl.obolibrary.org/obo/NCBITaxon_3702"],
)
def test_a_taxon_field_reads_any_spelling_as_the_term(value) -> None:
    """Data written while the field was an integer or a string stays valid."""
    client = MetaseedClient(profile="ena", version="1.0")

    sample = client.create_entity(
        "Sample", {"alias": "test-taxon", "taxon_id": value, "scientific_name": "A"}
    )

    assert sample.data["taxon_id"] == "NCBITaxon:3702"


def test_a_taxon_field_refuses_a_value_that_names_no_taxon() -> None:
    client = MetaseedClient(profile="ena", version="1.0")
    study = client.create_entity(
        "Study", {"alias": "S1", "title": "T"}, skip_validation=True
    )
    client.create_entity(
        "Sample",
        {"alias": "SA1", "taxon_id": "Arabidopsis thaliana", "scientific_name": "A"},
        parent_id=study.id,
        skip_validation=True,
    )

    messages = [i.message for i in client.validate().issues if i.field == "taxon_id"]

    assert any("NCBITaxon:3702" in m for m in messages), messages
