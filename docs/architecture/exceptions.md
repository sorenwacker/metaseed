# Exceptions

Metaseed has one exception hierarchy, at the public API boundary, plus module-local exceptions that never cross it.

## Public API hierarchy (`api/errors.py`)

Everything a consumer of `MetaseedClient` can catch inherits from `MetaseedError`.

```python
from metaseed.api.errors import ProfileNotFoundError, ValidationError

try:
    client = MetaseedClient("nonexistent", "1.0")
except ProfileNotFoundError as e:
    print(f"Profile not found: {e.profile}")
```

| Exception | When raised |
|-----------|-------------|
| `ProfileNotFoundError` | Profile or version does not exist; names the extra to install where an uninstalled distribution publishes it. Also a `ValueError`. |
| `InvalidSpecError` | A specification cannot be parsed or is inconsistent: one given to `from_spec` or `from_yaml`, or an installed profile the loader refuses; the message is the loader's reason |
| `EntityNotFoundError` | Entity ID not found in the store |
| `EntityTypeNotFoundError` | Entity type not in the profile schema |
| `ParentFieldError` | No single field of the parent holds a child of the given type: the named one does not, or several do. Also a `ValueError`. |
| `ValidationError` | Entity data fails validation |

## Module-local exceptions

Modules below the API raise their own exceptions and the API layer translates them at its boundary. These are implementation details: code outside the raising module's layer catches the public exception, not these.

| Exception | Module | When raised |
|-----------|--------|-------------|
| `SpecLoadError` | `specs/loader.py` | A profile cannot be loaded. Its subclass `ProfileMissingError` means the profile, or that version of it, is not there; any other `SpecLoadError` means it is there and cannot be read (not valid YAML or LinkML, refused by the profile schema or its rules, or stored in both formats). `MetaseedClient` raises `ProfileNotFoundError` for the first and `InvalidSpecError` for the second, so an invalid profile is not reported as a missing one |
| `SeekApiError` | `seek/client.py` | A SEEK instance answers with an error status. Carries `status_code`, `detail` (what SEEK said was wrong: the JSON:API `errors`, or for a refused form such as `/isa_assays` the messages of the page's `error_explanation` list) and `request_body` (what was sent, at most 4000 characters) |
| `OntologyServiceError` | `services/ontology.py` | OLS did not answer a term lookup (a transport error or a status other than 404). A `TermSourceUnavailableError`, the type every other OLS request raises for an outage, so a caller catching that one catches all of them; it was a plain `Exception` (#835) |

Saving a specification over a stored version (`save_spec`) compares the two first. When the stored file does not load, there is nothing to compare: `save_spec` raises `StoredVersionUnreadableError`, a `ValueError` like every other refusal of a save, naming the reason, and writes nothing. The stored version is repaired through the Spec Builder's **Repair**, or the draft saved as another version.

## Adding an exception

1. If API consumers must catch it, add it to `api/errors.py` inheriting `MetaseedError`; otherwise define it in the module that raises it.
2. Carry structured attributes, not just a message string.

```python
class DatasetNotFoundError(MetaseedError):
    """Dataset not found in storage."""

    def __init__(self, dataset_id: str) -> None:
        self.dataset_id = dataset_id
        super().__init__(f"Dataset '{dataset_id}' not found")
```
