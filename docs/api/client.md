# MetaseedClient API

`MetaseedClient` is the recommended entry point for programmatic use of metaseed. It provides a clean, stable API for working with metadata schemas, creating entities, and validating data. For a step-by-step introduction, see the [MetaseedClient tutorial](../tutorials/client.md).

## Quick Start

```python
from metaseed import MetaseedClient

# Create a client for a specific profile
client = MetaseedClient("miappe", "1.2")

# Create entities
inv = client.create_entity("Investigation", {
    "unique_id": "INV-001",
    "title": "Drought Tolerance Study"
})

study = client.create_entity("Study", {
    "unique_id": "STU-001",
    "title": "Field Trial 2024"
}, parent_id=inv.id)

# Validate all entities
result = client.validate()
if not result.valid:
    for issue in result.issues:
        print(f"{issue.field}: {issue.message}")

# Serialize for storage
data = client.serialize()
```

## Creating a Client

### From a profile name

```python
# Use latest version
client = MetaseedClient("miappe")

# Specify version
client = MetaseedClient("miappe", "1.2")
client = MetaseedClient("isa", "1.0")
client = MetaseedClient("ena", "1.0")
```

### From a custom spec

Use `from_spec()` when working with custom or dynamically-generated schemas:

```python
spec = {
    "version": "1.0",
    "name": "custom-profile",
    "entities": {
        "Sample": {
            "description": "A biological sample",
            "fields": [
                {"name": "id", "type": "string", "required": True, "description": "Unique ID"},
                {"name": "name", "type": "string", "required": False, "description": "Display name"}
            ]
        }
    }
}

client = MetaseedClient.from_spec(spec)
```

## Entity CRUD Operations

### Create

```python
entity = client.create_entity("Investigation", {
    "unique_id": "INV-001",
    "title": "My Study"
})

# With parent relationship
child = client.create_entity("Study", {
    "unique_id": "STU-001",
    "title": "Child Study",
    "investigation_id": "INV-001"
}, parent_id=entity.id)
```

`parent_id` must be the id of an entity in the dataset: an unknown one raises `EntityNotFoundError` and creates nothing. An entity under no parent the dataset holds is reached by neither `validate()` nor a save, which both start at the roots, so it would otherwise vanish on the next save while the call reported success. When the parent holds the child's type in several fields, name the one with `parent_field`; without it `create_entity` raises `ParentFieldError`, which names the fields (see [Containment](#containment-where-a-child-goes)):

```python
client.create_entity("Agent", {"name": "Publisher"}, parent_id=catalog.id, parent_field="publisher")
```

### Permissive Mode (skip_validation)

For progressive editing where users fill in fields over multiple sessions:

```python
# Create draft with incomplete data (skips Pydantic validation)
draft = client.create_entity(
    "Investigation",
    {"title": "Work in progress"},  # missing required unique_id
    skip_validation=True,
)

# Update draft without validation
client.update_entity(
    draft.id,
    {"title": "Still working on it"},
    skip_validation=True,
)

# Validate when ready to check for issues
result = client.validate_entity(draft.id)
if not result.valid:
    for issue in result.issues:
        print(f"Warning: {issue.field}: {issue.message}")
```

A permissive write keeps every value, converted where its field accepts it. A value in a `date`, `datetime`, `integer`, `float` or `boolean` field that the field accepts is stored as that type, as a validated write stores it: `"2024-01-02"` in a date field is a `date`, `"3"` in an integer field is `3`. A value the field does not accept, such as `"soon"` in a date field, is stored as typed, and validation reports it (#851).

This is useful for web forms where:
- Users create entities with minimal data
- Fields are filled in over multiple sessions
- Validation warnings are shown but don't block saving

Loading a nested document (`load_nested`, `load_yaml`, and so the shipped
examples and every YAML the exporter writes) is permissive in the same way, but
it validates first and only falls back when pydantic refuses. A well-formed
entity therefore gets the profile's declared types: `insert_size: "250"` is stored
as the integer `250`, and a quoted `run_date` as a `date`. This matters because
a serialization cannot carry the type — YAML quotes a date, and the Excel export
writes every cell as text on purpose, since Excel otherwise reads gene names as
dates and strips leading zeros from identifiers.

What pydantic refuses is stored as written, exactly as before:

- an entity missing a required field, because the UI persists a draft on purpose
- a value that is not the declared type, because `n/a` in an integer field is
  what a person typed, and replacing it with nothing to satisfy a schema would
  delete their input

`validate()` reports both, so nothing is hidden and no entity is dropped. The
difference is only that a value which *can* be read as its declared type now is.

### Read

```python
entity = client.get_entity(entity_id)

print(entity.id)
print(entity.entity_type)
print(entity.data)
print(entity.label)  # Derived display label
print(entity["unique_id"])  # Subscript access
```

### Update

```python
entity = client.update_entity(entity_id, {
    "unique_id": "INV-001",
    "title": "Updated Title"
})
```

### Delete

```python
client.delete_entity(entity_id)
```

## Tree Navigation

```python
# Get complete tree
tree = client.get_tree()
for node in tree:
    print(f"{node.entity_type}: {node.label}")
    for child in node.children:
        print(f"  - {child.label}")

# Get root entities only
roots = client.get_roots()

# Get children of a specific entity
children = client.get_children(parent_id)

# Get label for an entity
label = client.get_entity_label(entity_id)
```

## Serialization

### Save

```python
import json

# Default flat format (list of entities with _type metadata)
data = client.serialize()

# Tree format (nested hierarchy with labels)
data = client.serialize(format="tree")

with open("dataset.json", "w") as f:
    json.dump(data, f, indent=2)
```

### Load

```python
with open("dataset.json") as f:
    data = json.load(f)

# Auto-detects format (flat or tree)
client.load(data)

# Load from YAML file
client.load_yaml("dataset.yaml")
```

`load_yaml` reads both shapes a dataset comes in. A list, or a mapping with an
`entities:` key, is the serialization `serialize()` writes, where each entity
carries its `_type`. Anything else is a nested document — a root object with its
children embedded in its own fields, which is how the shipped examples and
hand-written datasets are written:

```yaml
unique_id: INV-2024-WHEAT-001
title: Impact of drought stress on wheat yield
studies:
  - unique_id: STU-2024-001
    title: Field trial 2024
```

```python
client = MetaseedClient(profile="miappe", version="1.1")
client.load_yaml("wheat-drought-study.yaml")   # root and every nested entity
```

Where a profile declares containment with `owns` markers, only owned fields
become entities of their own; an embedded value-object stays inline. A plain
string in a child field is a reference, not a child, and is left alone.

An entity in the `entities:` list may hold children written inside its fields, as a saved-dataset file built by hand from an example does. `load()` makes each such child an entity of its own under that parent, recursively, and takes it out of the parent's field so a save writes it once. The exception is a field in which the list already stores children of that parent as records of their own: there, the objects written inside the parent are an old copy of those records, which may be out of date (a renamed record keeps its old name in the copy), and the records count, as everywhere else. The decision is made per field: a parent holding one type in several fields, such as a DCAT catalogue's Agents in `creator` and `publisher`, has the Agents written inside `publisher` loaded even when its creators are stored as records. A stored child that records no field (a file written before `_parent_field`) may be in any field that holds its type, so it counts for each of them. Before, every child written inside its parent stayed there, where validation, link checks and the SEEK sync did not see it, and nothing reported it (#500).

A tree node without an `id` is loaded under a generated one, and its children are attached to that generated id — a stored id is not required to keep a subtree together.

### Permissive loading

`load()` is strict by default: a tree node whose `entity_type` is missing or not defined by the profile aborts the whole load, so one bad node makes a whole dataset unreadable. Pass `on_skip` to load permissively instead. The callback turns the mode on *and* receives every dropped node, so a permissive load cannot discard data without telling the caller:

```python
from metaseed import MetaseedClient, SkippedNode

skipped: list[SkippedNode] = []
client = MetaseedClient("miappe", "1.2")
loaded = client.load(data, on_skip=skipped.append)

for skip in skipped:
    print(f"dropped {skip.entity_type!r}: {skip.reason}")
```

A skipped node takes its subtree with it. Re-parenting the orphans to the skipped node's parent would assert a parent-child link the payload never stated and the profile may not permit, so `load()` drops what it cannot place rather than inventing structure. `SkippedNode.node` holds the raw payload node, including the dropped subtree, so a caller that wants to recover the children has them.

| `SkippedNode` field | Meaning |
|---------------------|---------|
| `entity_type` | The node's `entity_type`, or `None` if absent or not a string |
| `reason` | Why the node could not be loaded |
| `node` | The raw payload node, including its dropped subtree |
| `descendants_dropped` | Number of nodes below it that were dropped with it |

The flat format reports through `on_skip` too (#513). It is loaded entity by entity and drops an entity it cannot place, one with no `_type`, a type the profile does not define, or values the entity cannot be constructed from, whether or not `on_skip` is passed; the callback receives each one with `node` set to the stored entity and `descendants_dropped` 0, since a flat entity holds no subtree. Without `on_skip` the drop is only logged, so a caller that writes back what it loaded passes `on_skip` and refuses when it is called, as `metaseed dataset import` does.

### Fields the profile does not define

A stored entity can carry a value under a field name its profile does not define, most often a field that a later version of the profile renamed or removed. The flat format keeps such a value: `load()` holds it beside the entity, `serialize()` writes it back unchanged, and updating the entity's declared fields leaves it in place. Dropping it on load lost it at the next save, since the web interface and the MCP server save the dataset they loaded.

`Entity.undeclared` holds them by field name (empty for most entities), and `remove_undeclared(entity_id, field)` removes one:

```python
from metaseed import MetaseedClient

client = MetaseedClient("miappe", "1.2")
client.load({"entities": [
    {"_type": "Investigation", "unique_id": "INV-1", "title": "Drought", "retired_note": "kept"},
]})
(root,) = client.get_roots()
assert client.get_entity(root.id).undeclared == {"retired_note": "kept"}
client.remove_undeclared(root.id, "retired_note")
assert client.get_entity(root.id).undeclared == {}
```

Validation reports each one as a value issue on that field, with a message naming the entity type it is not a field of, so a dataset carrying one is not valid against its profile until the value is moved to a declared field or removed. In the web interface the entity's form lists these values under **Not in this profile**, each with a control that removes it.

Such values arrive with whole datasets, not through editing, which refuses a field the profile does not define: a dataset file written by a script, an import, a pull from metaseed-hub, or a profile edited after the data was saved. Opening a dataset therefore says so. The web interface names each field and how many values it holds above the dataset's tree, and the MCP `load_dataset` result carries the same counts as `undeclared`, keyed `Type.field`.

The tree format does not carry them: its `data` holds the declared fields only.

### Serialization Formats

**Flat format** (default):
```json
{
  "profile": "miappe",
  "version": "1.2",
  "entities": [
    {"_type": "Investigation", "unique_id": "INV-1", "title": "..."},
    {"_type": "Study", "unique_id": "STU-1", "_parent_unique_id": "INV-1"}
  ]
}
```

**Tree format**:
```json
{
  "profile": "miappe",
  "version": "1.2",
  "tree": [
    {
      "id": "node-1",
      "entity_type": "Investigation",
      "label": "INV-1",
      "data": {"unique_id": "INV-1", "title": "..."},
      "parent_field": null,
      "children": [...]
    }
  ]
}
```

`parent_field` names the field of the parent that holds the node (`null` on a root). It is required when the parent holds the child's type in more than one field, such as a SEEK Study's Persons.

### Clear

```python
client.clear()
```

## Validation

### Validate all entities

```python
result = client.validate()

if result.valid:
    print("All entities valid")
else:
    for issue in result.issues:
        print(f"{issue.field}: {issue.message} (rule: {issue.rule})")
for warning in result.warnings:
    print(f"not checked: {warning.field}: {warning.message}")
```

A value in an `ontology_term` field is looked up through the configured term sources. A term no source knows is an issue; a term that could not be looked up, because a source is down, is a warning, and does not make the result invalid.

Children are stored as separate nodes under their parent, so a parent's own nested list is empty even when it has children. Validation therefore puts each child back into the parent field that holds it before judging the parent, and a list-cardinality rule (for example "a Run must have at least one file") counts the children in the tree. This is one function, `metaseed.engine.children.data_with_children`, used wherever a dataset is validated: `client.validate()`, the MCP `validate_dataset` tool and the web application's validation. With `nested=True` it embeds the whole subtree, each record naming its node, for the dataset-level passes (references, uniqueness). Those once read a second copy of the embedding that lacked its list branch: a parent whose list field was stored as `null` kept only its last child, and a broken reference in an earlier child went unreported (#834).

A child is put into the field it was recorded in. A child that records none, such as a File an importer linked to its Run by `run_ref` alone, goes into the one nested field of the parent that takes its entity type. When the parent has several fields of that type and the child records none, the field is not guessed: the child is left out of the parent's lists and is still validated on its own.

### Validate a specific entity

```python
result = client.validate_entity(entity_id)

# Use ValidationResult as bool
if result:
    print("Valid")
else:
    print(f"Found {result.error_count} errors")

# Get errors for a specific field
field_errors = result.get_field_errors("title")
```

## Schema Introspection

### List entity types

```python
types = client.list_entity_types()
# ['Investigation', 'Study', 'Person', 'Sample', ...]
```

### Get field information

```python
fields = client.get_entity_fields("Investigation")

for field in fields:
    status = "(required)" if field.required else ""
    print(f"{field.name}: {field.type} {status}")
    print(f"  {field.description}")
```

### Get complete schema

```python
schema = client.get_entity_schema("Investigation")

print(f"Entity: {schema.name}")
print(f"Description: {schema.description}")
print(f"Required fields: {schema.required_fields}")
print(f"Optional fields: {schema.optional_fields}")
print(f"Holds: {dict(schema.nested_fields)}")      # {"studies": "Study", ...}
print(f"Refers to: {dict(schema.reference_fields)}")
print(f"Identified by: {schema.identifier_field}")
```

`get_entity_schema` raises `EntityTypeNotFoundError` for a type the profile does not define; `find_entity_schema` returns `None` instead, for data whose types have not been checked. A client's schemas do not change, so each type's schema is built once.

### Containment: where a child goes

The shape of a containment field decides how many entities it holds and which field a new child lands in ([ADR 005](../architecture/decisions/005-the-tree-owns-link-and-unlink.md), [ADR 006](../architecture/decisions/006-relationships-are-recorded-edges.md)):

```python
client.holds_exactly_one("Study", "contact")        # True for a `type: entity` field
client.choose_parent_field("Investigation", "Study")  # "studies"
# Several fields holding the type and none named raises ParentFieldError,
# which names them: choose_parent_field("Catalog", "Agent", "publisher").
```

`create_entity` places a child under its parent without changing the parent's values. `name_in_parent` also writes the child's identifier into the parent field that holds it: a list field gains it once, an exactly-one field keeps the first child it names. `delete_entity` removes the identifier again. `parent_named_by` finds the record a reference field of new data names, the parent `create_entity` picks when none is given, before anything is stored:

```python
study = client.create_entity("Study", {"unique_id": "STU-1", "title": "S"}, parent_id=inv.id)
client.name_in_parent(study.id)                        # "studies"; inv's studies: ["STU-1"]
client.parent_named_by("Sample", {"study_ref": "STU-1"})  # study.id, or None
```

### Documents, entity data and the graph

```python
client.load_nested(document)                      # root values with children embedded
data = client.get_entity_data(entity_id)          # one entity's values
full = client.get_entity_data(entity_id, with_children=True)  # and its children's, one level
graph = client.to_graph()                         # {"nodes": [...], "edges": [...], "entity_types": [...]}
links = client.link_report()                      # .unplaced fails a dataset, .warnings are advice
name = client.export_filename("xlsx")             # "261217-miappe-1-2-INV-1.xlsx"
spec = client.profile_spec                        # a copy of the profile it validates against
```

### Checking data before it is stored

A form checks what was entered before it stores it. `check_data` validates values against an entity type's model and returns them as the model normalizes them; it stores nothing:

```python
values = client.check_data("Study", {"unique_id": "STU-1", "title": "Drought trial"})
# A value the model refuses raises ValidationError; its .errors hold one entry
# per field, so a year given as "last spring" gives an entry whose "field" is "year".
# Required values are not checked here: client.validate() reports them.
```

`parent_links` names the fields of a type that link a record to a parent of the given type, which the engine sets from the record's place in the tree, and `root_entity` is the profile's root entity type:

```python
client.parent_links("Person", "Investigation")    # {"investigation_id": "unique_id"}
client.root_entity                                # "Investigation", or None
```

A row a form holds before it is stored is labelled as the tree would label it, and one field of a schema is looked up by name:

```python
client.label_of("Study", {"unique_id": "STU-1", "title": "Drought trial"})  # "Drought trial"
client.identifier_of("Study", {"unique_id": "STU-1"})  # "STU-1"; None for a draft without one
client.get_entity_schema("Study").field("title").required   # a FieldInfo; KeyError if absent
```

## Error Handling

All errors inherit from `MetaseedError`:

```python
from metaseed import (
    MetaseedError,
    ProfileNotFoundError,
    EntityNotFoundError,
    EntityTypeNotFoundError,
)

try:
    client = MetaseedClient("invalid-profile")
except ProfileNotFoundError as e:
    print(f"Profile not found: {e.profile}")

try:
    entity = client.get_entity("invalid-id")
except EntityNotFoundError as e:
    print(f"Entity not found: {e.entity_id}")

try:
    client.create_entity("InvalidType", {})
except EntityTypeNotFoundError as e:
    print(f"Type {e.entity_type} not in {e.profile}")

# Catch all metaseed errors
try:
    ...
except MetaseedError as e:
    print(f"Metaseed error: {e}")
```

## Domain Objects

### Entity

Represents a stored entity instance:

```python
entity.id           # Unique identifier
entity.entity_type  # Type name (e.g., "Investigation")
entity.data         # Field values dict
entity.parent_id    # Parent entity ID or None
entity.label        # Derived display label
entity.get("field", default)  # Get field with default
entity["field"]     # Get field (raises KeyError if missing)
```

### EntityNode

Represents an entity in the tree hierarchy:

```python
node.id             # Unique identifier
node.entity_type    # Type name
node.label          # Display label
node.has_children   # Boolean
node.children       # List of child EntityNodes
node.parent_field   # Parent field holding this node (ADR 006), or None
node.to_dict()      # Convert to dictionary
```

### FieldInfo

Describes an entity field:

```python
field.name          # Field name
field.type          # Type string (e.g., "string", "list")
field.required      # Boolean
field.description   # Human-readable description
field.ontology_term # Optional ontology reference
field.items         # Item type for lists
field.constraints   # Validation constraints dict
field.allowed_values # The values a valid record may hold (constraints.enum), or None
field.options       # Suggested values, offered and not enforced, or None
```

### EntitySchema

Complete schema for an entity type:

```python
schema.name           # Entity name
schema.description    # Description
schema.ontology_term  # Optional ontology reference
schema.fields         # Tuple of FieldInfo
schema.required_fields   # Tuple of required field names
schema.optional_fields   # Tuple of optional field names
schema.all_field_names   # All field names
schema.nested_fields     # Read-only {field: entity type} for fields holding entities
schema.child_fields      # Read-only {field: entity type} for the tree's children
schema.reference_fields  # Read-only {field: (entity type, identifier field)}
schema.identifier_field  # The identifying field, or None
schema.external_reference_fields  # Reference fields whose target may be outside the dataset
schema.field("title")    # The FieldInfo of one field; KeyError if absent
```

### ValidationResult

Result of validation:

```python
result.valid        # Boolean: no issues; warnings do not count
result.issues       # List of ValidationIssue
result.warnings     # List of ValidationIssue: what could not be checked
result.error_count  # Number of issues
bool(result)        # True if valid
result.get_field_errors("field")  # Filter issues by field
```

### ValidationIssue

A single validation issue:

```python
issue.field      # The bare field name, e.g. "title"
issue.entity_id  # Which entity instance the issue is about
issue.message    # Error message
issue.rule       # Which spec rule failed, e.g. "required_fields"
```

## Comparison with ProfileFacade

| Feature | MetaseedClient | ProfileFacade |
|---------|---------------|---------------|
| Primary use | Programmatic API | Interactive/Jupyter |
| Entity storage | Built-in | Built-in |
| Tab completion | No | Yes |
| Direct model creation | No | Yes (`facade.Investigation(...)`) |
| Schema introspection | `get_entity_fields()` | `helper.field_info()` |
| Validation | `validate()` | Manual via validators |

For interactive use in Jupyter notebooks, the `ProfileFacade` convenience functions (`miappe()`, `isa()`, etc.) may be more convenient due to their tab-completion support.
