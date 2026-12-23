# DCAT Export

Metaseed can describe a dataset with [DCAT](https://www.w3.org/TR/vocab-dcat-3/)
(Data Catalog Vocabulary), the W3C catalog/discovery layer. DCAT is
complementary to the domain content standards (MIAPPE, ISA, Darwin Core, …): the
profile describes *what is inside* a dataset; DCAT describes *that the dataset
exists and where to get it*.

This page covers the DCAT model, the mapping from a metaseed dataset onto it, and
the RDF serialization. The design discussion is #25.

Metaseed targets **DCAT 3**, the current W3C Recommendation. DCAT 2 and 3 share
the `http://www.w3.org/ns/dcat#` namespace, so this is a matter of which terms
are used rather than which IRI. One practical consequence: rdflib ships `DCAT` as
a closed list of DCAT 2 terms, so DCAT 3 additions such as `dcat:version` are
emitted through `metaseed.dcat.serialize.DCAT3`, an unvalidated view of the same
namespace. The RDF is identical either way; without it a valid term looks like a
typo in rdflib's warnings.

## Class mapping

| metaseed | DCAT |
|----------|------|
| a profile / a collection of datasets | `dcat:Catalog` |
| a built dataset (`DatasetData`) | `dcat:Dataset` |
| a serialized export (YAML/JSON) | `dcat:Distribution` |
| a served API endpoint | `dcat:DataService` |
| versions of a dataset over time | `dcat:DatasetSeries` (DCAT 3) |

The DCAT classes are represented by a small intermediate model in
`metaseed.dcat.model` (`DcatCatalog`, `DcatDataset`, `DcatDistribution`,
`DcatAgent`, `DcatContactPoint`, `DcatChecksum`). It has no RDF dependency; the
serializer consumes it.

## Three profile shapes

The source of dataset-level metadata depends on the profile's root entity:

- **Container-rooted** (MIAPPE/ISA `Investigation`, ENA `Study`): the root
  entity already carries `title`, `description`, dates, `license`, and contacts,
  so most DCAT-AP Dataset properties are **derived** from root-entity fields.
  Every shipped container-rooted profile (ISA, MIAPPE, REMBI, ENA, MetaboLights, PRIDE and the SEEK plugin's profiles) maps at least its root's title and description to `dct:title` and `dct:description`, the two properties DCAT-AP requires of a Dataset; `tests/test_dcat/test_dcat_ap_3_conformance.py` validates each shipped example's export against the DCAT-AP 3 shapes and `tests/test_dcat/test_every_root_maps_a_title.py` checks the annotations (#577).
- **Record-rooted** (Darwin Core `Occurrence`, DiSSCo `DigitalSpecimen`): the
  root entity is a single record, not a dataset, so it provides no dataset-level
  metadata. These rely on explicit `CatalogMetadata` (the same pattern Darwin
  Core Archives use with a separate EML metadata document).
- **DCAT-native** (health-ri-core): the profile is itself a DCAT application profile, and its root entity's class is `dcat:Catalog`. The dataset already is the catalogue record, so the export is the dataset's own graph rather than a card built from root fields (#575); see [A DCAT-native profile's graph](#a-dcat-native-profiles-graph). The card is still built, from the root's `dcat` annotations, for the `/dcat` page and the mandatory-property check.

## Sourcing dataset metadata

Two sources are merged, **explicit wins**:

1. **Per-field `dcat` annotations in the spec** (spec_version 0.5+): each
   container-rooted profile's root entity annotates its fields with the DCAT
   property they fill (e.g. MIAPPE `submission_date: {dcat: dct:issued}`,
   `license: {dcat: dct:license}`, `contacts: {dcat: dcat:contactPoint}`). The
   mapping is declared in the profile, not in code — so any profile,
   including ones built in the Spec Builder, can self-describe its DCAT mapping.
   See [DCAT Mapping](../api/schema-specs.md#dcat-mapping). Record-rooted
   profiles have no such annotations.
2. **`CatalogMetadata`** (`metaseed.repositories.dataset_repository`): an
   optional, generic dataset-level block (`title`, `description`, `publisher`,
   `license`, `issued`, `contact_name`/`contact_email`, `landing_page`,
   `keywords`, `themes`). It is persisted with the dataset and is the explicit
   source for record-rooted profiles and the override for any profile.

`metaseed.dcat.resolver.build_dcat_dataset` reads the root entity's field specs
(their `dcat` annotations) and merges in the explicit `CatalogMetadata`.

### Which way the derivation runs

A repository accession carried by a dataset — an ENA `PRJEB…`, a PRIDE `PXD…`, a
MetaboLights `MTBLS…` — is annotated `dct:source`, not `dct:identifier`. That is
the *default*, not a universal truth, and the distinction matters.

The direction is genuinely ambiguous from the field alone. A dataset **imported**
from ENA is derived from ENA's record, and claiming ENA's accession as its own
identifier would make two records assert one identity — a harvester reads the
card as a duplicate, and any FAIR score it shows is borrowed from ENA's
persistent identifier. But a dataset **authored here for submission**, whose
accession ENA later assigned to *it*, is the origin: there the accession really
is this dataset's identifier, and `dct:source` understates it.

Nothing in a dataset records which happened. `create_dataset_from_accession`
discards the accession it imported by, and the value survives only as an
ordinary, user-editable field. So the spec makes the claim that is safe in both
directions — "this record relates to that accession" — and a platform that
*knows* it originated the dataset promotes it, by passing the accession as the
identifier when it builds the card (`fallback_identifier`, or the publication
context once a caller supplies one). Understating provenance is recoverable;
falsely claiming someone else's identifier is not.

When neither the dataset nor the caller supplies an identifier, the card has none and its node is a blank node. It is never named after the profile, which would give every dataset of one profile the same IRI. The UI and `metaseed dcat show` pass the dataset name.

DCAT-AP requires `dct:source` to be an IRI, so the accession is written as its record's landing page, the repository known from the accession's prefix, which the registries assign: `PXD` is PRIDE, `MTBLS` MetaboLights, and the INSDC prefixes (`PRJEB`, `PRJNA`, `ERP`, `SRP`, `SAMEA`, `ERR` and the like) ENA, so `PXD012345` becomes `https://www.ebi.ac.uk/pride/archive/projects/PXD012345`. The prefix decides, not the profile's name, since a profile of any name can hold an ENA accession. A URL stays as it is; an accession of no prefix metaseed knows is left out rather than written as text (#580).

`dct:source` is serialized alongside `prov:wasDerivedFrom`, which states the same
fact for a provenance reader. One model field drives both so they cannot drift.
`dct:isVersionOf` is reserved for the narrower case of a straight copy.

### Related publications

A field annotated `dct:relation` names publications, and DCAT-AP requires each to be an IRI (#576). The resolver writes every value as one:

- a URL stays as it is;
- a DOI, written `doi:10.1234/x`, `10.1234/x` or as a `doi.org` URL, becomes `https://doi.org/10.1234/x`;
- a PubMed ID becomes `https://pubmed.ncbi.nlm.nih.gov/<id>/`. A `pmid:` prefix marks one anywhere; a bare number counts as one only in a field whose name or ontology term names PubMed (ENA's `pubmed_ids`, `SRA:pubmed_id`), since elsewhere a number identifies nothing;
- a nested publication record (ISA's `Publication`) contributes its DOI, else its PubMed ID.

A value that is none of these, a citation written out as text for example, is left out of the record rather than written as a string DCAT-AP rejects.

## RDF serialization

`metaseed.dcat.serialize` turns the model into RDF — `to_turtle()` and
`to_jsonld()` — by building an `rdflib.Graph` with the DCAT, Dublin Core Terms,
FOAF, and vCard vocabularies. It and `metaseed.dcat.profile_graph` (below) are
the DCAT modules that depend on `rdflib`; both are imported lazily (never from
`metaseed.dcat.__init__`) and `rdflib` ships behind the optional extra:

```
pip install 'metaseed[dcat]'
```

so the model and resolver remain usable without it.

### A DCAT-native profile's graph

`metaseed.dcat.profile_graph.profile_graph(client)` writes a dataset as RDF in the terms its profile declares. It is the DCAT export of a DCAT-native profile, and it applies to any profile whose root entity's class is `dcat:Catalog`.

- **Each record is a node** typed with its entity's `ontology_term` (`Catalog` is a `dcat:Catalog`, `Kind` a `vcard:Kind`). A record whose identifier field names the record itself (it has no `ontology_term`, or `dct:identifier`) and holds an absolute `http`/`https` IRI is named by it; any other record is a blank node. An identifier under another term links elsewhere, as a quality certificate's `oa:hasBody` names the certificate's document, and naming the record by it would merge the two.
- **Each field with an `ontology_term` is a property** of its record. A field without one, such as health-ri-core's local `identifier`, is not written. A nested record is the object of its parent field's property: a Catalog's Dataset is linked by `dcat:dataset`, its contact point by `dcat:contactPoint`.
- **Values are typed by the field.** A `uri` is an IRI; `date` and `datetime` are `xsd:date` and `xsd:dateTime`; `float` is `xsd:decimal`; `boolean` is `xsd:boolean`; an `integer` is `xsd:nonNegativeInteger` when its constraints set a minimum of 0 or more, otherwise `xsd:integer`; any other value is a plain literal.
- **Four properties take their range from the vocabulary**, because the field type cannot say it: `dcat:temporalResolution` is an `xsd:duration`, `spdx:checksumValue` an `xsd:hexBinary`, and `foaf:mbox` and `vcard:hasEmail` are `mailto:` IRIs. The email fields hold plain addresses (`info@example.org`); the export adds the scheme, and a value that already carries it is written unchanged.
- **An IRI value is typed with its DCAT-AP 3 range**, as the card's values are ([Typed values](#typed-values)): a licence is a `dct:LicenseDocument`, a landing page a `foaf:Document`, an applicable legislation an `eli:LegalResource`. A range whose shape requires properties metaseed has not read for the linked IRI is not asserted: a Dataset, Catalog or Distribution needs a title and description, a `skos:Concept` a `skos:prefLabel` and a `skos:ConceptScheme` a title. The DCAT-AP 3 test pins the ten properties this leaves unmet in the health-ri-core example (`catalog`, `dataset`, `hasPart`, `hasVersion`, `sample`, `source`, `status`, `theme`, `themeTaxonomy` and `type`); `dataset` among them because Health-RI links a dataset series with `dcat:dataset`, and the series stays a `dcat:DatasetSeries`. The Health-RI core shapes have none of these requirements, and the export conforms to them.
- **Prefixes resolve to IRIs** from the profile's `ontologies` where it declares a `uri`, otherwise from the DCAT-AP and HealthDCAT-AP vocabularies `metaseed.dcat.profile_graph.VOCABULARIES` lists: `adms`, `dcat`, `dcatap`, `dct`, `dpv`, `dqv`, `foaf`, `healthdcatap`, `oa`, `prov`, `skos`, `spdx` and `vcard`. A term whose prefix neither names is refused with an error that names the terms, so a class or property is never dropped from the export.

`tests/test_dcat/test_dcat_ap_3_conformance.py` validates the shipped health-ri-core example's export against the recorded Health-RI core 2.0 shapes, and fails on any violation, and against the DCAT-AP 3 shapes, where it fails on any violation but the ten above.

### Typed values

DCAT-AP requires some values to be of a class, and a SHACL validator reads that only from an `rdf:type` in the graph (#578). The serializer writes the type with the value: a homepage or landing page is a `foaf:Document`, access rights a `dct:RightsStatement`, a licence a `dct:LicenseDocument`, and a standard the dataset conforms to a `dct:Standard`.

One range is left unmet on purpose. DCAT-AP 3 wants the record named by `dct:source` to be a `dcat:Dataset`, and a node of that type must carry a title and description. For a record in another repository metaseed has read neither, and it does not invent them, so the source record stays untyped and the DCAT-AP 3 test pins that one violation.

### Where the licence goes

DCAT 3 allows `dct:license` on any catalogued resource, so the serializer keeps it on the `dcat:Dataset`. DCAT-AP defines it on the Distribution, Catalog and DataService only, and a harvester such as data.europa.eu reads a dataset's licence from its distributions (#586). Each distribution therefore carries a licence: its own when it has one, otherwise the dataset's. Both are typed `dct:LicenseDocument`. A dataset with no distribution has its licence on the Dataset alone. A published record from metaseed-hub goes through the same serializer, so its distributions carry the release's licence.

### Paged catalogues

A catalogue that is too large to serve whole is served in pages. `DcatCatalog.page` describes the page being served as a `DcatCatalogPage`: its own address (`view`), the number of datasets in the whole catalogue (`total_items`), the address of the first page (`first`) and of the next one (`next`, absent on the last page). The serializer writes it in the [Hydra](https://www.hydra-cg.com/spec/latest/core/) paging terms that DCAT harvesters such as CKAN's follow: the catalogue links to the page with `hydra:view`, and the page is a `hydra:PartialCollectionView` carrying `hydra:totalItems`, `hydra:first` and `hydra:next`. `datasets` holds only the page's datasets. How pages are cut, and what a next link continues from, is the publishing platform's choice; metaseed only writes what it is given.

## Downloading the record

The card is registered as two export actions, one per serialization, so every host that reads the adapter registry offers it: *DCAT record (Turtle)* (`dcat-turtle`, `to_dcat_turtle`) and *DCAT record (JSON-LD)* (`dcat-jsonld`, `to_dcat_jsonld`). Each writes one file, which the web interface's toolbar downloads as that file rather than in a zip (#480). `to_dcat` gives both serializations at once:

```python
from metaseed.dcat.export import to_dcat, to_dcat_turtle

files = to_dcat(client)   # {"dcat.jsonld": ..., "dcat.ttl": ...}
turtle = to_dcat_turtle(client)   # {"dcat.ttl": ...}
```

Both actions are declared with `profiles=("*",)` — offered for **every** profile, not just
one. That wildcard exists for this case: a catalogue record describes a dataset
whatever standard its content follows, and the `dcat` adapter key names a
vocabulary rather than a profile, so the registry's usual "an adapter's key names
the profile it serves" convention would have offered it to nothing. It also
reaches profiles authored in the Spec Builder, whose names cannot be enumerated
here.

`to_dcat` emits the **dataset**, not a `dcat:Catalog` wrapping it: a catalogue
serializes to a JSON-LD `@graph`, which is the wrong shape for a consumer asking
about one dataset and cannot be embedded in a page as-is. A DCAT-native profile
is the exception: its dataset is a catalogue, so `to_dcat` emits its graph, with
the `dcat:Catalog` at the top ([above](#a-dcat-native-profiles-graph)). An empty dataset
returns an empty mapping, which hosts already report as nothing to export, rather
than a valid-looking record describing nothing.

`metaseed.dcat.export.build_card` is the shared resolution step, used by both the
export and metaseed's own `/dcat` page, so the page and the downloaded file
cannot describe the same dataset differently. For a DCAT-native profile the
page shows the card and the file holds the whole catalogue, of which the card's
title, description, dates and licence are the root's.

## Publishing the record elsewhere

metaseed resolves what a dataset *is*. Where it can be fetched, what identifies
it, and what may be done with it belong to whatever platform publishes it — a
repository deposit, a portal, a lab's own site. `metaseed.dcat.publication` is
how that platform supplies them:

```python
from metaseed.dcat import PublicationContext, build_published_dataset, origin_url

published = build_published_dataset(
    card,
    PublicationContext(
        landing_page="https://data.example.org/d/abc123",
        identifier="https://doi.org/10.5281/zenodo.1234567",   # optional
        license="CC-BY-4.0",
        source=[origin_url("pride", "PXD000001") or ""],
    ),
)
```

A publisher that releases versions of a dataset, as metaseed-hub does, also supplies `creators` (`dct:creator`, a list of `DcatAgent`), `contributors` (`dct:contributor`, for example whoever curated a copy of an imported dataset), `previous_version` (`dcat:previousVersion`, the landing page of the release before) and `status` (`adms:status`). `status` is one of the ADMS status values in `ADMS_STATUS` (`completed`, `deprecated`, `underDevelopment`, `withdrawn`); a withdrawn release keeps its record with `status` `withdrawn` rather than disappearing. A publisher whose data is not openly downloadable states it with `access_rights` (`dct:accessRights`, for example the EU vocabulary's `RESTRICTED`), and names who answers questions about the record with `contact_point` (`dcat:contactPoint`); both replace whatever the card was resolved with, so a contact recorded in the data never becomes the record's contact.

`landing_page` is the only required field: without somewhere to fetch the
dataset nothing else is assessable, and it stands in as the identifier until a
DOI exists. The publisher's identifier replaces any derived from content, the
publisher's licence and distributions win, and `source` and `conforms_to` are
merged rather than replaced. The input card is never mutated, so one resolved
card can be published to a staging URL and a real one without the first leaking
into the second.

`spdx_license_uri` upgrades a bare `"CC-BY-4.0"` to its spdx.org URI and passes
an explicit URL through — a licence a consumer cannot resolve is not
machine-readable. `origin_url` builds the landing page for a record in ENA,
PRIDE, or MetaboLights, and returns `None` for a profile with no repository
rather than guessing a URL that will not resolve.

This module is pure, so a host can build a published card without the
`metaseed[dcat]` extra and serialize it wherever it likes.

## Viewing and editing the card

The UI's **DCAT** panel shows the card (Turtle + JSON-LD) for the loaded dataset,
with copy/download buttons and an editor for the explicit `CatalogMetadata`
(title, description, publisher, license, keywords). The editor posts to
`POST /api/dcat/metadata`; the values are held on the session state and
round-tripped through dataset save/load. This is how record-rooted profiles
(Darwin Core, DiSSCo) supply the dataset-level metadata they cannot derive.
A standalone read-only page is also served at `GET /dcat`.

DCAT-AP requires a Dataset to have a `dct:title` and a `dct:description`. When the card lacks either, the panel, the `/dcat` page and `metaseed dcat show` name the missing properties and where to supply them: the panel's catalog metadata editor, or `metaseed dcat set --title --description`. The record is still shown and downloadable; the notice is on stderr for the CLI, so the record on stdout stays parseable. The check reads what the dataset and its catalogue metadata supply. The dataset name serves only as the card's identifier, never as its title: a card whose dataset and catalogue metadata give no title has no `dct:title`, so a DCAT-AP validator reports the record as incomplete instead of accepting a storage name such as `darwin-core-1_0-example` as its title (#600). Of the shipped examples, Darwin Core 1.0 and DiSSCo 0.4 supply no title of their own. `metaseed.dcat.missing_mandatory(card)` returns the list, and a test reads it back from the DCAT-AP 3 shapes so the two cannot drift (#577). The toolbar's DCAT download is a plain link and carries no notice; the panel beside it does.

A proper *harvestable* endpoint (content negotiation, embedded JSON-LD on a
landing page) is the remaining export step (#30).

## Out of scope for the core adapter

- `dcat:accessURL` / `dcat:downloadURL` are a **publishing** concern — they
  depend on where a dataset is hosted, so they come from the serving layer
  (e.g. metaseed-hub), not the core exporter. `mediaType`, `format`,
  `byteSize`, and `dcat:Checksum` are computed from the emitted file.
- SHACL validation is not run at export time. Tests check the output instead. `tests/test_dcat/test_dcat_ap_3_conformance.py` validates every shipped example's export, a published record and a catalogue page against the DCAT-AP 3.0.1 shapes, and the health-ri-core export against the Health-RI core 2.0 shapes; the violations each record has today are pinned there with the issue that fixes them, so a new violation and a fixed one both fail the test. `tests/test_dcat/test_shacl_conformance.py` checks one record against the earlier DCAT-AP 2.x shapes (#29).
