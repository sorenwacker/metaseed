# ISA-JSON compliance

SEEK can hold an ISA structure in two different shapes. The shape metaseed currently writes is accepted, stored and readable, but it is **not ISA-JSON compliant**, and SEEK refuses to export it as ISA-JSON. This page records what compliance requires, how it is reachable over HTTP, and what it costs metaseed to produce.

Verified against **SEEK 1.18.1** with `isa_json_compliance_enabled = true`.

## Prerequisites on the SEEK instance

The feature flags are the ones listed under *Required SEEK settings* in [SEEK Export](seek-export.md) — enabled in that order, under *Server administration → Enable/disable features*. What matters specifically here:

| Prerequisite | Verified value | Why |
| --- | --- | --- |
| `isa_enabled` | `true` | provides Investigation/Study/Assay |
| `samples_enabled` | `true` | provides Sample Types and Samples |
| `project_single_page_enabled` | `true` | prerequisite of ISA-JSON compliance, and the page both ISA endpoints redirect to |
| `isa_json_compliance_enabled` | `true` | puts the instance in ISA mode |
| Seeded ISA tags | 11 | tags are resolved by title; a bare instance has them |
| Seeded assay classes | `EXP`, `MODEL`, `STREAM` | `STREAM` is required to create an assay stream |

One qualification, because it is easy to over-read: `isa_json_compliance_enabled` is **not** consulted by `ISAStudiesController`, `ISAAssaysController`, `Study#is_isa_json_compliant?`, `Assay#is_isa_json_compliant?`, or `ISAExporter::Exporter`. Only the views check it. Turning it off therefore does not stop the sequence below from working or the export from succeeding — it hides SEEK's ISA affordances in the UI. Compliance is enforced by structure, and the flag is what makes that structure visible to a user.

Beyond the flags, the API token must belong to a person who is a **member of the target project**: every resource is created with that person as contributor, and the ISA endpoints read `User.current_user` directly.

## What compliance is

`is_isa_json_compliant` is a boolean column on Investigation, and a derived predicate on Study and Assay:

| Level | Predicate | Requirement |
| --- | --- | --- |
| Investigation | `is_isa_json_compliant` | the column is set |
| Study | `Study#is_isa_json_compliant?` | the Investigation is compliant **and** the Study owns at least one Sample Type |
| Assay | `Assay#is_isa_json_compliant?` | the Investigation is compliant **and** the Assay owns a Sample Type, or is an assay stream |

Compliance is therefore structural, not a label. Setting the flag alone does not make a Study compliant, and does not make the Investigation exportable.

## Why it matters

`ISAExporter::Exporter` refuses a non-compliant Investigation outright:

```
Only ISA-JSON compliant investigations can be exported to an ISA-JSON
```

Every Investigation metaseed creates today has `is_isa_json_compliant = nil`, so none of them can be exported as ISA-JSON. Setting the flag on an existing metaseed Investigation does not fix it: the export then fails on the Study, which owns no Sample Types.

## What compliance requires

A Study owns exactly two Sample Types, in order, and the second links to the first:

1. **Source** — its attributes carry the `source` and `source_characteristic` ISA tags.
2. **Sample Collection** — carries `protocol`, `sample` and `sample_characteristic` tags, plus an *input attribute*: type `Registered Sample List`, ISA tag `input`, `linked_sample_type_id` pointing at the Source type.

An Assay hangs off an **assay stream** (an Assay whose class is `STREAM`) via `assay_stream_id`, and owns its own Sample Type, which must have:

- exactly one attribute tagged `protocol`,
- exactly one tagged `data_file` **or** `other_material`,
- an ISA tag on *every* attribute,
- an input attribute linking back to the previous Sample Type in the chain.

The chain is what makes the stream a stream: `Assay#first_assay_in_stream` matches on `sample_type.previous_linked_sample_type == study.sample_types.second`. Streams are held together by linked Sample Types, not by tree position.

ISA tags are looked up by title rather than id — the numeric ids are seeded per instance and are not part of any published contract.

## The transport: two APIs, not one

The ISA structure is not reachable over the JSON:API alone.

| Resource | Endpoint | Encoding |
| --- | --- | --- |
| Investigation (incl. the compliance flag) | `POST /investigations` | JSON:API |
| Study + Source + Sample Collection types | `POST /isa_studies` | form-encoded |
| Assay stream | `POST /isa_assays` | form-encoded |
| Assay + its Sample Type | `POST /isa_assays` | form-encoded |
| Sample | `POST /samples` | JSON:API |

`/isa_studies` and `/isa_assays` back SEEK's web forms, but they authenticate with the same API token and need no browser session. Two things force their use:

- `assay_stream_id` is absent from `assay_params` and from the `assayPost` schema, so `POST /assays` accepts it, answers `200 OK`, and discards it.
- `SampleType has_and_belongs_to_many :studies`, but `study_ids` is not permitted on `POST /sample_types`, so a Sample Type cannot be attached to a Study over the JSON:API.

Both endpoints require form encoding. Their `format.json` branch is unreachable: `check_json_id_type` demands a JSON:API `data` member, and `convert_json_params` then drops the `isa_assay` / `isa_study` key. Repeated form keys must use `[]` rather than numeric indices — indexed keys parse as a Hash, which the controller iterates as an Array and crashes with a `TypeError`.

## The verified request sequence

Each step returns `302`; the whole sequence needs only an API token.

1. `POST /investigations` with `is_isa_json_compliant: true`.
2. `POST /isa_studies` with the Study, the Source type and the Sample Collection type. The Sample Collection's input attribute needs a `linked_sample_type_id` that passes validation before `ISAStudy#save` overwrites it with the real Source type — validation runs before the link is assigned, so any existing Sample Type id serves as a placeholder.
3. `POST /isa_assays` with `assay_class_id` = the `STREAM` class to create the stream.
4. `POST /isa_assays` per assay, with `assay_stream_id`, `input_sample_type_id` (the Study's Sample Collection type) and the assay's own tagged Sample Type.
5. `POST /samples` as today.

The result exports: `ISAExporter::Exporter` returns an ISA-JSON document with the study, its assays, and `materials` containing `sources` and `samples`.

## What this costs metaseed

**Provisioning becomes dataset-shaped.** Sample Types are currently derived from the profile — one per sample-bearing entity, shared across every Assay that uses it. A compliant stream needs one Sample Type *per assay instance*, because each type links to the previous one in that assay's chain. Two assays of the same profile entity need two Sample Types with different links, which a profile-time projection cannot express.

**Profiles need ISA tags.** Every attribute of a compliant Sample Type carries an ISA tag, and the tag set is constrained per level. `FieldSpec` has no field for this today, so the profile cannot say which of its fields is the protocol, which is the data file, and which are characteristics.

**Ordering becomes significant.** `study.sample_types.first` and `.second` are load-bearing — Source and Sample Collection respectively. Nothing in the current model records that ordering.

## Upstream defects encountered

Reported separately; none has a workaround inside SEEK's settings.

| Defect | Effect |
| --- | --- |
| `POST /assays` silently discards `assay_stream_id` | `200 OK` for a structure that was not built |
| `/isa_assays` and `/isa_studies` have unreachable `format.json` branches | JSON callers get `422` or `500` regardless of body |
| Hash-shaped `sample_attributes` raise `TypeError` | `500` instead of a `4xx` |
| `isa_exporter.rb:42` interpolates bare `investigation` instead of `@investigation` | the "studies should be ISA-JSON compliant" error raises `NameError`, masking the real cause |
| `ISAStudy` validates the input attribute's link before `save` assigns it | a placeholder `linked_sample_type_id` is required to create a Study |
| `SamplesController#authorize_sample_type` redirects a JSON request it refuses to `/` | `302` with an empty body instead of a `403`; see below |

### Authorization that lags behind a write

SEEK answers `can_view?` from its authorization lookup table whenever the table holds a row for the record, and computes the answer only when it holds none. Background workers maintain the table (`AuthLookupUpdateJob`, queue `authlookup`) after each write. A record the sync has just created can therefore be refused for a short time:

- A Sample into a new Sample Type: `authorize_sample_type` finds the type not viewable and redirects to `/` (observed 2026-12-12 on SEEK 1.18.3, one sample in about 230).
- A Sample linking a Sample created moments before: `validate_added_linked_sample_permissions` refuses it with `422` "includes a new private sample".

Nothing is created in either case: the first is a before-filter, the second a validation. The client treats every answer to a JSON:API request that is not a `2xx` as a refusal (`SeekApiError`), a redirect included, naming the status and the redirect's target. Before, the empty redirect was read as an empty document, and the sync reported only `'data'` (#645).

- A read of a record created moments before: SEEK answers `403` (observed 2026-12-13, `GET /sample_types/{id}` while importing a study just pushed).
- A delete of a record created moments before: SEEK's `destroy` checks `can_delete?` against the same table and answers `403` (observed 2026-12-29 in the v0.91.2 release, `DELETE /samples/2` about ten seconds after the push, #889).

Because nothing was created, a create refused in one of these two ways is sent again: up to four tries, with pauses of 2, 4 and 8 seconds, long enough for SEEK's job runner, which polls its queues every 5 seconds by default. Any other refusal fails at once, and a refusal that outlasts the tries is reported as above. A read SEEK forbids is tried again on the same schedule, since a read changes nothing; a record the user really cannot see therefore takes 14 seconds before its refusal is reported. A delete SEEK forbids is tried again on the same schedule, since a refused delete removes nothing; a record whose state forbids its deletion, such as a Study that still holds Assays, also answers `403` and is reported after the same 14 seconds. `packages/metaseed-seek/tests/test_seek/test_creates_wait_for_seek_authorization.py` covers these cases.

### A write SEEK completes after the client stopped waiting

A create can take SEEK longer than a read: on a freshly started SEEK 1.18.3 the first `POST /isa_assays` took 32.7 seconds on SEEK's side (its log: `duration=32674.46`), about ten times the later Assay creates, while the client waited 30 seconds for every request. The client gave up and the push reported a timeout for that record; SEEK created the Assay all the same, and no push result named it (#907). A write (`POST`, `PUT`, `PATCH`, `DELETE`) therefore waits `WRITE_TIMEOUT`, 120 seconds, or the client's own timeout where that is longer; a read waits the client's timeout, 30 seconds by default. A create or update SEEK still does not answer in time raises `SeekWriteUnanswered`, a `httpx.ReadTimeout` whose message says SEEK may have saved the record and whose note names the request, and the push adds that a second push finds it by its title and reuses it, as it reuses every record an earlier push created. It does not look the record up at once: in the observed case SEEK was still creating it when the client stopped waiting, so a lookup then would have found nothing. `packages/metaseed-seek/tests/test_seek/test_a_write_seek_does_not_answer.py` covers the client and the push report.

## Compliance is not sufficient for export

A compliant structure is what SEEK's *validation* requires. Its *exporter* requires more, and the difference only appears once the Study holds Samples.

`ISAExporter` walks a material chain: a Source sample, the Sample Collection sample produced from it, and the assay sample produced from that — each naming its predecessor in its input attribute. It also refuses a Sample with no protocol value:

```
Sample {2594: expsample} has no protocol
isa_exporter.rb:726  inputs.map  ->  undefined method `map' for nil
```

An Investigation with compliant Studies and **no** Samples exports cleanly, which is misleading: it is the empty case, not the working one.

Two consequences:

- Every Sample the sync creates records the Assay that produced it as its protocol. The Protocol attribute stays optional on the Sample Type, so a Sample created by other means is not refused.
- The material chain needs a profile with the levels to carry it. `seek-ready-template` 2.0 has a single Sample level, nested under Assay, so an assay sample has no predecessor to point at. **3.0** carries the chain: `Study -> Source -> Sample -> AssayMaterial`, each level naming its parent as its input. An `AssayMaterial` names the Assay that measured it by `reference`, because an Assay measures materials derived from many Samples and containment cannot express that.
- Each level's Sample Type is built from its *own* profile entity. Deriving all three from one entity makes every type demand the others' required attributes, and SEEK rejects each Sample for the fields belonging to a different level.

### The export needs Sample Types built from ISA Templates

Even with the chain complete, the export fails:

```
isa_exporter.rb:750   sample.sample_type.isa_template.level
                      undefined method `level' for nil
```

`process_sequence_output` reads each Sample Type's ISA Template to decide whether the material is a `data_file` or an `other_material`. A Sample Type built attribute-by-attribute — which is the only thing the API allows — has no template, so the export raises regardless of how correct the structure is.

Sample Types can be created from a template (`template_id` is permitted on `POST /sample_types`), but **Templates themselves cannot be created over the API**: `POST /templates` drops the nested attributes, and the ISA Template API is admin-UI-only. So the export path is gated on a template being installed by an administrator first, and on the profile's fields matching it.

This is the deepest of the upstream gates found, and unlike the others it has no workaround from the client side.

## Current status

The sync builds compliant, **exportable** content: Investigations carry `is_isa_json_compliant`, each Study owns a Source and a Sample Collection Sample Type, each Study gets one assay stream, every Assay hangs off it owning its own Sample Type chained to the Study's Sample Collection type, and Samples are created into their Assay's type. Sample Types are therefore created per dataset node rather than per profile entity; provisioning still builds its own for the FAIR-Data-Station file route, which matches samples by attribute PID. With the profile's ISA Templates installed (see below), `GET /investigations/{id}/export_isa` returns the pushed structure as ISA-JSON with its assays, sources and samples — `packages/metaseed-seek/tests/test_seek/test_live.py::test_a_pushed_dataset_is_exportable_as_isa_json` verifies exactly that against a live instance.

**The export request must be authenticated.** SEEK serves an unauthenticated `export_isa` the anonymous view: `200 OK`, but `ISAExporter` silently drops every assay stream whose samples the anonymous user cannot see, so a private or download-shared push exports with `assays: []` and no error. This masqueraded as an exporter defect for a while; the actual defect was `SeekClient._send` attaching the API token only on some code paths. The token now rides on every request the client sends.

Sample placement follows the material chain by depth (Source at 0, Sample Collection at 1, assay material at 2+), with two rules on top:

- A Sample **nested under an Assay** goes in that Assay's own Sample Type, linked to it — the shape profiles without material levels (e.g. `isa` 1.0) use, and the one SEEK itself models. A declared assay reference still wins over tree position.
- A Sample whose chain **never reaches an Assay link** is created in its Study-owned type but reported in `SyncResult.unlinked`: SEEK derives a Sample's Study and Investigation from its Assay association only, so nothing walking the ISA tree from the Investigation reaches such a record and a re-import drops it.

Two SEEK behaviours the sync works around, verified live:

- List routes can serve a **stale read** right after a create (authorization tables are maintained by background jobs): the just-created Sample Types of a new Study can be momentarily absent from `GET /studies/{id}/sample_types`. The type lookups retry briefly until the expected titles appear.
- Deleting a Study does **not** delete its Sample Types — they stay behind as orphans. `SyncResult.sample_types` records the created ones so a caller cleaning up after itself (the live tests do) can remove them.

Creating a Study needs a placeholder `linked_sample_type_id` (see the `ISAStudy` defect above). The sync creates one Sample Type per project named `<profile> ISA placeholder`, reused by title; it is an artifact of that defect, not part of the ISA structure.

### Every record needs a title

SEEK names an Investigation, Study, Assay and Sample by its title, and a re-push finds what an earlier push created by that title. The sync therefore titles each record from the dataset's own values: a Sample from its Sample Type's title attribute, and every record from the field its profile marks `is_label`, else the one marked `is_identifier`; an entity marking neither is read by `title`, `name`, `identifier` and `unique_id`. Before anything is sent, the sync checks every such record; if one has no title, the push stops, sends nothing, and reports each untitled record with the fields it would be titled by. There is no placeholder title: the tree's `New Study` label was once sent instead, and every untitled dataset then landed on the same SEEK Study. The FAIR Data Station export titles its instances by the same rule, falling back to the record's identity.

## Two ways a profile can describe the chain

The material chain SEEK exports — source → sample → assay material → assay data file — can be written in a profile in two shapes, and the sync treats them as one model.

**By nesting, untagged** (`seek-ready-template` 3.0 and 4.0): `Source` contains `Sample` contains `AssayMaterial`, an assay material names its Assay by a declared reference, and no field carries an ISA tag. The sync then synthesizes the structural columns every level needs (`Title`, `Input`, `Protocol`), adds a `Description` for an entity with a `description` field, tags the rest by level, derives the level from nesting depth, and looks the ISA Template up under a name it derives itself (`<profile> study source`, `<profile> study sample`, `<profile> assay - data file`) — the name the *Download ISA Templates* file uses. A core field (`identifier`, `unique_id`, `name`, `title`, `description`) is posted as the Sample's `Title` or `Description`, so it is not a column of its own: every column the sync posts a value under exists, and no required column waits for a value that went to `Title`. The columns once kept the core fields as well: a required `name` (PRIDE) or `title` (ENA) column stayed empty, and SEEK refuses such a Sample (`/data/attributes/name: is required`). No shipped profile that the sync pushes has such a field in its chain; the downloaded ISA Templates of PRIDE and ENA and a profile of one's own with one did (#686).

**By tags, against installed templates** (the CropXR profiles, and `seek-ready-template` 5.0, which names no template and so finds them under the derived names above): the entities sit as siblings — sources and samples under the Study, materials and data files under the Assay — and each names its predecessor through an `Input` field rather than by nesting. Such an entity is *template-bound*:

- `seek.template` names the ISA Template installed on the target instance (`CropXR source`, `CropXR phenotyping observation unit`, …). The sync attaches that template by title; the profile carries what the JSON:API does not expose about it.
- Its fields carry `isa_tag`s. The entity's **own fields are the columns** — nothing is synthesized. The field tagged with a level's title tag is the Sample Type's title attribute, the field tagged `input` is its input, and the field tagged `protocol` its protocol. Tags default by level (title tag on the label field, characteristic/comment tag on the rest), so only the columns that deviate declare one — `parameter_value`, `protocol` on a method column, `other_material` on an experiment id.
- Its **ISA level follows from its title tag**: `source` → `study source`, `sample` → `study sample`, `other_material` → `assay - material`, `data_file` → `assay - data file`. There is no separate level setting to keep in step with the tags.
- *Download ISA Templates* renders such an entity from the same plan, so the file reproduces the installed template and can provision a fresh instance with it.

ISA tags are SEEK's closed list of eleven column roles, not ontology terms; a field's `ontology_term` says what a column means, its `isa_tag` what structural role it plays in the ISA graph, and the two are independent.

### Placement follows the level, not the tree

Within a Study the sync places nodes in level order regardless of where they sit in the tree: the SEEK Assays first (a material needs the Assay that measured it), then sources, then samples, then assay materials, then assay data files. Both shapes satisfy every dependency under that order — a nested profile's materials find their Assay by reference, a tagged profile's materials find the observation unit their `Input` names.

Each Study owns its Source and Sample Collection types, built from the source-level and sample-level entities under it. Each **assay-level entity that has nodes under an Assay becomes its own SEEK Assay** in a stream (the first chain of a Study in the Study's stream, every other one in a stream of its own; see the SEEK-ready profiles guide), owning one Sample Type built from that entity — SEEK gives an Assay exactly one Sample Type, so a profile Assay with both a material and a data-file entity becomes two chained SEEK Assays (material → data file), which is how the CropXR instance models a stream. A profile whose Assay carries a single assay-level entity, or none at all, still yields one SEEK Assay as before.

An `Input` field may declare the entity it references (`reference: ObservationUnit`); the Sample Type built for that entity then links to the referenced entity's type rather than to the level before it. Assay-level entities under one profile Assay are grouped into the linear chains SEEK can hold — an entity referencing a study-level entity starts a chain, one referencing an assay-level entity continues it — and every chain beyond the first in a Study — a second chain under the same profile Assay, or another profile Assay of that Study (LC-MS and NMR of the same samples, say) — becomes its own assay stream: SEEK's `fix_assay_linkage_for_new_assays` splices an assay whose input type another assay in the stream already takes *in front of* that assay, so a stream is a line and never a branch. This is how a combined "assay with data file" (input: the study sample) coexists with a material → data file chain.

A sample's predecessor is the node it nests under, or — when the profile references instead — the sample the `Input` field names, resolved among the samples already placed in the predecessor type by title. The link is written under the key SEEK itself uses, `Input (<predecessor type's title attribute>)`: `Input (Title)` for a synthesized type, `Input (Source Name)` or `Input (subject_id)` for the CropXR ones. An `Input` that names no placed sample is reported, not written.

### Column for column: deriving the entity from the template file

The JSON:API never exposes an installed template's attributes, so a profile that must match the installed templates exactly is derived from the **template files** that configured the instance (the same format *Download ISA Templates* writes). `metaseed seek import-templates profile.yaml templates/*.json --write` re-derives every entity whose `seek.template` names one of the files: each attribute becomes a field with the template's `required`, `description`, `isaTag` and title flag; a SEEK type the field type cannot name (`ENA custom date`, `Text`, `Registered Data file`, `Registered Sample List`) is kept in `seek_attribute_type`; a `Controlled Vocabulary` attribute keeps its `CVList` as the field's `enum` *and* binds, through `seek_controlled_vocab`, the vocabulary SEEK created when the template was populated (named after the attribute), with `seek_cv_free_text` for `allowCVFreeText`. What only the profile knows — an `Input` field's `reference`, ontology terms, identity markers — is carried over; a field the template lacks is dropped, because the column does not exist in SEEK.

The sync then creates the Sample Type with exactly those columns: the recorded attribute type, the instance vocabulary resolved by title (an absent one is an error naming the column, and provisioning makes no copy of it), and each attribute's `template_attribute_id` read from `POST /templates/{id}/template_attributes` — the way SEEK's own from-template form records it. A `Registered Data file` column holds a reference to a SEEK DataFile record, so the sync registers the field's URL as a remote data file (SEEK fetches the URL's headers when registering, so it must be reachable from the instance) and stores the record's id; the same applies to such an attribute in Extended Metadata. Other record references (`Registered Sample`, `Registered Strain`) are reported and left empty.

The gate is the round trip: the derived entity rendered back through `to_isa_template_json` reproduces the template's attributes (`packages/metaseed-seek/tests/test_seek/test_definitions.py`).

### Extended Metadata travels with the Study and Assay

The flat fields of a Study or Assay entity are not Sample Type columns; SEEK holds them as **Extended Metadata**, in a type an administrator installs. An entity names its installed type by title (`seek.extended_metadata: "CropXR phenotyping study"`), and the sync resolves that to the instance's id when it runs and sends the values with the record on the same `/isa_studies` or `/isa_assays` request, under the keys SEEK's `determine_extended_metadata_keys` permits (`extended_metadata_attributes[extended_metadata_type_id]` and `[data][<attribute>]`).

A nested type — `CropXR phenotyping study` links `location`, `experimental_design` and `growth_facility` — is filled from the prefixed fields a profile flattens such a fragment into: `seek.extended_metadata_groups: {site: location, design: experimental_design, facility: growth_facility}` sends `site_latitude` as `location.latitude`. The nested type's attributes are read from the instance too, so a prefixed field the nested type lacks is reported like any other unknown field, and a type the instance does not have is an error rather than a silent drop. A record that is *reused* from a previous push keeps the metadata it has; the sync does not update it.

Investigation-level Extended Metadata is not sent yet: none of the profiles carries any, and the JSON:API route the Investigation is created over encodes it differently from the ISA forms.

## Reading the structure back

`import_from_seek` understands what the sync writes: assay streams are skipped (they are plumbing, not Assays — reading them back doubled the assay count on every round trip), and an assay sample that names an input is recognised as an assay material. Its input links are followed back to the collection Sample and the Source — which live in Study-owned Sample Types no JSON:API relationship walk reaches — and the chain comes back nested `Source -> Sample -> AssayMaterial`, with the input attribute expressed as that nesting rather than kept as a field value.
