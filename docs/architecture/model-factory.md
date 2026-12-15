# Model Factory

The Model Factory dynamically generates Pydantic models from YAML schema specifications at runtime. This keeps the YAML specs as the single source of truth and avoids code duplication across profiles and versions.

## How It Works

```mermaid
flowchart LR
    YAML[YAML Spec] --> Factory[Model Factory] --> Model[Pydantic Model]
```

1. **Load**: Read YAML specification file
2. **Parse**: Extract field definitions, types, and constraints
3. **Generate**: Create Pydantic model class with appropriate field types
4. **Register**: Store model in registry for later retrieval

`create_model_from_spec(spec)` builds a class and registers nothing. The registry, which nested-entity resolution reads, is filled only by `get_model` and a `ProfileFacade`, each under the profile and version it was asked for, and each class carries that pair as `__model_key__`. The validators build classes straight from a spec to check constraints; registered under whatever profile was set last in the process, such a class replaced another profile's entity of the same name, so validating an ISA Study after a MIAPPE one made MIAPPE build its Study from the ISA class (#678).

## Usage

```python
from metaseed.models import get_model

Investigation = get_model("Investigation", version="1.1", profile="miappe")

inv = Investigation(
    unique_id="INV001",
    title="Drought tolerance study"
)
```

## Type Mapping

| Schema Type | Python Type |
|-------------|-------------|
| `string` | `str` |
| `integer` | `int` |
| `float` | `float` |
| `boolean` | `bool` |
| `date` | `datetime.date` |
| `datetime` | `datetime.datetime` |
| `uri` | `pydantic.AnyUrl` |
| `ontology_term` | `str` |
| `list` | `list[T]` |
| `entity` | nested model |

## Constraints

YAML spec constraints are mapped to Pydantic field constraints:

| YAML | Pydantic |
|------|----------|
| `pattern` | `pattern` |
| `min_length` | `min_length` |
| `max_length` | `max_length` |
| `minimum` | `ge` |
| `maximum` | `le` |
| `enum` | `Literal` type |

A `pattern` on a `uri` field is the exception: Pydantic cannot apply a regex to `AnyUrl`, so the factory omits it and the validation engine enforces it on the value as written (see [Schema Specs](../api/schema-specs.md#constraints-by-field-type)).

Cross-field validation (date ranges, conditional fields) is handled by separate validators.

## See Also

- [Schema Specs](../api/schema-specs.md) - Specification format
- [Profiles](../profiles/isa.md) - Available profiles
