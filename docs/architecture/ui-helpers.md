# UI Helper Modules

The UI layer is organized into focused helper modules that handle specific concerns. This separation improves testability and reduces coupling in the route handlers. The submodules live under the `metaseed.ui.helpers` package, whose `__init__` re-exports their public functions for convenient access.

```mermaid
graph TD
    Routes[Route Handlers] --> H[metaseed.ui.helpers]
    H --> EH[metaseed.session.nested_items]
    H --> TH[table_helpers]
    H --> NH[navigation_helpers]
    H --> FC[FormContext<br/>from metaseed.forms]

    EH --> State[AppState]
    TH --> State
    NH --> State
    FC --> State
```

## Form rendering

Form rendering context and value collection are exposed through the `metaseed.ui.helpers` package.

### FormContext

Dataclass that encapsulates form rendering state, reducing parameter counts in template rendering. It is defined in `metaseed.forms` and re-exported from `metaseed.ui.helpers`.

```python
from metaseed.ui.helpers import FormContext

ctx = FormContext(
    entity_type="Study",
    schema=client.get_entity_schema("Study"),
    values={"title": "My Study"},
    node_id="abc123",  # None for create forms
)

# Access field categories; each field is in exactly one
required = ctx.get_required_fields()  # required, not holding entities
optional = ctx.get_optional_fields()  # optional, not holding entities
nested = ctx.get_nested_fields()      # holding entities, required or not
```

A field that holds entities, a list of entities or a single entity, is rendered once: as its table under Related Entities, whose header marks the field required and a single-entity field as holding exactly one. A single-entity table offers no second row, and the add-row route refuses one ([ADR 006](decisions/006-relationships-are-recorded-edges.md)).

### Dataset toolbar

The open dataset's toolbar (Validate, List, Graph, the exports, Import file) is one partial, `partials/dataset_toolbar.html`, shown on the dataset page and above every record form, so the graph can be switched on beside the record being edited. The form's first crumb, **Entities**, returns to the open dataset's page, `/dataset/<name>/edit`. **New Dataset** opens the first record's form without a page load. Its answer raises `datasetOpened`; the page's empty slot (`partials/dataset_bar_slot.html`), or the toolbar of the dataset open before, then asks `/dataset-bar` and is replaced by the answer: the window title for the new dataset, which htmx sets, and the empty slot again, since a dataset without a record has nothing to validate or export. The slot asks again on `entityCreated`, and from the first record on the answer is the toolbar. A toolbar of the same dataset is not redrawn when a record is added, so the List and Graph switches keep their state. The bar of the dataset open before stayed, so the second dataset's form sat under the first one's name and the window kept the title *Datasets*. The empty slot is a row of the page grid of its own, of no height, like the toolbar it becomes (`.layout:has(> #dataset-bar-slot)` in `style-base.css`): in the row that fills the screen it pushed the Datasets page and the name step below an empty band as tall as the free space. A plugin that declares an action page (`AdapterInfo.action_path`, such as FAIRDOM-SEEK's `/seek`) gets a link to it in the toolbar once it is enabled and configured on the Plugins page (`adapter_pages` in `ui/routes/core.py`), as its exports get buttons; the SEEK page was reachable only from the Plugins page. An export that writes one file (`GET /export/adapter/<key>`) downloads as that file, named after the dataset and with the media type of its suffix; one that writes several downloads as a zip of them (#480). The toolbar's **Import** (`POST /dataset/{name}/import`) replaces the open dataset's records with those of a dataset file (`.json`) or an exported workbook (`.xlsx`) and saves the dataset under its name; a file of another profile or profile version is refused. **Import** on the dataset list (`POST /import`) saves a dataset file as a new dataset, named after the file (`-2`, `-3` appended when the name is taken), and opens it; a workbook is refused there, because it does not record its profile. Either way a file that cannot be imported leaves every dataset as it was: before, the import replaced the session without saving, and the next edit wrote it over the dataset that was open.

### Page titles

`base.html` titles a page `<name> - Metaseed` from `page_title`, and marks the navigation bar's section from `nav_section` (`datasets`, `spec-builder`, `explorer` or `plugins`; `datasets` when unset). A page that extends `base.html` sets both at its top, outside any block (`{% set page_title = "Plugins" %}`), where Jinja runs the assignment before the layout; a route that renders `base.html` itself passes them in the context: the dataset page its dataset's name, the Datasets page *Datasets*, the graph window *Graph of <name>*. The pages with a layout of their own (the Explorer, the Spec Builder's pages) write their title in it. `tests/test_ui/test_every_page_names_itself.py` requests each page and fails on a title that does not name it, on two pages with the same title, and on a marked section that is not the page's.

### Choosing a standard

**New Dataset** lists the installed standards from `metaseed.web.standards.standard_choices()`: for each profile its display name, description and root entity, its versions newest first in numeric order, `latest_version`, and `example_versions`, the versions that ship an example. The cards draw each standard's versions with the macro `version_choices` in `components/version_choices.html`: the latest version first, the earlier ones under **Older versions**, and the page supplies each version's buttons through the macro's `caller`. metaseed-hub draws its New Dataset cards from the same function and macro, with its own buttons. The hub listed the standards with code of its own, offered one version dropdown marked *(latest)*, and showed **With Example** for whichever version was chosen when only the latest had an example. `tests/test_ui/test_new_dataset_offers_each_version_s_example.py` fails when a version without an example offers one or a version with one does not.

### Naming a profile

A page names a profile by its display name, the one **New Dataset** lists: *SEEK-ready template (ISA)*, not `seek-ready-template`. `metaseed.web.standards.profile_display_name(name, version)` gives that version's display name, else the latest version's, else the name itself for a profile this installation does not have, such as a record pulled from metaseed-hub; it is a global of the templates the core and its plugins render. The welcome line, the dataset cards, the dataset toolbar, the hub's pull list and the FAIRDOM-SEEK page printed the code name, so a profile named *Pot trial* in the Spec Builder read `pot-trial` everywhere else. The code name stays in the Spec Builder, whose **Name** field holds it. `tests/test_ui/test_pages_name_a_profile_by_its_display_name.py` fails on a template that prints a profile's code name as text.

### Editing a row's record

A table under Related Entities lists the records stored as children of the open record in that field. A record can also carry a copy of its children embedded in its own data, from a nested document or a dataset saved before its children were stored as records of their own; `get_nested_items_for_edit` uses that copy only for a field with no stored child records, as the Excel export does. A copy shown next to the records it duplicates showed values the records no longer held: a renamed Source kept its old name in the Study's table.

A table's heading counts its rows. **+ Add** answers with the new row alone; deleting a row answers with all the table's rows rendered again (`partials/inline_table_rows.html`, `partials/table_rows.html`, the same partials the tables render their bodies with), because a delete renumbers the rows after it on the server. A row used to be removed in the page alone, and the rows after it kept their old numbers: the next delete or cell edit on one of them reached its neighbour or nothing, so a row the person had deleted stayed in the dataset. After either answer the page counts the rows again and shows or hides the empty-table line (`static/js/table-edit.js`).

Every page drawn with a dataset open takes the toolbar's facts from `dataset_bar_context` (`ui/routes/core.py`): the dataset page, `/dataset-bar` and the **Datasets** page. The Datasets page used to pass the name alone, and its bar read *- 0 root entities*, with no standard or version and without the profile's exports.

Notifications go into `#notification-container`, which is drawn above every panel and dialog (`z-index: 3000`; panels and dialogs use 1000 to 1002, tooltips 2000): it shared the validation panel's 1000, and the panel, later in the page, covered an import error. `static/js/notifications.js` arms each one that enters the container, however it arrived (a swap, an out-of-band swap, `showNotification` or a script's own insertion; it watches the page with a `MutationObserver`, since an out-of-band swap replaces the container itself): an error or a warning gets a close button and stays, since each names something to act on; a success or an info fades after five seconds. It is the only definition of `showNotification`: every page that holds `#notification-container` loads it, the dataset pages, the Explorer and the Spec Builder's pages, and a host that embeds the Spec Builder's editor loads it too (the editor's frame documents the host's part). The Explorer defined its own `showNotification`, and the Spec Builder's **Save** its own timer, and both removed an error after five seconds; `tests/test_ui/test_notifications_have_one_script.py` fails on a second definition and on a page with the container that does not load the script. A response that leaves the page, by `HX-Redirect` or the `refreshPage` trigger, has its notifications kept in `sessionStorage` as kind and text and shown by the next page: **Import** answered with its message and reloaded the page in the same response, so the message, with the parent links the import had replaced, was gone before it could be read, and **Import** on the dataset list redirected without drawing it at all. The hub panel's push and pull answer the same way when they reload the page; they drew their outcome and reloaded it on a 1.2-second timer, which removed it.

A dialog is drawn light, as the page is: white, with the page's ink for text and the page's form controls. That holds for the dataset pages' `.dialog`, the lookup dialog and the Spec Builder's `.modal-dialog` (**New Entity** and the rule dialog). The Builder's were dark green, and in the rule dialog **Save Rule**, dark on dark, and the close button barely showed; the hub had already drawn them light with styles of its own. The YAML preview keeps its dark code view. `tests/test_ui/test_dialogs_are_drawn_light.py` is the gate. The note *Cloned from <specification> v<version>* beside the diagram's entity count is written in the page's muted ink, as the count is; it was ivory on the light toolbar and could not be read (`tests/test_ui/test_the_builder_start_page_selenium.py`).

htmx discards an answer with an error status, so `notifications.js` shows it instead: on `htmx:beforeSwap` an HTML answer with a 4xx status other than 401 is swapped where a success would have gone (the route wrote it for that place, as the hub's publish dialog does), and on `htmx:responseError` any other refused answer becomes an error notification, from a JSON `detail` or `error`, else the answer's text, else its status. A message already showing is not added twice, so a polling request that keeps failing shows one notice. 401 is left alone: the hub answers it by sending the browser to sign in. Before this, every refusal written as HTML with a 4xx status, and every `HTTPException` an htmx request met, said nothing (`tests/test_ui/test_a_refused_request_says_why_selenium.py`).

`GET /api/validate` answers each failing record with its `id`, `entity_type` and `label`, and each error with its `field`, its `field_label` (the field's `display_label` in the record's schema, the field name itself for a name the schema does not hold, such as a rule's) and its `message`. The validation panel (`validateDataset` in `static/js/core.js`) shows the label and makes each record's name a button that opens the record's form in `#main`.

An element id in `base.html` is not used again by a partial rendered into it, except by an element that replaces it out of band (`hx-swap-oob`). The record form's own validation result was `#validation-results`, the id of the dataset's validation panel, so **Validate** in the dataset bar wrote its result below the form's buttons and left the panel empty; the form's is now `#record-validation-results`. `tests/test_ui/test_page_ids_are_not_repeated.py` is the gate.

A count is written with its noun in the number it needs (*1 item*, *2 items*): by the macro `count` in `components/count.html` in a template, by `countOf` in `static/js/core.js` in a script, and by `metaseed.wording.count_of` in a Python message, which the web interface, the command line and the API all show (*Imported 1 entity into test-wheat-trial*, not *1 entities*). `tests/test_ui/test_counts_agree_with_their_noun.py` fails on a count followed by a fixed plural or a bracketed one (*2 rule(s)*, *1 study(ies)*) in a template, a script or a Python message of the core or of a plugin under `packages/`; a plugin is released with the core it pins, so its templates can call the macro. Log lines keep their `%d` formatting, which the logging module fills only when the line is written.

Every row has an **Edit** button. A row with a stored record (`_node_id`) opens that record in its own form. A row added with **+ Add** has no stored record yet; its **Edit** opens the row in the nested form (`/nested/<parent>/<field>/<row>`). Saving the nested form stores the row as a record and writes the dataset, as the open record's own **Save** does; the confirmation appears only after the write. A save that reported success while only the session held the row lost the record when the session ended (#356). A row's own rows are stored the same way, at any depth: a Study row holding ObservationUnit rows becomes a Study record with an ObservationUnit record under it, and the rows of a field the Study does not own are stored in the Study record itself. Every level is read through `row_values`. A save that leaves a row unstored, because the row does not validate, answers *Not saved* with the reason, not *Saved*. The Study row once carried its new unit's blank cells to the Study model, which refused it, and the form still said *Saved*; the unit was never stored (#844).

A form holds what is typed into it until it is saved: opening one of its rows, going back, following the breadcrumb or choosing another record replaces the form, and the typed values with it. So a record form or a nested form that has been typed into and not saved asks first (`static/js/unsaved-form.js`, on every form marked `data-unsaved-warning`): a request that would replace the form (htmx's `htmx:confirm`, whose target holds the form) waits for *This form has changes that are not saved. Leave it and lose them?*, and leaving the page asks through the browser's own `beforeunload` prompt. Saving is not leaving: the form's own requests, a cell of its inline tables (which saves itself) and **+ Add** (which replaces only its table) do not ask. Before the warning, a title typed into a Study row's form was gone after opening one of its ObservationUnit rows and coming back (#845).

The nested forms stack: from a Study row of the open Investigation into one of that Study's ObservationUnit rows, and so on. The rows of the open record are `current_nested_items`; the row a form at depth k edits is in the rows of the form at depth k-1 (`nested_row`, in `ui/helpers/table_helpers.py`). Every route that reads the row a nested form edits takes it from there: saving folds each level's edits into that row, and **+ Add** in a nested form's table fills the new row's reference to its parent (a Sample's `observation_unit_id`) from it. **+ Add** once read every row from `current_nested_items`, so a row added two levels down got an empty parent reference (#744). Saving a nested form (`POST /nested/<parent>/<field>/<idx>`) saves the form at the top of the stack, so it finds the row in the rows that form sits in (`form_rows(state, depth)`, which `nested_row` reads too); a request that does not name the open form is refused with 404. Opening a row of the shown form's table (`GET` on the same path) and the table routes read the shown form's own rows instead (`get_items_store`). Saving once resolved its row like opening, by the parent type, and a form two levels down answered 404 "Row not found" (#828).

### Allowed values

A field with allowed values is a dropdown in the entity form and in the cells of the local tables (the nested-list table and the inline tables of a form), as its column is in the exported workbook. The values are `FieldSpec.allowed_values()`, the field's `constraints.enum` (the Spec Builder's *Allowed Values*). A field with suggested values, its `options` (the Spec Builder's *Suggested Values*), is a text box that lists them as you type (a `<datalist>`) and accepts any other value; a field with both is a dropdown of the allowed values. `FieldSpec.describe()` reports the two as `allowed_values` and `options`, and every reader takes them from there; `tests/test_allowed_values_have_one_source.py` fails when code reads `options` as allowed values or a dataset template reads `constraints.enum` itself (#776). The dropdown's first choice is empty; on a required field the form cannot be sent with it, so a new record never takes the first value without the user choosing it. A stored value outside the list stays selected and is marked *not allowed*, so opening and saving a record does not drop it. `get_table_column_info` passes a column's allowed values as `column_allowed` and its suggestions as `column_suggestions`, and both row templates render the same controls. In a table, Tab, Enter and Ctrl+arrow move between cells as they do from a text cell (in the nested-list table and in a form's inline tables alike: `table-edit.js` takes the table and its rows from the active cell, and a block pasted from a spreadsheet fills the cells of that table, #602, and the route's answer, which counts the cells it changed (*Pasted 2 cells*), is shown as a notification; the script triggered an event no code listened to, so a paste said nothing, and a refused one left its values in the cells unsaved without a word), the plain arrow keys change the choice, and a value pasted from a spreadsheet that is not in the list is kept and marked rather than dropped (#539). The inline tables (the Related Entities section, `partials/related_entities.html`) are rendered after the entity form's `</form>`, not inside it; each cell saves through its own endpoint. Inside the form, a row's inputs share names with the form's own fields and with the other rows: htmx adds the enclosing form's inputs to a cell's POST, so editing a row stored the last row's values in it, and saving the form stored the last row's values in the parent (#604). `tests/test_ui/test_inline_tables_are_outside_the_form.py` fails when an inline-table input is rendered inside the form. A row is added with every cell blank, and a blank cell is an absent value: Save and Validate both read a row through `metaseed.forms.row_values`, which drops the row's bookkeeping keys (`_idx`) and its blank cells, so Validate does not report an optional cell the user left empty while Save accepts the row (#668). Saving the rows stores each one as a child record of the open record: a row that carries the id of a stored record updates that record, and a new row whose `alias` or `unique_id` matches one of the open record's own children updates that child. A row never updates a record under another parent; a new row whose identifier a record elsewhere in the dataset already uses becomes a new child of the open record. That holds for the fields the record owns (`owns: true` in the profile; every nested field of a profile that marks none). A nested field it does not own holds values embedded in the record, as an ISA Study's `unit_categories` holds OntologyAnnotation values: its rows are stored in the record itself, not as records of their own. Stored as records, they sat in no field of the Study, so the table no longer found them and a saved row vanished (#676).

### Field notes

Hovering over a field's label in the entity form, required or optional, opens its note: the description, whether it is required, its type, an example, and its pattern, length or range, allowed values and the validation rules that name it. `field_notes(client, entity_type)` in `metaseed.web.tables` builds the notes for one entity type from `heading_note`, the builder the exported Excel headings use, so the form and the workbook describe a field in the same words. The label carries the note as `data-note`; `static/js/field-notes.js` draws it in one box attached to the page body, which stays open while the pointer is on it so a long note can be scrolled. A note opens without a mouse too: tapping a label or a heading opens it (the tap's own `mousedown` closed it again), and focus that arrives from the keyboard opens the note of the label of the focused input, or of the heading of the focused cell's column, placed below the input so the label stays readable. A click into an input does not open it, since the pointer already can. While it is open for an input, the input's `aria-describedby` names the box, so a screen reader reads the note; **Esc**, moving the focus away, scrolling and a click elsewhere close it. metaseed-hub loads the same script and builds its notes with the same function.

| Property | Description |
|----------|-------------|
| `is_edit` | True if editing existing entity |
| `description` | Entity description from spec |
| `ontology_term` | Ontology term from spec |

### Functions

| Function | Purpose |
|----------|---------|
| `collect_form_values(form_data, schema)` | Extract typed values from form submission, each through `form_value`, the one reading of a submitted value, which the row forms and the hub's forms call too; a `list` of any value type is split into one item per line; an `integer` or `float` value that does not parse is kept as typed, so the model reports it on the field and the save is an incomplete draft. Left out, it erased the stored value on an edit while the page said Saved (#833) |
| `form_field_groups(fields)` | Split fields into `required_fields`, `optional_fields` and `nested_fields`, each field in one; the form routes use only this |
| `filter_fields(fields, ...)` | Filter field list by required/nested criteria (in `metaseed.forms`) |
| `get_field_data(schema)` | The fields of an `EntitySchema` as dictionaries for template rendering |
| `is_nested_field(field)` | Check if field dict represents nested entity: `entity`, or `list` whose `items` is not a value type in `PRIMITIVE_TYPES` |
| `format_validation_errors(e)` | Convert ValidationError to user-friendly messages |

## metaseed.session.nested_items

Handles entity traversal and nested item extraction. It is part of the editing session (ADR 009), since the dataset manager reconciles an open form's rows with it on a reload; `metaseed.ui.helpers` re-exports its functions for the routes.

### Functions

| Function | Purpose |
|----------|---------|
| `to_dict(item)` | A copy of a record's mapping; None for anything else |
| `walk_nested_entities(data, entity_type, client)` | Recursively traverse nested entities, yielding (type, data) tuples |
| `extract_nested_items(record, schema)` | The nested fields of a record's values, by field |
| `collect_entities_by_type(state)` | Collect all entities (root and nested) organized by type |

### Example: Walking Nested Entities

```python
from metaseed.session.nested_items import walk_nested_entities

investigation_data = {
    "unique_id": "INV-1",
    "studies": [
        {"unique_id": "STU-1", "observation_units": [...]}
    ]
}

for entity_type, data in walk_nested_entities(investigation_data, "Investigation", client):
    print(f"{entity_type}: {data.get('unique_id')}")
# Output:
# Study: STU-1
# ObservationUnit: ...
```

## The inline tables (`metaseed.web.tables`)

A record's form shows each nested field as a table under **Related Entities**. The table's context is built by `metaseed.web.tables`, a reusable element that metaseed's editor and metaseed-hub both use; each passes its own rows ([ADR 013](decisions/013-inline-tables-take-their-rows-from-the-host.md)). metaseed's editor passes the rows held in the session until **Save** (`AppState.current_nested_items`, or a nested form's rows); the hub passes the record's stored children (`stored_rows`), whose cells save themselves.

| Function | Purpose |
|----------|---------|
| `build_inline_tables(client, entity_type, rows_by_field)` | One table per field named in `rows_by_field`, with the rows given for it |
| `inline_table(client, parent_entity_type, field_name, rows)` | One field's table: `kind` is `"values"` for a list of plain values, `"entities"` otherwise; `required`, `single` (ADR 006), and `error` for an item type the profile does not define |
| `values_table(field_name, item_type, rows)` | The table of a list of plain values: one `value` column of the item type |
| `table_columns(client, entity_type, parent_entity_type)` | The column metadata (below) |
| `table_rows(items)` | Rows from records (mappings) or values, each with its position `_idx`; a plain value becomes `{"value": ...}` |
| `stored_rows(parent, field_name, entity_type)` | Rows from the stored children of `parent` in one field, each with its node id `_node_id` |
| `reference_targets(client, entity_type)` | The reference columns of a type, with the entity and field each names |
| `get_parent_id_fields(client, entity_type, parent_entity_type)` | Of those, the columns naming the parent's type, by the field they target |
| `parent_reference_values(client, parent_entity_type, parent_data, entity_type)` | The values a new row takes for its columns naming the parent: each such column's target field, read from the parent |

| `field_notes(client, entity_type)` | The note each field's label and column heading show |

`MetaseedClient.profile_spec` is a copy of the whole profile on each read. `build_inline_tables` reads it once and passes it to each table as `spec=`, which `field_notes`, `table_columns` and `inline_table` also take; reading it for each table made opening a nested MIAPPE Study row three times slower. `tests/test_web/test_inline_tables.py` fails when a record's tables read it more than once.

`table_columns` returns:

| Key | Type | Description |
|-----|------|-------------|
| `columns` | `list[str]` | The fields that hold a value, required first; nested fields have tables of their own |
| `column_types` | `dict[str, str]` | Field type per column |
| `column_constraints` | `dict[str, dict]` | Constraints per column |
| `column_ontologies` | `dict[str, list[str]]` | The ontologies an `ontology_term` column searches, for the columns that name some |
| `column_allowed` | `dict[str, list]` | `FieldSpec.allowed_values()` of a string column: its cells are a dropdown |
| `column_suggestions` | `dict[str, list]` | A string column's suggested values (`options`) where it has no allowed values |
| `column_notes` | `dict[str, str]` | `field_notes` of the row type |
| `required_columns` | `list[str]` | Required fields |
| `reference_fields` | `dict[str, dict]` | `reference_targets` of the row type |
| `parent_id_fields` | `dict[str, str]` | The columns naming the parent's type, with the field they target |
| `has_nested_children` | `bool` | Whether the row type has nested fields |

The columns naming the parent are left out of a table under a record, the inline tables of a form and the nested-list table alike: every row's value is the record the page is about, which the page already names (owner, 2026-12-29). A row keeps their values, a new row gets them from the parent (`parent_reference_values`), and the row's own form shows them read-only, marked *auto*. The cell, bulk-edit and paste routes refuse to write them (`_writable_fields` in `ui/routes/table.py`): a written value would move the row to another parent. They are the record's parent links ([The field naming a record's parent](../specification/system-specification.md#the-field-naming-a-records-parent)): the single-valued reference columns whose target is the parent's type, not the columns of some name. A child naming its Study in `study_ref` is read as one naming it in `study_id`, and a list such as MIAPPE's `Event.observation_unit_ids` stays editable. The hub took the name `<parent type>_id` and guessed a new row's parent reference from the parent's `unique_id`, `id`, `identifier` or `name` (#397).

A table is named by its field's label, `EntitySchema.field_label` (the field's `display_label`, or the name itself for one the schema does not hold): in the inline table's heading, and in the full-page table's heading and breadcrumb (`field_label` in `table_context`). The validation panel's `field_label` comes from the same method.

`POST /entity` creates a root record from the new-record form and takes no parent. A child is a row of its parent's table: the parent's save (`PUT /entity/{node_id}`, `materialize_nested_children`) stores each new row as a record in the table's field, which a parent holding the type in several fields needs (ADR 006).

Each child field of a record has an inline table with its own **+ Add**, which appends a row to that named field (ADR 006); its **Edit** opens the row's whole form. The form has no second add button per field: the **Add child entity** buttons below the tables, and the `GET /form/child/...` form they opened, were removed on 2026-12-29 because across the 21 shipped profile versions every one of the 317 child fields has a table, so each button repeated a **+ Add** (owner's decision).

A column's allowed values include a validation rule's `enum` on its field, because every profile gets a rule's `enum`, `pattern`, `minimum` and `maximum` copied onto the field the rule names, loaded or passed in memory (#876); no table reads a rule. A note is built from the profile however it was given (`client.profile_spec`); the notes once read only a spec passed in memory, and those of metaseed's own MIAPPE form, loaded by name, left out the profile's rules on 61 fields.

## table_helpers

What is metaseed's own about its tables: where a form's rows are, and the nested-list table's page.

| Function | Purpose |
|----------|---------|
| `get_items_store(state, parent_type, field_name)` | The rows of the shown form's table: the top nested form's rows when it is `parent_type`, else the open record's |
| `form_rows(state, depth)` | The rows the nested form at `depth` sits in: the form above it's, or the open record's at depth 0 |
| `nested_row(state, depth)` | The row the nested form at `depth` edits |
| `editor_inline_tables(state, entity_type, items_source)` | The inline tables of metaseed's form: `build_inline_tables` with the session's rows, each row carrying the node id of its stored record when every row has one |
| `table_context(state, parent_type, field_name, items)` | The whole context `partials/table.html` renders with: `table_columns`, rows, breadcrumb and the nested-edit context |

### One table context

The nested-list table (`partials/table.html`) is rendered by three routes: opening it (`GET /table/...`), a bulk edit (`POST /table/.../bulk`) and **Save & Back** from a nested form (`POST /nested/...` with `_action=back`). All three take their context from `table_context`, so the table looks the same however it was reached: allowed-value columns are dropdowns, ontology and reference columns have their lookup, required columns are marked, the columns naming the parent are read-only, and **Back** returns to the nested form one level up. Save & Back once built a context of its own without the column metadata and the nested-edit context, so the table it showed had plain text cells, no required markers and a Back button to the root form (#822). `tests/test_ui/test_one_table_context.py` fails when a route renders the table with a context of its own.

## navigation_helpers

Handles breadcrumb building and reference field resolution.

### Functions

| Function | Purpose |
|----------|---------|
| `build_breadcrumb(state)` | Build breadcrumb navigation from nested edit stack |
| `build_ancestor_breadcrumb(state, node)` | Build breadcrumb from a node's containment chain (`parent_id` and `parent_field`, ADR 006), so an entity opened directly for editing still shows its ancestors and the field it sits in |
| `error_response(request, templates, message)` | Create error response with notification template |
| `get_parent_identifier(state, parent_type, target_field)` | Get parent entity's identifier value |

### Reference Field Resolution

A reference field names an entity by the value of another entity's field: `investigation_id: INV-1` names the Investigation whose `unique_id` is `INV-1`. Which fields are references, and what they target, is the client's answer, `EntitySchema.reference_fields` (`{field: (target_type, target_field)}`), read from the open profile through the session's `MetaseedClient`. The inline tables, the nested forms and `/api/reference-fields/{entity_type}` use it; the UI does not parse a profile's references itself or load the profile again from disk.

The lookup that fills a reference field, `/api/lookup/{entity_type}`, offers each entity of that type once, by the value of its type's identifier field (the field every shipped reference targets) and its label as `MetaseedClient.label_of` derives it. It does not guess the identifier from a list of usual names: a Darwin Core Occurrence keyed on `occurrenceID` or an ISA Assay keyed on `filename` is offered like a MIAPPE Study keyed on `unique_id`.

## Module Dependencies

```
session.nested_items (standalone)
table_helpers       --> metaseed.web.tables (columns, rows, the parent's reference fields)
metaseed.web.tables --> MetaseedClient (EntitySchema.reference_fields, parent_links)
```

`FormContext` is defined in `metaseed.forms` and re-exported from
`metaseed.ui.helpers`. The helper modules depend on `AppState` for session
state access.

## The stylesheet

Every page links one stylesheet, `static/css/style.css`, and its scripts by content hash, `style.css?h=<hash>`, the first 12 hex digits of the file's SHA-256, so a changed file gets a new address. `make stylesheet` (`scripts/stamp_stylesheet.py`, also the pre-commit hook of that name) writes the hashes into the templates' links with `metaseed.ui_assets.stamp_static_links`, after it has stamped `style.css`, whose own hash depends on its imports. The hash is written into the template rather than computed while rendering, so a page renders the same in any Jinja2 environment: a host's, or a plugin test's of its own, which the release runs against the new core when the plugin is held back. The links used to carry hand-kept numbers (`?v=108`): a change to a stylesheet part that left the number alone kept `style.css`, and with it the old imports, in the browser's cache, so the Datasets page still showed the empty band its fix had removed until the page was reloaded by force. A link written through `{{ static_url }}/` is stamped as one written through `/static/`: the Spec Builder's frame links its scripts that way, because a host serves metaseed's static files at an address of its own, and its links kept hand-kept numbers (`spec-builder.js?v=29`) that neither the stamp nor the gate saw. `tests/test_ui/test_one_stylesheet_version.py` fails on a static link in a template whose hash is stale. Every `var(--name)` without a fallback names a custom property the parts define (the palette, spacing and type in `:root` of `style-base.css`): a declaration naming an undefined one is dropped by the browser without a word, and twelve such names had left, among others, the validation panel with no background, so the page showed through it. `tests/test_ui/test_stylesheet_variables_are_defined.py` is the gate. The rules themselves are in parts beside it, `static/css/style-*.css`, each under the 1000-line limit; `style.css` holds only `@import` rules that load them in cascade order (#632). A browser keeps an unversioned file as long as its own heuristics allow, and a file installed from a wheel can carry a modification time decades old, so each import names its part with that part's content hash, `@import url("style-base.css?h=<hash>");`: a changed part gets a new address.

After editing a part, `make stylesheet` (`scripts/stamp_stylesheet.py`) writes the new hashes into `style.css`; the pre-commit hook of the same name runs it on every commit that changes a stylesheet. `tests/test_ui/test_stylesheet.py` fails while a hash is stale, while a part exists that `style.css` does not import, and while `style.css` holds a rule of its own.

`metaseed.ui_assets.stylesheet_text()` returns the parts in that order, joined: the text a browser applies. Tests that read rules, here and in metaseed-hub, read it through that function, so a rule moved from one part to another is still found.

## Data in the page

Every value that comes from data — a record's fields and label, a dataset or spec name, an entity or rule name, a validation message, an ontology term, a server's error text — reaches the page as text, never as markup or code. A dataset or spec arrives from other people (a hub pull, an import, a shared file), and the web interface sends no Content-Security-Policy, so markup in a value would run as script with every same-origin route the user can call (#722).

- Server-rendered HTML relies on Jinja's autoescaping. A Jinja value is never written into an inline event handler (`onclick="f('{{ name }}')"`): the browser decodes the escaped quote before it runs the handler. The value goes into a `data-*` attribute and the handler reads `this.dataset`. `tests/test_ui/test_data_is_text_in_the_page.py` fails on a `{{` inside an `on…=` attribute.
- A script that builds HTML escapes each value with `escapeHtml` from `static/js/escape.js`, which escapes `& < > " '` and so is safe in text and in a quoted attribute. It is the only definition; every page loads `escape.js` before its other scripts, and a host that serves metaseed's scripts (metaseed-hub serves `lookup.js`, `graph.js`, `explore-panel.js` and `ontology-autocomplete.js`) loads it before them too. A script never concatenates a value into an inline handler; the same test fails on one.
- A link built from data goes through `safeUrl`, which passes `http:`, `https:` and `mailto:` and refuses any other scheme (`javascript:`).
- A message that is only text is set with `textContent`.
- The page loads no script or stylesheet from another origin. htmx 1.9.12 and vis-network 9.1.9 are served from `static/vendor/` (versions, sources and licences in its `README.md`), so a changed file at a CDN cannot run in the page, the interface works without network access, and the hub's `script-src 'self'` policy admits it. `tests/test_ui/test_templates_need_no_eval.py` fails on a script or stylesheet from another origin in a template, and on a vendored file whose SHA-256 differs from the one its README records.

The same test also fails on a second definition of `escapeHtml`, on a page that loads a script before `escape.js`, and on a Jinja value in an inline script without `tojson`. In a browser it loads a record whose identifier is a script payload and opens the Validate panel, and it writes notes with `javascript:` and attribute-breaking links into the notes preview; it fails if a payload runs or a link keeps its script.
