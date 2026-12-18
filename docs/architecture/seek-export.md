# SEEK Export

For the task-oriented walkthrough — enabling the plugin, provisioning, syncing,
and the file import — see [Publishing to FAIRDOM-SEEK](../guides/seek-export.md).
This page is the format and API reference behind it.

Export a metaseed ISA dataset to [FAIRDOM-SEEK](https://seek4science.org/). SEEK
ingests the output with its **own built-in** "Import from FAIR Data Station"
feature — metaseed generates the RDF directly; **no external FAIR Data Station
tool is involved.**

```python
from metaseed.seek import to_fair_data_station_rdf

turtle = to_fair_data_station_rdf(client)   # needs metaseed[seek]
```

`to_fair_data_station_rdf` renders any **ISA-shaped** metaseed dataset
(Investigation → Study → Assay/Sample) as a Turtle RDF document. It uses
`rdflib` (the `metaseed[seek]` extra), and mirrors the format SEEK's reader
(`lib/seek/fair_data_station/`) expects:

- **instances** — one resource per entity, typed `jerm:Investigation`/`Study`/
  `Assay`/`Sample`, linked by `jerm:hasPart`, with `schema:identifier`/`name`/
  `title`/`description` and one triple per populated field;
- **property definitions** — each field property declared `rdf:Property` with
  `rdfs:label`, `schema:description`, `schema:valuePattern` (from the field's
  regex constraint) and `schema:valueRequired`. SEEK turns these into **Extended
  Metadata** attributes automatically.

## Workflow: configure once, populate per dataset

The flow has two roles, mirroring how SEEK itself is used — an **admin** sets a
project up once, then **users** populate it repeatedly:

| Role | Step | Frequency |
|------|------|-----------|
| Admin | Create the SEEK **project**; enable the feature flags below | once per instance/project |
| Admin | **Provision** the profile's model into that project — Controlled Vocabularies + Sample Types (`execute_provisioning_plan`) | once, then only when the profile changes |
| User | Author a dataset in metaseed, download its RDF, and **import** it into the project | per experiment |

Each import adds **one Investigation** (Investigation → Study → ObservationUnit →
Sample) to the shared project — it does **not** create a new project. A new
project is only made when an admin explicitly creates one. The provisioned Sample
Types are reused across every user import; re-provisioning is idempotent (a
same-named CV/Sample Type is reused as-is — editing a provisioned type's columns
is left to an admin, see [Updating existing content](#updating-existing-content)).

## Using it from the web UI

The **SEEK** adapter is listed on the **Plugins** page (`/settings`) — enabled by
default when its extra (`httpx` + `rdflib`) is installed. While enabled, the
*Export to SEEK* page at `/seek` offers, per the two roles above: **Provision
model** (pick profile + project) to configure the SEEK model, and **Download SEEK
ISA RDF (.ttl)** to export the currently loaded dataset for import. Disabling the
adapter hides the page (404).

The project a **provision** or JSON:API **sync** targets is chosen from the
project dropdown on the `/seek` page. The downloaded **RDF is project-agnostic** —
for the file-import path the project is decided in SEEK, by which project's
*Import from FAIR Data Station* page you upload it to.

## Required SEEK settings

The *Import from FAIR Data Station* action only appears once a chain of feature
flags is enabled. All live under *Server administration → Enable/disable features*
(`/admin/features_enabled`), and each states its own prerequisites in SEEK's UI.
Enable them in this order:

| Setting (SEEK label) | Section | Requires | Why it is needed |
|----------------------|---------|----------|------------------|
| Single page enabled | SEEK features | — | Prerequisite of ISA-JSON compliance |
| ISA enabled | Resource Types | — | Provides Investigation/Study/Assay |
| Samples enabled | Resource Types | — | Provides Sample Types and Samples |
| Compliance with ISA-JSON schemas enabled | SEEK features | Single page, ISA, Samples (SOPs recommended) | Instance-wide ISA-JSON schemas the import targets |
| Observation Units enabled | Resource Types (under ISA) | ISA | FDS builds Investigation → Study → **ObservationUnit** → Sample |
| FAIR Data Station enabled | Resource Types (under ISA) | ISA **and** Observation Units | Exposes the import/update action itself |

Feature flags are cached: after toggling, a change may need an application restart
or cache clear before the action appears. Verify the two ISA sub-options
(*Observation Units*, *FAIR Data Station*) show as enabled before importing.

## Then, in SEEK

1. With the settings above enabled, open your **Project → Import from FAIR Data
   Station** and upload the `.ttl`. SEEK builds the
   Investigation/Study/ObservationUnit/Sample structure and derives the Extended
   Metadata Types from the RDF.

## Two-phase API integration (provision → sync)

Besides the file export above, the `/seek` page drives SEEK directly over its
JSON:API using the **URL + API key** configured on the Plugins page:

1. **Configure the model** (`POST /seek/provision`) — projects the active profile
   onto the SEEK model surface the API actually permits a project member to
   create: **Controlled Vocabularies** (from a field's closed `enum`, term IRIs
   optionally resolved via OLS) and **Sample Types** (from the profile's
   sample-bearing entities, one attribute per field with the right base type).
   Idempotent: a same-named CV/Sample Type is reused, not duplicated.
2. **Sync the dataset** (`POST /seek/sync`) — walks the loaded dataset and creates
   Investigations, Studies, Assays, and Samples (placed in the provisioned Sample
   Types), threading the ids SEEK returns.

```python
from metaseed.seek import (
    client_from_settings,
    provision_profile,
    sync_dataset_to_seek,
    target_project_id,
)
from metaseed.services.terms import get_term_source

seek = client_from_settings({"url": "http://localhost:3001", "api_key": "<token>"})
# The project given, else the one saved in the plugin settings, else the
# instance's first: the rule the CLI and the SEEK page share.
pid = target_project_id(seek, requested=None, configured=None)
# The sequence the CLI and the SEEK page run: plan with the configured term
# sources (CV term IRIs), then create idempotently.
provisioned = provision_profile(seek, profile, project_id=pid, term_source=get_term_source())
sync_dataset_to_seek(seek, client, project_id=pid, cv_ids=provisioned.cv_ids)
```

**Extended Metadata Types** cannot be created over the API (admin-UI only), so
metaseed instead offers a **model-only TTL** (`GET /seek/model-ttl`,
`to_fair_data_station_model_rdf(profile)`) that a SEEK admin uploads under *Extended
Metadata Types → New*, on the *FAIR Data Station RDF file* tab — the "hybrid" half of the
flow for custom Investigation/Study/Assay metadata. SEEK builds flat types from it; the per-type JSON files keep the profile's structure (see [Install the Extended Metadata Types](../guides/seek-export.md#install-the-extended-metadata-types-one-admin-step-per-profile)).

## Why this path (and not the config APIs)

SEEK's Extended Metadata Type API is **admin-UI-only**
(`POST /extended_metadata_types` redirects to the admin form). `POST /templates`
is admin-UI-only over the JSON:API, but *does* accept nested
`template_attributes_attributes` when the body is form-encoded — see
[SEEK Object Inventory](seek-inventory.md). SEEK's FAIR-Data-Station RDF import is the one native,
scriptable path that creates the ISA structure **and** the Extended Metadata from
a single file. Controlled vocabularies (including ontology-backed ones via
`source_ontology` + `ols_root_term_uris`) remain available over the JSON:API.

A [taxon field](../api/schema-specs.md#taxon-fields) is provisioned as an `Integer` attribute and pushed as the NCBI Taxonomy number, in both the FAIR Data Station file and the API route.

## Sample import: how the pieces line up

Investigation and Study round-trip from the RDF with no extra setup. **Samples**
need the provisioned Sample Type and the RDF to agree on five points that SEEK's
FDS reader (`lib/seek/fair_data_station/`, verified against SEEK 1.18.1) imposes.
`execute_provisioning_plan` and `to_fair_data_station_rdf` now satisfy all five —
they are recorded here because each is a silent hard requirement, and the
domain ontology plays **no** part in the matching.

1. **A Sample Type must pre-exist; matching is by attribute PID string.** The
   import never creates Sample Types — it matches each RDF sample to an existing
   one by exact-string equality of attribute `pid` URIs, needing at least one
   shared non-blank PID (`sample.rb#find_closest_matching_sample_type`). The data
   RDF emits each field under its property IRI, so *that* IRI is the PID.
   `metaseed.seek.naming.property_iris(profile)` gives it: the field's
   `ontology_term` when it is a full IRI or a CURIE with a declared prefix and no
   other field of the profile shares it, else
   `urn:metaseed:profile:<profile>:<version>#<field>` (see the SEEK export guide, #609).
   → provision sets each attribute's `pid` to the same IRI the RDF emits, so the
   two paths meet. A Sample Type provisioned before #609 keeps its
   `http://schema.org/<field>` PIDs; metaseed finds it by title, but SEEK's own
   FAIR Data Station import no longer matches it to a newly written file.

2. **Blank PIDs never match.** SEEK drops blank PIDs (`compact_blank`); an
   attribute a sample should populate must carry the URI from (1). → provision
   assigns PIDs to every field attribute (a `MissingSampleTypeException` means this
   is absent).

3. **The Sample Type must be viewable by the importer.** The matcher only
   considers types `authorized_for(:view, person)`. Because the same person
   provisions and imports, the type's contributor already has view access, so it
   is created private (SEEK's default). Sharing it more widely is subject to the
   instance's sharing limits, which reject an over-permissive policy over the API.

4. **`Title` and `Description` attributes, exact case.**
   `sample.rb#populate_seek_sample` assigns `data['Title']`/`data['Description']`,
   which must map to attributes titled exactly `Title` and `Description`;
   attribute-name uniqueness is case-insensitive, so a lowercase `description`
   would collide. → provision leads every Sample Type with a `Title` (the
   `is_title` attribute) and `Description`, and does not emit core identity/
   description fields as separate attributes.

5. **Every sample needs a title, from `schema:title`.** MIAPPE samples have no
   title field — they are keyed by `unique_id`, emitted as `schema:identifier` —
   so without more the required `Title` is blank and the sample is invalid. →
   `to_fair_data_station_rdf` emits `schema:title` (and `schema:name`) for every
   instance, falling back to the identity when the entity has no title field.

## Updating existing content

Re-importing through *Import from FAIR Data Station* is **create-only**: it errors
if an Investigation with the same external identifier already exists. To change an
imported Investigation, use its own **Actions → Update from FAIR Data Station**
(`update_from_fairdata_station`), which runs SEEK's `update_isa` and reassigns
attributes in place — updating field values (including descriptions) and adding
new samples, matched by external identifier, without duplicating.

SEEK's external identifier **is** `schema:identifier`, which the RDF emits from
each entity's `unique_id`. So an update keys on `unique_id`: keep it stable across
edits — **changing `unique_id` makes SEEK create a new resource instead of
updating the existing one.**

**Adding a column** (a new profile field on a sample-bearing entity) is a schema
change on the Sample Type. `execute_provisioning_plan` does **not** edit an
existing Sample Type — it reuses it as-is. Editing attributes over the JSON:API
means PATCHing the whole `sample_attributes` list, which would drop attribute
facets SEEK holds but the API does not read back (`allow_cv_free_text`,
`description`, `unit`, sample-type links) and can duplicate `is_title`/`pos`. So a
new column is added by a SEEK admin (or by recreating the type on a clean
project), not automatically.

## Manual UI test

End-to-end, driving both apps by hand:

1. **metaseed** (`/`) — build or load a dataset in the target profile (e.g. MIAPPE).
2. **metaseed** (`/seek`, *Configure the model*) — pick the profile + project and
   **Provision model** to create the Sample Type in SEEK.
3. **metaseed** (`/seek`, *Or export a file*) — **Download SEEK ISA RDF (.ttl)**.
4. **SEEK** — target Project → Actions → **Import from FAIR Data Station** → upload
   the `.ttl`, set sharing, Submit. The Investigation/Study/ObservationUnit/Samples
   appear in the project.
5. **Update** — edit values in metaseed, re-download the RDF, then in SEEK on the
   imported Investigation → Actions → **Update from FAIR Data Station** → upload.

## Importing from SEEK (SEEK → metaseed)

**A library call only.** No web page, CLI command or MCP tool offers this import, by decision (#837). It brings an Investigation back on a profile derived from the instance's Sample Types (`seek-imported`), not on the profile it was pushed with: a control for it would leave a new profile behind for every import, and a dataset that cannot be validated against the standard it was built for. The import a user would reach for, back into the template-bound profile the data was pushed with, is a separate piece of work. `packages/metaseed-seek/tests/test_seek/test_the_seek_import_is_library_only.py` fails when a module other than the importer reaches `import_from_seek` while this page still says it is library-only, and when this paragraph is removed.

The read direction mirrors the export: `import_from_seek(seek_client,
investigation_id)` walks a SEEK Investigation over the JSON:API
(Investigation → Study → ObservationUnit → Sample), reads each Sample's
`attribute_map` plus the ISA core fields, and reconstructs a metaseed dataset.

```python
from metaseed.seek import client_from_settings, import_from_seek

seek = client_from_settings({"url": "https://fairdomhub.org"})  # public read needs no key
dataset = import_from_seek(seek, "8")     # -> a MetaseedClient
```

Because SEEK's Sample Types are user-defined, the profile is **derived from the
instance**: one entity per ISA level, with each Sample field taken from the Sample
Types encountered — including its type, so a `Date` attribute imports as `date`
and a `Controlled Vocabulary List` as a `list` (rather than collapsing to
`string`, which the re-export would drop). The derived-spec dataset re-exports
through `to_fair_data_station_rdf` (which reads the facade's in-memory spec),
closing the loop: pull from one instance (e.g. FAIRDOMHub), edit, push to another
(e.g. a local instance).

Instances without ISA-JSON compliance answer the `observation_units` sub-route
with a 4xx; the import degrades gracefully to the Investigation/Study skeleton
(no samples) rather than aborting.

**Import scope (current).** The importer captures every sample-level field with
its type, but the Investigation/Study/ObservationUnit/Assay levels keep only
their `identifier`/`title`/`description` — other core attributes on those levels
are not yet read. Samples are read by both routes they can reach SEEK by:
ObservationUnit (the FAIR-Data-Station import) and Assay (the JSON:API sync), so
a dataset pushed by the sync comes back with its Assays. Assay *streams* are
skipped — they are the sync's plumbing, not Assays. An assay sample naming an
input is recognised as an assay material and its input links are followed back
through the ISA material chain, so the chain returns nested
`Source -> Sample -> AssayMaterial` under the Study (see
[ISA-JSON compliance](seek-isa-compliance.md)); the input attribute itself is
expressed as that nesting, not kept as a field value. Reconstructing custom
Extended-Metadata attribute types on the non-Sample levels is a follow-up.

## Status of the JSON:API sync path

The `POST /seek/sync` / `sync_dataset_to_seek` path (creating Investigations/
Studies/Assays/Samples directly over the JSON:API) predates the FAIR-Data-Station
route and is **not idempotent** — re-running it duplicates the ISA tree rather
than updating in place. Prefer the RDF import/update path above, which SEEK
matches by external identifier. The JSON:API sync remains for the flat
push-samples case and is a candidate for deprecation.

## Positional hierarchy note

SEEK reads the ISA hierarchy **positionally** (Investigation → Study →
ObservationUnit → Sample → Assay), not by `rdf:type`. A profile therefore needs an
ObservationUnit level between Study and Sample for samples to land at the right
depth; the `miappe` profile has one, the `isa` profile does not (its Study-level
Samples import one level high, as ObservationUnits).
