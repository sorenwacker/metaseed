# Excel Round-Trip

A dataset leaves as a workbook and comes back as the same dataset. Export and
import are one seam. Both halves of the file format itself — what the export
writes and what the import reads back — live in the library, so every
application offering an Excel import reads a workbook identically.

The write half is `metaseed.workbook`, in the core: `build_workbook_from_client` builds the workbook of the dataset a `MetaseedClient` holds, and `workbook_bytes` returns its file. It sits below the web app so the command line writes the same file (`metaseed dataset export -f xlsx`, `metaseed example -o out.xlsx`) without loading FastAPI (ADR 004, #665); `metaseed.ui.services.export` reads the web session for it. The read half, `workbook_to_payload`, is `metaseed.workbook.reader`, in the core next to the writer, so the format has one home and the command line, the web interface and the hub read a workbook with the same code without loading FastAPI. No module of the web interface imports openpyxl at run time; `tests/test_modularity.py` fails if one does. metaseed-hub imports both halves from `metaseed.workbook`, where metaseed declares them for integrators (#791).

```python
from metaseed.session.dataset_manager import DatasetManagerFactory
from metaseed.session.datasets import import_payload
from metaseed.ui.services.export import export_to_bytes
from metaseed.workbook.reader import workbook_to_payload

raw = export_to_bytes(state).getvalue()
payload = workbook_to_payload(
    raw, profile="miappe", version="1.1", client=state.get_or_create_client()
)
import_payload(DatasetManagerFactory().get_manager(state), payload)
```

## What the export writes

One sheet per entity type, a header row of field names, and every data cell
written as text — Excel otherwise reinterprets gene names as dates and strips
leading zeros from identifiers. `_format_cell_value` in `src/metaseed/workbook/export.py` produces that text for every value, numbers and booleans included, and the write loop stores what it returns with a text number format; the guarantee has that one home and a unit test (`tests/test_ui/test_export_service.py`).

Some columns are structural rather than data:

- **`Belongs to type`** and **`Belongs to`** name the record that holds the row: its entity type, for example `Study`, and its identifier alone, for example `STU-1`. A profile need not give a child a field naming its parent, so without these columns the tree would not survive the round trip. Both are written on the sheet of every entity type that some field can hold, and on no other sheet, `Belongs to type` directly before `Belongs to`. See [Adding a row](#adding-a-row).

    The identifier stands alone so that the column is a join key: in pandas, `persons.merge(studies, left_on="Belongs to", right_on="unique_id")` matches a person to the study that holds it without first removing a prefix. The type is a column of its own, and not dropped, because on some sheets a row can belong to records of several types: a MIAPPE Person belongs to an Investigation or to a Study, and an identifier does not say which. Where that is so, a join filters on `Belongs to type` first. The type is written on sheets with one possible holder too, so that every sheet reads the same way.
- **The parent link's column** (`investigation_id` on the Study sheet), where the profile gives the child one, is written with the row's value, so a sheet still joins on it. It is greyed out in every row it is the parent link of, and its heading note says the value is set from **Belongs to**. Where a sheet's rows belong to records of different types and the field is the parent link under only some of them, the note names those types and the cells of the other rows stay white: there the field is an ordinary reference (a FactorValue's `factor_id` under an ObservationUnit names the Factor the value is a level of). On import, **Belongs to** places the row and the parent link is then set from that parent; a typed value that differs is replaced and listed in the import's result ([The field naming a record's parent](../specification/system-specification.md#the-field-naming-a-records-parent)). Only a row whose **Belongs to** is empty is placed by its parent link.
- **A containment column per nested field** (`studies` on Investigation,
  `observation_units` on Study) holds *how many* children that field holds for
  the row. The children themselves are rows on their own sheet, so the column is
  a summary for a human reading the workbook. A record that holds one type in
  several fields counts each field on its own: a Health-RI Dataset with one
  `publisher` and two `creator` Agents shows 1 and 2, where both columns once
  showed 3, the Agents of either field (#769). A child is counted under the
  record that holds it, by type and identifier, so a Study and an Investigation
  that share an identifier do not count each other's children.
- **The first sheet, `How to add data`**, explains filling in the workbook: extending a sheet's table, choosing **Belongs to**, reading a heading's note, and importing.
- **Sheets prefixed `metaseed `** belong to the export (controlled terms, field
  documentation) rather than to any entity type.

Every entity is written once. A record can also be present as a copy embedded in its parent's data, from a nested document or from a dataset saved before its children were stored as records of their own. The export writes an embedded copy only when the parent has no stored child of that type: a dataset carrying stale copies next to its stored records would otherwise write every child twice, and the copies, which may predate edits, come back as extra records.

Scalar list fields are joined into one cell, and a cell whose text would make
Excel evaluate a formula is prefixed with a quote.

The dropdowns, heading notes and rules come from the dataset's specification. A client built from a supplied specification (`MetaseedClient.from_spec`) carries it in memory, and the export and the import read that one through `MetaseedClient.profile_spec`; no part of the workbook asks a `SpecLoader` by name. A specification stored by the hub has no profile file, so it reaches the workbook this way.

### Adding a row

A row is added by typing in the first empty row below a sheet's table: Excel and LibreOffice extend the table to it, and its dropdowns and checks apply to the new row.

**Belongs to type** and **Belongs to** say where the row goes. The **Belongs to type** dropdown lists every entity type that can hold the sheet's entity type: on the MIAPPE Sample sheet, `ObservationUnit`; on the Person sheet, `Investigation` and `Study`, because both hold persons. When one type holds the entity in two fields, as a DCAT catalogue holds an agent as `creator` and as `publisher`, the entry names the field: `Catalog.creator`. The **Belongs to** dropdown lists the identifier of every record of those types. It is read from the sheets as they are, so a parent added in the same edit can be chosen for a new child. Both dropdowns warn rather than refuse, as every dropdown in the workbook does; what a value may be is decided by the import.

**Belongs to type** may be left empty where only one entry is possible, as on the MIAPPE Sample sheet; the import takes that one. Where several are possible it must be filled in, because an identifier alone can name records of two types.

A row leaves **Belongs to** empty when it is not contained in anything: the root entity, or a record placed by a reference field it carries, as a Darwin Core Event is by `parentEventID`.

Two earlier layouts still import. Workbooks exported from 0.67.0 up to this change carry **Belongs to** alone, holding `Type: identifier`; a sheet with no **Belongs to type** column is read that way, so the heading row, not the cell text, decides how a cell is read, and an identifier containing `: ` is never split. Workbooks exported before 0.67.0 carry a `_parent` column with the parent's identifier alone. The import still reads it, choosing among the records with that identifier one whose type holds the row.

## What the import does

`workbook_to_payload` reverses each of those, and the reversal is the part that
must not be reimplemented:

- **A containment column is never imported.** It holds a count, and a count
  written into a field meant to hold children puts the string `'0'` where a list
  belongs. The tree is rebuilt from the sheets and from **Belongs to**, so the column
  has nothing to contribute on the way back.
- **A typed field is read back as its declared type.** The export writes every cell as text, but a profile declares fields such as `insert_size` an integer, `insert_size_stddev` a float and `run_date` a date. Kept as text, each would hold a string where its type says otherwise, which the dataset stores without complaint. Each cell is converted to the type the specification declares for its field: `integer`, `float`, `boolean`, `date` and `datetime`. A value that does not convert, such as `n/a` in an integer field, keeps the text the person wrote, and validating the dataset reports it, so nothing typed into the workbook is discarded and no workbook that imports today stops importing.
- **Scalar lists are split** on the separator the export joined them with.
- **Formula-escaped cells are unescaped**, or a round trip changes the data.
- **`Belongs to type` and `Belongs to` become `_parent_field` and `_parent_unique_id`**: `Study` and `STU-1` are read as identifier `STU-1` and the one field of Study that holds the row, `persons` on the Person sheet; `Catalog.creator` names the field itself. A single **Belongs to** cell from an earlier workbook, `Study: STU-1`, is read the same way. A legacy `_parent` cell becomes `_parent_unique_id` alone.
- **Placeholder rows** — the `<field>` cells a downloaded template carries — are
  not entities and are skipped.
- **A workbook that yields no row is refused**, because an empty import is never what was meant, and the message says which of the two causes it found: no sheet is named after an entity type of the profile (the workbook was exported from a different profile; the message lists the sheets it holds), or the matching sheets hold no rows (the message names them, so the person sees where a row was expected).

### What the import refuses

A workbook is imported whole or not at all. Each of the following refuses it, with a message naming every sheet and row concerned, because an import that places what it can leaves a dataset the person has to repair by comparing it with the workbook:

- A **Belongs to type** that is empty on a sheet whose rows may belong to more than one type, or filled in while **Belongs to** is empty.
- A type that does not hold the sheet's entity type, or a type holding it in more than one field when the value names none. The message lists what may be written.
- In a workbook with a single **Belongs to** column, a value that is not `Type: identifier` or `Type.field: identifier`.
- An identifier that names no record of that type in the workbook.

## Installing the entities

`workbook_to_payload` produces payloads; `import_payload` installs them, the
same call the JSON import uses, so both formats load through one path. The tree
comes from `_parent_unique_id`, which the loader resolves against the entities
it has already created — only among those whose type can hold the child
(`EntityHelper.child_fields`). An identifier value can belong to records of
several types, so a lookup by value alone could attach a child to the wrong
record ([ADR 006](decisions/006-relationships-are-recorded-edges.md)).

When a payload states `_parent_field`, the loader takes, among the records sharing the identifier, the one whose type holds the child in that field, and files the child there. A payload from a workbook states it for every row with a **Belongs to**, so nothing about such a row's parent is inferred. A payload without it, from a legacy `_parent` column or saved before ADR 006, is resolved as ADR 006 describes.

Installing into an *existing* dataset rather than replacing one is not yet the
library's: the hub still does that itself, in `add_entities_in_order`, together
with the placement rules it needs — a breadth-first containment order so a
parent precedes the types it contains, `_parent` matched against the declared
identifier field only, and a message per row that could not be placed as
written. It reads `_parent_field` the same way the loader does. That is a remaining fork, and moving it here is the next step. Until
then it is named rather than left to be discovered.

## Why the parsing is the library's

The hub reimplemented this path, and the copy was not merely duplicated — it
was behind, and it corrupted data. It never unescaped formula cells, so a study
titled `=cmd|calc` came back as `'=cmd|calc`, keeping the export's quote
forever. It never split scalar lists, so `["block", "plot"]` came back as the
string `"block, plot"` — the same `list[any]` defect that was found and fixed
for containment columns, in a second field where no test looked.

That is the cost the anti-fork rule names. `tests/test_hub_contract.py` freezes
what the hub imports, so this surface cannot be renamed out from under it, and
the hub's `tests/test_no_forked_code.py` fails if a second parser reappears.

## Testing

`tests/test_ui/test_excel_roundtrip.py` exports a dataset and reimports it,
asserting the same entities, the same tree and the same values — including the
ones Excel mangles and the scalar lists the export joins. A template's
placeholder rows are covered directly, since a template is the one workbook a
user is most likely to import unedited.

`tests/test_ui/test_excel_uses_the_clients_own_spec.py` exports and reimports a dataset whose specification exists only in memory, and fails if a UI or workbook module looks a specification up by name without asking the client first.
