# Spec Builder Tutorial

The Spec Builder is a visual tool for creating custom profile specifications. It provides an ERD-style canvas for designing entities and their relationships.

The web UI and the [MCP tools](../api/spec-builder-mcp.md) are two interfaces over
the same [Spec Builder Engine](../architecture/spec-builder.md); both produce
identical results.

## Accessing the Spec Builder

Start the web interface with `metaseed ui` and click **Builder** in the top bar.

The tutorial [Build your own standard, then use it](../tutorials/your-own-standard.md) builds a small specification with one rule of each type and records a dataset with it.

## Creating a New Specification

### Start from Scratch

Click **Start from Scratch** to create an empty specification.

### Clone a Template

Select a built-in profile (MIAPPE, ISA, etc.) as a starting point. This copies all entities and fields, which you can then modify.

## Core Concepts

### Entities

Entities are the main data structures in your specification (e.g., Project, Investigation, Sample). Each entity has:

- **Name**: PascalCase identifier (e.g., `BiologicalMaterial`)
- **Description**: Human-readable explanation
- **Fields**: The data fields this entity contains

For a specification whose datasets are pushed to FAIRDOM-SEEK, the entity editor's **SEEK** settings say what the entity becomes there: its **SEEK role** (the ISA object, such as Investigation, Study or Assay), the **ISA template** whose columns its fields are (for the sample-level roles), and the **Extended metadata type** its fields are pushed into (for the Investigation, Study and Assay roles). Each names a template or type installed on the SEEK instance by its title. A role that is not one of the editor's choices, which only a script can send, is refused with the roles there are, and the entity is left as it was. See [SEEK-ready profiles](seek-ready-profiles.md).

An edit the specification cannot hold is refused, and the editor names the reason: a name another entity or field has, a second field marked as the identifier, an unknown ISA tag, a validation rule named like another, a root entity that does not exist, or a version not in `MAJOR.MINOR` or `MAJOR.MINOR.PATCH` form. Nothing changes then.

### Fields

Fields define the data within an entity. Each field has:

| Property | Description |
|----------|-------------|
| Name | snake_case identifier (e.g., `sample_id`) |
| Type | Data type (see below) |
| Required | Whether the field must have a value |
| Description | Human-readable explanation |
| Items/Target | For `list` and `entity` types, the target entity |
| Owns | For `list`/`entity` fields, marks the target as a **containment child** rather than a lookup or embedded value-object. Drives the entity tree. |
| Identifier / Label | Declare which field is the entity's identifier and which is its display label, instead of relying on field position. |
| Tier | Advisory completeness tier (`required` / `recommended` / `optional`); `Required` remains the validation rule. |
| Display label / Unit / Example | Presentation metadata used when generating forms and templates. |
| Suggested Values | Values the entity form, the tables and the workbook offer as you type, one per line; any other value is accepted and nothing checks them. To restrict a field to a list, fill in **Allowed Values** under Constraints instead. |

The identity, ownership, and metadata markers correspond to the `owns`,
`is_identifier`, `is_label`, `tier`, `label`, `unit`, `example`, and `options`
keys in the [specification language](../api/schema-specs.md#field-markers).
Leaving a marker unset writes nothing to the spec, so an existing profile is not
changed by opening and re-saving it.

> **Owns is all-or-nothing per profile.** Once any field in the spec is marked
> *Owns*, the tree is built strictly from owned relationships across every
> entity. Mark **all** genuine containment fields, or an unmarked child will
> appear inline on its parent rather than as its own tree node.

### Field Types

| Type | Description | Items/Target |
|------|-------------|--------------|
| `string` | Text value | - |
| `integer` | Whole number | - |
| `float` | Decimal number | - |
| `boolean` | True/false | - |
| `date` | Date (YYYY-MM-DD) | - |
| `datetime` | Date and time | - |
| `uri` | URL or URI | - |
| `ontology_term` | Ontology reference | - |
| `list` | List of items | Entity name or primitive type |
| `entity` | Single nested object | Entity name |

## Modeling Relationships

There are several ways to connect entities:

### 1. Nested Lists (Hierarchical)

Use `type: list` with `Items/Target` set to an entity name.

```yaml
Project:
  fields:
    - name: investigations
      type: list
      items: Investigation
```

This embeds Investigation objects inside Project. Data is hierarchical/nested.

**Use when**: Parent contains children (e.g., Project contains Investigations).

**Auto-created fields**: When you add a list field pointing to another entity, the Spec Builder automatically:

1. Adds an `identifier` field to the parent entity (if missing)
2. Adds a back-reference field to the child entity (e.g., `project_id` with `reference: Project.identifier`)

This ensures children can reference their parent without manual setup.

### 2. Single Nested Entity

Use `type: entity` with `Items/Target` set to an entity name.

```yaml
Sample:
  fields:
    - name: location
      type: entity
      items: Location
```

This embeds a single Location object inside Sample.

**Use when**: One-to-one relationship with embedded data.

### 3. Foreign Key Reference

Use `type: string` with the **Reference** field (under Advanced) set to `Entity.field`.

```yaml
Sample:
  fields:
    - name: location_id
      type: string
      reference: Location.identifier
```

This stores only the ID, with validation that the referenced Location exists.

**Use when**: Relational-style data where entities exist independently.

### 4. Parent link (filled from the parent)

A child that names its parent carries a `reference` to the parent's identifier:

```yaml
Investigation:
  fields:
    - name: project_id
      type: string
      reference: Project.identifier
```

Where an Investigation is nested under a Project, `project_id` is its parent link: metaseed fills it from the parent when the record is added, keeps it in step when the record is saved or the parent's identifier changes, and shows it read-only, marked *(auto)*, in every form and table. Editing the value never moves the record ([The field naming a record's parent](../specification/system-specification.md#the-field-naming-a-records-parent)). Nesting one entity in another creates this field for you.

**Use when**: the child's records should say which parent they belong to, for example so a table exported per entity type can be joined back.

## Example: Research Project Structure

Here's a typical hierarchical structure:

```yaml
name: research-project
root_entity: Project

entities:
  Project:
    fields:
      - name: identifier
        type: string
        required: true
      - name: title
        type: string
        required: true
      - name: investigations
        type: list
        items: Investigation

  Investigation:
    fields:
      - name: identifier
        type: string
        required: true
      - name: title
        type: string
      - name: studies
        type: list
        items: Study
      - name: contacts
        type: list
        items: Person

  Study:
    fields:
      - name: identifier
        type: string
        required: true
      - name: title
        type: string
      - name: start_date
        type: date
      - name: samples
        type: list
        items: Sample

  Sample:
    fields:
      - name: identifier
        type: string
        required: true
      - name: organism
        type: string
      - name: collection_date
        type: date

  Person:
    fields:
      - name: name
        type: string
        required: true
      - name: email
        type: string
      - name: affiliation
        type: string
```

## Adding Entities via the UI

Click **New Entity** at the top of the sidebar, drag it onto the canvas, or double-click the canvas, and name the entity in the dialog. Click an entity on the canvas to open it in the entity panel. **Hide** in the panel's header, or right-click on the canvas, hides an entity from the diagram without changing the specification; **Show All** brings every hidden entity back.

## Adding Fields via the UI

1. Click an entity in the ERD canvas
2. In the right panel, click **+ Add Field**
3. Enter field name (snake_case)
4. Select field type
5. For `list` or `entity` types, set **Items/Target** to the entity name
6. Click **Save Field**

The ERD canvas follows every field edit without a reload: adding, changing, moving or removing a field redraws that entity's box and its relationship lines in place, and the other entities keep their positions.

### Type-Specific Settings

For certain field types, additional settings appear:

| Field Type | Settings |
|------------|----------|
| `list`, `entity` | Items/Target - the entity to embed |
| `ontology_term` | Ontologies - OLS IDs to search (e.g., `po, chebi`) |

### Constraints

The Constraints section shows options relevant to the selected field type:

**String/URI fields:**
- Pattern (with presets for Email, URL, ORCID, DOI)
- Min/Max Length
- Allowed Values (enum), one per line

**Numeric fields (integer/float):**
- Minimum/Maximum value

**List fields:**
- Min/Max Items

Suggested Values and Allowed Values both take one value per line, so a value may hold a comma, such as `Tanzania, United Republic of`.

### Advanced Field Options

Expand the **Advanced** section to access:

- **Codename**: Alternative name for code generation (camelCase)
- **Ontology Term**: Semantic reference (e.g., `MIAPPE:DM-1`)
- **Unique Within**: Enforce uniqueness (`parent` or `global`)
- **Reference**: Foreign key validation (`Entity.field`)

## Validation Rules

Rules check more than one field or record at a time. Open the **Rules** tab in the sidebar, type a name for the rule and click **+ Add**; the rule opens in a dialog. Click a rule in the list to edit it, or **x** to delete it. The dialog shows the settings of the chosen **Rule Type**; **Save Rule** saves those and no others, and a refused save is explained in the dialog.

**Rule Type** is one of:

- **Conditional**: fields that must have a value together, written over field names (`A OR B`, `A AND B`), or fields required when other fields hold given values (**Require these fields** ... **when**). A comparison such as `end_date >= start_date` checks that the right-hand field is not after the left-hand one, the same as under **Date Range** or **Auto-detect**.
- **Date Range**: a start field that may not come after an end field.
- **Coordinate Pair**: a latitude and a longitude field that are given together.
- **List Cardinality**: the fewest and most items a list field may hold.
- **Uniqueness**: a field whose value may not repeat, within a parent or across the dataset.
- **Reference Integrity**: a field whose value must name a record of another entity.
- **Auto-detect from fields**: the type is read from the fields you fill in.

**Applies To** names the entities the rule checks: `all`, one entity, or several separated by commas. Names match however they are spelled, so `sample-type`, `sample_type` and `SampleType` name the same entity. Renaming or deleting an entity updates every rule that names it, in any of those spellings.

## Arranging the Diagram

The toolbar above the diagram has two layouts. **Layout** arranges the entities by force, which keeps entities joined by a reference close together. **Tree** arranges them as the containment tree the specification describes, with the root entity at the top and each nested entity one level below the entity that holds it; levels and neighbours are spaced by the size of their boxes, so no two entities overlap. **Tree** is a toggle: selecting it again, or selecting **Layout**, returns to the free arrangement, and the button is highlighted while the tree is shown. Neither layout changes the specification.

## Saving and Exporting

### Save

Click **Save** to store your specification. Saved specs appear in "Your Specifications" on the start page, where **Edit v1.0** opens one again; the note beside the diagram's entity count then reads *Editing my-profile v1.0*. A specification opened from a template, or one of yours given a new name, reads *Cloned from …* instead, since **Save** stores it as a new specification. Until then, every change is held in the editor only: **Apply** in the **Profile** tab and in the entity panel answers *Applied*, and the star after the name in the header shows that the specification has changes **Save** has not stored yet.

The **Name** field takes lowercase letters, digits and single hyphens between them, for example `my-profile`. While you type, capitals become lowercase and other characters become a hyphen, so `My Profile` becomes `my-profile`; a hyphen at either end is removed when you leave the field, not while you type, so the hyphen in `soil-survey` can be typed. The save is refused for a name in another form, such as `My Profile` sent by a script.

The **Version** field takes `MAJOR.MINOR` or `MAJOR.MINOR.PATCH`, for example `1.2` or `1.2.1`; the hint under the field says so. A value in another form, such as `v1.2` or `1.2-draft`, is marked as you type and the save is refused. Raise MAJOR when a dataset that was valid may now fail, MINOR when the profile only gains or loosens something, and PATCH when only descriptions, display names, labels or examples changed ([Profile Versioning](../api/schema-specs.md#profile-versioning)).

Specs are saved to:

- Linux/macOS: `~/.local/share/metaseed/specs/`
- Windows: `%LOCALAPPDATA%/metaseed/specs/`

A saved specification is listed under **+ New Dataset** on the **Datasets** page, by its display name; **Start v1.0** (its version) makes a dataset with it. Once a saved dataset uses a version, a change that could make its records fail, such as a new rule or a newly required field, is refused for that version: **Save** names the change and the datasets, and the version to save it as instead, for example `2.0` ([Profile Versioning](../api/schema-specs.md#profile-versioning)). A change that cannot make its records fail, such as a new optional field, is saved under the same version, and a dataset open on that version shows it at once. **Save** answers with the specification's display name and version, for example *Saved Soil Survey 1.0*.

A dataset stays on the version it was made with. Once a newer version is saved, the dataset's toolbar offers **Upgrade to v2.0**. It first lists what the upgrade changes for that dataset: the values of fields the new version no longer has, which are dropped, and how many records will not pass the new version's checks, which keep their values and are shown by **Validate** afterwards. **Upgrade** saves the dataset under its name, now on the new version; it upgrades the dataset as last saved, so save the record you are editing first. A record whose type the new version no longer has blocks the upgrade, since it would be lost; the dialog names it. `metaseed dataset upgrade <name>` reports the same and writes it with `--apply`.

### A specification the current rules refuse

A rule added to the specification format in a newer metaseed applies to every specification saved before it. One that breaks the rule no longer loads: since 0.69.0, for example, a `list` field with a `pattern` must say its item type (`items: string`), because the pattern applies to each item. Such a specification still appears under "Your Specifications", and opening it shows a **Repair** page instead of the editor. The page names every problem by entity and field (for example `Agent.agent_type: a pattern applies to each item of a list of strings, but this list holds no item type`) and holds the stored file's text; correct the entries it names and click **Save repaired specification**. The text is checked against the current rules first and written to the file only when it passes; the editor then opens it. A text that still fails is not written, and the page names the next problem.

A dataset built on such a specification cannot be opened either. Opening it shows the datasets list with a notice naming the specification and its problem, and a **Repair** button that opens the same page.

The Repair page edits only your own specifications, under the specs folder below. At the command line, edit the file itself; `metaseed spec validate <file>` names what is wrong.

### Export

Click **Export** to download the specification as a YAML file, or **LinkML** to download it as a LinkML schema, the format the shipped profiles are stored in and LinkML's generators read (see [LinkML](../architecture/linkml.md)). **Import YAML** on the start page reads either file: a LinkML schema written by metaseed comes back as the same specification. **Docs MD**, **Docs CSV** and **Docs XLSX** download its documentation: every entity in containment order with its fields, descriptions, constraints and examples, as described under [Specification Documentation](spec-merge.md#specification-documentation).

### Preview

Click **Preview** to see the generated YAML before saving; **Copy** in the preview puts it on the clipboard.

## Common Patterns

### Identifier Fields

Most entities need an identifier:

```yaml
- name: identifier
  type: string
  required: true
  unique_within: global
```

### Required vs Optional

Mark essential fields as required. Optional fields provide flexibility:

```yaml
- name: title
  type: string
  required: true    # Must have a title

- name: description
  type: string
  required: false   # Description is optional
```

### Lists with Constraints

Ensure lists have at least one item:

```yaml
- name: samples
  type: list
  items: Sample
  constraints:
    min_items: 1
```

## Tips

1. **Start with the hierarchy**: Decide which entity is the root and how others nest inside it.

2. **Add identifiers first**: Every entity that will be referenced needs an identifier field.

3. **Use Preview often**: Check the YAML output to verify your structure.

4. **Clone existing profiles**: Start from MIAPPE or ISA to see established patterns.

5. **Keep it simple**: Only add fields you actually need. You can extend later.
