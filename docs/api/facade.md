# Facade API

The Facade API provides an interactive interface for exploring and creating metadata entities. It features tab completion, built-in help, and guided entity creation. For a step-by-step introduction, see the [ProfileFacade tutorial](../tutorials/facade.md).

## Quick Start

```python
from metaseed import miappe, isa, ProfileFacade

# Use convenience functions
m = miappe()
i = isa()

# Or create directly with explicit version
m = ProfileFacade("miappe", "1.1")

# The records the facade stores are in its client
m.client.get_tree()
```

### Profile shortcuts

`miappe()`, `isa()`, `ena()`, `pride()`, `metabolights()`, `dissco()`, `darwin_core()`, `health_ri_core()` and `rembi()` each take an optional `version` and return a `ProfileFacade` for their profile.

`metaseed.ena`, `metaseed.pride` and `metaseed.metabolights` are also the names of the adapter packages. Python rebinds `metaseed.<name>` to the package when the package is imported, so these three packages are callable: calling the package is the same as calling the shortcut. `from metaseed import ena; ena()` returns the ENA facade whether or not `metaseed.ena` has been imported. A test fails when a shortcut shares its name with a subpackage that is not callable.

## ProfileFacade

`ProfileFacade` is the main entry point for working with a metadata profile.

### Creating a Facade

```python
from metaseed import ProfileFacade

# Load MIAPPE with default version
m = ProfileFacade("miappe")

# Load specific version
m = ProfileFacade("miappe", "1.1")

# Load ISA profile
i = ProfileFacade("isa", "1.0")

# A profile given as a spec, and a client that already holds a dataset
custom = ProfileFacade("custom", spec=spec)
m = ProfileFacade(client)
```

`ProfileFacade(profile, version)` builds a `MetaseedClient` for the profile, `ProfileFacade(profile, spec=...)` one for a spec, and `ProfileFacade(client)` uses the client given. A missing profile raises `ProfileNotFoundError`.

### Properties

| Property | Type | Description |
|----------|------|-------------|
| `profile` | `str` | Profile name (e.g., "miappe") |
| `version` | `str` | Profile version (e.g., "1.1") |
| `entities` | `list[str]` | Available entity names |
| `client` | `MetaseedClient` | The client the facade is built on; it holds the records the facade stores |

### Methods

#### `help(entity_name: str | None = None)`

Display help for the profile or a specific entity.

```python
# Profile overview
m.help()

# Entity-specific help
m.help("Investigation")
```

#### `search(query: str) -> list[str]`

Search for entities or fields by keyword (case-insensitive).

```python
results = m.search("date")
# ['Environment.date', 'Event.date', 'Investigation.submission_date', ...]

results = m.search("sample")
# ['ObservationUnit.samples', 'Sample (entity)']
```

### Entity Access

Access entities via attribute lookup. Tab completion works in Jupyter and IPython.

```python
# Direct access
inv_helper = m.Investigation

# Case-insensitive
inv_helper = m.investigation
```

## EntityType

Each entity type of the profile is a `metaseed.facade.EntityType`, built from the client's `get_entity_schema`, `get_model` and `profile_spec`, with introspection and creation methods.

### Properties

| Property | Type | Description |
|----------|------|-------------|
| `name` | `str` | Entity name |
| `description` | `str` | Entity description from spec |
| `ontology_term` | `str \| None` | Ontology term for the entity |
| `required_fields` | `list[str]` | Required field names |
| `optional_fields` | `list[str]` | Optional field names |
| `all_fields` | `list[str]` | All field names |
| `nested_fields` | `dict[str, str]` | Fields containing nested entities `{field: entity_type}` |
| `child_fields` | `dict[str, str]` | The nested fields that contain their entities `{field: entity_type}` |
| `reference_fields` | `dict[str, tuple[str, str]]` | Fields that refer to another entity `{field: (entity_type, target_field)}` |
| `identifier_field` | `str \| None` | The field that identifies an entity of the type |
| `fields_by_tier` | `dict[str, list[str]]` | Field names grouped into `required`, `recommended` and `optional` |
| `model` | `type[BaseModel]` | The Pydantic model of the type |
| `example_data` | `dict[str, Any]` | Example values from spec |

### Field Introspection

#### `field_info(field_name: str) -> dict[str, Any]`

Get detailed information about a field.

```python
info = m.Investigation.field_info("unique_id")
# {
#     'name': 'unique_id',
#     'type': 'string',
#     'required': True,
#     'description': 'Unique identifier for the investigation.',
#     'ontology_term': 'PPEO:hasIdentifier',
#     'constraints': {'pattern': '^[A-Za-z0-9_-]+$', 'min_length': 1, 'max_length': 100}
# }
```

The dictionary is the field's description, `FieldSpec.describe()`: `name`, `type`, `required` and `description` always, and each of `codename`, `items`, `reference`, `ontology_term`, `ontologies`, `within`, `constraints`, `allowed_values`, `example`, `options`, `unit`, `label` and `tier` when the profile declares it. `allowed_values` is `constraints.enum`, the only values a valid record may hold; `options` are the declared suggestions, which are not enforced (#776). Every surface that describes a field reports this one dictionary, or a subset of it named there: `client.get_entity_fields()`, the MCP tools `get_field_spec` and `get_profile_schema`, the MCP resource `profile://{name}/{version}/entity/{entity}`, and the Spec Builder's diagram. A key one of them reported alone, such as `ontologies`, which tells an agent where `validate_ontology_terms` will look a term up, was missing from the others.

#### `help()`

Print formatted help showing all fields.

```python
m.Investigation.help()
# ============================================================
# Investigation (miappe v1.1)
# ============================================================
#
# A MIAPPE investigation represents a phenotyping project...
#
# --- Required Fields (2) ---
#   * unique_id: string
#   * title: string
# ...
```

#### `example()`

Generate example code for creating the entity.

```python
m.Investigation.example()
# # Create a Investigation
# Investigation = profile.Investigation
#
# instance = Investigation.create(
#     unique_id="...",
#     title="..."
# )
```

### Creating Entities

#### `create(**kwargs) -> BaseModel`

Create an entity instance with validated data. It is stored nowhere. A value the model refuses raises `metaseed.api.ValidationError`, whose `errors` name each field.

```python
import datetime

investigation = m.Investigation.create(
    unique_id="INV-001",
    title="Drought Stress Study",
    description="Investigating drought response in wheat",
    submission_date=datetime.date(2024, 1, 15),
)
```

#### Calling the type

Calling the type validates the values as `create()` does, stores the record in `m.client` with `client.create_entity`, and returns it as a model.

```python
# Validated, stored nowhere
investigation = m.Investigation.create(unique_id="INV-001", title="My Study")

# Validated and stored in m.client
investigation = m.Investigation(unique_id="INV-001", title="My Study")
m.client.get_tree()
```

#### `get_label(instance) -> str`

Get a human-readable label for an entity instance.

```python
inv = m.Investigation(unique_id="INV-001", title="My Study")
label = m.Investigation.get_label(inv)
# "My Study"
```

#### `validate_ontology_terms(data, warn=True) -> list[str]`

Check each ontology-term value of `data` against the ontologies its field names, and return a warning for each one that is wrong. A value that could not be checked, during an outage of the term service, is not reported.

## The dataset

The records the facade stores are in its client. Listing, validating, saving and loading go through it, `m.client`, with the [Client API](client.md):

```python
m = miappe("1.2")
m.Investigation(unique_id="INV-001", title="My Investigation")

m.client.get_tree()            # the stored records
m.client.validate()            # the dataset checked against the profile
document = m.client.serialize()
```

## Convenience Functions

### `miappe(version: str = "1.1") -> ProfileFacade`

```python
from metaseed import miappe

m = miappe()           # Default version
m = miappe("1.1")      # Explicit version
```

### `isa(version: str = "1.0") -> ProfileFacade`

```python
from metaseed import isa

i = isa()              # Default version
i = isa("1.0")         # Explicit version
```

## Nested Structures

Create nested entity structures by composing entity types.

```python
m = miappe()

# Create investigation with nested studies
investigation = m.Investigation(
    unique_id="INV-001",
    title="Complete Phenotyping Project",
    studies=[
        m.Study(
            unique_id="STU-001",
            title="Greenhouse Trial",
        ),
        m.Study(
            unique_id="STU-002",
            title="Field Trial",
        ),
    ],
)

print(len(investigation.studies))  # 2
```

## Discovery Workflow

A typical workflow for exploring an unfamiliar profile:

```python
from metaseed import miappe

# 1. Load the profile
m = miappe()

# 2. See available entities
print(m.entities)

# 3. Get profile overview
m.help()

# 4. Explore a specific entity
m.Investigation.help()

# 5. Check required fields
print(m.Investigation.required_fields)

# 6. Get field details
print(m.Investigation.field_info("unique_id"))

# 7. Find fields by keyword
print(m.search("date"))

# 8. Create an entity
inv = m.Investigation(unique_id="INV-001", title="My Investigation")
```
