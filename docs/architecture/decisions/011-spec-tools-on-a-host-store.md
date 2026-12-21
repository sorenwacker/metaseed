# ADR 011: The Spec Builder MCP Tools Edit Drafts in a Store the Host Supplies

**Date:** 2026-12-21
**Status:** Accepted
**Context:** metaseed-hub #423; ADR 010

## Decision

metaseed defines the Spec Builder MCP tools once. A host registers them on its MCP server with a store it implements, which decides where drafts live and who may edit them, as the web editor does with `DraftStore` (ADR 010).

| Name | What it is |
|------|------------|
| `SpecDraftStore` | The port a host implements. `create(name, spec, *, template_source)` stores a new draft and returns its address. `open(draft)` returns a `SpecBuilder` over a copy of the draft's specification. `commit(draft, builder)` stores an edit and returns the draft's address afterwards. `delete(draft)` removes a draft. `drafts()` lists the caller's drafts as `DraftEntry` (`name`, `version`, `address`). `profile(profile, version)` returns a profile to clone, compare with or export. Each method raises `ValueError` with a message for the caller when it refuses. |
| `register_spec_builder_tools(mcp, open_store, *, local_files=False)` | Registers the tools. `open_store` returns, for the call being served, an async context manager yielding that caller's store. With `local_files`, `spec_export` takes `output_path` and `spec_save` is registered: both write to the machine the server runs on, which only a single-user local server may do. |

Every tool that reads or edits a draft takes `draft`, the draft's address in the store. A draft is addressed by its specification's name; a store that holds two versions of one name may require `name@version`. Renaming a draft with `spec_set_metadata` changes its address, and the reply carries the new one.

Every edit opens a copy, applies one `SpecBuilder` call and commits it, so an edit `SpecBuilder` refuses changes nothing in the store. The reply to an edit or a new draft is the draft's address, its summary and the issues `SpecBuilder.validate` reports. A refusal is `{"error": message}`.

metaseed's MCP server registers the tools with `SessionSpecDrafts`, which keeps drafts by name in the session's `AppState`, and with `local_files=True`. metaseed-hub registers them with a store on its draft table, scoped to the caller's account.

## Context

metaseed-hub defined its own 20 Spec Builder tools, under the names metaseed's MCP server uses. Each pair made the same `SpecBuilder` call from the same parameters, and they had drifted:

- metaseed's `spec_create` set a display name and an ontology; the hub's did not.
- metaseed's server offered `spec_compare`; the hub's did not.
- The hub's tools took a `draft` name, named the entity `entity` and replied with the issues; metaseed's acted on the session's one draft, named the entity `name` and replied with a summary.
- Both read the rule attributes from the tool's local variables, a workaround the hub's dead-code whitelist had to name parameter by parameter.

The hub could not register metaseed's tools: they were synchronous and read the draft from the session's `AppState`, while the hub's drafts are rows read through an async database session, per caller.

## Considered Alternatives

### Alternative 1: An optional `draft`

Every tool would take `draft: str | None`, and metaseed's store would use its one draft when it is left out. **Rejected because:** one tool would mean two things depending on the server, and its description would have to explain both. A session with named drafts also lets an agent work on two drafts at once.

### Alternative 2: Share the tool bodies, keep a wrapper per host

**Rejected because:** each host would still define 20 tools with their parameter lists, which is where the drift was.

### Alternative 3: Move the tools out of `metaseed.agent` first

`metaseed.agent` holds metaseed's MCP server, an application. **Not done here:** the hub already imports declared names from `metaseed.agent.mcp` (`current_request`, `SPEC_BUILDING_INSTRUCTIONS`), and moving library code out of `metaseed.agent` is #791. The registrar moves with them.

## Consequences

- `metaseed.agent.mcp.spec_drafts` holds `SpecDraftStore`, `DraftEntry` and `SessionSpecDrafts`; `metaseed.agent.mcp.tools.spec_builder` holds the tools. Both are declared integration surface.
- `AppState.spec_draft`, the session's one draft, becomes `spec_drafts`, keyed by name.
- metaseed's MCP clients pass `draft` to every tool that reads or edits a draft, and `entity` where they passed `name` to the entity tools. The hub's clients gain `spec_compare` and the display name and ontology of `spec_create`.
- `list_spec_drafts` and `spec_delete_draft` are metaseed's tools, so metaseed's server offers them too.
- metaseed-hub deletes its spec and rule tool modules, and a gate there fails when the hub defines a tool metaseed's registrar provides.
