# ISA-Tab Export

A shared, reusable ISA-Tab writer plus the MetaboLights submission exporter that
wraps it — the export side of the integration bridge.

## Shared ISA-Tab writer

```python
from metaseed.isatab import to_isatab

docs = to_isatab(client)   # {"i_Investigation.txt": ..., "s_<study>.txt": ..., "a_<assay>.txt": ...}
```

`to_isatab` renders any **ISA-shaped** metaseed dataset (Investigation → Study →
{Person, Publication, Factor, Protocol, Assay}) as ISA-Tab documents: the
labeled-section `i_Investigation.txt`, plus a study file and assay file per study
and assay. Pure and dependency-free (stdlib tab-delimited text); files are
referenced, never read or written.

Because ISA-Tab is the shared backbone of the `isa` and `metabolights` profiles
(and FAIRDOM-SEEK, #33), this one writer serves all of them.

### One tab-delimited dialect for reading and writing

Every ISA-Tab file metaseed writes or reads, the investigation, study, assay and metabolite assignment (MAF) files, goes through `metaseed.isatab.dialect`: `write_table(rows)` and `read_table(text)`, Python's `csv` with a tab delimiter, `"` as the quote character and minimal quoting. A value holding a tab, a line break or a double quote is written in double quotes with each inner quote doubled, as ISA-Tab allows; any other value is written bare. Reading undoes it, so a multi-line description or protocol, or a value with a tab, comes back as it was written. Before this, each writer joined cells with a tab and each reader split lines and then tabs, so a line break in a description started a new row and a tab added a cell (#764). Blank lines are skipped and cells are stripped of surrounding whitespace, as before.

PRIDE's `submission.px` is not ISA-Tab: its format defines no quoting, so its writer and reader keep their own.

### Assay files

An assay file has one row per sample and one column per data-file type; a sample with two files of the same type takes two rows. The column for a `DataFile.file_type` is the type itself (`Raw Data File`, `Derived Data File`, `Free Induction Decay Data File`, `Acquisition Parameter Data File`), and the reader maps a column back to the type by the same table, `metaseed.isatab.DATA_FILE_TYPES`, so the type round-trips; MetaboLights' own names (`Raw Spectral Data File`, ...) read as the same types. A file without a type is written as a raw data file. The row's `Sample Name` is the file's `sample`; a file without one is written in a row with an empty `Sample Name`. The writer once paired the n-th file with the n-th sample of the assay and wrote every file as raw, so an import and export swapped files between samples (#766).

### Every label a section defines is written

ISA-Tab states that each investigation-file section "MUST contain the following
labels", and the reference investigation file published with the specification
writes them all — many with empty values. The writer does the same: a label the
profile has no field for is emitted with an empty value rather than left out,
because a consumer reads the file by its labels and cannot tell an absent label
from an absent value.

### Ontology annotations travel as a triplet

An ontology term is three rows in the investigation file — the term, its
`Term Accession Number`, then its `Term Source REF` — and three columns in a
study or assay table, where the order is the other way round (`Term Source REF`
before `Term Accession Number`). Both are written wherever a term appears.

No ISA-shaped profile stores the ontology as its own field, so the source is
read back from the accession: `PATO:0000461` and the OBO PURL
`http://purl.obolibrary.org/obo/OBI_0500020` each name their ontology in the
identifier. Those names are what the `ONTOLOGY SOURCE REFERENCE` section
declares, so a `Term Source REF` used elsewhere resolves to a declared source.

### A protocol's parameters and the process that links materials

`Study Protocol Parameters Name` carries each protocol's `ProtocolParameter`
entities, semicolon-separated in that protocol's column — they are separate
entities in the profile, and omitting the row dropped the only record of what a
protocol was run with.

In a study table, a `Protocol REF` column sits between `Source Name` and
`Sample Name`: ISA-Tab links the two materials through a process, and the
protocol it names MUST be of type `sample collection`. The writer picks the
study's protocol of that type, and leaves the cell empty when the study declares
none rather than referencing a protocol of the wrong type.

## MetaboLights export

```python
from metaseed.metabolights import to_metabolights

docs = to_metabolights(client)   # ISA-Tab + one m_*.txt MAF per assay
```

`to_metabolights` is `to_isatab` plus the MetaboLights-specific **MAF**
(Metabolite Assignment File) — a `m_*.txt` skeleton carrying the standard MAF
column header for each assay. So `import_accession` and `to_metabolights`
round-trip through the `metabolights` profile.
