# Architecture Overview

Schema-driven architecture where YAML specs define metadata structure, and Pydantic models are generated at runtime.

```mermaid
graph TB
    subgraph Interfaces
        CLI[CLI - Typer]
        Web[Web - HTMX]
        API[REST API - FastAPI]
        MCP[MCP Server]
    end

    subgraph PublicAPI["Public API"]
        Client[MetaseedClient]
        Facade[ProfileFacade - conveniences]
    end

    subgraph Core["Core Layer"]
        Engine[EntityGraph - engine]
        Factory[Model Factory]
        Validators
        Repos[Entity Repository]
        Registry[Adapter registry - metaseed.adapters]
    end

    subgraph Data["Data Layer"]
        Specs[Schema Specs - YAML]
        Storage
    end

    subgraph Agent["Agent Layer"]
        Parsers[File Parsers]
        Mapping[Column Mapping]
        Extract[Extraction Context]
    end

    subgraph Plugins["Plugin distributions - packages/"]
        Profiles[metaseed-profiles]
        Archives[metaseed-ena, -pride, -metabolights, -brapi]
        Seek[metaseed-seek]
    end

    Interfaces --> Client
    Facade -->|"subclass of the engine until ADR 008 step 2, #484"| Engine
    Client --> Engine
    Engine --> Factory
    Engine --> Validators
    Core --> Data
    MCP --> Agent
    Agent --> Core
    Plugins -->|"entry point metaseed.plugins"| Registry
    Plugins --> Client
    Registry -->|"specs_dir, examples_dir"| Specs
    Registry -->|"commands_ref"| CLI
    Registry -->|"routes_ref, templates_dir, spec_warnings_ref"| Web
```

## Components

| Component | Responsibility |
|-----------|----------------|
| **[MetaseedClient](../api/client.md)** | Clean public API for programmatic access |
| **Schema Specs** | YAML files defining fields, types, and ontology references |
| **Model Factory** | Generates Pydantic models from specs at runtime |
| **Validators** | Cross-field validation, ontology checks, referential integrity |
| **EntityGraph** (`metaseed.engine`) | The entities of one dataset: store, parent and reference links, tree and graph views, reading and writing documents. Reached only through `MetaseedClient` ([ADR 008](decisions/008-engine-behind-the-client.md)) |
| **[ProfileFacade](../api/facade.md)** | Conveniences for interactive use: attribute helpers, help, search, the profile accessors. Still a subclass of `EntityGraph`; rebuilding it on `MetaseedClient` is step 2 of [ADR 008](decisions/008-engine-behind-the-client.md) (#484) |
| **[Entity Repository](entity-repository.md)** | Unified API for entity CRUD with pluggable backends |
| **[Metadata Agent](metadata-agent.md)** | AI-assisted metadata extraction via MCP |
| **Adapter registry** (`metaseed.adapters`) | The adapters and the plugins announced through the `metaseed.plugins` entry point; the injection points through which a plugin adds profiles, examples, command groups, web pages and Spec Builder advisories ([Integration adapters](integration-adapters.md)) |
| **Plugin distributions** (`packages/`) | `metaseed-profiles` and one distribution per adapter (`metaseed-ena`, `-pride`, `-metabolights`, `-brapi`, `-seek`), each installed by its extra ([ADR 007](decisions/007-profiles-and-adapters-are-plugins.md)) |
| **CLI** | Command-line interface (Typer) |
| **Web UI** | Visual editor (HTMX) |
| **REST API** | HTTP endpoints (FastAPI) |

## Design Principles

1. **Schema-first**: Metadata structure defined in YAML specs
2. **Ontology-backed**: References to PPEO, ISA, PROV-O ontologies
3. **Validation-focused**: Multiple validation layers
4. **Interface-agnostic**: Core logic separated from interfaces
5. **Clean API boundary**: Public API decoupled from internal implementation

## Dependency Direction

Dependencies point one way: the interfaces (CLI, web UI, REST API, MCP server) depend on the core, and the core never imports an interface. In particular no package outside `metaseed.ui` imports `metaseed.ui`, so a consumer can import the tools without loading FastAPI; the one exception is the `ui` command, which starts the web interface ([ADR 004](decisions/004-core-does-not-import-the-web-app.md), which also documents the gate `tests/test_modularity.py`). The editing session the web interface, the MCP server and metaseed-hub's editor share (the open dataset, its tree and the form-editing state) is the core package `metaseed.session` ([ADR 009](decisions/009-the-editing-session-is-a-core-layer.md)). Plugin distributions depend on the core, never the reverse: the core reaches a plugin only through the registry's lazy references, and `tests/test_distributions.py` fails when a core module imports a plugin package. The other direction holds too: library code does not live in an application package. A module under `metaseed.ui`, `metaseed.cli` or `metaseed.agent` that uses none of its application's frameworks (FastAPI, Starlette, Jinja2, Typer, the MCP SDK) and nothing else of that application, yet is imported by another application, a plugin or the hub (`tests/hub_contract.py`), belongs in the core; `tests/test_application_packages_hold_no_library_code.py` fails on one (#791). An application's injection point is exempt: `metaseed.agent.mcp.context.MCPContext` declares the MCP server's dependencies, and the web interface, which hosts an MCP server, imports it to compose one. So are the Spec Builder tools a host registers on its own MCP server, `metaseed.agent.mcp.tools.spec_builder.register_spec_builder_tools`, and the draft store they edit through, `metaseed.agent.mcp.spec_drafts.SpecDraftStore`, which metaseed-hub composes with its draft table ([ADR 011](decisions/011-spec-tools-on-a-host-store.md)). The modules that are library code today are listed there with their reason: the re-exports kept at their old paths until the hub imports the core's (hub #402 for the workbook functions, hub #405 for `ui.state`), and the alias of the spec builder's draft summary the hub imports from the MCP tools (hub #404).

## Public API Design

The `MetaseedClient` class provides a clean public API boundary that:

- Is the one way into the engine (`EntityGraph`) for every interface: the web UI, the MCP server, the CLI, the adapters and metaseed-hub ([ADR 008](decisions/008-engine-behind-the-client.md))
- Returns immutable domain objects (`Entity`, `EntityNode`, `FieldInfo`) instead of internal types
- Uses a dedicated exception hierarchy (`MetaseedError` and subclasses)
- Supports both installed profiles and custom spec dictionaries

```python
from metaseed import MetaseedClient

client = MetaseedClient("miappe", "1.2")
inv = client.create_entity("Investigation", {"unique_id": "INV-001", "title": "My Study"})
result = client.validate()
```

For interactive use (Jupyter notebooks), `ProfileFacade` adds tab completion and help. It is still a subclass of the engine, not a wrapper of the client; that is step 2 of ADR 008 (#484):

```python
from metaseed import miappe
m = miappe()
m.Investigation.help()  # Tab completion and help
```

## Dependency Injection

The codebase uses dependency injection rather than module-level globals.

### MCPContext

`MCPContext` holds what an MCP tool needs: the session's state, a factory for
its entity service, and its dataset factory. `session_context` is the one place
that builds it: the standalone server, `set_mcp_state` and the web interface
call it with what differs (the state, the dataset factory, the notifier, the
term source, the adapter switch), and an edit's auto-save goes through the
context's own dataset factory, read when it runs (#834).

```python
from metaseed.agent.mcp.context import session_context
from metaseed.session.dataset_manager import DatasetManagerFactory

context = session_context(dataset_factory=DatasetManagerFactory())
```

**A tool never resolves its own context.** It is handed one per call, because
that is the only way two callers can share a process without sharing a session.
How it is handed one depends on how many callers there are:

- **One caller** — `metaseed mcp` and the web UI. `create_server()` with no
  argument serves a single process-wide session; `set_context` binds it. This
  is the intended use of the default, not a shortcut.
- **Several callers** — an HTTP host serving different people. It passes a
  resolver, called inside each tool body:

  ```python
  from metaseed.agent.mcp.caller import current_request
  from metaseed.agent.mcp.context import ContextUnavailableError

  def resolve() -> MCPContext:
      request = current_request()
      if request is None:
          raise ContextUnavailableError("no MCP request in scope")
      return context_for(authenticate(request))

  server = create_server(resolve_context=resolve)
  ```

  Note the missing fallback. A host that cannot identify its caller must fail,
  because the only thing left to fall back to is another caller's session.

The resolver is called *inside* the tool body deliberately: an MCP server
dispatches each handler from its own task group, so a context bound around the
HTTP request is not visible by the time the tool runs. `current_request()` reads
the SDK's own per-request channel, which is.

A gate (`tests/test_agent/test_mcp_tools_have_no_ambient_state.py`) fails the
build if a module under `agent/mcp/tools/` imports the server or picks its own
context — at any nesting depth, since the recurring mistake is an import inside
a function body that import-graph linters do not see.

| Field | Type | Description |
|-------|------|-------------|
| `state` | `AppState` | Shared application state |
| `get_entity_service` | `Callable` | Factory for EntityService instances |
| `dataset_factory` | `DatasetManagerFactory` | Manages dataset persistence |


The `cache_key` property enables consistent caching across components that operate on profile-version combinations.

## Entity Relationships

Entities are linked through **parent ID reference fields**. Each nested entity includes a reference to its parent, enabling:

- Round-trip Excel export/import
- Flat tabular representation
- Cross-entity validation

### MIAPPE Entity Hierarchy

```
Investigation
├── contacts → Person (investigation_id)
└── studies → Study (investigation_id)
    ├── persons → Person (study_id)
    ├── geographic_location → Location (study_id)
    ├── data_files → DataFile (study_id)
    ├── biological_materials → BiologicalMaterial (study_id)
    ├── observation_units → ObservationUnit (study_id)
    │   ├── samples → Sample (observation_unit_id)
    │   └── factor_values → FactorValue (observation_unit_id)
    ├── observed_variables → ObservedVariable (study_id)
    ├── factors → Factor (study_id)
    ├── events → Event (study_id)
    └── environments → Environment (study_id)
```

### Parent Reference Fields

| Entity | Parent Field | Parent Type |
|--------|--------------|-------------|
| Study | `investigation_id` | Investigation |
| Person | `investigation_id` or `study_id` | Investigation or Study |
| BiologicalMaterial | `study_id` | Study |
| ObservationUnit | `study_id` | Study |
| Sample | `observation_unit_id` | ObservationUnit |
| DataFile | `study_id` | Study |
| Factor | `study_id` | Study |
| FactorValue | `factor_id` | Factor |
| Event | `study_id` | Study |
| Environment | `study_id` | Study |
| Location | `study_id` | Study |

These references are required fields, ensuring every entity can be linked back to its parent for tabular export and validation. Each is the record's parent link: metaseed sets it from the record the entity is nested under and shows it read-only ([The field naming a record's parent](../specification/system-specification.md#the-field-naming-a-records-parent)).
