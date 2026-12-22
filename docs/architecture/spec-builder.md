# Spec Builder Engine

## Overview

The spec builder authors and edits profile specifications (`profile.yaml`). The
authoring logic lives in a single domain module, `src/metaseed/specs/builder.py`,
exposed through two interfaces that share it:

- the web UI (`src/metaseed/ui/spec_builder/`), and
- the MCP server (`src/metaseed/agent/mcp/tools/spec_builder.py`).

**Key principle**: the engine has no UI or MCP dependencies. Both interfaces are
thin adapters over `SpecBuilder`. This mirrors the extraction agent's separation
(see [Metadata Extraction Agent](metadata-agent.md)) and ensures the two
interfaces cannot drift apart, because they execute the same code.

An interface never edits the `ProfileSpec` itself: no attribute assignment, no `del`, no `append` on the spec, an entity, a field or a rule. Pydantic does not validate an assignment, so an edit made that way skips the validators and the checks `SpecBuilder` runs. Until #717 the web UI's field, rule, entity, metadata and root-entity edits did exactly that: a field renamed onto a sibling's name, a second `is_identifier`, an unknown `isa_tag` or a rule renamed onto another rule's name were reported as saved and refused only when the draft was saved or loaded, and an unknown root entity was ignored while the form said "saved". `tests/test_ui/test_spec_edits_go_through_the_builder.py` fails when a route under `ui/spec_builder/` assigns to, deletes from or appends to anything but its own `SpecBuilderState`.

## Motivation

Before this module, two pieces of authoring logic were embedded in the UI route
handlers:

- the entity-rename cascade (`_update_entity_references` in
  `ui/spec_builder/routes_entities.py`), which rewrites `field.items`,
  `field.reference`, `field.parent_ref`, and validation-rule `applies_to` /
  `reference` when an entity is renamed; and
- auto back-reference creation (`_auto_create_back_reference` in
  `ui/spec_builder/routes_fields.py`), which inserts an `identifier` field on the
  parent and a back-reference field on the target when a nested field is added.

Exposing spec authoring over MCP without extracting this logic would have
duplicated it, creating the same drift risk as historical reference-resolution
defects. Extraction makes one implementation authoritative.

## Architecture

```
┌──────────────────────┐     ┌──────────────────────────────┐
│   UI spec_builder    │     │   MCP tools/spec_builder.py  │
│   routes_*.py        │     │   spec_create, spec_add_*…   │
└──────────┬───────────┘     └───────────────┬──────────────┘
           │                                 │
           └───────────────┬─────────────────┘
                           │
              ┌────────────┴─────────────┐
              │  specs/builder.py        │
              │  SpecBuilder             │
              └────────────┬─────────────┘
                           │
        ┌──────────────────┼───────────────────┐
        │                  │                    │
┌───────┴──────┐  ┌────────┴────────┐  ┌────────┴────────┐
│ specs/schema │  │ specs/loader    │  │ specs/          │
│ ProfileSpec… │  │ (clone source)  │  │ persistence.py  │
└──────────────┘  └─────────────────┘  └─────────────────┘
```

## SpecBuilder

`SpecBuilder` wraps a single mutable `ProfileSpec` and is the only place spec
mutations are defined.

### Construction

| Constructor | Behavior |
|-------------|----------|
| `SpecBuilder.empty(name, version, *, display_name=None, description="", ontology=None)` | New spec with no entities. |
| `SpecBuilder.from_template(profile, version)` | Deep-copy a built-in or user spec loaded via `SpecLoader`, keeping its `version`. The draft is a derivative of that version; the author sets the new profile name and version with `set_metadata` before saving. Profile versions are `MAJOR.MINOR` or `MAJOR.MINOR.PATCH` ([Profile Versioning](../api/schema-specs.md#profile-versioning)), so a draft cannot carry a marker suffix and stay loadable. |
| `SpecBuilder.from_yaml(text)` | Parse YAML and validate with `ProfileSpec.model_validate`. |
| `SpecBuilder.from_spec(spec)` | Wrap an existing `ProfileSpec` (used by the UI to adopt `SpecBuilderState.spec`). |

`builder.spec` returns the underlying `ProfileSpec`. `builder.summary()` returns the draft's summary: name, version, display name, root entity, each entity's field names and the rule names. The MCP tool `spec_status` and every editing tool return it, and so does the hub's MCP server; it was a private helper of metaseed's MCP tools, which the hub imported by its underscore name (#793).

### Operations

| Group | Methods |
|-------|---------|
| Profile | `set_metadata(**fields)`, `set_root_entity(name)` |
| Entities | `add_entity(name, *, description="", ontology_term=None)`, `update_entity(name, *, description=None, ontology_term=None, seek_role=...)`, `rename_entity(old, new)`, `delete_entity(name)` |
| Fields | `add_field(entity, name, type, **fields)`, `update_field(entity, field_name, **fields)`, `update_field_constraints(entity, field_name, *, clear=(), **values)`, `delete_field(entity, field_name)`, `move_field(entity, field_name, direction)` |
| Rules | `add_rule(name, **fields)`, `update_rule(rule_name, **fields)`, `delete_rule(rule_name)` |
| Output | `to_yaml()`, `validate()`, `warnings()` |

Each operation refuses what would leave the draft unable to address what it holds, with a `ValueError` the interfaces show as the reason:

- `update_field` and `update_rule` refuse a `name` that is malformed (fields) or empty (rules), or that another field of the entity or another rule already has. `add_field` and `add_rule` refuse the same.
- `update_field` rebuilds the field through `FieldSpec` and re-validates the entity, so a field validator (`isa_tag`, `pattern`), a field model check (a pattern on a non-text list) and the entity's single `is_identifier` / `is_label` hold. `update_field_constraints` goes through it.
- `set_root_entity` refuses a name that is not an entity; an empty name clears the root, as `delete_entity` does for the root it deletes.
- `update_entity` sets `description`, `ontology_term` (empty clears it) and the SEEK `seek_role`, keeping the rest of the entity's `seek` block.

`delete_entity` removes what names the entity, so no interface leaves a draft pointing at an entity that is gone (#719):

- a `list` or `entity` field whose `items` is the entity is removed: it nests nothing once the entity is gone, and with `items` cleared it would hold anything (`validate()` reports such a field);
- a field's `reference` or `parent_ref` naming the entity is cleared; the field keeps its values;
- a rule's `applies_to` loses the entity, a rule that applied only to it is removed, and a rule `reference` naming it is cleared;
- the root is cleared when the entity was the root.

The hub's spec builder had this cascade in a copy of its own, while the library left every reference dangling.

`rename_entity` performs the reference cascade, and renaming a field through `update_field` rewrites every `Entity.field` reference to it (`reference`, `parent_ref`, rule `reference`). `add_field` performs auto
back-reference creation when the new field is nested (`type` is `list` or
`entity` and `items` names an existing entity). Both behaviors are identical to
the pre-extraction UI behavior.

Index bookkeeping (which field is being edited) is a UI concern and stays in
`SpecBuilderState`; `SpecBuilder` addresses fields and rules by name.

### Update semantics: whole attributes versus constraints

The `update_*` methods assign each supplied attribute onto the target object.
Per attribute this is a replacement, which for a scalar (`required`,
`description`) is indistinguishable from a partial update. It is not
indistinguishable for `FieldSpec.constraints`, because one attribute holds eight
values: `update_field(entity, name, constraints=Constraints(minimum=1))` sets the
field's constraints *to that object*, discarding any `enum`, `pattern` or
`maximum` it previously carried.

`update_field_constraints` is the partial-update path, kept a separate method
rather than a flag on `update_field` for two reasons. The two methods take
different key spaces — `update_field(**attrs)` takes `FieldSpec` attribute names,
`update_field_constraints(**values)` takes `Constraints` field names, and
`pattern`, `minimum` and `maximum` exist in neither dictionary as the same thing
— so merging them into one signature would make `pattern=` ambiguous. And a
caller that genuinely holds a complete constraint set (the web field editor,
below) should not have to opt out of merging.

It merges the supplied values over the field's current constraints, creates the
object when the field has none, and takes `clear` — an iterable of constraint
names to unset, since an omitted keyword cannot mean "remove". A name that is
neither in `Constraints` nor valid for `clear` raises `ValueError` listing the
valid names; a name given both as a value and in `clear` raises rather than
resolving an order of precedence.

The same reading extends to the field markers (`owns`, `is_identifier`,
`is_label`, `example`, `options`, `unit`, `label`, `tier`, plus `codename`,
`ontologies`, `unique_within` and `dcat`). Each is one whole attribute, so
`update_field` assigns it whole and no third convention is needed: the scalar
markers are indistinguishable from a partial update, and the two list-valued ones
(`options`, `ontologies`) are single values — one list of suggestions, one
ontology list — not containers of independently addressable named values the way
`Constraints` is. `Constraints` earned `update_field_constraints` because one
attribute holds eight *named* values; a list has no names to merge on, which is
why `enum` is already swapped whole inside that merge. `options` and `ontologies`
are replaced for the same reason.

Markers also need no `clear` counterpart. `clear` exists because an omitted
numeric constraint cannot express "remove"; a marker can, because its empty value
is representable — `False`, `""`, `[]`. `specs.builder.normalize_markers` maps
those onto `None`, matching `FieldForm.apply_to`, so an unset marker is absent from the
serialized spec rather than written as `owns: false` and the `content_hash` does
not record whether a marker was ever toggled.

`FIELD_MARKER_NAMES` is derived from `FieldSpec.model_fields` by subtracting the
core authoring attributes the field tools already took as named arguments
(`name`, `type`, `required`, `description`, `items`, `ontology_term`,
`reference`, `parent_ref`, `constraints`). It is exported for the same reason as
`CONSTRAINT_NAMES`: an adapter (the MCP tools, which metaseed-hub also registers) mirrors the set instead of hardcoding it, and a new `FieldSpec`
attribute becomes settable without a second edit. A test asserts every name in the
tuple is a parameter of both field tools, so adding an attribute to the schema
fails the suite until it is either exposed or deliberately added to the core set.

When the merge leaves every constraint unset, `constraints` is set to `None`
rather than an all-`None` object. Both would validate, but they are not
interchangeable downstream: `canonical_json` dumps with `exclude_none=True`, so
an empty `Constraints` survives as `"constraints":{}` while `None` drops out
entirely, and the same spec would otherwise carry two different
`content_hash` values depending on its edit history. `SpecBuilder.to_yaml` uses
the same `exclude_none=True` dump, so the distinction is equally visible in the
saved file.

The `spec_update_field` MCP tool runs `update_field` and `update_field_constraints` as two steps, so it applies both to a copy of the draft and replaces the draft only when both succeed. A call that fails, for example one naming a constraint both as a value and in `clear`, leaves the draft unchanged.

### Validation

`validate()` performs a full model build, not only structural checks. It
constructs `ProfileFacade(spec.name, spec.version, spec=self.spec)`, which runs
every entity through `models.factory.create_model_from_spec`. This exercises the
same code path a real load uses, so type, constraint, and reference errors
surface during authoring. The facade accepts a pre-loaded `spec`
(`facade/core.py`), so validation runs in memory without writing a file.

`validate()` also reports a `version` that is not `MAJOR.MINOR` or `MAJOR.MINOR.PATCH`. `ProfileSpec`
rejects such a value when a spec is *loaded*, but attribute assignment on an
existing draft is not re-validated, so `set_metadata(version=…)` can leave a
draft that would not load back. Reporting it as an issue keeps the draft
editable and still catches the problem before `save_spec` writes the file
(which refuses it outright). See
[Profile Versioning](../api/schema-specs.md#profile-versioning).

`validate()` reports a container field that names no element type: a `list` or `entity` field with no `items`. The model build cannot catch this — `list` maps to `list[Any]` and `entity` to `Any` regardless of `items` — so such a field builds cleanly while accepting anything and never resolving as a nested entity. An `items` value naming a primitive (`string`, `integer`, …, see `specs.schema.PRIMITIVE_TYPES`) is a valid list element type and is not an issue; only an absent or empty `items` is.

`validate()` returns a list of issues; an empty list means the spec builds
cleanly.

### Advisories: `warnings()`

`warnings()` reports findings that are not defects. The spec builds, loads and
validates datasets; something in it is merely unlikely to be what the author
meant. It is a second method rather than extra entries in `validate()` for two
reasons. A non-empty `validate()` means "this spec is broken" to every caller —
the MCP `spec_validate` tool derives `valid` from it, and every edit tool reports it as `issues` — so an advisory placed
there would flip valid specs to invalid. And the documented `list[str]` return
shape stays exactly as it was, so no caller has to change to keep working.

The one advisory today is a **weak inferred identifier**. `EntityHelper` resolves
an entity's identifier from a declared `is_identifier` marker, falling back to the
first non-reference field. The fallback always yields *something*, so an entity
identified by an optional, free-form column validates silently while its index
keys and node IDs are built on a value that may be absent or repeated. The check
duplicates that inference rule (the helper needs a built `EntitySpec`, which a
draft mid-edit may not produce) so the advisory cannot name a different field
than the one a dataset is actually keyed by.

A field is reported only when nothing in the spec says its value will be present
(`required`), distinguishing (`unique_within`) or shaped (`pattern`, `enum`,
`options`), it is a `string`, and its own name does not state that it is an
identifier — `id`, `sample_id`, `locationID`, `database_identifier` are taken at
their word. `name` and `title` are not exempt: they state a display *label*, and
keeping labels distinct from identity is the reason the markers exist.

The name check is a heuristic, and it is confined to suppressing advice. It never
resolves identity and never changes what a dataset is keyed by; at worst it
withholds a suggestion. That is a different risk class from the heuristics the
markers replaced, which silently picked the wrong field.

Among the shipped profiles the advisory fired for two entities (#212), and the
two were not one problem:

- `isa` 1.0 `Process.name` is an entity whose identifier *is* that field
  — it was simply never declared. It now declares it. Nothing about it is
  keyed differently: the marker names the field inference already resolved to,
  which the [comparator](../api/schema-specs.md#comparing-versions) classifies
  compatible, so no version was bumped to record it. That reclassification was
  the substance of the fix; before it, saying out loud what the format already
  did counted as a breaking change.
- `pride` 1.0 `Publication` is identified by its `doi`, not by the `title`
  inference picks. Moving it is a real change to what datasets are keyed by, so
  it belongs in a MAJOR version rather than in a MINOR or PATCH one.

A test pins the expected set per profile, so a profile edit cannot introduce a
new weak identifier unnoticed.

## The rule editor

Validation rules are edited by name, one form per rule, with the fields shown
per rule type. Two of those fields are predicates (`where` on a cardinality or
uniqueness rule, `when` on a conditional one), and they are edited as repeated
rows of field / operator / value with an all-or-any toggle, assembled into the
structured predicate server-side.

Rows rather than a text box, because the field can then be offered from the
fields the counted entity actually declares — which puts the load-time "unknown
field" error out of the editor's reach instead of moving it to after the save.
Values are read as YAML, which is how the same value would be written in the
profile: `true` is a boolean, `3` a number, `[a, b]` a list.

A flat group is what rows can express. A predicate loaded from YAML that nests
deeper is shown read-only as its one-line `render_predicate()` spelling and
posted back untouched: the editor not being able to show something is not a
reason to destroy it.

## Persistence

User-created specs are written under the platform data directory
(`src/metaseed/specs/persistence.py`), separate from the specs the installed distributions publish
(`<package>/specs/<profile>/<version>/`). Saving refuses names that collide
with a built-in profile. Persistence is independent of both UI and MCP so either
interface can save a draft.

The web interface's Spec Builder reaches stored specs only through the `SpecPersistence` port (`ui/spec_persistence.py`): it lists them, opens one (`load_template`), reads its notes (`load_notes`), saves and deletes through it. `create_app(spec_persistence=...)` takes the implementation, as it takes `dataset_factory`; without one it uses `FilesystemSpecPersistence`. Opening once read the spec and its `notes.md` from the filesystem around the port, so a store other than the filesystem listed specs the builder could not open, and `load_template` had no caller (#836).

`save_spec` writes only a profile that loads again (#593). The draft is edited in place, and Pydantic checks a model when it is built, not when an attribute is assigned, so a draft can hold a shape `ProfileSpec` refuses (a `list` field with a `pattern` and no `items`), or a validation rule the loader refuses (a predicate or presence condition naming a field its entity lacks, see [Condition Syntax](../api/schema-specs.md#condition-syntax)). Before anything is written, the text about to be saved is read back as a profile and put through the loader's rule checks (`profile_rule_problems`, the same function the loader calls); a failure is a `ValueError` naming each problem, and no file or directory is created. The web interface's Save, the MCP `spec_save` tool and `metaseed spec save` all go through `save_spec`, so each reports the refusal.

## The editor in a host

The editor is mounted by an application, which supplies a `DraftStore` ([ADR 010](decisions/010-reusable-web-elements.md)):

```python
class DraftStore(Protocol):
    async def open(self, request: Request, *, for_edit: bool) -> SpecBuilderState: ...
    async def commit(self, request: Request, state: SpecBuilderState) -> None: ...
```

- `open` returns the state the request edits. The router asks with `for_edit=True` for every method but `GET` and `HEAD`, so a host refuses someone who may read the draft but not change it, by raising `HTTPException(403)`. A draft that does not exist is the host's `404`. A state with no specification is the router's `400`.
- `commit` is called after every edit that changed the state, with the edit already applied to it. The host stores it, or raises; the router does not catch what it raises, so the host's exception handlers render a refusal (metaseed-hub's revision conflict and its check that the stored specification loads back).
- `metaseed.web` imports FastAPI and Jinja2, so it needs the `ui` extra, as `metaseed.ui` does; the core imports neither (`tests/test_modularity.py`, `tests/test_ui_is_an_optional_extra.py`).
- The router passes every template `editor_url`: the mount's `root_path` followed by the router's `prefix` with its path parameters filled from the request. The partials post to `{{ editor_url }}/entity/...`, so one set of partials serves `/spec-builder` and `/hub/spec-builder/<draft id>`.

metaseed's web interface mounts it at `/spec-builder` with `SessionDraftStore` (`metaseed.ui.spec_builder.store`). It holds the one draft in the session's `AppState`, and its `commit` marks the draft changed, so an edit stays in memory until **Save** writes it through `SpecPersistence`. The editor's routes are the entities, fields, validation rules, profile metadata and notes, the diagram data, the YAML preview and its *Apply*, and the YAML, LinkML and documentation downloads. The start page, new, clone, repair, reset, save, import and deleting a saved specification decide which draft exists and where it is stored, so they are metaseed's own pages and stay in `metaseed.ui.spec_builder`. metaseed-hub mounts the same router at `/spec-builder/{draft_id}` with a store on its draft table.

The page around the editor is the host's, but the editor's frame is metaseed's ([ADR 012](decisions/012-the-editor-page-frame-is-metaseed-s.md)). A page renders with `page_context(request, prefix, state, *, static_url)` from `metaseed.web.spec_editor`, which gives the specification, its diagram data (`diagram_entities`, which the refresh route returns too), the field types, the clone source, `editor_url` and `static_url`. It asks `editor_url(request, prefix)` with the prefix the host mounted the router at, the function the router's own templates use, so the page and the partials cannot address two places. `spec_builder/frame.html` holds two macros: `editor_frame` renders the sidebar tabs and their panels, the diagram canvas and its toolbar, the entity panel, the preview overlay and the add-entity and rule dialogs, and takes the host's parts as arguments (`sidebar_top`, `tabs`, `panels`, `actions`); `editor_scripts` writes the data the scripts read and loads `spec-builder-core.js`, its wiring `spec-builder.js` and `help-markers.js`. The wiring configures the core with `url(path)` = `EDITOR_URL + path` and publishes every function the core returns, which the partials' inline handlers call by name. metaseed's `spec_builder/base.html` is its header around the frame, with **Save** and **New Spec** as actions. `tests/test_web/test_spec_editor.py` fails on a page context that builds `editor_url` itself, and `tests/test_web/test_spec_editor_frame.py` on a template under `spec_builder/` that names `/spec-builder` or `/static` itself.

## Interface adapters

- **Web**: the editor is the reusable element `metaseed.web.spec_editor` ([ADR 010](decisions/010-reusable-web-elements.md)), described in *The editor in a host* below. Each editing route opens the request's `SpecBuilderState` from the host's store, edits a copy of its specification through `SpecBuilder`, and commits the copy; an edit `SpecBuilder` refuses is shown in the form and changes nothing. The field editor posts every input on every save, so its form maps through `FieldForm.attributes()` and `update_field` replaces each attribute, constraints included: an empty box means the user emptied it, not that the value is unchanged. This is the one place where whole-object replacement is the correct reading of the input. `FieldForm` refuses a number it cannot read (`Minimum must be a number`) instead of dropping it, which cleared the constraint without a word.
  The entity editor sets the description, the ontology term and the SEEK role, template and Extended Metadata type through `update_entity`, then the rename through `rename_entity`, on one copy, so a refused rename (a duplicate or invalid name) leaves the entity unchanged. The entity's other SEEK settings (its Extended Metadata groups, measurement type and technology type) stay as they are (#523). Choosing *none* clears the role alone; the entity's `seek` block goes only when nothing is left in it.
  The profile metadata form sets the root through `set_root_entity`, which refuses a root naming no entity, and refuses a version `check_profile_version` refuses before it calls `set_metadata`: such a version was stored, and the loader then refused the draft. `set_metadata` itself accepts one, and `validate()` reports it (see *Validation*), so a draft an agent builds stays editable.
- **MCP**: the tools are registered with a store the host supplies (`SpecDraftStore`, [ADR 011](decisions/011-spec-tools-on-a-host-store.md)) and address each draft by name. Each edit opens a copy of the draft as a `SpecBuilder`, applies one call and commits the copy, so a refused edit changes nothing. metaseed's server keeps drafts in the session's `AppState.spec_drafts`; metaseed-hub registers the same tools with a store on its draft table. See
  [Spec Builder MCP Tools](../api/spec-builder-mcp.md) for the tool reference.
