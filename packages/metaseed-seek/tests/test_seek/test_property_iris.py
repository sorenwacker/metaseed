"""The property IRI a field is published under in SEEK (#609).

SEEK identifies a FAIR Data Station type by its attributes' PIDs, and a PID was
``http://schema.org/<field name>``: two unrelated profiles with a field of one
name became one type in SEEK, and schema.org defines most of those IRIs not at
all. A field's IRI now states its meaning when the profile gives one, and is the
profile's own otherwise.
"""

from __future__ import annotations

import re

import pytest
from tests.builtin_specs import builtin_only_loader

from metaseed.seek.naming import property_iris
from metaseed.specs.schema import (
    EntityDefSpec,
    FieldSpec,
    FieldType,
    OntologyDefinition,
    ProfileSpec,
)

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")

#: Ruby's URI::ABS_URI, which SEEK validates a PID against, in essence: a scheme,
#: then no whitespace.
_ABSOLUTE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:\S+$")


def _profile(name: str, fields: list[FieldSpec], **extra) -> ProfileSpec:
    return ProfileSpec(
        version="1.2",
        name=name,
        display_name=name,
        description="d",
        ontology="T",
        root_entity="Study",
        entities={"Study": EntityDefSpec(description="d", fields=fields)},
        **extra,
    )


def _field(name: str, term: str | None = None) -> FieldSpec:
    return FieldSpec(name=name, type=FieldType.STRING, ontology_term=term)


def test_a_field_without_a_term_is_named_in_the_profile_s_namespace() -> None:
    iris = property_iris(_profile("trial", [_field("plot_count")]))

    assert iris["plot_count"] == "urn:metaseed:profile:trial:1.2#plot_count"


def test_two_profiles_with_a_field_of_one_name_do_not_share_it() -> None:
    first = property_iris(_profile("trial", [_field("irrigated")]))
    second = property_iris(_profile("greenhouse", [_field("irrigated")]))

    assert first["irrigated"] != second["irrigated"]


def test_a_name_with_a_space_is_percent_encoded_in_the_fragment() -> None:
    iris = property_iris(_profile("trial", [_field("Source Name")]))

    assert iris["Source Name"] == "urn:metaseed:profile:trial:1.2#Source%20Name"


def test_a_term_written_as_an_iri_is_the_property_iri() -> None:
    term = "http://purl.org/ppeo/PPEO.owl#hasLicense"

    iris = property_iris(_profile("trial", [_field("license", term)]))

    assert iris["license"] == term


def test_a_term_with_a_declared_prefix_is_expanded() -> None:
    profile = _profile(
        "trial",
        [_field("license", "PPEO:hasLicense")],
        ontologies={
            "PPEO": OntologyDefinition(
                name="PPEO", uri="http://purl.org/ppeo/PPEO.owl#"
            )
        },
    )

    assert (
        property_iris(profile)["license"] == "http://purl.org/ppeo/PPEO.owl#hasLicense"
    )


def test_a_term_with_an_undeclared_prefix_is_not_an_iri() -> None:
    iris = property_iris(_profile("trial", [_field("alias", "SRA:alias")]))

    assert iris["alias"] == "urn:metaseed:profile:trial:1.2#alias"


def test_a_term_two_fields_share_names_neither() -> None:
    """SEEK would read both fields' values as one attribute."""
    term = "http://purl.org/ppeo/PPEO.owl#hasLicense"

    iris = property_iris(
        _profile("trial", [_field("license", term), _field("data_license", term)])
    )

    assert iris == {
        "license": "urn:metaseed:profile:trial:1.2#license",
        "data_license": "urn:metaseed:profile:trial:1.2#data_license",
    }


def _built_in_profiles():
    loader = builtin_only_loader()
    for name in loader.list_profiles():
        versions = loader.list_versions(name)
        if versions:
            yield name, loader.load_profile(versions[-1], name)


@pytest.mark.parametrize(
    "name,spec",
    list(_built_in_profiles()),
    ids=lambda v: v if isinstance(v, str) else "",
)
def test_no_shipped_field_is_named_by_an_undefined_schema_org_iri(name, spec) -> None:
    schema_org = [
        f"{field}: {iri}"
        for field, iri in property_iris(spec).items()
        if iri.startswith(("http://schema.org/", "https://schema.org/"))
    ]

    assert not schema_org, f"{name}: {schema_org}"


@pytest.mark.parametrize(
    "name,spec",
    list(_built_in_profiles()),
    ids=lambda v: v if isinstance(v, str) else "",
)
def test_every_shipped_iri_is_one_seek_accepts_and_labels_by_its_fragment(
    name, spec
) -> None:
    for field, iri in property_iris(spec).items():
        assert _ABSOLUTE.match(iri), f"{name}.{field}: {iri!r}"
        assert iri.rsplit("#", 1)[-1], f"{name}.{field}: {iri!r} has no label part"
