# Editing a Dataset in Excel

A dataset can be exported as an Excel workbook, filled in or extended in Excel or LibreOffice, and imported back. This page describes that workflow; the file format itself is described in [Excel Round-Trip](../architecture/excel-round-trip.md).

## Export

Open the dataset and choose **Export Excel** in the toolbar, or at the command line run `metaseed dataset export <name> -f xlsx -o <name>.xlsx`; both write the same workbook. The export is always the open dataset's: when none is open, for instance on a page left open while the web interface was restarted, the download is refused with *No dataset is open*, instead of an empty workbook of the default standard. The web interface names the download `YYMMDD-<profile>-<version>-<root identifier>.xlsx`, for example `261217-miappe-1-2-INV-1.xlsx`: the date of the export, the profile, its version with dots as hyphens, and the root record's identifier cut to 30 characters (`export` when the root has none). The identifier is the value of the field the profile makes the root entity's identifier, the field a reference to it names: `unique_id` in MIAPPE, `identifier` in ISA, `occurrenceID` in Darwin Core. The name once took a field called `unique_id` whatever the profile, so a Darwin Core or ISA download was always named `export`. metaseed-hub names its downloads the same way. Any character other than an ASCII letter, a digit, `.`, `_` or `-` becomes `-` in the name, so `INV 1/a` gives `INV-1-a`. It contains:

- **How to add data**: the first sheet, a short version of this page.
- **One sheet per entity type** (Investigation, Study, Sample, ...), one record per row. The first row holds the field names.
- **Hidden sheets** prefixed `metaseed`, which hold the dropdown lists. Leave them unchanged.

A column named after a field that holds records of another type, such as `studies` on Investigation, shows how many records that field holds for the row; the records themselves are rows on their own sheet. Each such column counts its own field: a Dataset with one `publisher` and two `creator` Agents shows 1 and 2. The import ignores these columns, so editing them changes nothing; add or remove the records on their own sheet instead.

## Read what a field holds

Click a column heading: a note appears beside it while the heading is selected, without having to hover over the small red mark in its corner. Hovering over the heading shows the same note. It lists one fact per line, each with its label: whether the field is required, then `Format:` (its type, in words), `Example:` (written as it is typed in a cell, a list's values separated by commas), `Unit:`, and its `Pattern:`, `Length:`, `Range:`, `Allowed values:`, `Suggested values:` and `Rules:` where the specification declares them. The field's description follows the facts, so a long description never hides the format and example. A note longer than Excel's 255-character limit for a selected-cell message is shortened there; the hover note is complete. A column with allowed values has a dropdown, and Excel warns when a cell holds another value. A column with suggested values has a dropdown too, but accepts any value without a warning. A cell that breaks a rule is coloured.

## Add a row

Type in the first empty row directly below a sheet's table. The table extends to include the new row, and its dropdowns and checks apply to it. Rows typed elsewhere, for example after a gap, are outside the table and get no dropdowns.

## Say where the row belongs

Every sheet whose records sit inside another record has two columns that name the record holding the row: **Belongs to type**, its entity type, and **Belongs to**, its identifier:

| Sheet | Belongs to type | Belongs to | Meaning |
| --- | --- | --- | --- |
| Sample | `ObservationUnit` | `OU-2` | The sample was taken from observation unit OU-2. |
| Person | `Study` | `STU-1` | The person is listed on study STU-1. |
| Person | `Investigation` | `INV-1` | The person is a contact of investigation INV-1. |

Choose both values from the cells' dropdowns. **Belongs to type** lists the entity types that can hold the row; when one type holds it in two fields, the entry names the field, for example `Catalog.creator`. **Belongs to** lists the identifiers of the records of those types, read from the sheets as they currently are: a parent added in the same edit appears in the list once its identifier cell is filled in.

**Belongs to type** may be left empty on a sheet where only one type can hold the row, such as Sample. On a sheet such as Person it is required, because an identifier alone does not say whether it names an investigation or a study.

Because **Belongs to** holds the identifier alone, it joins directly with the holding sheet's identifier column, for example in pandas:

```python
import pandas as pd

sheets = pd.read_excel("dataset.xlsx", sheet_name=None, dtype=str)
samples = sheets["Sample"].merge(
    sheets["ObservationUnit"], left_on="Belongs to", right_on="unique_id", suffixes=("", "_unit")
)
study_persons = sheets["Person"].query("`Belongs to type` == 'Study'")
```

Leave **Belongs to** empty only for the top-level record (for example the Investigation) and for records that are placed by a reference field of their own.

A sheet can also have a column that names the parent by a field of the record, such as `investigation_id` on the Study sheet. It is greyed out and its heading note says *set from Belongs to*: leave it as it is or empty. A cell of that column that is not greyed is one you fill in: on the FactorValue sheet, `factor_id` is greyed in the rows that belong to a Factor and is typed in the rows that belong to an ObservationUnit, where it names the factor the value is a level of. The import sets it from **Belongs to**, and if a typed value differs, it is replaced and the import's result lists it, for example *Study STU-2: investigation_id INV-9 replaced by INV-1, the record that holds it* ([The field naming a record's parent](../specification/system-specification.md#the-field-naming-a-records-parent)).

To add a new branch of the tree, add the parent first and then its children: for example a Study row with identifier `STU-2`, then ObservationUnit rows with **Belongs to type** `Study` and **Belongs to** `STU-2`.

## Import

Save the workbook, open the dataset it belongs to, choose **Import file** in the dataset toolbar, and select the `.xlsx` file. The workbook's records replace the dataset's records, and the dataset is saved under its name. A workbook does not record which profile it was exported from, so it is read with the open dataset's profile, and **Import file** on the dataset list, where no dataset is open, refuses it.

The workbook is read as a whole. If any row cannot be placed, nothing is imported and the message lists every problem with its sheet and row, for example:

- an empty **Belongs to type** on a sheet where more than one type can hold the row;
- a type that cannot hold the row (`Study does not hold Sample`), with the values that are allowed;
- an identifier that matches no record in the workbook.

Correct the listed rows and import again. After a successful import, the message also lists each parent link the import replaced, as described in [Add a row](#add-a-row), and each reference that names no record of the dataset, for example *Sample barley-leaf-3, Input: Reference not found: Source 'plant-3'* when no Source row has that name. The message is then a warning and stays until you close it. Such a row is imported as it is: correct the name in the workbook and import again, or in the dataset. Run **Validate** to see required fields that are still empty.

## Rules

- Do not rename sheets or change the heading row: the import uses them to map each value to its field.
- Every record keeps its identifier column filled in; other rows refer to it by that identifier.
- Workbooks with a single **Belongs to** column holding `Type: identifier` (exported from metaseed 0.67.0 until the two columns were introduced) still import, and so do workbooks exported before 0.67.0, which have a `_parent` column holding the parent's identifier only.
