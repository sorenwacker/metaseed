# Specification Language

Metaseed uses a YAML-based specification language to define metadata schemas. Specifications describe entities (data structures), their fields, relationships, and validation rules.

## Overview

A specification (spec) defines a complete metadata standard. Metaseed includes built-in specs for MIAPPE, ISA, DiSSCo, Darwin Core, and others. You can create custom specs using the Spec Builder UI or by writing YAML directly.

```yaml
spec_version: "0.2"
name: my-profile
version: "1.0"
display_name: My Profile
description: Custom metadata schema for my project
root_entity: Project
ontology: myonto

ontologies:
  OBI:
    name: Ontology for Biomedical Investigations
    uri: http://purl.obolibrary.org/obo/obi.owl
    ols_id: obi

entities:
  Project:
    description: Top-level container
    fields:
      - name: identifier
        type: string
        required: true
      - name: title
        type: string
      - name: studies
        type: list
        items: Study

  Study:
    description: A research study
    fields:
      - name: identifier
        type: string
        required: true
      - name: project_id
        type: string
        reference: Project.identifier

validation_rules:
  - name: identifier_format
    applies_to: all
    field: identifier
    pattern: "^[A-Za-z0-9_-]+$"
```

## Profile Structure

| Field | Required | Description |
|-------|----------|-------------|
| `spec_version` | no | Specification format version (default: "0.1") |
| `name` | yes | Profile identifier (lowercase, hyphens) |
| `version` | yes | Profile version, `MAJOR.MINOR` or `MAJOR.MINOR.PATCH` (e.g., "1.0", "2.1", "1.2.1") — see [Profile Versioning](#profile-versioning) |
| `display_name` | no | Human-friendly name for UI |
| `description` | no | Profile description |
| `ontology` | no | Base ontology prefix (e.g., PPEO, OBI) |
| `ontologies` | no | Dictionary of ontology definitions (spec_version 0.2+) |
| `root_entity` | no | Primary entity type (default: "Investigation") |
| `entities` | yes | Dictionary of entity definitions |
| `validation_rules` | no | Cross-entity validation rules |

## Specification Format Versions

The `spec_version` field indicates which version of the specification language format is used. This is distinct from the profile's own `version` field.

| spec_version | Description |
|--------------|-------------|
| `0.1` | Initial format. Implicit default for existing specs. |
| `0.2` | Adds `ontologies` section for structured ontology definitions. |
| `0.3` | Adds explicit `type` and `message` fields to validation rules, plus `lat_field`, `lon_field`, `start_field`, `end_field` for explicit field configuration. |
| `0.4` | Adds `ontologies` field to FieldSpec for scoping `ontology_term` type fields to specific OLS ontologies. |
| `0.5` | Adds `dcat` field to FieldSpec for mapping a root entity's fields onto DCAT/DCAT-AP properties (see DCAT Mapping). |
| `0.6` | Adds relationship-role and metadata markers to FieldSpec: `owns` (owning-parent relationship), `is_identifier`/`is_label` (declared identity/label), and `example`, `options`, `unit`, `label`, `tier` (form/template metadata). See Field Markers. |
| `0.7` | Adds predicates to validation rules: `where` (the subset a `cardinality` rule counts or a `uniqueness` rule compares) and `when`/`require` (a requirement that depends on a value). See Rule Predicates. |
| `0.8` | Adds `reference_scope` to FieldSpec, declaring that a reference may resolve outside the dataset. See Entity References. |
| `0.9` | Adds a profile-level `seek` block with `template_group`, and `measurement_type` and `technology_type` to an entity's `seek` settings, for the metadata block of an exported SEEK ISA Template. See the [SEEK export guide](../guides/seek-export.md). |

Existing specs without `spec_version` are automatically treated as version `0.1`.

`SUPPORTED_SPEC_VERSION` (`metaseed.specs.versioning`) is the highest version this metaseed understands. A profile declaring a higher one still loads if it happens to use nothing new; if it uses a construct this version does not know, the load error names the mismatch rather than only the rejected key:

```
SpecLoadError: Invalid profile /path/to/profile.yaml: validation_rules.3.where:
Extra inputs are not permitted (the profile declares spec_version 0.7; this
metaseed supports up to 0.6)
```

Nothing branches on `spec_version` at runtime: it is declarative, so a 0.7 construct in a spec declaring 0.5 is read normally.

## Repeated keys

A mapping in a profile document may name each key once. YAML parsers commonly keep the last of two equal keys and drop the first without a message, so a hand edit that adds `isa_tag: input` below an existing `isa_tag: protocol` would otherwise load as `isa_tag: input`. Metaseed refuses such a document instead, with an error that names the key and the lines of both occurrences:

```
SpecLoadError: Failed to parse profile /path/to/profile.yaml: while constructing a mapping
  in "<unicode string>", line 12, column 9
found repeated key 'isa_tag' (first on line 14)
  in "<unicode string>", line 15, column 9
```

The rule applies to every profile or specification document metaseed reads, through one parser, `load_spec_yaml` in `metaseed.specs.spec_yaml`: a `profile.yaml` or `profile.linkml.yaml` in a specs directory, the spec builder's **Import YAML** and its YAML editor, `metaseed spec import` and every `metaseed spec` command that opens a draft, the MCP tool `spec_import_yaml`, `EntityGraph.from_yaml`, `metaseed migrate-specs`, `metaseed seek import-templates`, and the local profiles `metaseed hub profiles` compares with the hub's. Each reports the error in its own way: the spec builder shows it, the command line prints it and exits with an input error (`metaseed migrate-specs` lists the file as unreadable), the MCP tool returns it as `{"error": ...}`, and a profile in a specs directory does not load, so every command or page that needs it shows the `SpecLoadError`. YAML merge keys (`<<: *anchor`) are not repeated keys; a key written next to a merge overrides the merged value as YAML defines. Dataset files are not read through this parser.

## Where a profile is found

`SpecLoader` looks for `<specs directory>/<profile>/<version>/` in the user's specs directory first, then in metaseed's built-in specs, then in each installed plugin's, and the first match wins. The profile name and the version are each one directory name. `../`, a path separator, or a symlink below a specs directory that leads out of it never reaches a file outside the specs directories; names and versions come from the MCP tools, the API and the command line. A loaded profile is cached by its file, modification time and size, so an edited file is read again. A cache hit checks only the profile and version directories for a symlink, and each specs directory is resolved once per process (`tests/test_specs/test_loader_stays_inside_the_specs_directories.py`).

## Profile Versioning

A spec carries two independent version fields. They are easy to confuse, so state which one is meant:

| Field | Versions | Changes when |
|-------|----------|--------------|
| `spec_version` | the **specification format** — the YAML vocabulary metaseed understands | metaseed adds a new construct to the format (table above) |
| `version` | the **profile** — one metadata standard, such as MIAPPE or Darwin Core | the profile author changes that standard's entities, fields, or constraints |

A profile at `version` `1.2` written in `spec_version` `0.6` is normal: the two numbers are unrelated.

### Version format

`version` is `MAJOR.MINOR` or `MAJOR.MINOR.PATCH`: two or three dot-separated runs of digits, matching `^\d+\.\d+(\.\d+)?$`. `"1.0"`, `"0.4"`, `"12.3"` and `"1.2.1"` are valid; `"1"`, `"1.2.3.4"`, `"1.1-dev"`, `"v1.1"` and `"latest"` are not. A non-conforming value is rejected when the spec is validated, in an error naming the offending value and the rule.

A missing PATCH is zero: `1.2` and `1.2.0` are the same version. They sort and compare equal, a lookup by either spelling finds the spec, and a profile cannot hold one spec under each spelling; saving the second is refused.

A spec file written before this rule existed is listed but cannot be loaded. [`metaseed migrate-specs`](cli.md#migrate-specs) finds those files and normalizes the value.

| Component | Meaning |
|-----------|---------|
| MAJOR | **Breaking.** A dataset that validated under the previous version may fail under this one. |
| MINOR | **Compatible.** Every dataset valid under the previous version is still valid, and the profile accepts, describes or exports something it did not before. |
| PATCH | **Editorial.** Only text a reader sees changed: a `description`, `display_name`, `label` or `example`. Validation, exports and identifiers behave exactly as under the previous version. |

The bump is a claim about datasets, not about effort. Narrowing `Credit.role` to an enum is a one-line edit and a MAJOR change; correcting a typo in its description is a PATCH. The [comparator](#comparing-versions) states which of the three a pair of specs needs.

A profile that tracks the version of an external model can carry that model's three-part number, for example `1.2.1` for release 1.2.1 of the model, provided the change between the two releases is of the kind the number claims.

### Content hash

A version number says how a spec relates to its predecessor; it does not identify a spec. Two files can both declare `cinema` `1.1` and hold different content — a local draft and a published release, for instance. `ProfileSpec` therefore exposes a content hash:

```python
from metaseed.specs import SpecLoader

spec = SpecLoader(profile="miappe").load_profile(version="1.2", profile="miappe")
spec.content_hash  # 'sha256:<64 hex characters>'
spec.short_hash    # 'sha256:<first 12 hex characters>' — for display
```

Equal hashes mean identical content; different hashes mean the specs differ somewhere. The short form is for logs and UI labels only; compare on `content_hash`.

#### Canonicalization rule

The hash is `sha256` over the spec serialized as JSON with:

- `mode="json"` — enums and other rich types become their JSON scalars, so a spec built in memory hashes the same as the same spec loaded from YAML.
- `exclude_none=True` — an omitted optional key and an explicit `null` are the same statement in a profile YAML, so they must not hash differently. This matches what `SpecBuilder.to_yaml()` writes, which is what makes the round-trip stable.
- Defaults kept (`exclude_defaults=False`) — a field written as `required: false` and one omitting `required` both load as `False` and hash alike, and the hash does not silently shift when a value happens to equal a default.
- `sort_keys=True`, compact separators — mapping key order in the source YAML is not content. Reordering `entities`, or the keys within a field, does not change the hash.

Two consequences follow from the rule:

- **Lists are ordered content.** `fields` is a YAML sequence, so reordering fields *does* change the content hash. That is intentional: field order drives form and template layout. The [comparator](#comparing-versions) still classifies a pure reorder as compatible, so a reorder changes the hash without requiring a version bump.
- **The hash covers the whole document**, including `name`, `version` and `spec_version`. It answers "is this the same spec?", not "is this the same schema?".

### Comparing versions

`metaseed.specs.compare` decides what a bump has to be, rather than trusting the author's claim:

```python
from metaseed.specs.compare import compare_specs, required_bump

comparison = compare_specs(old_spec, new_spec)
for change in comparison.breaking:
    print(change)          # e.g. "Credit.person became required"
comparison.required_bump   # 'major'
required_bump(old_spec, new_spec)  # same value, without the change list
```

`compare_specs` returns a `SpecComparison`: `changes` (all of them, in a stable order), `breaking` and `compatible` (the two partitions), and `required_bump`. Each `SpecChange` carries `kind`, `compatibility`, `target` (`Entity` or `Entity.field`), a human-readable `message`, and the `old` / `new` values behind it.

`required_bump` is `"major"` if any change is breaking, `"minor"` if there are only compatible changes and at least one of them is not editorial, `"patch"` if every change is editorial (below), and `"none"` if the two specs have identical content.

A change is **editorial** when it is a `field_metadata_changed`, `entity_metadata_changed` or `profile_metadata_changed` change to `description`, `display_name`, `label` or `example` only. The other attributes in that row of the table (`ontology_term`, `codename`, `unit`, `tier`, `dcat`, `is_label`) stay compatible but not editorial: they change what an export emits or how a record is labelled, so they need a MINOR bump.

#### Classification

| Change | Classification | Kind |
|--------|----------------|------|
| Root entity changed | breaking | `root_entity_changed` |
| Entity removed | breaking | `entity_removed` |
| Field removed | breaking | `field_removed` |
| Required field added | breaking | `required_field_added` |
| Optional field became required | breaking | `field_became_required` |
| Field type changed | breaking | `field_type_changed` |
| Nesting link (`items`) retargeted | breaking | `nesting_retargeted` |
| Nesting link (`items`) removed | breaking | `nesting_removed` |
| Enum introduced, or values removed from it | breaking | `enum_narrowed` |
| `ontologies` introduced on a field, or an ontology removed from it | breaking | `ontologies_narrowed` |
| `minimum` / `min_length` / `min_items` raised or introduced | breaking | `constraint_tightened` |
| `maximum` / `max_length` / `max_items` lowered or introduced | breaking | `constraint_tightened` |
| `pattern` added or changed | breaking | `pattern_tightened` |
| Validation rule added or changed | breaking | `validation_rule_added`, `validation_rule_changed` |
| The entity's effective identifier changed | breaking | `identifier_changed` |
| Any other semantic field attribute changed (`reference`, `unique_within`, `owns`) | breaking | `field_changed` |
| Entity added | compatible | `entity_added` |
| Optional field added | compatible | `optional_field_added` |
| Required field became optional | compatible | `field_became_optional` |
| Enum widened or dropped | compatible | `enum_widened` |
| `ontologies` widened or dropped | compatible | `ontologies_widened` |
| A bound loosened or dropped | compatible | `constraint_loosened` |
| `pattern` removed | compatible | `pattern_relaxed` |
| Fields reordered within an entity (also `identifier_changed` when it moves an undeclared identifier) | compatible | `fields_reordered` |
| `description`, `ontology_term`, `display_name`, `label`, `codename`, `example`, `options`, `unit`, `tier`, `dcat`, `is_label` changed; on an entity or the profile, any attribute without a row of its own (`ontology`, `ontologies`, `seek` today) | compatible | `field_metadata_changed`, `entity_metadata_changed`, `profile_metadata_changed` |
| `is_identifier` declared on the field inference already resolved to | compatible | `identifier_declared` |
| Validation rule removed | compatible | `validation_rule_removed` |

**`is_identifier` is compared per entity, not per field.** What a consumer can observe is the entity's *effective* identifier — the field marked `is_identifier`, or, absent a marker, the first non-reference field. Marking the field that inference already chose leaves that unchanged, so it is classified compatible: it records a decision the format was already making, and no dataset is keyed differently afterwards. Marking a different field, or removing a marker so inference lands elsewhere, changes index keys and node IDs and is breaking.

Three rules resolve the cases classification cannot decide by inspection, all erring toward breaking:

- **A changed `pattern` is breaking.** Whether one regex accepts a superset of another is not decidable here, so any change to a `pattern` that remains set counts as tightening. Only removing it is compatible.
- **An introduced bound or enum is breaking.** Going from unconstrained to constrained can only reject values that previously passed.
- **A field's `ontologies` is an allowed set, like an enum.** The term check accepts a value of an `ontology_term` field only from the ontologies the field names, so removing one rejects terms that were valid, and naming ontologies on a field that named none restricts a field that accepted any. Ontology ids are compared without regard to case, as the term check reads them (#778).
- **An unrecognized semantic attribute is breaking.** Field attributes are split into a cosmetic set (the last compatible row above) and everything else. A change to anything outside the cosmetic set is reported as `field_changed` and classified breaking, so a field attribute added to the format in a future `spec_version` is conservatively flagged until it is classified deliberately. An entity's and the profile's own attributes are read from their models the same way: every attribute without a dedicated rule (`fields`; `entities`, `validation_rules`, `root_entity`, `name`, `version`, `spec_version`) is compared as metadata, so one added to the format cannot change unseen. A hand-kept list once left out the profile's `seek` settings: a changed SEEK template group compared as identical, with bump `none` (#836).

`spec_version` and `version` differences are not themselves changes: the comparator describes the content, and the version is the claim being checked against it.

### Where the rules are enforced

| Point | Behavior |
|-------|----------|
| `ProfileSpec` validation | Rejects a `version` that is not `MAJOR.MINOR` or `MAJOR.MINOR.PATCH`. Applies on load, on `model_validate`, and on YAML import. |
| `SpecBuilder.validate()` | Reports a malformed `version` as an issue alongside structural issues, so an in-progress draft can be edited freely and checked before saving. |
| `save_spec()` | Refuses to write a spec whose `version` is malformed, since the resulting file could not be loaded back; a spec whose version another spec of the profile already holds under the other spelling (`1.2` beside `1.2.0`); and a breaking change to a version a saved dataset uses (below). |
| [`spec_compare`](spec-builder-mcp.md) MCP tool | Compares a draft against a released version and reports the required bump, before a save is attempted. |

Saving is gated on the comparator only where data depends on the version. `spec_save` is the only persistence path and is used repeatedly while editing, and a half-finished draft legitimately differs from what was saved before by removals it will re-add, so an edit to a version no saved dataset uses is written as it stands. Once a saved dataset names the profile and version, a breaking change would make that dataset stop matching the profile it names: a value under a removed or renamed field is then [outside the profile](client.md#fields-the-profile-does-not-define), and a newly required field fails. `save_spec()` therefore refuses a breaking change to a version that a saved dataset uses. The refusal names the breaking changes, the datasets, and the next MAJOR version to save the profile as instead; the spec builder, `metaseed spec save` and the `spec_save` tool report it as they report any other refused save. A compatible change is written in place, since every dataset valid before is still valid.

## Ontologies Section

The `ontologies` section (spec_version 0.2+) defines ontologies used in the profile. Each entry maps an ontology prefix to its definition.

```yaml
ontologies:
  OBI:
    name: Ontology for Biomedical Investigations
    uri: http://purl.obolibrary.org/obo/obi.owl
    ols_id: obi
  ENVO:
    name: Environment Ontology
    uri: http://purl.obolibrary.org/obo/envo.owl
    ols_id: envo
  PO:
    name: Plant Ontology
    uri: http://purl.obolibrary.org/obo/po.owl
    ols_id: po
```

| Field | Required | Description |
|-------|----------|-------------|
| `name` | yes | Human-readable ontology name |
| `uri` | no | Namespace URI for the ontology |
| `ols_id` | no | OLS4 identifier for lookups via the ontology tools |

The `ols_id` enables integration with the OLS4 ontology lookup tools. When defined, users can search for terms within specific ontologies referenced by the profile.

## Entities

Entities represent distinct data structures in your schema. Each entity has a name (PascalCase) and contains fields.

```yaml
entities:
  Sample:
    ontology_term: OBI:0000747
    description: A physical specimen collected for analysis
    fields:
      - name: identifier
        type: string
        required: true
      - name: organism
        type: string
      - name: collection_date
        type: date
    example:
      identifier: "SAMPLE001"
      organism: "Arabidopsis thaliana"
      collection_date: "2024-03-15"
```

| Field | Required | Description |
|-------|----------|-------------|
| `ontology_term` | no | Ontology reference for the entity |
| `description` | no | Human-readable description |
| `fields` | yes | List of field definitions |
| `example` | no | Example values (for documentation) |

## Fields

Fields define the data attributes within an entity.

### Label Convention

**By default the first field's value is used as the entity's display label, and
the first non-reference field as its identifier.** This applies to node labels in
graph visualization, tree view labels in the UI, and entity identification in
references. A field marked `is_label: true` / `is_identifier: true` overrides this
positional default (see Field Markers) — use the markers when the first field is a
parent reference or a nested model rather than a scalar identifier.

The identifier rule has one implementation, `metaseed.specs.schema.identifying_field`. Node keys, `profile info`, the MCP profile tools and dataset validation all read it, so a reference that names only an entity (`reference: Source`) resolves against the same field the dataset is keyed by. Validation once registered only a declared identifier, and `profile info` showed none for an entity whose identifier is inferred (#834).

Place the field that best identifies the entity first in the field list (or mark
it explicitly). This could be `name`, `identifier`, `alias`, `title`, or any other
field appropriate for the metadata model:

```yaml
# ENA uses 'alias' as the identifying field
fields:
  - name: alias         # First field → used as label
    type: string
    required: true
  - name: accession
    type: string

# MIAPPE uses 'name'
fields:
  - name: name          # First field → used as label
    type: string
    required: true
  - name: description
    type: string
```

This convention keeps specs aligned with the actual metadata standard while providing consistent UI behavior.

```yaml
fields:
  - name: latitude
    type: float
    required: true
    description: Geographic latitude in decimal degrees
    ontology_term: WGS84:lat
    constraints:
      minimum: -90.0
      maximum: 90.0
```

| Field | Required | Description |
|-------|----------|-------------|
| `name` | yes | Field identifier (snake_case) |
| `type` | yes | Data type (see Field Types) |
| `required` | no | Whether a **valid** entity must carry it (default: false). Reported by validation, not enforced when the entity is built — see [Required fields](#required-fields) |
| `description` | no | Human-readable description |
| `ontology_term` | no | Semantic ontology reference (e.g., `MIAPPE:DM-1`) |
| `ontologies` | no | List of OLS IDs to search for `ontology_term` type fields |
| `constraints` | no | Validation constraints |
| `items` | conditional | Element type for `list` or target for `entity` |
| `reference` | no | Entity reference in format "Entity.field" (see Relationships). A single-valued reference to the type the record is nested under is its parent link, which metaseed sets from the parent ([The field naming a record's parent](../specification/system-specification.md#the-field-naming-a-records-parent)). The former `parent_ref` is read as `reference` |
| `unique_within` | no | Uniqueness scope: "parent" or "global" |
| `dcat` | no | DCAT/DCAT-AP property this root-entity field maps to (see DCAT Mapping) |
| `owns` | no | On a relationship field, marks it the owning-parent/containment relationship (see Field Markers) |
| `is_identifier` | no | Marks this field as the entity's declared identifier (see Field Markers) |
| `reference_scope` | no | `dataset` (default) or `external` — whether a `reference` must resolve here (see Entity References) |
| `is_label` | no | Marks this field as the entity's declared display label (see Field Markers) |
| `example` | yes, on every value field | Illustrative value for templates, forms and the hub's field panel. Every field that holds a value carries one; `list` and `entity` fields whose `items` name another entity hold child records and carry none (see Field Markers) |
| `options` | no | Suggested values: forms, tables and the workbook offer them and accept any other value; nothing enforces them. To restrict a field to a list, use `constraints.enum` |
| `unit` | no | Expected unit, where the standard defines one |
| `label` | no | Human-readable field label distinct from the machine `name` |
| `tier` | no | Advisory completeness tier: `required`, `recommended`, or `optional` |

### Field Markers

*(spec_version 0.6+)*

**Why these exist.** Downstream consumers (form/template generators, completeness
indicators) need to know an entity's owning-parent relationship, its identifier
and label field, and per-field metadata such as allowed values and units. Before
these markers that knowledge was not in the spec, so consumers reverse-engineered
it with heuristics (scan for entity-typed fields, assume the first field is the
label) or hard-coded it per profile — both of which pick wrong cases and drift out
of date as the standard evolves. Putting the knowledge in the spec, once, keeps
every consumer correct and profile-agnostic. All markers default to absent, so
un-migrated specs are unaffected.

**`owns` — owning-parent relationship.** A relationship (`entity` or
`list`-of-entity) field can be genuine *containment* (the target belongs to this
entity) or a plain *lookup* (a reference to a shared entity, or an embedded
value-object such as an `OntologyAnnotation`). Both look identical in the spec,
so `owns: true` marks the containment ones.

Ownership is resolved at the **profile** level, not per entity. If a profile
declares any `owns` marker (`ProfileFacade.uses_ownership()` is true), containment
is treated as fully declared and honored strictly: each entity's tree children are
exactly its `owns: true` relationships (`EntityHelper.owned_child_fields`) —
including that an entity with *no* marked relationship has *no* children. This is
what lets a value-object-only entity (e.g. isa `Person`, whose only relationships
are `roles → OntologyAnnotation` and `comments → Comment`) keep those inline
instead of pulling them out as separate, unlinkable tree nodes. If a profile
declares no `owns` markers, every nested relationship is treated as a child
(backward compatible).

Consequence in the UI: loading an example materializes only owned children, so a
declared profile (isa) renders as one clean tree rather than a flat list of
orphaned annotations. Example: isa `Study.samples`/`assays`/… are `owns: true`
while `Study.characteristic_categories → OntologyAnnotation` is left unmarked.

Migration is complete-per-profile: mark **every** genuine containment field, since
under strict mode an unmarked relationship is treated as a lookup (not dropped
data — the value stays inline — but not shown as a child node).

**`is_identifier` / `is_label` — declared identity.** By default the identifier is
the first non-reference field and the label is the first field. These positional
rules mis-resolve entities whose first field is a nested model or a parent
reference (e.g. isa `Source` would label by its parent `study_id`). Marking one
field `is_identifier: true` and/or one field `is_label: true` overrides the
convention. At most one field per entity may set each marker (enforced at load).

The label is the text of the label field's value. Values that validation turns into typed objects — `uri`, `date` and `datetime` fields — are converted to text, so an entity labels the same before and after it is validated. A field declared `is_label` whose type is `list` contributes its first entry, which lets an entity with repeatable names (one per language) label by name. When the declared field is empty the label is `New <Entity>`; when its value is a nested entity the label comes from the first non-reference field holding a single value.

Both markers are set from the web field editor and from the MCP
[`spec_add_field` / `spec_update_field`](spec-builder-mcp.md#fields) tools, and are
read whatever the spec's `spec_version` says. When an entity declares no
`is_identifier` and the positional fallback lands on an optional free-text field,
`spec_validate` reports it as a warning rather than leaving the spec silently
valid — see [Issues versus warnings](spec-builder-mcp.md#issues-versus-warnings).

**`example` is required on every value field.** A field without an example tells a reader nothing about what to enter, and the hub's field panel and the generated templates show nothing for it. The rule covers every field except a `list` or `entity` field whose `items` name another entity: that field holds child records, which the profile's example dataset illustrates. The example must satisfy the field's own `type`, `constraints` and `options`. Two gates hold the rule: `tests/test_specs/test_every_field_has_an_example.py` fails the suite for any shipped profile that breaks it, and `spec_validate` reports a draft's fields without an example as warnings (see [Issues versus warnings](spec-builder-mcp.md#issues-versus-warnings)). A profile's example dataset is required separately (`test_every_shipped_profile_version_has_an_example`).

**`example` / `options` / `unit` / `label` / `tier` — field metadata.** Surfaced
through `get_field_data()`, the client's `FieldInfo`, and the MCP field tools so
consumers can generate forms, spreadsheet templates, dropdowns and completeness
indicators from the spec. `options` are suggestions and are never enforced; a field's allowed values are its `constraints.enum`, which `FieldSpec.allowed_values()` returns. Before #776, `options` stood for the allowed values wherever `constraints.enum` was unset, yet validation never checked them;
`tier` is advisory only — `required` remains the validation source of truth. The
facade's `fields_by_tier` (`m.Investigation.fields_by_tier`) groups an entity's fields into
required/recommended/optional.

## Field Types

| Type | Description | Python Type | Example |
|------|-------------|-------------|---------|
| `string` | Text value | `str` | `"hello"` |
| `integer` | Whole number | `int` | `42` |
| `float` | Decimal number | `float` | `3.14` |
| `boolean` | True/false | `bool` | `true` |
| `date` | ISO 8601 date | `datetime.date` | `"2024-03-15"` |
| `datetime` | ISO 8601 datetime | `datetime.datetime` | `"2024-03-15T14:30:00"` |
| `uri` | Valid URI/URL | `pydantic.AnyUrl` | `"https://example.org"` |
| `ontology_term` | Ontology reference | `str` | `"GO:0008150"` |
| `list` | Collection | `list[Any]` | See below |
| `entity` | Single nested object | `Any` | See below |

`uri` maps to `AnyUrl` (not `HttpUrl`), so `ftp://` and `mailto:` are accepted.
`list` is `list[Any]` — the `items` type does not enter the annotation; `entity`
maps to `Any`, not a generated nested model.

In the web form, a `list` whose `items` is a value type — any type in the table above except `list` and `entity` — is edited as a text box holding one value per line, and each line is submitted as one item. A `list` or `entity` whose `items` names an entity is edited through that entity's child table.

### Ontology Term Fields

Fields with `type: ontology_term` enable OLS4 (Ontology Lookup Service) integration in the UI. Use the optional `ontologies` field to scope lookups to specific ontologies:

```yaml
# Search only Plant Ontology
- name: tissue
  type: ontology_term
  ontologies: ["po"]
  description: Plant tissue type

# Search multiple ontologies
- name: trait
  type: ontology_term
  ontologies: ["pato", "to"]
  description: Trait from PATO or Trait Ontology

# Search all ontologies (default when ontologies not specified)
- name: any_term
  type: ontology_term
  description: Any ontology term
```

The `ontologies` field accepts a list of OLS IDs (e.g., `po`, `pato`, `ncbitaxon`). When omitted, searches across all available ontologies.

`within` narrows further, to one branch of an ontology rather than the whole of it:

```yaml
- name: event_accession_number
  type: ontology_term
  ontologies: ["co_715"]
  within: CO_715:0000006     # only terms beneath this one
  ontology_term: MIAPPE:DM-70 # unchanged: what the column *means*
```

The two annotation keys answer different questions: `ontology_term` says what the column means, `within` says what may go in it. Scoping by whole ontology cannot tell a technology type from a file format when both come from the same ontology, and a profile built from a single domain ontology cannot distinguish its columns at all (#229).

`within` constrains the picker *and* validation — a rule enforced only where values are offered is one that typing or importing walks straight around. A value beneath the branch passes; one demonstrably outside it is reported; and where nobody can place it — a flat local vocabulary has no hierarchy, a service may not answer, and OLS carries no CO_715 at all — the result is *not checked*, never invalid. See [Term sources](../architecture/term-sources.md#scoping-to-a-branch).

See [Ontology Lookup Guide](../guides/ontology-lookup.md) for details on autocomplete, modal search, and configuration.

#### Taxon fields

A field of type `ontology_term` whose `ontologies` is exactly `[ncbitaxon]` is a *taxon field*. It stores the NCBI Taxonomy term the lookup returns, for example `NCBITaxon:3702`.

```yaml
- name: taxon_id
  type: ontology_term
  ontologies: [ncbitaxon]
  example: NCBITaxon:3702
```

Why: a taxon typed as an `integer` gets a number box, so a person has to know the NCBI number of their organism, and nothing checks that `3702` names a taxon at all. As an ontology term it is chosen by name from NCBI Taxonomy and validated against it. The repositories that receive the value expect the bare number instead: ENA's `TAXON_ID` is an integer, and a SEEK sample attribute provisioned for a taxon holds an integer. So every export writes a taxon field as the NCBI number (`3702`), and a SEEK attribute for it is provisioned as `Integer`. A value already written as a number, an `NCBITaxon_3702` identifier or the term's OBO IRI exports the same way; a value that names no NCBI taxon is left out of the export rather than sent as text a repository would refuse.

A taxon field reads any of those spellings as the term: `3702`, `"3702"`, `NCBITaxon_3702` and the OBO IRI are stored as `NCBITaxon:3702`, so a dataset written while the field was an integer or a plain string stays valid. A value that names no NCBI taxon, such as `Arabidopsis thaliana`, is refused with a message naming the expected form.

Every shipped field that holds an NCBI Taxonomy identifier is a taxon field: ENA `Sample.taxon_id`, PRIDE `Sample.ncbi_taxonomy_id` and `Species.ncbi_taxonomy_id`, REMBI `Biosample.ncbi_taxon`, SEEK `Organism.ncbi_id` and MetaboLights `Sample.organism_term`. `tests/test_specs/test_taxon_fields.py` fails when a shipped field described as an NCBI Taxonomy identifier is not one.

### DCAT Mapping

*(spec_version 0.5+)*

The optional `dcat` annotation declares which [DCAT](https://www.w3.org/TR/vocab-dcat-3/) / DCAT-AP property a field provides when a dataset is described as a catalog "card" for discovery (e.g. for a data portal or a FAIR-assessment tool). It is the discovery-layer analogue of `ontology_term`: where `ontology_term` says what a field *means* semantically, `dcat` says what catalog property it *fills*.

The annotation is only read on the **profile's root entity** (the dataset-level container, e.g. `Investigation` for MIAPPE/ISA, `Study` for ENA). Annotations on non-root entities are ignored.

Supported terms and the DCAT Dataset property each fills:

| `dcat` value | Fills | Expected field shape |
|--------------|-------|----------------------|
| `dct:identifier` | dataset identifier | scalar |
| `dct:title` | title | scalar |
| `dct:description` | description | scalar |
| `dct:issued` | issued date | scalar (date) |
| `dct:license` | license | scalar (URI or string) |
| `dct:accessRights` | access rights | scalar |
| `dct:publisher` | publisher name | scalar |
| `dct:relation` | related resources (e.g. publications) | scalar or list |
| `dcat:contactPoint` | contact point | a list of contact objects (`name`/`email`) |
| `dcat:keyword` | keywords | scalar or list |
| `dcat:theme` | themes | scalar or list |
| `dcat:landingPage` | landing page | scalar (URI) |

Example — a MIAPPE `Investigation` root entity:

```yaml
- name: title
  type: string
  dcat: dct:title
- name: submission_date
  type: date
  dcat: dct:issued
- name: license
  type: uri
  dcat: dct:license
- name: contacts
  type: list
  items: Person
  dcat: dcat:contactPoint
```

Profiles whose root entity is a single record rather than a dataset container (e.g. Darwin Core `Occurrence`) have no dataset-level fields to annotate; their card metadata comes instead from an explicit, dataset-level catalog-metadata block. Explicit catalog metadata also overrides any value derived from an annotation.

See [DCAT Export](../architecture/dcat.md) for the full mapping, serialization (JSON-LD / Turtle), and the in-app viewer.

### List Fields

Lists contain multiple items. Use `items` to specify the element type:

```yaml
# List of strings
- name: keywords
  type: list
  items: string

# List of nested entities
- name: samples
  type: list
  items: Sample
```

`items` is required on `list` and `entity` fields. Omitting it is not rejected at load time — the generated model is `list[Any]` or `Any` either way — but [`validate()`](../architecture/spec-builder.md#validation) reports it, because a container with no element type accepts anything and is never resolved as a nested entity.

### Entity Fields

Single nested object (one-to-one relationship):

```yaml
- name: location
  type: entity
  items: Location
```

## Constraints

Constraints define validation rules for individual fields. Different constraints apply to different field types.

### String Constraints

```yaml
- name: identifier
  type: string
  constraints:
    pattern: "^[A-Z]{2}[0-9]{4}$"  # Regex pattern
    min_length: 1                   # Minimum characters
    max_length: 100                 # Maximum characters
    enum: ["draft", "submitted"]    # Allowed values
```

| Constraint | Description |
|------------|-------------|
| `pattern` | Regular expression the value must match. A pattern that is exactly `None` is read as no pattern: the Spec Builder wrote that text into fields that had another constraint and no pattern (#541), and as a pattern it refused every value. The pattern is written in the syntax of the Rust `regex` engine that enforces it: no lookahead, lookbehind or backreferences. A spec holding a pattern that engine cannot compile is refused where the pattern is declared, on a field or on a validation rule, with the pattern and the engine's reason, so it never loads; before #713 it loaded and every validation of the entity failed. A pattern matches anywhere in the value unless it is anchored: `^` and `$` pin it to the start and the end, and `$` is the end of the value, not a line. Every pattern is read this way, on any field type, on the identifier and in a `pattern` rule; until #715 those three were matched from the start of the value only, so an unanchored pattern meant one thing on a `string` field and another on a `uri` field |
| `min_length` | Minimum character count |
| `max_length` | Maximum character count |
| `enum` | List of allowed values |

Common patterns:
- Email: `^[\w.-]+@[\w.-]+\.[a-z]{2,}$`
- URL: `^https?://.*`
- ORCID: `^\d{4}-\d{4}-\d{4}-\d{3}[0-9X]$`
- DOI: `^10\.\d{4,}/.*$`

### Numeric Constraints

```yaml
- name: temperature
  type: float
  constraints:
    minimum: -273.15  # Absolute zero
    maximum: 1000.0
```

| Constraint | Description |
|------------|-------------|
| `minimum` | Inclusive lower bound |
| `maximum` | Inclusive upper bound |

### List Constraints

```yaml
- name: keywords
  type: list
  items: string
  constraints:
    min_items: 1   # At least one keyword
    max_items: 10  # Maximum 10 keywords
```

| Constraint | Description |
|------------|-------------|
| `min_items` | Minimum number of items |
| `max_items` | Maximum number of items |

### Constraints by Field Type

| Field Type | Available Constraints |
|------------|----------------------|
| `string` | pattern, min_length, max_length, enum |
| `integer`, `float` | minimum, maximum |
| `list` | min_items, max_items; pattern on a list of `string` items |
| `uri`, `ontology_term` | pattern, min_length, max_length |
| `boolean`, `date`, `datetime`, `entity` | none (field-level) |

A `pattern` on a `uri` field, whether declared as a field constraint or as a [validation rule](#validation-rules), is matched against the value as written, for example `urn:uuid:69658110-5216-4e10-95c3-b1bdca2a1e52`. Pydantic cannot apply a regex to its parsed `AnyUrl` type, so the model factory leaves the pattern off the field and the validation engine checks it with a `PatternRule`. On `string` and `ontology_term` fields, which are strings in the model, the pattern is a Pydantic constraint; a rule `pattern` on such a field is merged onto the field. A `pattern` rule on a `date`/`datetime` field is not enforced (the field's own date parsing applies).

A `pattern` on a `list` field with `items: string` applies to each item, as for a list of ORCIDs or DOIs; an item that does not match is reported with its position, `agent_identifier.1`. On a list of any other item type a pattern is refused when the profile is read, naming the field, so `spec_validate` and `metaseed check` report it before a dataset is created. The model factory once passed the pattern to the list itself, and the first entity created against the profile failed with a TypeError (#337).

## Relationships

### Hierarchical (Parent-Child)

Use `list` type in the parent to embed children, and `reference` in the child to link back:

```yaml
entities:
  Investigation:
    fields:
      - name: identifier
        type: string
        required: true
      - name: studies
        type: list
        items: Study

  Study:
    fields:
      - name: identifier
        type: string
        required: true
      - name: investigation_id
        type: string
        required: true
        reference: Investigation.identifier
```

The `reference` field:
- Links child entities to their parent
- Auto-filled from parent context when editing nested data, and shown read-only in the parent's table under **Related Entities**
- Visible in flat exports (Excel, CSV)
- Used for MCP auto-detection of parent relationships

### Entity References

Use `reference` for any entity-to-entity link:

```yaml
- name: protocol_id
  type: string
  reference: Protocol.name
```

This validates that the referenced entity exists and enables auto-linking.

`Entity.field` names the field of the target that the value must match. A `reference` naming only the entity — `reference: Source` — means the target's identifier field, the one it marks `is_identifier`; a value must match that field of a record in the dataset. Template-bound profiles use this form for their `Input` lists, which name predecessor samples by title. Both forms are read the same way everywhere a reference is: checked by `metaseed check` and `validate()`, drawn by the dataset graph as a dashed edge per value, and offered by the editor's reference pickers as the target's identifier values.

#### References that resolve outside the dataset

By default a reference means *the target is a record in this dataset*, and a value with no match is reported as `Reference not found`. Many identifiers are not like that. Darwin Core's `acceptedNameUsageID` and `parentNameUsageID` name a taxon in GBIF's backbone or Catalogue of Life; `occurrenceID` can name a museum catalogue record; DiSSCo and ENA both carry accessions minted elsewhere. Declaring such a field with a plain `reference` would report correct data as broken, which is why those fields were left undeclared and unchecked instead.

`reference_scope` says which it is (spec_version 0.8):

```yaml
- name: acceptedNameUsageID
  type: string
  reference: Taxon.taxonID
  reference_scope: external
```

| Value | Meaning |
|---|---|
| `dataset` (default, and what an absent key means) | The target must be a record in this dataset. A value with no match is an error. |
| `external` | The target may live elsewhere. A value that *does* match a record here is still checked — an external identifier is not an excuse to stop looking — and one that does not is reported as **not checked**, never as broken. |

Three outcomes rather than two, for the same reason the [term check](../architecture/term-sources.md) has three: an identifier nobody can resolve from here is not thereby wrong, and calling it wrong fills a dataset with errors it cannot justify.

"Not checked" is reported once per field, with a count — one warning naming `Taxon.acceptedNameUsageID` and how many values went unresolved, not one per row. A dataset of 10,000 occurrences would otherwise report the same fact 10,000 times, and a surface that noisy is one nobody reads.

**Where this grows.** The next question an external reference raises is *outside where* — GBIF's backbone, ROR, ORCID, a particular museum. The `ontologies:` section is the precedent: external vocabularies declared once at profile level, with fields pointing at them by name. An identifier authority would take the same shape, adding a URI template and a pattern so an external identifier becomes checkable rather than merely unchecked. It is deliberately not built yet — no profile has asked for it, and building a resolution port before one has is designing against a guess. When it is, it arrives as a key beside `reference_scope`, and every spec written today keeps its meaning.

### One-to-One Embedding

Use `entity` type for single nested objects:

```yaml
- name: measurement_type
  type: entity
  items: OntologyAnnotation
```

## Validation: Field Constraints vs Rules

Metaseed provides two validation mechanisms. Choose based on your needs:

### Field Constraints (Pydantic Layer)

Use for **single-field** validation at **model creation time**:

- Pattern matching (regex)
- Numeric ranges (min/max)
- Enum/vocabulary restrictions
- String length limits
- List item counts

```yaml
fields:
  - name: latitude
    type: float
    constraints:
      minimum: -90
      maximum: 90

  - name: status
    type: string
    constraints:
      enum: ["draft", "submitted", "published"]

  - name: email
    type: string
    constraints:
      pattern: "^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$"
```

Field constraints are enforced by Pydantic when creating model instances. Invalid data raises a validation error immediately.

`required` is the exception: it is not enforced at creation. See below.

### Required fields

`required: true` says what a **valid** entity must carry. It does not stop an entity being created or saved without it — validation reports the gap instead.

```python
client.create_entity("Investigation", {"title": "Work in progress"})  # no unique_id: fine
client.validate()   # reports: unique_id — Field 'unique_id' is required
```

The reason is that metadata is gathered a piece at a time. Refusing the whole entity because one field is not known yet would throw away the fields that are known, which is the opposite of useful when an agent or a person is working through a source document.

What this does **not** relax:

- A **wrong** value is still refused at creation. `unique_id: "not a valid id!"` breaks the field's `pattern` and raises, exactly as before. Only absence is tolerated.
- The generated JSON Schema still lists the profile's required fields, so a consumer reading the schema can enforce whatever it likes.
- Any surface that saves an entity reports which required fields were missing when it saved.

A parent–child edge comes from the tree, so a child placed under its parent is linked whether or not it also carries a reference back. Marking that reference `required` is a profile decision, reported like any other required field.

### Validation Rules (Engine Layer)

Use for **cross-field** or **cross-entity** validation:

- Date range comparisons (start before end)
- Conditional requirements (A OR B)
- Coordinate pairs (lat/lon together)
- Uniqueness constraints
- Reference integrity

```yaml
validation_rules:
  - name: date_range
    type: date_range
    applies_to: [Study]
    start_field: start_date
    end_field: end_date
    message: "Study end date cannot be before start date"

  - name: coordinates_together
    type: coordinate_pair
    applies_to: [Location]
    lat_field: latitude
    lon_field: longitude

  - name: identifier_unique
    type: uniqueness
    applies_to: all
    field: identifier
    unique_within: parent
```

Validation rules run after model creation via the validation engine. They can check relationships between fields and entities.

`applies_to` names entities however they are spelled: case, underscores and hyphens are ignored, so `sample-type`, `sample_type` and `SampleType` name the same entity. A single name may be written without a list, `applies_to: Study`, and means the same as `applies_to: [Study]`. Every reader of an entity name compares it this way (`comparable_entity_name`), and every reader that asks which entities a rule covers asks `applies_to_entity`: the engine choosing which rules run, the loader copying a rule's `pattern`, `enum`, `minimum` or `maximum` onto its field, `ProfileSpec.get_entity`, the uniqueness check, the LinkML export writing a rule's presence logic onto each class it covers, the web interface's list of an entity's rules, and the merge view's rule edges. The LinkML export once read a single name letter by letter, and matched a list exactly, so `applies_to: Study` and `applies_to: [study]` wrote no class expression (#771). `MetaseedClient.from_yaml` reads its file as the loader does, in either format, with the same checks and the same copying. A profile passed in memory, to `MetaseedClient.from_spec` or `ProfileFacade(name, spec=...)`, gets the same copying, applied to a copy of the profile so the caller's object (a Spec Builder draft, say) does not gain constraints it does not declare. metaseed-hub builds every dataset on a stored profile this way, and such a rule was enforced nowhere there until #876. The engine leaves those four constraints to the field, so a loader that matched the name differently left such a rule unenforced everywhere.

### When to Use Which

| Scenario | Use |
|----------|-----|
| Email format | Field constraint (`pattern`) |
| Latitude range | Field constraint (`minimum`, `maximum`) |
| Status vocabulary | Field constraint (`enum`) |
| End date after start date | Validation rule (`date_range`) |
| Either DOI or PubMed ID required | Validation rule (`conditional`) |
| Lat/lon both present or both absent | Validation rule (`coordinate_pair`) |
| Unique identifier within parent | Validation rule (`uniqueness`) |
| Reference points to existing entity | Validation rule (`reference`) |

## Validation Rules

Validation rules define cross-field or cross-entity constraints.

```yaml
validation_rules:
  # Explicit type (recommended)
  - name: study_date_range
    type: date_range
    applies_to: [Study]
    start_field: start_date
    end_field: end_date
    message: "End date must be after start date"

  # Conditional requirement
  - name: publication_identifier
    type: conditional
    description: Must have doi, pubmed_id, or title
    applies_to: [Publication]
    condition: "doi OR pubmed_id OR title"

  # Coordinate pair
  - name: location_coordinates
    type: coordinate_pair
    applies_to: [Location]
    lat_field: latitude
    lon_field: longitude

  # Cardinality
  - name: at_least_one_sample
    type: cardinality
    applies_to: [Study]
    field: samples
    min_items: 1

  # Uniqueness
  - name: unique_sample_id
    type: uniqueness
    applies_to: [Sample]
    field: identifier
    unique_within: parent

  # Referential integrity
  - name: protocol_exists
    type: reference
    applies_to: [Process]
    field: executes_protocol
    reference: Protocol.name
```

### Rule Types

| Type | Description | Required Fields |
|------|-------------|-----------------|
| `conditional` | Boolean condition over which fields hold a value (A OR B, A AND B); a comparison (`end_date >= start_date`) is a range check, as it is without a type (#781) | `condition` |
| `date_range` | Date comparison | `start_field`, `end_field` (or `condition`) |
| `coordinate_pair` | Lat/lon pair validation | `lat_field`, `lon_field` (optional, defaults to latitude/longitude) |
| `cardinality` | List min/max items | `field`, `min_items` and/or `max_items` |
| `uniqueness` | Unique within scope | `field`, `unique_within` |
| `reference` | The field's value is the identifier of a record of the named entity, checked over the whole dataset as a field's own `reference` is; a missing record is reported under the rule's name, with its `message` when it has one | `field`, `reference` |

### Rule Fields

| Field | Required | Description |
|-------|----------|-------------|
| `name` | yes | Rule identifier |
| `type` | no | Explicit rule type (recommended). If omitted, inferred from other fields |
| `description` | no | What the rule checks |
| `message` | no | Custom error message. It replaces the generated one, except on a `cardinality` rule with `where`, where it comes first and the generated count and the counted items follow |
| `applies_to` | no | Entity names or `"all"` (default: `"all"`) |
| `field` | conditional | Target field for single-field rules |
| `condition` | conditional | Boolean condition expression |
| `reference` | conditional | Entity.field for integrity checks |
| `unique_within` | conditional | `"parent"` or `"global"` for uniqueness scope |
| `min_items` | no | Minimum list items (cardinality) |
| `max_items` | no | Maximum list items (cardinality) |
| `start_field` | conditional | Start field for date_range |
| `end_field` | conditional | End field for date_range |
| `lat_field` | no | Latitude field for coordinate_pair (default: `latitude`) |
| `lon_field` | no | Longitude field for coordinate_pair (default: `longitude`) |
| `where` | no | Predicate selecting which items a `cardinality` rule counts, or which records a `uniqueness` rule compares (spec_version 0.7) |
| `when` | no | Predicate deciding whether `require` applies to a record (spec_version 0.7) |
| `require` | no | Fields a record must carry when `when` holds (spec_version 0.7) |

### Rule Predicates

A `cardinality` rule counts the items of a list. `where` says *which* items to count, so a constraint about some of a collection can be written — "exactly one attribute is the display column", not "the attribute list has exactly one entry".

```yaml
- name: exactly_one_display_column
  type: cardinality
  applies_to: [SampleType]
  field: attributes
  where:
    field: is_display_column
    op: "=="
    value: true
  min_items: 1
  max_items: 1
```

**A predicate is a mapping, not an expression string.** Its leaf form is `{field, op, value}`; its composite forms are `{all: [...]}`, `{any: [...]}` and `{not: {...}}`. YAML types the literal for free (`value: true` is a boolean, `value: "true"` a string), a malformed predicate is rejected field by field at construction rather than at parse time, and — the deciding reason — a mapping is canonical under `canonical_json`, so reformatting cannot change the content hash or force a MAJOR bump. The one-line spelling survives as the *rendering*: `render_predicate()` produces `is_display_column == true`, which is what error messages, the rules list and `spec_validate` show.

| Operator | Holds when |
|---|---|
| `==`, `!=` | The value equals / differs from `value`. A type mismatch is simply false. |
| `in`, `not_in` | The value is / is not a member of the `value` list. |
| `>`, `>=`, `<`, `<=` | Both operands are numbers, or both are dates, and the comparison holds. Anything else is a validation error against that record, not a false — a mistyped comparison must not silently disable the constraint it was written for. |
| `is_set`, `is_not_set` | The field carries a value / does not. `value` is omitted. |

**An absent or null field makes every operator false except `is_not_set`.** So a predicate over an optional field selects only the records where it is set. The other reading is written explicitly:

```yaml
where:
  any:
    - field: name
      op: is_not_set
    - field: name
      op: "!="
      value: Input
```

**What a predicate can see is the item being counted, and nothing else.** In the example above `is_display_column` is read from each `SampleAttribute`, not from the `SampleType` the rule is declared on: the rule already reaches one level down through `field`, and the predicate adds no traversal of its own. Parent fields, other entity types, dotted paths and aggregate functions are deliberately absent; a wider scope can be added later without changing what an existing predicate means.

**Bounds, checked once at profile load rather than per value:** nesting depth at most 8, at most 64 nodes, and at most 256 entries in a literal list. A predicate naming a field the item entity does not declare is also rejected at load, so a rule cannot silently never fire. `spec_validate` reports the same problems while a draft is being edited.

#### `where` on a uniqueness rule

`uniqueness` compares a field's values across records. `where` says which records are compared at all, which is how an exemption is written:

```yaml
- name: singleton_isa_tags
  type: uniqueness
  applies_to: [SampleAttribute]
  field: isa_tag
  unique_within: parent
  where:
    all:
      - field: isa_tag
        op: in
        value: [source, protocol, sample, data_file, other_material]
      - field: name
        op: "!="
        value: Input
```

A record the predicate excludes is neither compared nor remembered — remembering it would let an exempt record collide with the next one that is not exempt. The predicate here reads the record whose value is being counted, not a parent.

Uniqueness is enforced by `DatasetValidator` over the whole tree rather than by an engine rule, because an engine sees one record and uniqueness is a question about the records around it.

#### `when` and `require`

The `condition` string tests whether fields are *present*; it never reads a value, so "required when another field holds a particular value" could not be written. `when` is a predicate over the record's own fields and `require` names what it demands:

```yaml
- name: cv_terms_required_for_controlled_vocabulary
  type: conditional
  applies_to: [SampleAttribute]
  when:
    field: data_type
    op: "=="
    value: Controlled Vocabulary
  require: [cv_terms]
```

They are an alternative to `condition`, not a layer over it: a rule setting both is rejected at load rather than resolved by a precedence nobody would remember. `when` without `require` (or the reverse) is rejected too — half of one construct reports nothing, or is a plain required field written in the wrong place. A missing field is reported as *incompleteness*, like any other required field, so it does not block saving work in progress.

**Comparator.** Adding a `where` where none existed narrows what the rule rejects, so it is `rule_predicate_added` and compatible — except on a rule with `min_items`, where narrowing the counted population can push a record below the bound; that is `rule_predicate_narrowed_count` and breaking. Editing or removing an existing predicate is breaking: deciding whether one predicate selects a superset of another is not decidable here, the same reason a changed `pattern` counts as tightened.

### Condition Syntax

Conditions use field names with boolean operators:

```
field_name                    # True if field has value
NOT field_name                # True if field is empty
field1 AND field2             # Both have values
field1 OR field2              # At least one has value
(a AND b) OR (NOT a AND NOT b)  # Complex logic
field1 >= field2              # Comparison (dates, numbers)
```

A field an entity does not define is always absent, so a presence condition naming one is decided before any record is seen: `(first_name AND last_name) OR name` on an entity without `name` always demands both names, and `(latitude AND longitude) OR (NOT latitude AND NOT longitude)` on an entity without either always passes. Every field a presence condition names must therefore be a field of each entity its `applies_to` lists. A profile with a rule that breaks this fails to load, with an error naming the rule, the entity and the field, as a predicate naming an undeclared field does; `SpecBuilder.validate()`, which the `spec_validate` tool and metaseed-hub's spec builder check run, reports the same problem while a draft is edited. A rule with `applies_to: all` is not checked, since it is written to apply to whichever entities carry its fields. Comparisons (`field1 >= field2`) are not covered by this check.

### Backward Compatibility

Rules without a `type` field continue to work. The engine infers the type from other fields:

- `condition` with `>=` or `<=` -> a range check: numeric when both fields are declared numbers, otherwise `date_range`. A `conditional` rule reads a comparison the same way (#781).
- `condition` with lat/lon fields -> `coordinate_pair`
- `condition` with AND/OR -> `conditional`
- `min_items`/`max_items` with `field` -> `cardinality`
- `unique_within` with `field` -> `uniqueness`
- `reference` with `field` -> `reference`

Using explicit `type` is recommended for clarity and to avoid ambiguity.

## Feedback comes from the spec

Everything a user or an agent is told about what is wrong or missing in a dataset is derived from the specification. Nothing re-implements those checks, and nothing should: a second source of truth would only let the two disagree.

`MetaseedClient.validate()` returns a `ValidationResult`; its fields are documented under [ValidationResult](client.md#validationresult).

The part that matters for a consumer is `ValidationIssue.rule`, which names *which spec rule* failed — a required field, a named entry in `validation_rules`, a constraint. That distinguishes "a required field is empty" from "a relationship needs at least one item", so a caller can group and act on issues rather than parsing prose. A host that reports only `valid: true/false` gives an agent nothing to do next, and an agent that believes it has finished stops, leaving a half-filled dataset.

The rule for anything consuming this: **pass the issues through; do not re-derive them.** A host that recomputes "which fields are required" from the spec has duplicated the rule engine and will drift from it.

`ValidationResult` is not a sequence — iterating it raises `TypeError`. Test it with `bool(result)` or read `.valid`, and read the issues from `.issues`.

The same applies to a profile's schema: `required`, `description`, and `ontology_term` on each `FieldSpec` are what let a caller fill a dataset correctly in the first place, so a schema surfaced without them forces the caller to guess.

## Design Patterns

### Field Ordering

Place the most identifying field first in each entity's field list. The first field's value is used as the display label throughout the UI:

```yaml
fields:
  - name: name            # First → display label
    type: string
    required: true
  - name: description
    type: string
  - name: other_fields
    type: string
```

Use whatever field name fits the metadata standard (`name`, `identifier`, `alias`, `title`, etc.).

### Ontology Linking

Link fields to ontology terms for semantic interoperability:

```yaml
- name: organism
  type: string
  ontology_term: NCBITAXON:organism
  description: Scientific name of the organism
```

### Common Field Patterns

```yaml
# Email with validation
- name: email
  type: string
  constraints:
    pattern: "^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$"

# ORCID identifier
- name: orcid
  type: string
  constraints:
    pattern: "^[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9X]$"

# DOI
- name: doi
  type: string
  constraints:
    pattern: "^10\\.[0-9]{4,}/.*$"

# Controlled vocabulary
- name: status
  type: string
  constraints:
    enum: ["draft", "submitted", "published", "archived"]

# Geographic coordinates
- name: latitude
  type: float
  constraints:
    minimum: -90.0
    maximum: 90.0

- name: longitude
  type: float
  constraints:
    minimum: -180.0
    maximum: 180.0
```

## Load-bearing behaviors and limitations

Behaviors that affect how specs are interpreted but are easy to miss:

- **`codename`** (on `FieldSpec`) — an alternative identifier used for import
  column matching (`extraction/mapping.py`), MCP field info, and ISA-Tab export. Its
  format varies by profile (camelCase in MIAPPE, CURIEs in DiSSCo, XML tags in
  ENA). Fields with no `codename` map source columns less well.
- **`seek`** (on `EntityDefSpec`, a `SeekEntityConfig`) — routing metadata for the
  SEEK exporter (e.g. an entity's JERM role). Absent from most profiles.
- **Identifier pattern** — a field named `unique_id` **or** `identifier` must
  match the pattern the profile declares for it (a `pattern` rule, or the
  field's own `constraints.pattern`); when neither is declared, the engine
  imposes `^[A-Za-z0-9_-]+$` (`UniqueIdPatternRule`), so a DOI- or URI-shaped
  identifier needs a declared pattern. A declared pattern is checked once: by
  the Pydantic model on a `string` field, by the engine on a `uri` or
  `ontology_term` field. Both used to check a `string` identifier, and one bad
  value was reported twice (#835).
- **Rule-level pattern merge** — a `pattern`/`enum`/`minimum`/`maximum` declared on
  a `validation_rule` is copied onto the matching field for Pydantic enforcement,
  whether the profile was loaded or passed in memory,
  **only when the field is `string`/`integer`/`float`**; on other field types the
  merge is skipped (uri/ontology_term patterns are enforced by the engine
  instead, dates by the field's own parsing).
- **Not yet implemented** — the field-level `unique_within` attribute is parsed but not enforced; use a rule-level `unique_within` for uniqueness. An unknown rule `type:` raises `ValueError` rather than being silently ignored.
- **Reference rules** — a `type: reference` rule is enforced by `DatasetValidator` with the field-level references; before 0.95.1 it was parsed and never run. A rule that names the same field and target as the field's own `reference` is checked once.
- **Defaults** — a profile's `entities` and an entity's `fields` are optional
  (default `{}` / `[]`); `enum` on a `list` field builds `list[Literal[...]]`; and
  every `required: true` field also gets an engine-level required-fields check on
  top of the Pydantic one.

## File Organization

Specs are stored as YAML files, `profile.yaml`, or as LinkML schemas, `profile.linkml.yaml` (one or the other per version directory; see [LinkML](../architecture/linkml.md#reading-a-linkml-profile)). The profiles metaseed ships are LinkML; a profile you create, and a plugin's, may be either. This page describes the model both formats hold, written in the YAML form:

```
packages/metaseed-profiles/src/metaseed_profiles/specs/
├── miappe/
│   └── 1.2/
│       └── profile.linkml.yaml
└── isa/
    └── 1.0/
        └── profile.linkml.yaml

~/.local/share/metaseed/specs/
└── custom/
    └── 1.0/
        └── profile.yaml
```

User-created specs are saved to:
- Linux/macOS: `~/.local/share/metaseed/specs/`
- Windows: `%LOCALAPPDATA%/metaseed/specs/`

A user spec takes precedence over a published spec with the same profile name and version. Published specs come from the installed distributions that declare a `metaseed.plugins` entry point: `metaseed` itself, `metaseed-profiles` and any other plugin.

### Loading and caching

`SpecLoader` parses a `profile.yaml` once per process. The parsed `ProfileSpec` is held in a cache shared by every `SpecLoader` instance and keyed by the file's path, modification time and size; editing or replacing the file invalidates its entry on the next load. Validation builds a loader for each nested entity it checks, so without the shared cache a dataset of N records re-parses the profile about N times, which for a large profile costs seconds per record (#311). Parsing uses libyaml's `CSafeLoader` when PyYAML was built with libyaml, and the pure-Python `SafeLoader` otherwise; both accept the same YAML.

The cached `ProfileSpec` is the same object for every caller. Code that edits a loaded spec must work on a copy (`copy.deepcopy`), as the spec builder does when it clones a profile.

## Best Practices

1. **Use descriptive names**: Field names should clearly indicate their purpose.

2. **Add descriptions**: Help users understand what each field expects.

3. **Link to ontologies**: Improve semantic interoperability.

4. **Start minimal**: Add only needed fields. Extend later as requirements emerge.

5. **Use validation rules**: Catch errors early with patterns and constraints.

6. **Follow naming conventions**:
   - Entities: PascalCase (`BiologicalMaterial`)
   - Fields: snake_case (`collection_date`)
   - Profile names: lowercase with hyphens (`my-profile`)

7. **Test with examples**: Include `example` values in entities to verify your schema works.

## See Also

- [Quick Start](../getting-started/quickstart.md) - Launch the web UI with `metaseed ui`
- [Spec Builder Tutorial](../guides/spec-builder.md) - Visual tool for creating specs
- [Model Factory](../architecture/model-factory.md) - How specs become Pydantic models
- [Profiles](../profiles/isa.md) - Available built-in profiles
