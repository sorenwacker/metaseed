# System Specification

## Purpose

Metaseed creates, edits, validates, and serializes structured research metadata
against a chosen standard. The set of supported standards is open: each is
described by a YAML *profile* rather than hard-coded, so one codebase serves
MIAPPE, ISA, Darwin Core, DiSSCo, ENA, JERM, PRIDE, and MetaboLights, and a new
standard is added by writing a profile, not by changing the engine.

## Scope

This specification covers the metaseed library: the profile model, the runtime
model generation, the two-layer validation, and the serialization guarantees. It
does **not** cover the web application (metaseed-hub) or the CLI, which are
consumers of the library; nor does it cover the correctness of any individual
profile's mapping to its upstream submission system, which each adapter documents
separately.

## Terminology

| Term | Definition |
|------|-----------|
| **Profile** | A named, versioned YAML file describing one standard: its entity types, their fields, the root entity, and cross-entity rules. |
| **Entity type** | A class of object within a profile (e.g. `Investigation`, `Study`, `Sample`). |
| **Field** | A typed, named attribute of an entity type, optionally carrying an ontology term, constraints, and markers. |
| **Entity** | An instance of an entity type holding user data. |
| **Root entity** | The single entity type that sits at the top of a profile's hierarchy. |
| **Dataset** | A collection of entities for one profile and version, forming a tree. |
| **Engine** | `EntityGraph` (`metaseed.engine`), the in-process store and single source of truth for a dataset's entity graph. Only the client reaches it. |
| **Client** | `MetaseedClient`, the public boundary over the engine; it returns immutable domain objects and raises only `MetaseedError`. |
| **Facade** | `ProfileFacade`, conveniences for interactive use built on a client: an `EntityType` per entity type, help and search. |

The normative definition of the profile file format — every field type, marker,
constraint, and rule — is the [Specification Language](../api/schema-specs.md)
reference. This document specifies the *behavior* built on top of it.

## The data model

A profile defines a directed hierarchy of entity types rooted at one
`root_entity`. At runtime metaseed generates one Pydantic model per entity type
from the profile, so field types and constraints are enforced by model
construction. Requiredness is not: see [Required fields](#required-fields).

A dataset is a tree of entities:

- **Parent–child** edges come from a nested-entity field on the parent, or from a
  child carrying a reference field that names its parent.
- **Entity references** link entities by identifier without nesting.
- **One-to-one embedding** folds a single related entity inline.

The engine MUST resolve these relationships into a single tree reachable from the
roots. The edge cases of that resolution — a reference to a missing parent, a
vanished backing file — are specified in
[ADR 002](../architecture/decisions/002-edge-case-behavior.md) and are covered by
tests: a dangling parent reference MUST NOT cause the entity to disappear.

### The field naming a record's parent

A record's **parent link** is a single-valued field of the record whose `reference` names the entity type of the record's parent in the tree. A MIAPPE 1.2 Study's `investigation_id` (`reference: Investigation.unique_id`) is the parent link of a Study nested under an Investigation. Which fields are parent links is decided by what they reference, never by their name. A list-valued reference is never a parent link: it names a selection of records, as MIAPPE's `Event.observation_unit_ids` names the observation units an event applies to, and only the source can state that. A field referencing a type the record is not nested under, and every reference of a record without a parent, are ordinary references too, edited like any other field. Which of the two a field is depends on where the record sits: a MIAPPE FactorValue's `factor_id` (`reference: Factor.unique_id`) is the parent link of a value listed under a Factor, and an ordinary reference, naming the factor the value is a level of, for a value recorded under an ObservationUnit.

Because the reference decides, a field that names the record's parent without declaring it is invisible to every part of this rule: its value is typed, never set, and never checked. A shipped profile therefore declares a `reference` on every field named after the type its entity is nested under (`investigation_id` on a Study nested under an Investigation, `factor_id` on a FactorValue nested under a Factor), unless the field is the record's own identifier. `tests/test_specs/test_a_field_named_after_its_holder_declares_it.py` fails on a shipped profile that does not (#878); MIAPPE 1.1 `Study.investigation_id` and MIAPPE 1.1 and 1.2 `FactorValue.factor_id` were three such fields.

The parent link mirrors the tree; it does not decide it (#879):

- **Placing a record.** A record that has no place yet is placed under the record its parent link names: a record added without a parent (`add_entity` with no `parent_id`), an entity of a flat load that carries no stored parent, a workbook row whose **Belongs to** is empty. This is the only time the value decides anything. Where the record's place is stated otherwise (a parent given to `add_entity`, a stored parent in a saved dataset, **Belongs to** in a workbook), that wins.
- **Once placed, the library writes it.** Adding a record under a parent sets its parent link to the parent's targeted value. Saving a placed record through any surface (`MetaseedClient.update_entity`, the web forms and tables, the MCP and CLI tools) sets the parent link from the parent and discards a different value the caller sent, rather than refusing the save, so a client that still sends the field keeps working. When a parent's targeted field changes, the parent links of its children follow.
- **Loading and importing set it too, and say so.** After a load (a saved dataset, a JSON import, an Excel import) has placed every record, each placed record's parent link is set from its parent. A dataset whose links agree with its tree is unchanged. Each value that differed is replaced and reported, as an entity the load cannot place is (#513): `MetaseedClient.load` passes it to `on_relink`, and logs it when no callback is given, and the web interface's and the CLI's imports list every replacement in their result, for example *Study STU-2: investigation_id INV-9 replaced by INV-1, the record that holds it*.
- **It is shown, not edited.** Every form and table shows a parent link read-only, marked *(auto)*, with its value. The workbook greys the field's cell in every row it is the parent link of, and notes in the heading that the value is set from **Belongs to** ([Excel round trip](../architecture/excel-round-trip.md)). On a sheet whose rows belong to records of different types, the note names the types it is set under, and the field's cells in the other rows are not greyed: a FactorValue sheet greys `factor_id` in the rows that belong to a Factor and leaves it to be typed in the rows that belong to an ObservationUnit. An edited value never changes a record's parent. metaseed has no move yet: a record under the wrong parent is deleted and added again under the right one.

The rule is enforced once, in the engine, so a surface cannot bypass it. `tests/test_engine/test_the_parent_link_follows_the_tree.py` covers adding, saving with another value, renaming the parent, and a load that replaces and reports a contradicting value; `tests/test_workbook/test_the_parent_link_follows_belongs_to.py` an import whose **Belongs to** and parent link disagree; `tests/test_ui/test_the_parent_link_is_shown_auto.py` the Study form and row form showing `investigation_id` as *(auto)*, and the Event table letting `observation_unit_ids` be edited.

A field once declared a parent with `parent_ref: Entity.field`, a second name for `reference` that nothing read (#877). It is no longer part of the profile format. A profile or draft that still carries it is read as `reference: Entity.field`, unless the field also sets `reference`, which then stands, and is saved without it. `tests/test_specs/test_parent_ref_is_read_as_reference.py` covers this.

## Runtime model generation

Given a profile and version, metaseed generates validated Pydantic models:

```python
from metaseed import get_model

Investigation = get_model("Investigation")
inv = Investigation(unique_id="INV-001", title="Drought Study")
```

Model generation MUST be deterministic: the same profile and version always
produce the same model surface (field names, types, requiredness).

## Validation

Validation has two layers, and both run before a dataset is considered valid.

1. **Field constraints (model layer).** Type and per-field constraints
   (`pattern`, `min_length`/`max_length`, `minimum`/`maximum`,
   `min_items`/`max_items`, `enum`) are enforced when an entity model is
   constructed. A validator MUST check every constraint it advertises: list
   cardinality and zero-valued length bounds are enforced, not silently skipped
   (see [ADR 002](../architecture/decisions/002-edge-case-behavior.md)).
   Requiredness is deliberately excluded here and reported by the engine layer
   instead; see [Required fields](#required-fields). A field's allowed values
   are its `constraints.enum` and nothing else; `FieldSpec.allowed_values()`
   returns them. A field's `options` are suggested values: the entity form, the
   tables and the workbook offer them, any other value is accepted, and no
   validator checks them. A LinkML enum range is a closed list, so a LinkML
   profile's enum is read as `constraints.enum` (#776).
2. **Validation rules (engine layer).** Cross-field and cross-entity rules
   (uniqueness, coordinate pairs, conditional requirements, reference integrity)
   run over the assembled dataset. A rule's `condition` has one meaning whatever
   its `type`: a comparison (`a >= b`) is a range check, anything else a
   presence expression (#781). A rule's `applies_to` is `all`, one entity
   name or a list of names, and every reader compares the names ignoring case,
   underscores and hyphens through `applies_to_entity`: the engine, the
   uniqueness check, the LinkML export, the web interface and the Spec Builder's
   rename and delete (`tests/test_specs/test_rules_cover_entities_one_way.py`).

There is one validator. `MetaseedClient.validate()`, `metaseed check` (`DatasetValidator`) and the web interface's **Validate** button run the same checks over the same records: both layers per entity, then the dataset-level passes — reference integrity, declared uniqueness and reference cycles — with the identifier registry built from every record first, so a reference to a record anywhere in the dataset resolves. `DatasetValidator.validate_records` is that dataset-level pass over in-memory records, and `validate()` calls it; a client composed with a supplied spec (`from_spec`) hands that spec to the validator, which then resolves nothing by name. A test holds the two paths to the same issues on the same data (`tests/test_validators/test_one_validator.py`); `validate()` used to run only the per-entity checks, so a reference to a record that does not exist went unreported through every consumer built on it. Every issue `validate()` reports carries `entity_id`, the node it belongs to, for the dataset-level passes as for the per-entity ones. The **Validate** button (`GET /api/validate`) is `validate()` on the open dataset's facade, with the issues grouped by that `entity_id`; it once had a loop of its own that ran only the per-entity checks and looked the profile up by name, so references went unchecked and a facade built from a supplied spec had every entity reported unknown (`tests/test_ui/test_the_validate_button_is_the_one_validator.py`). The MCP tools are the same: `validate_dataset` is `validate()` on the session's facade, its issues grouped by record, the dataset-level ones under `dataset_errors`, and `validate_entity` reports the issues `validate()` reports for that record, its references included. They too had a loop of their own with both defects, and an agent told to finish with `validate_dataset` was told a dataset with a dangling reference was valid (#710). Ontology terms are checked by both, in `EntityChecks`, the per-entity checks both run: a value in an `ontology_term` field is looked up in the ontologies its field names, through the configured term sources (`get_term_source()`), so the first run on a dataset may need a network and later runs are answered from the cache. A term no source knows is an issue (rule `ontology_term`). A term no source could be asked about, because a source is down or unreachable, is a warning: it goes into `ValidationResult.warnings` (`DatasetValidationResult.warnings` for `check`), never into `issues`, so an outage leaves `valid` as it was. The **Validate** button lists the warnings under *Not checked*, one line per record type, field and message with the number of records it applies to and the first three of them, since an outage leaves every record holding a term unchecked; MCP `validate_dataset` and `metaseed datasets validate` return them as `not_checked`, and `metaseed check` prints them as warnings. A reference to a record outside the dataset (`reference_scope: external`) is reported the same way. The web interface and the MCP server pass the term sources they were composed with; the Validate route runs the lookup in a worker thread, so a slow source does not stall other requests. A source that did not answer is not asked again for 60 seconds: every term in that window is a warning at once, without a request, so Validate during an outage returns in about the time one request takes rather than one timeout per term (#773). The outage is logged once, when the window opens, not once per term (#910). `validate()` once left terms out, so `metaseed datasets validate` and the Validate button passed a value `metaseed check` rejected (`tests/test_validators/test_one_validator.py`). A plugin's checks for its profile (`validate` actions, such as PRIDE's ProteomeXchange submission rules and the PRIDE and MetaboLights CV-term lookups) run inside `validate()`, after the dataset-level passes, with the term sources `validate()` was given; their findings are issues, and a term no source could be asked about is a warning, as above. `validate(enabled=...)` takes the host's switch for disabled adapters: the web interface, the MCP server and the CLI pass theirs, so a disabled plugin's checks do not run; a library call without it runs the checks of every installed plugin. `metaseed validate <file>` runs the same checks on its one entity through `profile_check_findings`, the function `validate()` calls; `metaseed check` on a document or a directory loads the records `DatasetValidator` read (`DatasetValidationResult.records`) into one client and runs them through `document_check_findings`, which calls it too (#830). They once ran only there, so a PRIDE dataset without a lab head passed **Validate**, `validate_dataset` and `metaseed dataset validate` while `metaseed validate` failed it (#825, `tests/test_validators/test_every_host_runs_the_profile_checks.py`).

A validation rule of `type: reference` (or without a type, with `reference`) is one more declared reference for the dataset-level pass: its `field` must hold the identifier of a record of the entity its `reference` names, as a field's own `reference` does, and a value that names no record is reported under the rule's name, with the rule's `message` when it has one. Such a rule was parsed and never run, so a Reference Integrity rule built in the Spec Builder caught nothing (`tests/test_validators/test_a_reference_rule_is_enforced.py`). A rule naming the same field and target as the field's own `reference` is checked once.

An import says which references name no record. Once the web interface's **Import file** (a dataset file or a workbook, into the open dataset or as a new one) or `metaseed dataset import` has loaded the records, it runs the reference-integrity pass `validate()` runs on them (`MetaseedClient.unresolved_references`) and lists each reference that names no record of the dataset, with the record and the field, for example *Sample barley-leaf-3, Input: Reference not found: Source 'plant-3'*. The import is not refused: the records are saved as loaded, as a workbook that imported before this check still does, and the web interface answers with a warning instead of a success. An import used to say nothing about such a reference; only **Validate** reported it (`tests/test_ui/test_an_import_names_references_to_no_record.py`).

Validation reports results as structured issues rather than exceptions:

```python
from metaseed import MetaseedClient

client = MetaseedClient("miappe", "1.2")
client.create_entity("Investigation", {"unique_id": "INV-001", "title": "S"})
result = client.validate()
```

`validate()` MUST return a `ValidationResult` whose issues each identify the
offending field or rule; it MUST NOT raise for ordinary validation failures.

The distinction between the two layers, and when to use a field constraint versus
a rule, is detailed in
[Specification Language › Validation](../api/schema-specs.md#validation-field-constraints-vs-rules).

### Required fields

`required: true` states what a **valid** entity must carry. It does not gate
construction: an entity with a required field missing is built and stored, and
validation reports the gap.

This is deliberate. Metadata is assembled a piece at a time, often by an agent
reading a source document, and refusing the whole entity because one field is
not known yet would discard the fields that are. The purpose of `required` is to
guide an incomplete record towards a correct one, not to prevent the incomplete
record existing.

Three consequences follow, and an implementation MUST honour all three:

- A **missing** value is allowed; a **wrong** value is not. A field that breaks
  its `pattern`, bounds, or type is still rejected at construction.
- The published JSON Schema MUST continue to declare the profile's required
  fields, so a consumer can decide for itself what to enforce. The generated
  model no longer expresses requiredness, so this list comes from the profile
  via `spec_required_fields()`.
- Any surface that saves an entity MUST report the missing required fields it
  saved with. Nothing raises, so the guidance has to be looked for rather than
  caught.

A parent–child edge is carried by the tree, not by the child's reference field.
Whether a child must also name its parent is the profile's decision, expressed
as `required` on that reference and reported by validation like any other.

A surface that fills a reference the caller left out (the MCP tools fill one when the dataset holds exactly one candidate) MUST fill only a single-valued reference to another entity type, and MUST leave a field the caller sent, including `[]` and `null`, as sent, except a placed record's parent link, which the library always sets from the parent ([The field naming a record's parent](#the-field-naming-a-records-parent)). A list-valued reference names a selection of records, which only the source can state.

## Serialization

A dataset serializes to a hierarchical (tree) structure suitable for JSON, and to
YAML via the storage helpers. Serialization MUST round-trip: loading a serialized
dataset back into a facade MUST reproduce the same entity graph (this round-trip
is a target gate; see the [development notes](../development/testing.md)).

Reads MUST NOT expose mutable internal state: accessors return copies, so a
caller cannot corrupt the store by mutating a returned object
([ADR 002](../architecture/decisions/002-edge-case-behavior.md)).

## Extraction from source files

Extraction turns the rows of a table (CSV, Excel and the other parsed formats) into records of one entity through a column mapping: each entry names an entity field and the column it is read from, or a default value. A mapping that names a column the table does not have, or a field the entity does not have, MUST be refused before any row is read, with a message naming each unknown column (and the table's headers) or field: read as an empty cell, a misspelt column would drop its field from every record while the extraction reported success. The MCP tool `extract_entities` returns the refusal as its `error`; `metaseed extract run` exits with an input error. A cell whose value cannot be converted to the field's type is reported per row ([Metadata agent](../architecture/metadata-agent.md#3-extract-entities)).

## Outside services in the web interface

The web interface MUST NOT wait for an outside service on its event loop. A route that calls a repository importer, the hub or a term source runs that call in a worker thread (`run_in_threadpool`), so one slow or unreachable service delays only its own request. The repository import (#391), the Validate route's term lookups and every hub route (`tests/test_ui/test_hub_routes_wait_off_the_event_loop.py`, #817) do so.

## Downloads in the web interface

A download's name is put into the `Content-Disposition` header, and parts of it are the user's text: a profile name, a dataset name, a record's `unique_id`. A quote in it would end the `filename` parameter and let the text add parameters of its own, such as a `filename*` a browser prefers. Every download MUST therefore build its header with `metaseed.web.downloads.attachment_headers(filename)`, which keeps ASCII letters, digits, `.`, `_` and `-`, replaces every other run of characters, with the hyphens beside it, by one `-`, trims `-` from both ends, and names the file `download` when nothing is left. metaseed's routes, its plugins' routes and metaseed-hub's use it; `tests/test_web/test_downloads.py` fails on a `Content-Disposition` header written anywhere else (#863).

A dataset's download, **Export Excel** or an adapter's export, MUST be refused with 409 *No dataset is open* when no dataset is open, instead of downloading the empty workbook of the session's default standard: a page left open while the web interface restarted still showed the toolbar, and **Export Excel** downloaded a workbook with no records under a name that matched no dataset (`tests/test_ui/test_an_export_needs_an_open_dataset.py`).

## Pages in the web interface

A page MUST name a profile by its display name, the one **+ New Dataset** lists, and fall back to the profile's name only for a profile that is not installed. The Spec Builder, whose **Name** field holds the name, is the exception. The dataset cards, the dataset toolbar and the FAIRDOM-SEEK page printed the name, so a profile named *Pot trial* read `pot-trial` (`tests/test_ui/test_pages_name_a_profile_by_its_display_name.py`).

The Explorer MUST name each compared profile by its display name and version (*MIAPPE 1.1*), so that two versions of one profile can be told apart: comparing MIAPPE 1.1 with 1.2, the *Show/Hide* switches and the entity panel's field tags read *MIAPPE* twice, and the heading of a profile explored alone read `miappe/1.1`. Its *Show/Hide* switches MUST filter by the states the legend names: *Only in* the base or the compare profile, and *Unchanged*. The third switch read *Common* and hid every entity both profiles hold, the changed ones with them, so hiding the unchanged entities of MIAPPE 1.1 against 1.2 emptied the canvas although every entity had changed (`tests/test_ui/test_the_explorer_names_and_filters_profiles_selenium.py`). The filter is `nodeIsVisible`, beside `edgeIsVisible` in `static/js/explore-graph.js`, and the names come from `nameProfiles` in `static/js/explore-panel.js`; a host that draws the Explorer loads both. The legend, the canvas, the entity panel and the HTML report MUST colour a state alike: the report kept colours of its own, green for an added entity where the canvas uses green for an unchanged one (`tests/test_specs/test_merge/test_the_report_colours_states_as_the_canvas.py`). **Layout** after **Tree** MUST spread the entities as it does when the graph is first drawn: vis-network restores its own physics settings when its tree layout is switched off, in the same call that asked for other ones, and the entities came to lie on top of each other (`tests/test_ui/test_tree_layout_selenium.py`).

A request to the Explorer that names a profile or version that does not exist is the caller's mistake and MUST answer 400 with the name it could not find, for one profile as for several: the report of a single profile, which documents that profile, answered 500 (`tests/test_ui/test_explore_errors.py`).

Every page of the web interface MUST name itself in its `<title>`, followed by *Metaseed*: the open dataset's name on its page, otherwise the page's own name (*Datasets*, *Plugins*, *FAIRDOM-SEEK*, *Builder*). The navigation bar MUST mark the section the page belongs to. Every page was titled *Metaseed*, so several tabs could not be told apart, and the Plugins page marked *Datasets* (`tests/test_ui/test_every_page_names_itself.py`).

A dataset opened without a page load MUST take over the page around its form. **Create dataset** answers with the first record's form only; the answer raises `datasetOpened`, on which the window takes the new dataset's title, the bar of the dataset open before gives way to the empty place the new dataset's bar takes once its first record is saved (before that it has nothing to validate or export), and the address becomes the dataset's page, which a reload opens. The page kept the *Datasets* title and the bar of the dataset open before, so the second dataset's form sat under the first one's name (`tests/test_ui/test_the_toolbar_follows_a_new_dataset.py`). **+ New Dataset** makes another dataset, so the bar of the dataset open before gives way to that empty place as soon as New Dataset opens: the standards and the *From a repository* box were drawn under the open dataset's name, beside its **Import file**, which replaces that dataset's records (`tests/test_ui/test_new_dataset_leaves_the_open_dataset_selenium.py`).

A control MUST say what it takes. The Datasets page's **Import file** saves a dataset file as a new dataset, and the dataset toolbar's **Import file** replaces the open dataset's records with those of a dataset file or a workbook, which its title says; a record is pulled from a repository by its accession under **+ New Dataset**, *From a repository*, which the empty Datasets page names. Both buttons read *Import*, and a reader looking for a repository pull opened a file chooser (`tests/test_ui/test_import_controls_say_what_they_take.py`). An ontology field says how it is searched, *Type a word, then Tab to search*, and the search dialog looks for the word typed in the field when it is not a term identifier: the field read *Search ontology terms...*, although typing in it searches nothing, and the dialog showed the typed word as a chosen term beside an empty search box (`tests/test_ui/test_a_word_typed_in_an_ontology_field_is_searched_selenium.py`). An entity's type is shown as its profile spells it: the dataset's record list drew it in capitals, so *SampleAttribute* read *SAMPLEATTRIBUTE* (`tests/test_ui/test_entity_types_read_as_spelled_selenium.py`).

The Spec Builder's header MUST show the specification's current name and whether it holds unsaved changes. Both were drawn on page load only: the name typed under **Apply** did not appear, and the unsaved mark (`*`) stayed after **Save**. Every write the editor sends that succeeds raises `specChanged`, and the header asks for itself again (`/spec-builder/status`). **Apply**, in the **Profile** tab and in the entity panel, confirms with *Applied*: it said *Saved* while the header marked the specification unsaved (`tests/test_ui/test_apply_says_applied.py`). **Save** MUST answer with the specification's display name and version, *Saved Pot trial 1.1*: it named the file's full path, which a person does not need and which carries the account name into every screenshot. A version saved again MUST reach a dataset open on it at once: the open dataset is reopened under the saved specification, where its records kept the specification they were opened with until the application was restarted, and a new field stayed off its forms and tables (`tests/test_ui/test_a_saved_specification_reaches_the_open_dataset.py`).

The Spec Builder's controls MUST stay usable at a window width of 1400 px. The entity panel lies over the diagram's toolbar; while it is open, the toolbar's buttons wrap beside it, because **Save** was underneath it. A field of the entity panel opens with a click on its row or with Enter on its name, which is a button; the row opened on a click only (`tests/test_ui/test_a_field_opens_from_the_keyboard_selenium.py`). On the start page, a built-in specification's card under **Clone Template** keeps its name on one line, and its version buttons wrap below the name when they do not fit beside it: the five versions of *SEEK-ready template (ISA)* squeezed its name into a column one word wide (`tests/test_ui/test_the_builder_start_page_selenium.py`).

A rule opens in the rule dialog, whether it is added with **+ Add** or clicked in the list; a refusal to save it is shown in the dialog, and a saved rule closes it and says *Rule saved* in the page's notifications, which fade like every confirmation; it was a line above the rules list that stayed until the list was next drawn (`tests/test_ui/test_a_saved_rule_is_confirmed_as_a_notification.py`). The added rule's form was drawn into the sidebar, a third of the dialog's width. The dialog has one control per rule setting: List Cardinality, Uniqueness and Reference Integrity each had a **Field** box named `field`, a browser sends every box of a form, and the server kept the last, so a Uniqueness or List Cardinality rule was saved without its field and never fired (`tests/test_ui/test_a_rule_form_sends_each_setting_once.py`). Each section of settings names the rule types it belongs to (`data-types`); the section of another type is hidden and its controls disabled, so only what is shown is sent.

A notification MUST behave the same on every page: an error or a warning stays until it is closed, a success or an info fades after five seconds. One script, `static/js/notifications.js`, arms every notification that enters `#notification-container`; every page metaseed serves loads it, and a host that embeds the Spec Builder's editor loads it too. The Explorer and the Spec Builder each carried their own copy, which removed an error after five seconds (`tests/test_ui/test_notifications_have_one_script.py`).

A field's note MUST open from the mouse, the keyboard and a touch screen alike: when the pointer rests on the field's label or column heading, when that label or heading is tapped, and when the field's input or a cell of the column receives focus from the keyboard; **Esc** closes it. The input it opened for is described by the note (`aria-describedby`) while it is open. It opened only on hover, which a keyboard or a touch screen cannot do (`tests/test_ui/test_a_field_note_opens_without_a_mouse_selenium.py`).

The answer to a request the page sends in the background MUST be shown when the server refuses it. htmx, which sends these requests, discards an answer with an error status (4xx or 5xx), so a refusal with a reason said nothing: a publish the hub refused for an ORCID iD, a draft specification or validation problems left the dialog unchanged, and an import from a page left open on another dataset did nothing. An HTML answer is now put where the request would have put its answer; any other answer's message (a JSON `detail`, or the text) appears as an error notification. A sign-in the hub asks for (401) is left to the hub's own redirect, and a repeated message is shown once (`tests/test_ui/test_a_refused_request_says_why_selenium.py`).

The dataset graph's **Hierarchical** layout MUST fit a wide tree into its panel: the records a parent holds that hold nothing stand in one stack beside the subtrees, five to a column, since a row of every record a parent held drew the MIAPPE example's study 28 records wide, fitted at a tenth of its size (`tests/test_ui/test_tree_layout_follows_containment_selenium.py`). The controls of the free layout MUST be disabled while the tree is shown: **Start Physics** pulled the records out of the tree (`tests/test_ui/test_tree_layout_follows_containment_selenium.py`).

A control MUST NOT be shown only while the mouse rests over it: a keyboard or a touch screen cannot hover. The dataset card's **Push to hub** and **Delete** were drawn transparent until the pointer moved over the card. `tests/test_ui/test_no_control_appears_only_on_hover.py` fails on a style sheet rule that reveals an element on `:hover` alone. A control MUST stay readable while the pointer rests on it: the secondary buttons' hover rule gave a pressed **List** or **Graph** toggle its light background behind the toggle's light label, and the pressed button went blank (`tests/test_ui/test_a_pressed_toggle_stays_readable_under_the_pointer_selenium.py`).

A message from a request that reloads the page MUST be shown after the reload. A push or pull with the hub drew its outcome and reloaded the page 1.2 seconds later, which removed it; a pull that saved the hub's copy beside a differing local dataset, under another name, said so only in that moment. The outcome is now a notification that the page keeps across the reload (`tests/test_ui/test_hub_routes.py`); the copy saved beside is a warning, which stays until it is closed.

## Saving rows in the web interface

A form's **Save** MUST answer *Saved* only when every row it holds is stored and the dataset is written. A row added in a table, and the rows added inside it at any depth, are stored as records under their parent; a row that does not validate is kept in its table, marked, and the save answers *Not saved* with the row's label, the field's label and the reason, for example *Not saved: Sample S1: Depth cm: Input should be greater than or equal to 0*. The record's own **Save** listed a refused row among the record's gaps, as *Saved draft Survey: North field (incomplete — Sample: Input should be greater than or equal to 0)*, which read as saved and named neither the row nor the field (`tests/test_ui/test_a_refused_row_is_named_as_not_saved.py`). Blank cells and bookkeeping keys are dropped from a row and from every row inside it before it is checked (`metaseed.forms.row_values`). A cell of a field that holds a list of plain values MUST hold the values separated by commas, as a workbook cell does: the table shows a stored list that way and stores the cell's text as the list, through `metaseed.cell_text`, which the workbook's export and import use too. The table stored the text, and **Save** refused every such row with *Input should be a valid list*, whatever was typed (`tests/test_ui/test_a_list_typed_in_a_table_cell_is_stored.py`). The answer to a record's **Save** MUST appear below the form's buttons, where **Validate** answers, and the page MUST keep its position when the form is redrawn: the answer was drawn above the form, out of the window when **Save** was pressed below a long record's fields, and the browser's scroll anchoring could carry the window to the bottom of the page on the redraw, so a *Not saved* row went unseen (`tests/test_ui/test_a_save_is_answered_beside_its_button_selenium.py`). `tests/test_ui/test_a_nested_row_is_edited_in_the_browser_selenium.py` walks a Study row and an ObservationUnit row inside it to the dataset file (#844). A record's **Save** MUST store every value the person did not change exactly as it was stored. A text value that holds a line break is drawn in a box of several lines, which keeps it (`partials/text_value.html`, which the hub's form draws its text values with too). A one-line text box drops the line breaks of its value, so changing a record's title and saving it stored its description without its line breaks, and the history named the person who saved as the author of that change (`tests/test_ui/test_a_saved_record_keeps_its_line_breaks_selenium.py`, #912). A form with typed values that are not saved MUST ask before anything replaces it or the page is left; the person chooses to stay or to discard them (#845). The form a **Save** draws again MUST be the form the record opened with, its breadcrumb included: it was built apart, and an Assay opened under its Study read *Entities > Assay: Leaf RNA-seq* once saved (`tests/test_ui/test_a_saved_record_keeps_its_breadcrumb.py`). The answer MUST name the record by its values as saved: an Investigation renamed from *Pot trial 2026* to *Pot trial 2026 (1.1)* was confirmed as *Saved Investigation: Pot trial 2026* (`tests/test_ui/test_save_names_the_record_as_saved.py`). A table cell clicked open MUST stay open while its input has the focus, and close when the focus moves elsewhere: a cell closed 100 ms after its input lost the focus whether or not the focus had come back, so a cell clicked open just after another control had the focus could close before the first keystroke (`tests/test_ui/test_a_cell_focused_again_stays_open_selenium.py`).

## Upgrading a dataset to a newer version

A dataset MUST be able to move to a newer installed version of its profile, in place and under its name. A specification whose ISA Templates are on a SEEK changes only under a new version, because SEEK keeps an installed Template when its file is uploaded again, and the Spec Builder refuses to save, under a version a saved dataset uses, a change that could make its records fail; without an upgrade, a dataset stayed on the old version.

- The dataset toolbar MUST offer **Upgrade to v<version>** while an installed version of the dataset's profile is newer, in numeric order, than the dataset's; it offers the newest.
- The button MUST first show what the upgrade changes for this dataset: each field whose values the newer version has no field for, with the number of values, which the upgrade drops; and the number of records that will not pass the newer version's checks, which keep their values and are named by **Validate** afterwards.
- A record whose type the newer version lacks, or that sits in a field of its parent that the newer version lacks, MUST block the upgrade, named with its type and count, since whole records would be lost.
- **Upgrade** MUST change the dataset's version, drop the values it listed, save the dataset under its name and reopen it under the newer version. It upgrades the dataset as last saved: a row typed into a table and not yet stored with the record's **Save** is not part of it.
- `metaseed dataset upgrade <name>` MUST report the same changes for the newest version, or for `--to <version>`, and write them only with `--apply`.

`metaseed.upgrade` holds the one implementation, which the web interface and the command line call (`tests/test_upgrade.py`, `tests/test_ui/test_a_dataset_is_upgraded_in_place.py`).

## Storage and ports

The core is pure and depends on injectable ports rather than a fixed backend. The
default adapters (`JsonStorage`, `YamlStorage`, the in-memory and file entity
repositories) cover single-user and file-based use; a consumer such as
metaseed-hub injects its own database-backed adapters without forking the core.
The storage contract is documented in [Storage](../api/storage.md).

## Comparing a dataset with its hub copy

A push plan and a pull compare a local dataset with a hub dataset as multisets of entities. Both sides MUST be in the form the library writes a saved dataset in: a hub dataset stored as a tree is read with `MetaseedClient.load` and written with `MetaseedClient.serialize`, so a parent link has one encoding on both sides. A parent is named by its identifier where that value is unique within its type and by record id otherwise; reading the tree with a second flattener named every parent by record id, and an unchanged dataset planned as changed (#824). Reading a tree needs the dataset's profile; counting its entities for the pull list does not. A pull of a dataset whose profile is not installed MUST be refused before anything is saved, naming the profile and version. The web interface and the CLI pull through one library function, `metaseed.hub.sync.pull_dataset`.

## Supported standards

Standards ship as installed profiles; repository adapters that import from or
export to an upstream system are optional extras (`metaseed[ena]`,
`metaseed[pride]`, `metaseed[metabolights]`, `metaseed[brapi]`, `metaseed[seek]`,
`metaseed[dcat]`). An adapter is a pure mapper/writer and MUST import without
pulling in the web framework. Per-adapter scope and caveats are documented under
[Architecture › Integration Adapters](../architecture/integration-adapters.md).

An installed adapter can be disabled for one instance (`metaseed plugin disable`, or the toggle on the Plugins page). A disabled adapter MUST contribute nothing in any host: its imports, exports and checks are neither offered nor run by the web interface, the MCP server or the command line, and its pages and command groups are hidden. Every host asks the adapter lookup (`metaseed.adapters.actions_for_profile`, `import_action_for_profile`, `importable_profiles`, `fetch_record`) with its enable switch; `tests/test_a_disabled_adapter_offers_nothing.py` fails when a host calls the lookup without it.

An adapter that declares a page of its own (`AdapterInfo.action_path`, such as FAIRDOM-SEEK's) MUST be reachable from the open dataset's toolbar once it is enabled and configured, and MUST NOT be linked there while it is disabled (`tests/test_ui/test_the_toolbar_leads_to_a_plugin_s_page.py`).
