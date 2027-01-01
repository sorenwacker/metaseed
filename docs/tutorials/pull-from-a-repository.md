# Pull a study from a public repository

In this tutorial you bring a published study into metaseed by its accession: a foxtail millet sequencing study from the European Nucleotide Archive (ENA), *PRJEB1234*. You look at what came over, check it and export it, then pull a study from MetaboLights the same way. It takes about 15 minutes and needs the web interface (`metaseed ui`) and an internet connection.

A pull copies the study's metadata: its description, samples, experiments and runs, and the names of its data files. The data files themselves are not downloaded.

## 1. Find the repository box

Click **Datasets** in the top bar, then **+ New Dataset**. The page starts with **From a repository**: a box for identifiers and a button for each repository metaseed can read.

Type the accession in the box:

```
PRJEB1234
```

![The From a repository box with an ENA accession typed in](../images/tutorials/pull-from-a-repository/01-accession.png)

Each line of the box becomes one dataset, so you can pull several studies of one repository at once, one accession per line. Click **Import ENA accession**.

## 2. Wait for the outcome

A table opens below the buttons, with a row for each accession. Its outcome reads *Waiting...* while metaseed asks ENA, and *Imported* once the study is saved as a dataset. The dataset is named after the study's title, *A haplotype map of foxtail millet genome*, with underscores for the spaces; a name holds at most 40 characters of the title.

![The import table: PRJEB1234 imported as a dataset named after the study](../images/tutorials/pull-from-a-repository/02-imported.png)

An outcome of *Not checked* means the repository did not answer; try again later. *Failed* says why the record could not be read, such as an accession the repository does not know.

## 3. Look at the records

Click the dataset's name in the table. The dataset opens as a list of its records: the **Study**, *PRJEB1234*, under it each **Sample** and **Experiment** ENA holds for it, and under each Experiment its **Run** records.

![The pulled dataset: the Study with its Samples, Experiments and Runs](../images/tutorials/pull-from-a-repository/03-records.png)

ENA publishes more columns than the ENA profile has fields for. None of them is dropped: a column without a field is kept as an attribute record under its record, a **SampleAttribute**, **ExperimentAttribute** or **RunAttribute**, whose tag is ENA's column name and whose value is ENA's value as published.

## 4. Open the Study

Click the Study at the top of the list. Its **Title**, **Description** and **Center name** come from ENA.

![The Study's form, filled in from ENA](../images/tutorials/pull-from-a-repository/04-study.png)

**Alias** holds the accession, *PRJEB1234*, and so does each record's alias: a Sample names its Study by that alias, and the accessions make those references resolve. The alias the submitters gave the study, *Foxtail millet sequencing*, is kept under **Study attributes**, further down the form, as `study_alias`.

## 5. Check the dataset

Click **Validate** in the dataset's toolbar. The panel on the right counts the records and reports each one that fails a check of the ENA profile.

![The Validate panel: every record of the pulled study passes](../images/tutorials/pull-from-a-repository/05-valid.png)

Each sample's species is checked against the NCBI Taxonomy through the Ontology Lookup Service. When that service does not answer, the panel lists each species under *Not checked* with the number of samples that name it; they stay valid, and **Validate** checks them again once the service answers.

A pull saves every record, also one that lacks a required field, so that nothing ENA holds is lost on the way in; **Validate** then names what is missing. Fill it in on the record's form and click **Save**.

The toolbar also exports the dataset: **ENA XML** writes the records as ENA's submission XML, **DCAT record (Turtle)** and **DCAT record (JSON-LD)** describe the dataset for a data catalogue, and **Export Excel** writes a workbook with a sheet per kind of record.

## 6. Pull from MetaboLights

Click **Datasets**, then **+ New Dataset**. The open dataset's toolbar gives way: the pull makes a new dataset, whichever dataset is open. Type a MetaboLights study accession in the box:

```
MTBLS1
```

Click **Import MetaboLights study**. The study comes over as a dataset of the MetaboLights profile, with its Investigation, Study, Assays, Samples and Protocols.

![The import table: MTBLS1 imported from MetaboLights](../images/tutorials/pull-from-a-repository/06-metabolights.png)

A MetaboLights study also brings its contacts, as **Person** records with the names the submitters gave. Keep that in mind before you share the dataset.

PRIDE works the same way: type a ProteomeXchange accession, such as `PXD000001`, and click **Import PRIDE project**. For **Import from BrAPI**, type the address of a BrAPI v2 server, or of a trial or study on it, such as your institute's breeding database; the hint beside the button shows the form.

To hide a repository's button, turn its plugin off under **Plugins** in the top bar.

## See also

- [ENA Integration](../architecture/ena-import.md): which ENA columns fill which fields, and how attributes are made.
- [MetaboLights Import](../architecture/metabolights-import.md), [PRIDE Import](../architecture/pride-import.md) and [BrAPI Import](../architecture/brapi-import.md): what each importer reads.
- [Excel](../guides/excel.md): edit a pulled dataset in a workbook and import it back.
