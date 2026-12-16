# MetaboLights v1.1

The `metabolights` profile models a metabolomics study for submission to
[MetaboLights](https://www.ebi.ac.uk/metabolights/). It follows the ISA
(Investigation → Study → Assay) structure, with **`Investigation`** as the root
entity. A single merged `Assay` entity covers both mass-spectrometry and
NMR technologies, differentiated by its populated fields rather than by a
subtype.

## Entities

| Entity | Role |
|--------|------|
| `Investigation` | Root — the overall project, its contacts and studies |
| `Study` | A study with its protocols, factors, samples and assays |
| `Assay` | An analytical run (MS or NMR), its measurement/technology types |
| `Sample` | A biological sample with organism and characteristics |
| `Protocol` | A named protocol (e.g. extraction) with parameters |
| `ProtocolParameter` | A parameter of a protocol |
| `Factor` | A study factor (independent variable) |
| `FactorValue` | A factor's value on a sample |
| `Characteristic` | A sample characteristic (category + value) |
| `Metabolite` | An identified metabolite (assignment) |
| `DataFile` | A data file of an assay, its type and the sample it was measured from |
| `Person` | An investigation/study contact |
| `Publication` | An associated publication |

## Entity-Relationship Diagram

```mermaid
erDiagram
    Investigation {
        string identifier
        string title
        string description
    }
    Study {
        string identifier
        string title
    }
    Assay {
        string identifier
        string filename
        string technology_type
        string measurement_type
    }
    Sample {
        string name
        string organism
    }
    Protocol {
        string name
        string protocol_type
    }
    ProtocolParameter {
        string name
    }
    Factor {
        string name
        string factor_type
    }
    FactorValue {
        string factor_name
    }
    Characteristic {
        string category
    }
    Metabolite {
        string metabolite_identification
    }
    DataFile {
        string filename
        string file_type
        string sample
    }
    Person {
        string first_name
        string last_name
        string email
    }
    Publication {
        string title
    }

    Investigation ||--o{ Person : contacts
    Investigation ||--o{ Publication : publications
    Investigation ||--o{ Study : studies
    Study ||--o{ Protocol : protocols
    Study ||--o{ Factor : factors
    Study ||--o{ Sample : samples
    Study ||--o{ Assay : assays
    Protocol ||--o{ ProtocolParameter : parameters
    Sample ||--o{ Characteristic : characteristics
    Sample ||--o{ FactorValue : factor_values
    Assay ||--o{ DataFile : data_files
    Assay ||--o{ Metabolite : metabolites
```

## Data files and their samples

An assay file (`a_*.txt`) links each data file to the sample it was measured from: the file appears in the row of that `Sample Name`, under a column naming its type (`Raw Spectral Data File`, `Derived Spectral Data File`, `Free Induction Decay Data File`, `Acquisition Parameter Data File`). `DataFile.sample` holds that sample's name and `DataFile.file_type` the type (`Raw Data File`, `Derived Data File`, `Free Induction Decay Data File`, `Acquisition Parameter Data File`). An import fills both from the assay file; an export writes each file in a row of its sample and under the column of its type, so the assay file round-trips (#766). A file without a sample, as every file of a 1.0 dataset is, is written with an empty `Sample Name`: no sample is chosen for it.

## Versions

| Version | Change |
|---------|--------|
| 1.1 | `DataFile.sample`, the sample a data file was measured from (optional). A MetaboLights import creates a 1.1 dataset. |
| 1.0 | First version. A data file has no sample. |

## Metabolite identifiers

`Metabolite.database_identifier` holds one or more identifiers of the compound in a public metabolite database. Each is a ChEBI (`CHEBI:17790`), HMDB (`HMDB0001844`) or LIPID MAPS (`LMFA01010001`) identifier, and several in one value are separated by `;` or `|`. ChEBI is MetaboLights' preferred database. The prefix tells which database an identifier belongs to, so the check does not read `database`: in a sample of 40 public studies on 2026-12-12, 29 of the 31 with identifiers left the MAF's `database` column empty, and the two that filled it named a spectral library (`NIST`) or held an HMDB identifier there (#561).

A value that names no database fails the check: a placeholder such as `HMDB` without a number, a laboratory or vendor code, or a mass and retention-time code. KEGG (`C00031`), METLIN and PubChem identifiers fail too, because their form (a bare number, or a letter and digits) does not tell which database they belong to.

`database` and `database_version` keep the MAF columns of the same names, the database and the release of it the identifiers were taken from, so an import keeps them and an export writes them back.

## Usage

```python
from metaseed import metabolights

m = metabolights()

sample = {"name": "S1", "organism": "Homo sapiens"}

investigation = m.Investigation(
    identifier="MTBLS1",
    title="Example metabolomics investigation",
    description="A demonstration MetaboLights investigation for the profile docs.",
    contacts=[{"first_name": "Jane", "last_name": "Doe", "email": "jane@example.org"}],
    studies=[
        {
            "identifier": "s_MTBLS1",
            "title": "Study 1",
            "protocols": [{"name": "Extraction", "protocol_type": "extraction"}],
            "samples": [sample],
            "assays": [
                {
                    "identifier": "a_MTBLS1",
                    "filename": "a_mtbls1.txt",
                    "technology_type": "mass spectrometry",
                    "measurement_type": "metabolite profiling",
                    "samples": [sample],
                }
            ],
        }
    ],
)
```

## References

| Resource | URL |
|----------|-----|
| MetaboLights | <https://www.ebi.ac.uk/metabolights/> |
| ISA framework | <https://isa-tools.org/> |
