"""The DCAT output, checked on real records against DCAT-AP 3 and Health-RI core (#579).

metaseed targets DCAT 3 (docs/architecture/dcat.md). The shapes are vendored:
DCAT-AP 3.0.1 in tests/fixtures/dcat_ap_3_shapes, Health-RI core 2.0 in
tests/fixtures/health_ri_shapes, with Health-RI's own example records in
tests/fixtures/health_ri_examples; each folder's README names source and date.

Every shipped example's export, a published record and a catalogue page are
validated. The violations each one has today are pinned below with the issue
that fixes them, so the gate fails on a new violation and on a fixed one alike:
a fix removes its entry, and a regression cannot hide behind a known failure.
"""

from __future__ import annotations

import copy
from pathlib import Path

# Imported, not importorskip: a gate that skips when its checker is missing
# passes while checking nothing. pyshacl is in the dev group CI installs.
import pyshacl
import pytest
import rdflib
import yaml

from metaseed import MetaseedClient
from metaseed.dcat import (
    DcatAgent,
    DcatCatalog,
    DcatContactPoint,
    PublicationContext,
    build_published_dataset,
)
from metaseed.dcat.export import build_card, to_dcat
from metaseed.dcat.serialize import to_turtle
from metaseed.profiles import ProfileFactory
from metaseed.repositories.dataset_repository import CatalogMetadata
from tests.builtin_specs import EXAMPLES_DIRS

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
SH = rdflib.Namespace("http://www.w3.org/ns/shacl#")
DCT = rdflib.Namespace("http://purl.org/dc/terms/")
DCAT = rdflib.Namespace("http://www.w3.org/ns/dcat#")

#: Property shapes DCAT-AP 3.0.1's ranges.ttl lists but the release never
#: defines; pyshacl refuses a shape without a path, so these five links are
#: dropped. A re-vendored release that changes them fails here first.
_UPSTREAM_DANGLING = 5


def _graph(paths: list[Path]) -> rdflib.Graph:
    graph = rdflib.Graph()
    for path in paths:
        graph.parse(path, format="turtle")
    return graph


def _dcat_ap_3() -> rdflib.Graph:
    shapes = _graph(sorted((FIXTURES / "dcat_ap_3_shapes").glob("*.ttl")))
    dangling = [
        (shape, ref)
        for shape, ref in shapes.subject_objects(SH.property)
        if (ref, SH.path, None) not in shapes
    ]
    assert len(dangling) == _UPSTREAM_DANGLING, dangling
    for shape, ref in dangling:
        shapes.remove((shape, SH.property, ref))
    return shapes


DCAT_AP_3 = _dcat_ap_3()
HEALTH_RI = _graph(sorted((FIXTURES / "health_ri_shapes").glob("*.ttl")))


def _violations(data: rdflib.Graph, shapes: rdflib.Graph) -> set[str]:
    """The local names of the properties with a violation."""
    _conforms, report, _text = pyshacl.validate(data, shacl_graph=shapes, advanced=True)
    return {
        str(report.value(result, SH.resultPath)).rsplit("/", 1)[-1].rsplit("#", 1)[-1]
        for result in report.subjects(rdflib.RDF.type, SH.ValidationResult)
        if report.value(result, SH.resultSeverity) == SH.Violation
    }


def _turtle(text: str) -> rdflib.Graph:
    graph = rdflib.Graph()
    graph.parse(data=text, format="turtle")
    return graph


# --- the setup itself must be able to fail -------------------------------------

_REFERENCE = """
@prefix dcat: <http://www.w3.org/ns/dcat#> .
@prefix dct: <http://purl.org/dc/terms/> .
<https://example.org/dataset/1> a dcat:Dataset ;
    dct:title "A reference dataset"@en ;
    dct:description "A dataset with what DCAT-AP 3 requires."@en .
"""


def test_a_reference_dataset_conforms_to_dcat_ap_3() -> None:
    assert _violations(_turtle(_REFERENCE), DCAT_AP_3) == set()


def test_a_dataset_without_a_title_violates_dcat_ap_3() -> None:
    graph = _turtle(_REFERENCE)
    graph.remove((None, DCT.title, None))

    assert _violations(graph, DCAT_AP_3) == {"title"}


@pytest.mark.parametrize(
    "example",
    sorted((FIXTURES / "health_ri_examples").glob("*.ttl")),
    ids=lambda p: p.stem,
)
def test_health_ri_reference_records_conform_to_its_shapes(example: Path) -> None:
    assert _violations(_graph([example]), HEALTH_RI) == set()


def test_a_health_ri_dataset_without_a_title_violates_its_shapes() -> None:
    graph = _graph([FIXTURES / "health_ri_examples" / "example-dataset.ttl"])
    graph.remove((None, DCT.title, None))

    assert "title" in _violations(graph, HEALTH_RI)


# --- metaseed's records ----------------------------------------------------------

#: Violations each shipped example's export has today, and the issue fixing them.
EXPECTED_EXPORT_VIOLATIONS = {
    # Record-rooted: the title and description come from catalogue metadata (#577).
    "darwin-core/1.0": {"title", "description"},
    "dissco/0.4": {"title", "description"},
    "ena/1.0": set(),
    # The catalogue's own graph (#575). An IRI linked where DCAT-AP 3 wants a
    # Dataset, Catalog, Distribution, Concept or ConceptScheme is left untyped,
    # since a node of those classes needs a title or label metaseed has not
    # read for it; the series is linked by dcat:dataset, as Health-RI links it,
    # and typed dcat:DatasetSeries only. See dcat.md, A DCAT-native profile's graph.
    "health-ri-core/2.0": {
        "catalog",
        "dataset",
        "hasPart",
        "hasVersion",
        "sample",
        "source",
        "status",
        "theme",
        "themeTaxonomy",
        "type",
    },
    "isa/1.0": set(),
    "metabolights/1.0": set(),
    "metabolights/1.1": set(),
    "miappe/1.1": set(),
    "miappe/1.2": set(),
    "pride/1.0": {
        "source"
    },  # the source record is not typed; see dcat.md, Typed values
    "pride/2.0": {
        "source"
    },  # the source record is not typed; see dcat.md, Typed values
    "rembi/1.5": set(),
    "seek/1.0": set(),
    "seek-ready-template/1.0": set(),
    "seek-ready-template/2.0": set(),
    "seek-ready-template/3.0": set(),
    "seek-ready-template/4.0": set(),
    "seek-ready-template/5.0": set(),
}


def _examples() -> list[tuple[str, Path]]:
    found = []
    for root in EXAMPLES_DIRS:
        found.extend(
            (f"{path.parent.parent.name}/{path.parent.name}", path)
            for path in sorted(Path(root).glob("*/*/*.yaml"))
        )
    return found


def _export(key: str, path: Path) -> rdflib.Graph:
    profile, version = key.split("/")
    facade = ProfileFactory().create(profile, version)
    facade.load_nested(copy.deepcopy(yaml.safe_load(path.read_text())), None)
    return _turtle(to_dcat(MetaseedClient.from_facade(facade))["dcat.ttl"])


def test_every_shipped_example_is_pinned() -> None:
    assert {key for key, _ in _examples()} == set(EXPECTED_EXPORT_VIOLATIONS)


@pytest.mark.parametrize("key,path", _examples(), ids=[k for k, _ in _examples()])
def test_a_shipped_examples_export_against_dcat_ap_3(key: str, path: Path) -> None:
    assert _violations(_export(key, path), DCAT_AP_3) == EXPECTED_EXPORT_VIOLATIONS[key]


@pytest.mark.parametrize("key", ["darwin-core/1.0", "dissco/0.4"])
def test_a_record_rooted_export_conforms_once_catalogue_metadata_is_given(
    key: str,
) -> None:
    """The title and description a record cannot carry come from the catalogue (#577)."""
    ((_, path),) = [(k, p) for k, p in _examples() if k == key]
    profile, version = key.split("/")
    facade = ProfileFactory().create(profile, version)
    facade.load_nested(copy.deepcopy(yaml.safe_load(path.read_text())), None)
    metadata = CatalogMetadata(
        title="Test occurrence records", description="Test records for the export"
    )

    graph = _turtle(
        to_dcat(MetaseedClient.from_facade(facade), catalog_metadata=metadata)[
            "dcat.ttl"
        ]
    )

    assert _violations(graph, DCAT_AP_3) == set()


def test_the_health_ri_export_conforms_to_health_ri_shapes() -> None:
    """The catalogue's own graph, not a card built from its root (#575).

    The card was one blank ``dcat:Dataset`` with a title, a description, a date
    and a licence, and broke the shapes on nine properties.
    """
    ((key, path),) = [(k, p) for k, p in _examples() if k == "health-ri-core/2.0"]

    assert _violations(_export(key, path), HEALTH_RI) == set()


def test_the_health_ri_export_is_the_catalogue_with_its_datasets() -> None:
    ((key, path),) = [(k, p) for k, p in _examples() if k == "health-ri-core/2.0"]
    graph = _export(key, path)

    (catalogue,) = graph.subjects(rdflib.RDF.type, DCAT.Catalog)
    linked = {
        kind
        for dataset in graph.objects(catalogue, DCAT.dataset)
        for kind in graph.objects(dataset, rdflib.RDF.type)
    }
    # A series is linked by dcat:dataset too, as Health-RI links it.
    assert linked == {DCAT.Dataset, DCAT.DatasetSeries}


def _published() -> object:
    client = MetaseedClient("isa", "1.0")
    client.create_entity(
        "Investigation",
        {
            "identifier": "INV-1",
            "title": "A published investigation",
            "description": "Published to check the record's shape.",
        },
        skip_validation=True,
    )
    return build_published_dataset(
        build_card(client),
        PublicationContext(
            landing_page="https://example.org/releases/1",
            license="CC-BY-4.0",
            access_rights="http://publications.europa.eu/resource/authority/access-right/RESTRICTED",
            publisher=DcatAgent(name="Example publisher", uri="https://example.org"),
            contact_point=DcatContactPoint(name="Data desk", email="data@example.org"),
        ),
    )


#: A published record today.
EXPECTED_PUBLISHED_VIOLATIONS: set[str] = set()

#: A catalogue page today.
EXPECTED_CATALOGUE_VIOLATIONS: set[str] = set()


def test_a_published_record_against_dcat_ap_3() -> None:
    assert _violations(_turtle(to_turtle(_published())), DCAT_AP_3) == (
        EXPECTED_PUBLISHED_VIOLATIONS
    )


def test_a_catalogue_page_against_dcat_ap_3() -> None:
    catalogue = DcatCatalog(
        title="Example catalogue",
        description="Releases published to everyone.",
        homepage="https://example.org/",
        publisher=DcatAgent(name="Example publisher", uri="https://example.org"),
        datasets=[_published()],
    )

    assert _violations(_turtle(to_turtle(catalogue)), DCAT_AP_3) == (
        EXPECTED_CATALOGUE_VIOLATIONS
    )
