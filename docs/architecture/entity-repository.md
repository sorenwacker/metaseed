# Entity Repository Architecture

The entity repository provides a unified API for entity CRUD operations, enabling consistent data access across UI, MCP, and external integrations.

## Overview

```mermaid
graph TB
    subgraph Consumers
        UI[Web UI]
        MCP[MCP Server]
        Hub[metaseed-hub]
    end

    subgraph Service["Entity Service"]
        ES[EntityService]
    end

    subgraph Repositories["Repository Implementations"]
        MER[MemoryEntityRepository]
    end

    subgraph Storage["Storage Backends"]
        MEM[In-Memory - AppState]
    end

    UI --> ES
    MCP --> ES
    Hub --> ES

    ES --> MER

    MER --> MEM
```

## Components

| Component | Location | Responsibility |
|-----------|----------|----------------|
| **EntityRepository** | `metaseed.repositories.base` | Abstract interface for entity storage |
| **EntityData** | `metaseed.repositories.base` | Transfer object with hierarchy info |
| **MemoryEntityRepository** | `metaseed.repositories.memory` | Wraps in-memory AppState as a repository |
| **EntityService** | `metaseed.ui.services.entities` | Business logic layer |

## EntityRepository Interface

The `EntityRepository` ABC defines the contract for entity persistence:

```python
from metaseed.repositories import EntityRepository, EntityData

class EntityRepository(ABC):
    def list_entities(self, entity_type: str | None = None) -> list[EntityData]: ...
    def get_entity(self, entity_id: str) -> EntityData | None: ...
    def create_entity(self, entity_type: str, data: dict, parent_id: str | None = None) -> EntityData: ...
    def update_entity(self, entity_id: str, data: dict) -> EntityData: ...
    def delete_entity(self, entity_id: str) -> bool: ...
    def get_tree(self) -> list[EntityData]: ...
    def get_profile(self) -> str: ...
    def get_version(self) -> str | None: ...
    def set_profile(self, profile: str, version: str | None = None) -> None: ...
```

## EntityData

The `EntityData` dataclass is the transfer object between repository and consumers:

```python
@dataclass
class EntityData:
    id: str
    entity_type: str
    label: str
    data: dict[str, Any]
    parent_id: str | None = None
    children: list[EntityData] = field(default_factory=list)
```

## Usage Patterns

### UI with AppState

The UI uses `MemoryEntityRepository` to wrap the in-memory `AppState`:

```python
from metaseed.ui.state import AppState
from metaseed.repositories import MemoryEntityRepository
from metaseed.ui.services.entities import EntityService

state = AppState(profile="miappe")
repo = MemoryEntityRepository(state)
service = EntityService(repo)

# Create entity
result = service.create_entity("Investigation", {"title": "My Study"})
```

### Where the entities are stored

`MemoryEntityRepository` is the one implementation: the web interface and the MCP server both edit the open dataset in memory, and the MCP server shares the web interface's session (`agent/mcp/ui_session.py`) rather than a file. Saving the dataset to disk is the dataset repository's job ([Dataset Repository](dataset-repository.md)), which writes atomically. A file-backed entity repository existed until #813 and was removed because no application used it.

## Tree Hierarchy

Entities form a tree structure managed by `TreeNode` parent-child relationships:

```
Investigation (root)
├── Study (parent_id -> Investigation)
│   ├── ObservationUnit (parent_id -> Study)
│   └── BiologicalMaterial (parent_id -> Study)
└── Person (parent_id -> Investigation)
```

The hierarchy is separate from Pydantic model nested fields, which contain string references to related entities.

### Who decides a new entity's parent

The engine's `EntityStore` makes the parent decisions, for every caller: the client, the repositories, the MCP tools and the web interface.

- **Which parent.** A parent named by `parent_id` must be in the store, otherwise `UnknownParentError` is raised and nothing is stored. With no `parent_id`, the parent is the entity a reference field of the new data names (a Sample's `study_ref` naming a Study), looked up by the reference's target type and value. `ProfileFacade.parent_from_references(entity_type, data)` is that lookup, for a caller that needs the parent before it creates.
- **The child's reference to the parent.** Under an explicit parent, a reference field the caller left empty is filled with the value of the field the reference declares as its target (`reference: Study.alias` takes the parent's `alias`).
- **The parent field.** It is the one named, or the parent's single field for the child's type; never a guess among several (ADR 006).

The memory repository, behind the MCP tools and the web interface, adds one rule for interactive creation: a parent with no field for the child's type is refused. The store itself accepts one, because importers and the SEEK sync place entities under ancestors that do not contain them, such as a Sample under the Assay it was measured in.

## Loading a stored dataset

### A node keeps its id across reloads

The web interface's graph reloads the dataset from disk on every poll, every two seconds, and matches nodes by id; a node whose id changes is removed and drawn again, so the graph jumps. Each entity therefore keeps the `_node_id` stored with it. Two entities stored with the same `_node_id` (a record copied into a second parent keeps the copy's id) must still become two nodes, so the second takes the stored id with a suffix counting the repeat, `<id>-2`, then `<id>-3`. The suffix depends only on the order of the file, so it is the same on every load; a random id here gave the duplicates a new identity on every poll.

## Service Operations

All entity operations are methods on `EntityService`; there are no module-level
functions. Construct a service with a repository and call its methods:

```python
from metaseed.ui.state import AppState
from metaseed.repositories import MemoryEntityRepository
from metaseed.ui.services.entities import EntityService

service = EntityService(MemoryEntityRepository(AppState(profile="miappe")))

result = service.create_entity("Investigation", {"title": "Test"})
entities = service.list_entities()          # all entities, grouped by type
tree = service.get_tree()                   # nested tree structure
service.update_entity(result["id"], {"title": "Renamed"})
service.delete_entity(result["id"])
```

## Design Principles

The repository layer, shared by both the entity and dataset repositories,
follows these principles:

1. **Dependency Injection**: Repository passed to the service/manager, not global state
2. **Interface Segregation**: Small, focused repository interfaces
3. **Single Responsibility**: Service handles business logic, repository handles persistence
4. **Open/Closed**: New backends added without modifying existing code
