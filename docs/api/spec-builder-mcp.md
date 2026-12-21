# Spec Builder MCP Tools

MCP tools for authoring and editing profile specifications from an MCP client
(e.g. Claude Desktop). They expose the same operations as the web spec builder,
backed by the shared [Spec Builder Engine](../architecture/spec-builder.md).

## Drafts

The tools edit **drafts** kept in a store the host supplies ([ADR 011](../architecture/decisions/011-spec-tools-on-a-host-store.md)). metaseed's MCP server keeps them by name in the session, until the session ends or `spec_save` writes one to the user specs directory; metaseed-hub keeps them in the caller's account. Every tool that reads or edits a draft takes `draft`, the draft's address: its specification's name, or `name@version` where a store holds two versions of one name. A typical flow:

1. `spec_create` or `spec_clone` or `spec_import_yaml` — start a draft; the reply's `draft` is its address.
2. `spec_add_entity`, `spec_add_field`, `spec_add_rule`, … — edit it.
3. `spec_validate` — confirm it builds.
4. `spec_compare` — when the draft revises an existing profile, see whether the
   edits are breaking and which version bump they require.
5. `spec_save` — persist it (metaseed's own server only).

A draft's name is its specification's name. Starting a draft under a name the store already holds is refused, and so is renaming one onto it. `spec_set_metadata` with a new `name` moves the draft to that address, and the reply carries it. `list_spec_drafts` lists the drafts, and `spec_delete_draft` removes one.

Every edit applies to a copy of the draft and is stored only when it succeeds, so a refused edit leaves the draft as it was.

## Linking entities

A profile is a tree, not a set: every entity except the root must be nested under a parent, or datasets built from the profile can never reach it. The link is a field on the parent whose `type` is `list` (many children) or `entity` (exactly one child) and whose `items` names the child entity — adding it auto-creates the parent `identifier` field and the child's back-reference. `spec_set_root_entity` marks the top of the tree. An entity that is not the root and is not named in any other entity's `items` is orphaned; `spec_validate` does not currently flag orphans, so the linking step cannot be skipped and left for validation to catch. The server's MCP instructions state this workflow, so connected agents link entities as they build.

## Addressing

Entities, fields, and rules are addressed **by name**, not list index. Field
names are unique within an entity and rule names are unique within a spec, so an
agent can edit without tracking positions. The single exception is
`spec_move_field`, which reorders by direction (`up` / `down`).

## Tools

### Draft lifecycle

| Tool | Arguments | Description |
|------|-----------|-------------|
| `spec_create` | `name`, `version`, `display_name?`, `description?`, `ontology?` | Start an empty draft named `name`. |
| `spec_clone` | `profile`, `version`, `name?` | Start a draft from a profile the host offers (metaseed's server: a built-in or user spec; the hub: also a published one). Left empty, `name` is the profile's own. |
| `spec_import_yaml` | `yaml_text`, `name?` | Start a draft from YAML. Left empty, `name` is the document's own. |
| `list_spec_drafts` | — | The drafts in the store: `[{"draft": ..., "name": ..., "version": ...}]`. |
| `spec_delete_draft` | `draft` | Remove a draft. The hub refuses while datasets are built on it. |
| `spec_status` | `draft` | Summary of the draft: name, version, display name, root entity, each entity's field names, and rule names. |
| `spec_preview_yaml` | `draft` | The draft serialized to YAML. |
| `spec_export` | `format`, `draft?`, `profile?`, `version?`, `output_path?` | The specification as documentation: `markdown`, `xlsx` or `csv`, of the draft named, or of `profile` at `version`. `output_path` is offered only by metaseed's own server. See [Exporting a specification](#exporting-a-specification). |
| `spec_validate` | `draft` | Full model build; returns `{"draft": ..., "valid": bool, "issues": [...], "warnings": [...]}` (empty issues = valid; warnings never affect `valid`). |
| `spec_compare` | `draft`, `profile`, `version` | Compare the draft against a released version of `profile`; returns the classified changes and the required version bump. |
| `spec_save` | `draft`, `name?` | Persist the draft to the user specs directory. Offered only by metaseed's own server, which runs on the user's machine. |

#### Issues versus warnings

`spec_validate` reports two lists and they are not the same kind of finding.

- **`issues`** are defects: the spec does not build, a reference dangles, the
  `version` is malformed, a rule's `where` names a field that does not exist.
  `valid` is `false` while any issue remains.
- **`warnings`** are advisory: the spec builds and loads, but something in it is
  likely not what the author meant. Warnings never set `valid` to `false` and
  never block `spec_save`.

There are two warnings.

A **field without an example**: every value field carries an `example` (see [schema-specs](schema-specs.md#fields)); the warning names the entity and the fields that have none, one warning per entity.

A **weak inferred identifier**: an entity that declares no
`is_identifier` and whose positionally-inferred identifier is an optional,
unconstrained string. Such a field can be absent, duplicated across rows, and
free-form, yet it is what index keys and node IDs are built from — and because
inference always yields *something*, the spec is otherwise reported as valid. The
warning names the entity, the field it would infer, and the fix:

```json
{
  "valid": true,
  "issues": [],
  "warnings": [
    "Assay: no field declares is_identifier, so the identifier is inferred as 'variable_name', an optional free-text field. Mark the intended field with is_identifier: true."
  ]
}
```

The check asks `specs.schema.identifying_field`, the one definition of the rule —
the same one the facade and the version comparator use — so it cannot disagree
with the identifier a dataset actually gets. It stays quiet
when the entity declares `is_identifier`, when the inferred field is `required`,
when it is not a string, when a `pattern`, `enum`, `options` or `unique_within`
already pins its shape or uniqueness, and when the field's own name states that
it is an identifier (`id`, `sample_id`, `locationID`, `database_identifier`, …).
A name that states a *label* (`name`, `title`) is not exempt: an entity's display
label is exactly what the markers exist to keep separate from its identity.

`spec_compare` answers "what do my edits imply?" before the draft is saved. It
loads `profile` at `version` as the *old* side and the draft as the
*new* side, then returns:

```json
{
  "old": {"profile": "cinema", "version": "1.0", "content_hash": "sha256:1f0a2b3c4d5e"},
  "new": {"version": "1.1", "content_hash": "sha256:9e8d7c6b5a40"},
  "required_bump": "major",
  "declared_bump": "minor",
  "bump_satisfied": false,
  "breaking": [
    {"kind": "field_became_required", "target": "Credit.person",
     "message": "Credit.person became required", "old": false, "new": true}
  ],
  "compatible": []
}
```

`required_bump` is what the content changes demand, `declared_bump` is what the
draft's `version` claims relative to `version`, and `bump_satisfied` is whether
the claim covers the demand. Both are one of `none`, `patch`, `minor` and `major`, in that order, and `declared_bump` can also be `downgrade`. The tool is advisory — it reports, it does not
block `spec_save`. See
[Profile Versioning](schema-specs.md#profile-versioning) for the classification
table and the bump rule.

### Profile metadata

| Tool | Arguments | Description |
|------|-----------|-------------|
| `spec_set_metadata` | `draft`, `name?`, `version?`, `display_name?`, `description?`, `ontology?` | Update profile-level fields. A new `name` or `version` changes the draft's address. |
| `spec_set_root_entity` | `draft`, `entity` | Set the root entity (must already exist). |

### Entities

| Tool | Arguments | Description |
|------|-----------|-------------|
| `spec_add_entity` | `draft`, `entity`, `description?`, `ontology_term?` | Add an entity. |
| `spec_update_entity` | `draft`, `entity`, `description?`, `ontology_term?` | Update an entity's metadata. |
| `spec_rename_entity` | `draft`, `old_name`, `new_name` | Rename and cascade all references (`items`, `reference`, `parent_ref`, validation rules). |
| `spec_delete_entity` | `draft`, `entity` | Remove an entity; clears `root_entity` if it pointed there. |

### Fields

| Tool | Arguments | Description |
|------|-----------|-------------|
| `spec_add_field` | `draft`, `entity`, `field`, `field_type`, `required?`, `description?`, `items?`, `ontology_term?`, `reference?`, `parent_ref?`, constraint fields, marker fields | Add a field. A nested field (`field_type` is `list`/`entity` with `items` naming an existing entity) auto-creates the parent `identifier` and the back-reference on the target. |
| `spec_update_field` | `draft`, `entity`, `field_name`, `field_type?`, `required?`, `description?`, `items?`, `ontology_term?`, `reference?`, `parent_ref?`, constraint fields, marker fields, `clear?` | Update a field in place. Unset arguments keep their current value; supplied constraints merge into the field's existing ones, and `clear` names constraints to remove. |
| `spec_delete_field` | `draft`, `entity`, `field_name` | Remove a field. |
| `spec_move_field` | `draft`, `entity`, `field_name`, `direction` | Reorder a field (`up` / `down`). |

`field_type` is one of: `string`, `integer`, `float`, `boolean`, `date`,
`datetime`, `uri`, `ontology_term`, `list`, `entity`. Constraint fields map to
`Constraints`: `pattern`, `min_length`, `max_length`, `minimum`, `maximum`,
`min_items`, `max_items`, `enum`. Marker fields are the remaining `FieldSpec`
attributes: `codename`, `ontologies`, `unique_within`, `dcat`, `owns`,
`is_identifier`, `is_label`, `example`, `options`, `unit`, `label`, `tier`. See
[Specification Language](schema-specs.md) for field semantics and
[Field Markers](schema-specs.md#field-markers) for what each marker means — this
page documents only how to set them, not what they do.

#### Editing constraints

A field's constraints are one `Constraints` object holding all eight values, so
"change the minimum" and "replace the constraints" are different operations and
the tools keep them apart.

`spec_update_field` **merges**. A supplied constraint overwrites that one value
and leaves every other constraint on the field intact, so tightening a range
does not discard an existing `enum` or `pattern`. It creates the constraints
block if the field had none. Because an omitted argument means *unchanged*, it
cannot express removal; that is what `clear` is for — a list of constraint names
to set back to unset.

```
spec_update_field(draft="cinema", entity="Study", field_name="rating", minimum=1)
  # enum, maximum and pattern survive untouched

spec_update_field(draft="cinema", entity="Study", field_name="rating", clear=["maximum"])
  # removes maximum only

spec_update_field(draft="cinema", entity="Study", field_name="rating", minimum=0, clear=["enum"])
  # set and clear in one call
```

Naming the same constraint both as an argument and in `clear` is rejected: the
two say opposite things, and guessing which wins would hide the mistake. An
unknown name in `clear` is rejected with the list of valid names.

Clearing the last remaining constraint drops the whole `constraints` block
rather than leaving an all-unset one, so the field serializes without a
`constraints:` key and the spec's `content_hash` matches an otherwise identical
spec whose field never carried constraints.

#### Declaring identity and labels

An entity's identifier and display label are otherwise inferred from field
*position* — the identifier is the first non-reference field, the label is the
first field. `is_identifier` and `is_label` override that, so field order stays a
presentation decision instead of silently deciding entity identity. The markers
are read whatever the spec's `spec_version` is.

```
spec_add_field(draft="assays", entity="Assay", field="input", field_type="string")
spec_add_field(draft="assays", entity="Assay", field="file_name", field_type="string",
               required=True, is_identifier=True, is_label=True)
  # identifier is file_name, not the positionally-first `input`
```

Marking a field already in the draft is one call:

```
spec_update_field(draft="assays", entity="Assay", field_name="file_name", is_identifier=True)
```

At most one field per entity may set each marker. A second one is reported by
`spec_validate` as an issue (it is what makes the spec unloadable), so mark the
new field and unmark the old one in either order and validate before saving.

#### Setting and unsetting markers

Every marker follows the same rule as the rest of `spec_update_field`: an
**omitted** argument leaves the current value alone. Unlike a constraint, a
marker has an expressible empty value, so removal does not need `clear` —
passing `false` for a boolean marker, `""` for a text marker, or `[]` for a list
marker unsets it. An unset marker is absent from the YAML rather than written as
`false` or `""`, so a spec's `content_hash` does not depend on whether a marker
was ever toggled.

```
spec_update_field(draft="assays", entity="Assay", field_name="file_name", unit="")
  # removes the unit; every other marker on the field is untouched
```

A list-valued marker (`options`, `ontologies`) is **replaced**, not merged. This
mirrors constraints, where the merge granularity is the named constraint and the
list-valued `enum` is likewise swapped whole: `options` is one list of
suggested values, not eight independent values, so appending a term means resending the
list.

`tier` accepts only `required`, `recommended` or `optional`; any other value is
rejected before the draft is touched. `example` is set as a string here — richer
example types (numbers, booleans, lists) remain available to hand-authored YAML
through `spec_import_yaml`.

### Validation rules

| Tool | Arguments | Description |
|------|-----------|-------------|
| `spec_add_rule` | `draft`, `name`, rule fields | Add a validation rule. |
| `spec_update_rule` | `draft`, `rule_name`, rule fields | Update a rule. |
| `spec_delete_rule` | `draft`, `rule_name` | Remove a rule. |

Both tools take every attribute of `ValidationRuleSpec`: `type`, `description`,
`message`, `applies_to`, `field`, `condition`, `pattern`, `minimum`, `maximum`,
`enum`, `reference`, `unique_within`, `min_items`, `max_items`, `lat_field`,
`lon_field`, `start_field`, `end_field`, `where`, `when`, `require`. A test gates that list against
the model, so a key added to the rule format is unauthorable over MCP only until
that test is made to pass — half of them were missing before #211, which is why
an agent could declare a cardinality rule's type but not its bounds.

`where` is a predicate selecting which items a cardinality rule counts, passed as
a mapping:

```python
spec_add_rule(
    draft="seek-sample-types",
    name="exactly_one_display_column",
    type="cardinality",
    applies_to="SampleType",
    field="attributes",
    min_items=1,
    max_items=1,
    where={"field": "is_display_column", "op": "==", "value": True},
)
```

Groups are `{"all": [...]}`, `{"any": [...]}` and `{"not": {...}}`; the
operators are `==`, `!=`, `in`, `not_in`, `>`, `>=`, `<`, `<=`, `is_set` and
`is_not_set`. `when` is the same shape and pairs with `require` to make a
requirement depend on a value. A predicate naming a field the counted entity does not declare is
reported by `spec_validate` as an issue, not a warning: the rule carrying it
would never fire. See [Rule Predicates](schema-specs.md#rule-predicates).

## Exporting a specification

`spec_export` writes the same documentation the web interface downloads from the spec builder and the profile explorer, so a user reads the model in the same words in either place:

- **`markdown`**: one section per entity in containment order (root first), each a table of its fields with type, requirement, description, constraints and the example the specification gives, then the validation rules.
- **`xlsx`**: a workbook with the sheets *Entities*, *Fields* and *Rules*.
- **`csv`**: the *Fields* sheet as comma-separated text, one row per field.

The three formats, their media types and the file name, `<profile>-<version>` with `/` replaced by `-` and the format's suffix, are decided in one place, `metaseed.specs.documentation.documentation_file`, which this tool, `metaseed spec export` and the web interface's downloads all use.

Where the result goes:

- With `output_path`, offered only by metaseed's own server, the file is written there and the tool returns `{"path": ..., "format": ..., "bytes": ...}`. The path is on the machine the MCP server runs on. It must end in the format's suffix, `.md` for `markdown`, `.xlsx` for `xlsx` and `.csv` for `csv`, and an existing file is not overwritten: the file holds text from the draft, which an agent writes, so the tool cannot create a file another program would run, such as a `.pth` file or a shell profile (#572).
- Without it, `markdown` and `csv` return the text, and `xlsx` returns `{"filename": "<profile>-<version>.xlsx", "media_type": ..., "encoding": "base64", "content": ...}`, since a tool result is text.

From the command line, `metaseed spec export` writes the same documentation: `metaseed spec export draft.yaml --format markdown` prints it, `metaseed spec export --profile miappe --version 1.2 --format xlsx --output miappe.xlsx` writes a workbook. A workbook needs `--output`; Markdown and CSV are printed without it. The output file must end in `.md`, `.xlsx` or `.csv` to match the format, and an existing file is not overwritten.

## Return values and errors

Every tool returns a JSON string, except `spec_preview_yaml` and a text `spec_export`, which return the text. A new draft and every edit return the draft's address, its summary and the issues `spec_validate` would report:

```json
{"draft": "my-trait", "name": "my-trait", "version": "0.1", "display_name": "My Trait Profile",
 "root_entity": "Investigation", "entities": {"Investigation": ["identifier", "studies"], "Study": ["investigation_id"]},
 "validation_rules": [], "issues": []}
```

Failures return `{"error": "<message>"}` — for example naming a draft the store does not hold, an entity that does not exist, or a name that collides with a built-in profile on save. Errors do not raise; the client reads them from the result. A host may still fail a call it cannot attribute to a caller, as metaseed-hub does for a call without a valid token.

## Example session

```
spec_create(name="my-trait", version="0.1", display_name="My Trait Profile")
spec_add_entity(draft="my-trait", entity="Investigation", description="Top-level container")
spec_set_root_entity(draft="my-trait", entity="Investigation")
spec_add_entity(draft="my-trait", entity="Study")
spec_add_field(draft="my-trait", entity="Investigation", field="studies", field_type="list", items="Study")
  # auto-creates Investigation.identifier and Study.investigation_id back-reference
spec_add_field(draft="my-trait", entity="Study", field="title", field_type="string", required=True)
spec_validate(draft="my-trait")   # -> {"draft": "my-trait", "valid": true, "issues": [], "warnings": []}
spec_save(draft="my-trait")       # -> {"status": "saved", "path": "…/profile.yaml"}
```
