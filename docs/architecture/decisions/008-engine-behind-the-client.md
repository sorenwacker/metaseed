# ADR 008: The Engine Sits Behind MetaseedClient; ProfileFacade Is Built on the Client

**Date:** 261201
**Status:** Accepted (261201), amended 261201 (schema contract, order of work), 261223 (progress, the private-access gate first) and 261228 (steps 3 and 4 in detail, step 5 done, the return-type gate)
**Context:** Issue #484; supersedes the layering of [ADR 001](001-facade-as-entity-storage.md), whose single source of truth for the entity graph it keeps

## Decision

Three layers, each depending only on the one below it:

| Layer | Where | What it is | Who uses it |
|---|---|---|---|
| Engine | `metaseed.engine`, class `EntityGraph` | The entities of one dataset of one profile version: the store, the parent and reference links, tree and graph views, loading and writing documents. Today this is `ProfileFacade` and `metaseed.facade.{store,linking,children,graph,documents,node}`. | `MetaseedClient` only |
| Client | `metaseed.api`, class `MetaseedClient` | The one way into the engine. Returns immutable results, raises only `MetaseedError`, reports validation as a `ValidationResult`. | The local web UI, the MCP server, the CLI, the adapters, metaseed-hub, scripts |
| Conveniences | `metaseed.facade`, class `ProfileFacade` | Holds a `MetaseedClient` and adds what an interactive session wants: attribute helpers (`m.Investigation.create(...)`, `m.Investigation.help()`), `search`, and the profile accessors (`miappe()`, `isa()`, ...). | Notebooks and people at a prompt |

`ProfileFacade("miappe", "1.2")` and the accessors keep working: they build a client and wrap it. `ProfileFacade.client` returns the client it wraps.

### What the client gains

The hosts use about twenty engine members today (measured 261201 across the local UI, the MCP server, the CLI and metaseed-hub). Each becomes a client method with a documented contract, or a public function of `metaseed.api`, not a pass-through of the engine's signature:

| Hosts need | Client contract |
|---|---|
| `profile`, `version`, `profile_spec`, the entity type names (`entities`) | `client.profile`, `client.version`, `client.profile_spec`, `client.list_entity_types()` |
| `get_tree`, `get_roots`, `get_children` | Unchanged, and `get_tree()` returns the whole tree as immutable nodes in one call, so a host never reads a tree one entity at a time |
| `to_dict`, `load_from_dict`, `load_nested`, `load` | `client.to_document()` and `client.load_document(data, root=...)`, which report what they skipped as they do now |
| `to_graph` | `client.graph()`, the nodes and edges a host draws |
| `add_entity`, `update_entity`, `delete_entity`, `clear` | The existing `create_entity`, `update_entity`, `delete_entity`, `clear` |
| `facade.linking.choose_parent_field`, `holds_exactly_one`, `facade.children.data_with_children` | Public functions of `metaseed.api` that take the profile, since they describe the profile, not a dataset |
| `_instances`, `_spec`, `_loader`, `_root_entity` (read by `ui/state.py`, `agent/mcp/tools/datasets.py` and the hub) | Replaced by the public members above; nothing outside the engine reads them |

### Amendment: the schema the hosts read

Decided 261201, after step 1. The hosts depend on the engine most through `EntityHelper`, the per-type schema object, not through the members above: across metaseed's hosts, the adapters and metaseed-hub they read `all_fields` (25 uses), `nested_fields` (20), `field_info` (20), `reference_fields` (14), `identifier_field` (7), `child_fields` (7) and the private `_spec` (7). These become client contracts too:

| Hosts need | Client contract |
|---|---|
| `helper.nested_fields`, `child_fields`, `reference_fields`, `identifier_field`, `all_fields`, `field_info` | `client.get_entity_schema(type)`: `EntitySchema` gains `nested_fields`, `child_fields` and `reference_fields` as read-only mappings and `identifier_field`; its `fields` already carry what `field_info` returns |
| `holds_exactly_one(helper, field)` | `client.holds_exactly_one(entity_type, field)`, deciding by the one shape rule of ADR 005 |
| `choose_parent_field(helper, child_type, requested)` | `client.choose_parent_field(parent_type, child_type, requested=None)`, raising `ParentFieldError` (a `MetaseedError` that is also a `ValueError`) |
| `data_with_children(node, graph)` | `client.get_entity_data(entity_id, with_children=True)` |
| `facade.load_nested(document, entity_type)` | `client.load_nested(document, entity_type=None)` |
| `facade.to_graph()` | `client.to_graph()` |
| `facade.profile_spec`, `helper._spec` | `client.profile_spec`, a copy, so a caller cannot change the profile the engine validates against |
| `facade.to_dict()`, `load_from_dict()` | The existing `client.serialize()["entities"]` and `client.load({"entities": ...})` |
| `helper.create(...)` | The existing `client.create_entity(...)` |

`EntityHelper` stays an engine class; `ProfileFacade` wraps it for interactive use.

`MetaseedClient.facade` and `MetaseedClient.from_facade` are deprecated for one minor release and then removed; `ProfileFacade(client)` and `facade.client` replace them.

## Context

ADR 001 made `ProfileFacade` the single source of truth for the entity graph, which ended linking logic duplicated between the UI and the dataset managers. It also made the facade the place everything reaches into. `ProfileFacade` and its modules are about 3,400 lines, and `MetaseedClient` (about 560 lines) mostly passes calls through to it. 63 modules use the facade directly (36 in metaseed's web UI, MCP server, CLI, repositories and services; 27 in metaseed-hub), and two of them read its private fields. The client's promises (immutable results, only `MetaseedError`) therefore hold for library callers and for nobody else.

The name says the opposite of what the class does: a facade is a thin front over a subsystem, and `ProfileFacade` is the subsystem. The thin front is `MetaseedClient`.

ADR 007 makes the adapters separate distributions; they already take a `MetaseedClient`. Once every host also goes through the client, the client is the one surface the plugin distributions and metaseed-hub depend on, and a test can hold that line.

## Order of work

Each step keeps the suite green and is released only together with the last one, because the hub moves in the same release.

1. Create `metaseed.engine` by moving the store, linking, children, graph, document and node modules and the engine part of `ProfileFacade` into `EntityGraph`. `MetaseedClient` builds on `EntityGraph`. (Done 261201; `ProfileFacade` subclasses `EntityGraph` until step 4.)
2. Add the client contracts in the tables above, each with tests of its contract.
3. Move the local web UI (`AppState` holds a client), the MCP server, the CLI, the repositories and the adapters to the client.
4. Rebuild `ProfileFacade` on the client. Amended order: the hosts move first, because while they use `ProfileFacade` as the engine, rebuilding it first would break every one of them at once.
5. Move metaseed-hub to the client, in a pull request released with this metaseed release.
6. Turn on the gates.

### Progress (measured 2026-12-23, steps 3 to 6 updated 2026-12-28)

- Step 1 is done: the engine is `metaseed.engine.EntityGraph`, and `tests/test_engine_layers.py` fails when the engine imports a layer above it.
- Step 2 is done: the client has the contracts of both tables (`get_entity_schema`, `holds_exactly_one`, `choose_parent_field`, `get_entity_data`, `load_nested`, `to_graph`).
- Step 3 is done (2026-12-28): no metaseed module outside `metaseed.engine`, `metaseed.api` and `metaseed.facade` imports the engine, asks for an `EntityHelper` or uses `ProfileFacade`. On 2026-12-23, 11 modules imported the engine and 39 used `ProfileFacade` as the engine.
- Step 4 is done (2026-12-28): `ProfileFacade` is built on a client and `metaseed.facade` is gated as a host: it imports no engine module, and the private-access gate scans it. `MetaseedClient.facade` and `from_facade` are removed. The tests that check the engine itself build an `EntityGraph`, or reach a client's through `tests/engine_of.py`.
- Step 5 is done (2026-12-28): metaseed-hub holds a client in `AppState.client`, writes values through `AppState.add_node` and `update_node`, reads a record's values from `TreeNode.data` and an entity type's fields from `EntitySchema`. Its coupling gate fails on a hub module that imports `metaseed.engine` or `metaseed.facade`, names `ProfileFacade`, or asks for a helper or a facade. On 2026-12-23, 17 of its modules used `ProfileFacade`.
- Step 6 is done (2026-12-28): the four gates below run, in metaseed's suite and, for the last, in the hub's.

### Step 3 in detail (decided 2026-12-28)

- **The editing session holds a client.** `AppState.client` (a `MetaseedClient`) replaces `AppState.facade`, and `AppState.open_dataset(profile, version, client=..., ...)` replaces its `facade=` argument. Every host that installs records in the session, metaseed-hub included, hands over a client.
- **The session's tree carries data, not engine objects.** `TreeNode.data` is a read-only mapping of the record's stored values and replaces `TreeNode.instance`, the engine's own Pydantic model, through which a template or route could change a record without validation. The tree is built from `client.get_tree()` in one call.
- **Three client contracts are added**, because the hosts use them and the client has no equivalent:
    - `client.check_data(entity_type, data)` returns the values as the profile's model normalizes them, or raises the client's `ValidationError`, whose `errors` name each field. It stores nothing. It replaces `helper.create(**data)`, which the forms and the repository used to validate a record before storing it.
    - `client.parent_links(entity_type, parent_type)` returns the fields of `entity_type` that link a record to a parent of `parent_type` ([parent links](../../specification/system-specification.md)). It replaces `EntityHelper.parent_links`.
    - `client.root_entity` is the profile's root entity type, or `None`. It replaces `facade.root_entity()`.
- **The per-type schema comes from `client.get_entity_schema(type)`.** Hosts no longer call `facade.get_helper`.
- **A gate holds the step.** `tests/test_hosts_reach_the_engine_through_the_client.py` scans metaseed and its plugin packages. It fails when a module outside `metaseed.engine`, `metaseed.api` and `metaseed.facade` imports `metaseed.engine`, calls `get_helper` or `require_helper`, uses `ProfileFacade`, or reads a `facade` attribute. The package root may re-export `ProfileFacade`. `metaseed.facade` leaves the exemption in step 4. When it was written, 29 modules failed it.

### Step 4 in detail (decided 2026-12-28)

- **`ProfileFacade` holds a client.** It no longer subclasses `EntityGraph`. `ProfileFacade(profile, version)` and `ProfileFacade(profile, spec=...)` build a `MetaseedClient`; `ProfileFacade(client)` wraps an existing one; `facade.client` returns it. The accessors (`miappe()`, `isa()`, ...) are unchanged.
- **What a notebook session uses stays:** `profile`, `version`, `entities`, `help()`, `help_text()`, `search()` and the per-type object `m.Investigation`, with `create(**values)` (a validated model of the type, stored nowhere) and calling it (stores the record through the client and returns it as a model, as now), `help()`, `help_text()`, `example()`, `example_text()`, `example_data`, `field_info(name)`, `fields_by_tier`, `validate_ontology_terms(...)` and the field lists (`required_fields`, `optional_fields`, `all_fields`, `nested_fields`, `child_fields`, `reference_fields`, `identifier_field`).
- **The per-type object is the facade's, built on the client.** `m.Investigation` is a `metaseed.facade.EntityType` made from `client.get_entity_schema`, `client.get_model` and `client.profile_spec`. The interactive members (`help`, `help_text`, `example`, `example_text`, `example_data`, `fields_by_tier`, `validate_ontology_terms` and the docstring Jupyter shows for `m.Investigation?`) move from `EntityHelper` to it, so they keep one implementation; `EntityHelper` keeps the schema, the model, `create` (the engine builds drafts with it), `field_info`, `get_label` and the linking the engine needs; `EntityType.field_info` returns the same `FieldSpec.describe()`, and `EntityType.get_label` asks `client.label_of`. `create(**values)` checks the values with `client.check_data` and calling the type stores them with `client.create_entity`, so both raise `metaseed.api.ValidationError` where they raised pydantic's.
- **The dataset is the client's.** The engine members `ProfileFacade` inherited (`add_entity`, `get_entity`, `update_entity`, `delete_entity`, `get_roots`, `get_children`, `get_tree`, `list_entities`, `to_dict`, `load_from_dict`, `load_nested`, `load_yaml`, `to_graph`, `get_helper`, `require_helper`, `profile_spec`, ...) are removed from it. A notebook that stores records calls the client: `m.client.create_entity(...)`, `m.client.serialize()`, `m.client.load(...)`, `m.client.get_tree()`, `m.client.validate()`.
- **`MetaseedClient.facade` and `MetaseedClient.from_facade` are removed.** They have been deprecated since 0.78.0; no metaseed module uses them after step 3, and metaseed-hub stops in step 5.
- **The facade exports no engine name.** `metaseed.facade` stops re-exporting `EntityHelper`, `EntityNode`, `EntityStore` and `IDENTIFIER_FIELDS`, which the [API contract](../../specification/api-contract.md) never listed. `validate_ontology_term`, a documented entry point, moves from `metaseed.engine.helper` into `metaseed.facade` and keeps its import path.
- **The gate covers the facade.** `metaseed.facade` leaves the exemption of `tests/test_hosts_reach_the_engine_through_the_client.py`: it may not import the engine or ask for a helper. Its own modules and the package root may name `ProfileFacade`.

The private-access gate (the second gate below) is turned on before step 3, since it needs only those seven reads replaced by the public members the client and the helper already have, and from then on no new one can be written while the hosts move.

## Gates

- An import-scanning test fails when a module outside `metaseed.api` and `metaseed.engine` imports `metaseed.engine`, at module level, in a function body or under `TYPE_CHECKING`. `metaseed.facade` is not exempt: it reaches the engine through the client.
- An AST scan fails on any attribute access to a name starting with `_` on a `MetaseedClient`, `EntityGraph` or `ProfileFacade` from outside their own modules. It runs over metaseed and over metaseed-hub, in each repository's suite.
- A test fails when a public client method or property is annotated to return a type defined in `metaseed.engine` that `metaseed.api` does not export (`tests/test_the_client_returns_no_engine_object.py`), so it hands out an `Entity`, an `EntityNode` from `metaseed.api`, a schema or plain data, never the engine's `EntityNode`, a store or a helper. Two value types the engine defines, `ParentLinkReplaced` and `LinkReport`, are frozen, hold no engine object and are exported by `metaseed.api`, so a host names them without importing the engine.
- metaseed-hub's coupling test fails on any hub module that imports `metaseed.engine` or `metaseed.facade`; the hub has no boundary module that may.

## Consequences

- One place keeps the client's promises for every caller, and the plugin distributions and the hub depend on a surface with documented contracts.
- `metaseed.facade.store`, `.linking`, `.children`, `.graph`, `.documents` and `.node` are submodule paths, which the [API contract](../../specification/api-contract.md) already calls not public; they move without a deprecation period. `ProfileFacade`, the accessors, `MetaseedClient` and `EntityHelper` behaviour stay.
- Reads through the client copy into immutable objects. The tree and graph reads return everything in one call; the largest shipped example is timed before and after, and the change is reported in the pull request.
- About 63 modules change, 27 of them in metaseed-hub; the hub change ships in the same release.

## Considered Alternatives

### Rename only

Rename `ProfileFacade` to what it is and leave the layering. **Rejected because** the defect is that every host reaches past the client, which a rename does not change.

### Gate private access only

Keep the layering and add only the private-attribute scan. **Rejected because** the hosts would still depend on about twenty engine members with no documented contract, which is the surface the plugin distributions and the hub need to be stable.

### Make `MetaseedClient` mutable and return engine objects

Avoids copying. **Rejected because** a caller could then change engine state without validation, the defect immutable results exist to prevent.
