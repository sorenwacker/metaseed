# Quick Start

## CLI

The command-line interface provides tools for working with metadata files. You can list available entity types, generate empty templates, validate existing files, and convert between YAML and JSON formats.

```bash
metaseed entities
metaseed template investigation
metaseed validate data.yaml
metaseed convert data.yaml data.json
```

## Python API

### MetaseedClient (Recommended)

The `MetaseedClient` is the programmatic API for scripts and applications. The [MetaseedClient tutorial](../tutorials/client.md) builds a complete dataset step by step.

```python
from metaseed import MetaseedClient

client = MetaseedClient("miappe", "1.2")

# Create entities
inv = client.create_entity("Investigation", {
    "unique_id": "INV001",
    "title": "Drought study"
})

study = client.create_entity("Study", {
    "unique_id": "STU001",
    "title": "Field trial",
    "investigation_id": "INV001"
}, parent_id=inv.id)

# Validate
result = client.validate()
if not result.valid:
    for issue in result.issues:
        print(f"{issue.field}: {issue.message}")

# Serialize/load
data = client.serialize()
client.load(data)
```

!!! warning "Cardinality rules and flat storage"
    `MetaseedClient` stores children as a flat sibling list keyed by parent id; it
    does not populate the parent's nested list field. Profiles with list
    **cardinality** rules (e.g. "Investigation must have ≥1 study") therefore
    report the parent as invalid even after a child is created with
    `parent_id=...`, because `serialize()` emits an empty list on the parent.
    Validate the serialized nested tree if you rely on such rules. Tracked as a
    separate issue.

See [MetaseedClient API](../api/client.md) for complete documentation.

### Interactive Facade (Jupyter/Notebooks)

For interactive use with tab completion. The [ProfileFacade tutorial](../tutorials/facade.md) covers field discovery, example generation and search.

```python
from metaseed import miappe

m = miappe()
m.Investigation.help()  # Show fields
inv = m.Investigation(unique_id="INV001", title="Drought study")
```

See [Profiles](../profiles/isa.md) for ISA and other available profiles.

## Web UI

The web interface provides a visual editor for creating and editing metadata. Forms are generated dynamically from the schema specifications and validate input in real-time.

```bash
metaseed ui
```

The web interface is then served at `http://127.0.0.1:8080`; open that address in a browser (`--port` chooses another port).

The **Datasets** overview lists the saved datasets 24 to a page, newest first, with a pager below the list. The search box above the list narrows them to those whose name or standard contains the text; the search runs on the server as you type, and the page's address carries it, so a search can be bookmarked or shared.

A saved dataset reloads with every entity it was saved with. One whose values validation refuses, such as a record an importer stored as the server sent it, is kept and reported by **Validate**, never dropped on reload.

**Validate** also runs the checks an installed plugin adds for its standard: for a PRIDE dataset, the ProteomeXchange submission rules (a submitter and a lab head among the contacts, at least one RAW file and the rest) and a lookup of its PSI-MS and modification terms; for a MetaboLights dataset, a lookup of its terms. A term the ontology service could not be asked about is listed under *Not checked*, once per field and value with the number of records that hold it, and does not make the dataset invalid.

**Validate** in the dataset bar checks the whole dataset and lists the records that fail, with their messages, in the panel on the right; it does so from the dataset page and from a record's form alike. Each message names its field by the field's label, and each record's name opens that record's form, with the panel left open to work down the list. The form's own **Validate**, beside **Save**, checks only the record in the form, unsaved values included, and shows its result below the form's buttons.

Each page's browser tab names the page, followed by *Metaseed*: the open dataset's name on its page, *Datasets*, *Plugins*, *FAIRDOM-SEEK*, so several tabs can be told apart; the navigation bar marks the section the page belongs to.

Messages appear at the bottom right, on every page, the Explorer and the Spec Builder included. One that reports a failure, such as an import that was refused, stays until it is closed with its **×**; the others go after five seconds. A message from an action that reloads the page or opens another, such as **Import**, appears on the page that follows. With a dataset open, its bar stays at the top of the **Datasets** page too, with the same standard, version and count as on the dataset's own page.

Under **Related Entities**, each table of child records is headed by its field's label, as the form's fields are (*Biological materials*), and gives its count in its heading (*1 item*, *3 items*). **+ Add** appends an empty row, which is counted at once; it is stored with the form's **Save**, or with **Save** in the row's own form opened by **Edit**. A table leaves out the column that names the record above it, such as *Investigation id* in an Investigation's table of studies: every row names the record whose form is open, and the row's own form shows the link, marked *auto*. The **×** beside a record in the dataset's list deletes that record and the records under it, after asking.

In a table, Tab, Enter and Ctrl with an arrow key move between cells. In a cell that names another record, such as a sample's *Input*, the names that match appear below it as you type; Tab takes the highlighted name, or keeps what you typed when no list is shown yet, and in an empty cell it opens a search of all the names. A block copied from a spreadsheet and pasted into a cell fills the cells from there to the right and down, as far as the table's rows and columns reach, and a message says how many cells it changed, for example *Pasted 6 cells*. Add the rows with **+ Add** before pasting: a pasted line below the last row is left out. A field that holds several values, such as a sample's *Input*, takes them in one cell separated by commas, `plant-01, plant-02`, as a cell of the Excel workbook does, and the table shows them that way. A paste that does not reach the server says so in an error message. A row that a field's setting refuses, such as a value below its minimum, stays in its table without being stored, and **Save** names it: *Not saved: Sample S1: Depth cm: Input should be greater than or equal to 0*. **Save** answers below the form's buttons, as **Validate** does.

A record's form labels each field with the label its profile gives it, and otherwise with the field's name written as words (`unique_id` as *Unique id*); the entity tables head their columns the same way. A text value that holds a line break, such as a description of several paragraphs, is shown in a box of several lines, and saving the record keeps its line breaks. A required field is marked with an asterisk, and turns red only once it has been left empty or holds a value its rules refuse, not when the form opens. A field's note (its description, whether it is required, its format, an example and its rules) opens when the pointer rests on the field's label or on a table's column heading, when the label or heading is tapped on a touch screen, and when the field or one of the column's cells is reached with the keyboard; **Esc** closes it.

**+ New Dataset** asks for two things in this order: the standard and its version, chosen from the cards, where **Start v1.2** starts a dataset of that version, the latest first, and earlier versions are listed under **Older versions**; then the dataset's name, on a screen of its own that says which standard was chosen and offers a way back. A name holds letters, digits, hyphens and underscores, and starts with a letter or digit; text that is not one is made into one, each run of other characters becoming one hyphen and letters lowercase, so *Wheat drought 2024* is saved as `wheat-drought-2024`, the name the dataset page then shows. A name already in use is refused there, and nothing is replaced. A standard with a bundled example also offers **Load Example**, which saves the example as a new dataset named `<standard>-<version>-example`, the version's dots written as underscores, since a name holds none (`miappe-1_2-example`); loading it again never replaces that dataset, even after you changed it, but saves the example under the next free name (`-example-2`, and so on) (#656). **Load Example** on a card skips the name: the example is loaded under the example's own name. If the example cannot be loaded, the error is shown and the dataset you had open is left as it was.
