# MetaboLights Import

An ingest bridge to [MetaboLights](https://www.ebi.ac.uk/metabolights): **import**
public metadata for a study accession into a validated `metabolights`-profile
dataset. It follows the same seam as the [ENA importer](ena-import.md) — the
reference ingest adapter — and lives in `metaseed.metabolights`.

## What it does

```python
from metaseed.metabolights import import_accession

client = import_accession("MTBLS1")   # needs the metaseed[metabolights] extra
client.validate()                      # report any field gaps
client.serialize()                     # the metabolights dataset
```

Given a MetaboLights study accession (e.g. `MTBLS1`), it fetches the study's
metadata document and builds an Investigation with its Contacts, Publications,
and Studies — each Study carrying its Factors, Protocols (and their Parameters),
Samples (and their Characteristics and Factor Values), and Assays (with their
DataFiles and Metabolites).

The Samples, DataFiles and Metabolites are **not** in the ISA-JSON document —
its `samples`/`dataFiles` arrays are empty for every study. They are recovered
from the study's ISA-Tab files (`s_*.txt`, `a_*.txt`, `m_*.tsv`), which
`MetaboLightsClient.study_files` fetches from the study's public download
directory. This requires a **public** study; for an embargoed one the files are
absent and only the ISA-JSON metadata (Investigation/Study/Assay backbone)
imports.

Only a `404` on the study's download directory means the study is not public:
the import then logs that the ISA-Tab files are not published and goes on with
the backbone. Every request for the directory and its files is retried like the
importer's other requests (a transport failure, `429` or `5xx`, tried again up
to three times); a failure that persists, or any other error answer, fails the import with
that error. The import used to treat every failure as "not public", so a
timeout or a `503` from the download server returned a dataset without its
Samples, DataFiles and Metabolites, with nothing to say they were missing
(#808).

## The seam

`accession → fetch metadata → map (spec-driven) → validate → dataset`, in three
parts:

- **`metaseed.metabolights.client.MetaboLightsClient`** — calls the MetaboLights
  web service `studies/{accession}` endpoint and returns the parsed metadata
  document. Sends a descriptive `User-Agent` (EBI etiquette) and accepts an
  injected `httpx.Client` for testing. Requires `httpx` (the
  `metaseed[metabolights]` extra).
- **`metaseed.metabolights.mapper.build_dataset`** — pure and network-free: maps
  the document into `metabolights`-profile entities. Importable without the extra.
- **`metaseed.metabolights.import_accession`** — wires the two together.

## The source document

The MetaboLights web service exposes each study in the ISA model. The importer
reads the `isaInvestigation` object: its `people`, `publications`, and `studies`,
and within each study the `studyDesignDescriptors`, `factors`, `protocols`,
`samples`, and `assays`. ISA ontology annotations (dicts carrying
`annotationValue`) are flattened to their label; an organism is read from the
sample characteristic named `Organism`. The `organism_term` field is left unset:
it is typed as an `ontology_term`, whose coercion resolves the value against OLS4
and would make the otherwise network-free mapper issue a request per sample.

## How MetaboLights' records are read

MetaboLights' own records differ from the ISA model the profile follows in several ways. Measured on 261211 across 37 public studies, the importer reads them as follows (#558):

- **People and publications** sit on the study, never on the investigation. They become the investigation's contacts and publications.
- **The investigation's title and description** are empty in many studies (the description in 12 of 25 sampled), because MetaboLights describes the study. Both are optional in the profile.
- **Controlled values** come in more than one capitalisation ("Extraction" and "extraction", "published" and "Published"). A value that differs from one the profile lists only in case takes the profile's spelling. The profile lists MetaboLights' own technology and measurement types ("mass spectrometry assay", "NMR spectroscopy assay", "untargeted analysis", "targeted analysis", "metabolite profiling assay"), the NMR protocol types ("NMR sample", "NMR assay") and the publication status "Accepted".
- **Assay files.** The web service's ISA-JSON can name an assay file differently from the file the study holds (MTBLS366, MTBLS6863). When a named file does not exist and the study's `i_Investigation.txt` lists as many assay files as the ISA-JSON has assays, the assay takes the name at the same position. An assay's samples are the `Sample Name` values of its `a_*.txt` file, since the ISA-JSON leaves them empty, and its identifier is the file name without `.txt`.
- **Which files are an assay's.** An assay's `a_*.txt` file is the one its ISA-JSON names, and its metabolite assignment file (`m_*.tsv`) the one its `Metabolite Assignment File` comment names. When the name is missing or the study holds no file of that name, the study's only file of the kind stands in, but only when the study has a single assay: with two or more, that file may be another assay's, and the assay gets no data files or metabolites from it. A study with two assays and one MAF once gave the assay that named none a copy of the other's metabolites, which the export then wrote into its MAF (#809).
- **Quoted cells.** ISA-Tab allows a value or a column header in double quotes (MTBLS8183 quotes every InChI; ISA-API quotes every cell); the reader removes them in every table it reads: the samples of the study file, the data files of the assay file, and the rows of the metabolite assignment file. Only the rows lost them at first, so a quoted study file gave no samples and a quoted assay file no data files (#684). Every table, the investigation file included, is read through the one ISA-Tab dialect (see [ISA-Tab Export](isatab-export.md#one-tab-delimited-dialect-for-reading-and-writing)), so a quoted cell holding a tab or a line break is one cell.
- **MAF placeholders and decimal commas.** "unknown" and "-" mean no value and leave the field empty, except the compound's name. A retention time or m/z written with a decimal comma (MTBLS581: `0,468433333`) is read as the number. A DOI written as `doi:10...` is stored without the prefix.
- **Metabolite identifiers from several databases.** A MAF's `database_identifier` may hold HMDB or LIPID MAPS identifiers as well as ChEBI ones, several to a cell; they are kept as written and checked by their prefix (see the [profile page](../profiles/metabolights.md#metabolite-identifiers)). The `database` and `database_version` columns are kept as written (#561).
- **Contact e-mail addresses** are withheld by the public web service, so an imported contact has none, and validation reports it.

The live tests (`-m network`) import MTBLS1, MTBLS8183 and MTBLS366 and require the result to pass the profile apart from those e-mail addresses.

## Design choices

- **Metadata, not raw data.** Spectra are *referenced*, never downloaded: each
  assay data file becomes a `DataFile` entity whose `filename` is the name the
  study's `a_*.txt` file gives it, whichever import path produced it. That is
  the value an exported `a_*.txt` must carry; a URL there would not name a file
  in the submission. A public study's files are fetched from its download root
  (`studyHttpUrl`, falling back to `studyFtpUrl`) followed by that name.
- **Hierarchy via `parent_id`.** Entities are linked to their parents
  (Investigation → Study → {Factor, Protocol, Sample, Assay}, …) so the dataset
  mirrors the profile's parent-child structure.
- **Lenient build.** Entities are created with `skip_validation`, so a record
  that omits a field — or carries a free-text value outside a profile enum — does
  not abort the import; `client.validate()` reports gaps afterwards.
- **Optional extra.** The network dependency installs only with
  `pip install "metaseed[metabolights]"`; importing
  `metaseed.metabolights.mapper` (the pure mapper) needs nothing extra, and
  importing `metaseed.metabolights` does not pull in the web framework.

## Export

```python
from metaseed.metabolights import to_metabolights

docs = to_metabolights(client)   # {"i_Investigation.txt": ..., "m_*.tsv": ..., ...}
```

`to_metabolights` renders a `metabolights` dataset as the MetaboLights archive:
the ISA-Tab documents (via `metaseed.isatab.to_isatab`) plus one **Metabolite
Assignment File** (`m_*.tsv`) per Assay. Each MAF is the standard MAF column
header followed by **one row per `Assay.metabolites` entry**; the MAF column
names match the `Metabolite` entity field names, so each column is a direct
lookup (columns the profile does not model — e.g. `search_engine`, `taxid` —
stay empty). An assay with no metabolites yields a valid header-only MAF. Pure
and dependency-free.

Note: the *importer* does not populate metabolites (see Limitations), so a
populated MAF comes from datasets authored in metaseed or loaded with
`Assay.metabolites` present.

## CV-term compliance

```python
from metaseed.metabolights import validate_cv

issues = validate_cv(client)   # [] when every CV accession was checked and resolves
```

`validate_cv` collects the dataset's controlled-vocabulary accessions — each
sample's `organism_term` and each ChEBI identifier in a metabolite's
`database_identifier`, one by one when the value holds several — and resolves them against OLS4. HMDB and LIPID MAPS identifiers are not looked up: OLS4 does not hold those databases via the shared
`OntologyService`, returning a `ValidationError` (rule `cv_compliance`) per
accession that does not exist. An accession that could not be checked, because
the ontology service did not answer, is reported too, as kind `not_checked`
(rule `cv_compliance_not_checked`), which does not block
([From verdict to finding](term-sources.md#from-verdict-to-finding)). Pass
`service=` to inject a stub in tests.

## Limitations

- **Public studies only for sample/metabolite data.** The Sample, DataFile and
  Metabolite tables come from the study's ISA-Tab files on the public FTP
  download root. An embargoed or otherwise non-public study exposes no such
  files (its directory answers `404`), so it imports the ISA-JSON backbone
  (Investigation/Study/Assay, Contacts, Publications, Factors, Protocols) but
  no Samples, DataFiles, or Metabolites.
- **Free-text vs. enum values.** MetaboLights annotation values (e.g.
  `technology_type`, `measurement_type`) are recorded verbatim and may fall
  outside the profile's enumerations; `validate()` surfaces these.

## Future option

A later version may delegate fetching and table parsing to the official
[`metabolights-utils`](https://pypi.org/project/metabolights-utils/) library to
add per-sample rows and metabolite assignments. This first version is
`httpx`-only to match the ENA importer and keep the dependency surface minimal.

## Testing

The mapper is tested from a recorded study fixture; the client is tested with an
`httpx` mock transport (request shape + JSON parsing). One live smoke test
against the real MetaboLights API (accession `MTBLS1`) is marked `network` and
excluded from the default run.
