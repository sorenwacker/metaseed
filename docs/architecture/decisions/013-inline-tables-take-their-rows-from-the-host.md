# ADR 013: The Inline Tables Are Metaseed's; Their Rows Come From the Host

## Status

Accepted (2026-12-23, metaseed-hub #397)

## Context

A record's form shows each nested field as a table under **Related Entities**. metaseed and metaseed-hub each built that table's context, and the two builders had drifted (comparison on metaseed-hub #397, 2026-12-23):

- **Where the rows come from.** metaseed's form edits rows held in the session (`AppState.current_nested_items`, or a nested form's rows) until **Save**. The hub's cells save themselves on blur, so its rows are the stored child records, each with its node id.
- **What only the hub did.** A table for a list of plain values (`list` of `string`); a single entity (`type: entity`) shown as one row that can be edited while empty; the column naming the parent shown greyed out; a validation rule's `enum` offered as a dropdown; an unknown item type reported in the table.
- **What only metaseed did.** Each column's constraints, whether the row type has nested children, the table's own `required` and `single` (ADR 006), and the context every route showing the table uses (#822).
- **The same, computed twice.** Column notes, allowed and suggested values, ontology and reference columns.
- **One rule, two answers.** metaseed takes the column naming the parent from `EntityHelper.reference_fields`: the columns whose reference targets the parent's type. The hub took the name `<parent type>_id` and guessed a new row's identifier and parent reference from the names `unique_id`, `id`, `identifier` and `name`. A profile whose child names its parent in `study_ref` was read one way by metaseed and another way by the hub.
- **A note without its rules.** metaseed's notes read `facade.profile_spec`, which is `None` for a profile loaded by name, so the notes of MIAPPE's form left out the profile's rules on 61 fields; the hub loaded the profile for its notes.

The hub's rule-enum dropdown was a symptom: a profile passed in memory did not get a rule's enum copied onto its field (#876). With that fixed, `FieldSpec.allowed_values()` holds the rule's values on every path, and no table reads a rule.

## Decision

The table's context is built once, by `metaseed.web.tables`, and the host passes the rows.

| Name | What it is |
|------|------------|
| `build_inline_tables(facade, entity_type, rows_by_field)` | One table per field named in `rows_by_field`, with the rows given for it. |
| `inline_table(facade, parent_entity_type, field_name, rows)` | One field's table: a list of plain values (`kind: "values"`) or of entities (`kind: "entities"`, with `single` when it holds exactly one), its column metadata, `required`, and an `error` for an item type the profile does not define. |
| `values_table(field_name, item_type, rows)` | The table of a list of plain values. |
| `table_columns(facade, entity_type, parent_entity_type)` | The column metadata: columns (required first), types, constraints, ontologies, allowed values, suggestions, notes, required columns, reference columns, the columns naming the parent (`parent_id_fields`), and whether the row type has nested children. |
| `table_rows(items)` | Rows from records or values, each with its position (`_idx`). |
| `stored_rows(parent, field_name, entity_type)` | Rows from a record's stored children of one field, each with its node id (`_node_id`). |
| `parent_reference_values(facade, parent_entity_type, parent_data, entity_type)` | The values a new row of `entity_type` takes for its columns naming the parent. |
| `field_notes(facade, entity_type)` | The note each field's label and heading show, from the profile however it was given. |

metaseed's editor passes its session rows and the hub its stored children. The columns naming the parent were shown read-only, greyed out, in both applications; metaseed's editor used to leave them out. Amended 2026-12-29: metaseed's editor leaves them out of its tables again, by the owner's decision, because every row names the record the page is about; the builder still reports them (`parent_id_fields`), the routes still refuse to write them, and the row's own form shows them. The hub's tables decide for themselves. Which rows exist, and what a cell saves to, stays with the host: the hub keeps its cell routes, metaseed its session.

## Considered Alternatives

### Alternative 1: One builder that reads the session or the tree

**Rejected because:** it is one more `if` between two editing models. Both stay in the builder, and every fix to one must be checked against the other.

### Alternative 2: Move the template as well

**Rejected for now:** the two templates differ in every address and in what a cell posts (metaseed's cells name a row position in the session, the hub's a stored record), so one template needs every address from the context, as the Spec Builder's partials take them (ADR 010). The hub's `inline_table.html` renders metaseed's context and stays in the hub's list of known forks until then.

## Consequences

- `metaseed.web.tables` is declared in `metaseed.integration_surface`. `metaseed.ui.helpers.table_helpers` keeps what is metaseed's own: where a form's rows are (`get_items_store`, `form_rows`, `nested_row`) and the nested-list table's page context (`table_context`), which takes its columns from `table_columns`.
- `metaseed.ui.services.heading_note` is removed; its one function is `metaseed.web.tables.field_notes`.
- metaseed-hub deletes its builders (`_build_entity_list_table`, `_build_single_entity_table`, `_build_primitive_list_table`, its column helpers and `parent_reference_field`) and the Python that wrote a new row's HTML; a new row is rendered from the template every other row is.
