# ADR 010: Reusable Web Elements Live in `metaseed.web`

**Date:** 2026-12-20
**Status:** Accepted
**Context:** Issue #857; metaseed-hub #395

## Decision

metaseed is a library of reusable elements, and an application composes them. Elements that need a web framework (a FastAPI router, the templates it renders, the scripts the page loads) live in the package `metaseed.web`. An application, such as metaseed's own web interface (`metaseed.ui`) or metaseed-hub, mounts them and supplies what is its own: where the data lives, who may change it, and the page around the element.

The first element is the Spec Builder editor, `metaseed.web.spec_editor`:

| Name | What it is |
|------|------------|
| `DraftStore` | The port a host implements: `open(request, *, for_edit)` returns the request's `SpecBuilderState`, and `commit(request, state)` stores an edit. |
| `create_spec_editor_router(templates, store, *, prefix)` | The editing routes: entities, fields, validation rules, the profile metadata and notes, the diagram data, the YAML preview and its *Apply*, and the downloads. |

`prefix` may hold path parameters (the hub's is `/spec-builder/{draft_id}`). The routes pass every template an `editor_url`: the mount's root path followed by the prefix filled from the request, so the partials post back to the draft they were rendered for.

Rules:

- `metaseed.web` does not import an application package (`metaseed.ui`, `metaseed.cli`, `metaseed.agent`). An application imports `metaseed.web`, never the other way round.
- The core does not import `metaseed.web`; ADR 004 holds for it as for `metaseed.ui`. Like `metaseed.ui`, it needs the `ui` extra (FastAPI, Jinja2).
- What a host may import from `metaseed.web` is declared in `metaseed.integration_surface`, under the change policy of the API contract.
- The templates an element renders stay in the declared asset directory (`metaseed.ui_assets.TEMPLATES_DIR`, `STATIC_DIR`), which every host already loads. They take every URL from the context, and contain none of their own.

## Context

metaseed-hub had its own Spec Builder: seven route modules and fifteen templates, the entity, field and rule editors among them copies of metaseed's. They had drifted:

- The hub's rule form lacked rule types, messages and the `where`/`when` conditions.
- The hub's routes assigned form values onto the specification instead of calling `SpecBuilder`. It stored two rules of one name and a root naming no entity, the defects metaseed fixed in #717 and #719 (hub #395).
- metaseed's editor had no input for an entity's SEEK template and Extended Metadata type, which only the hub's had.
- metaseed's metadata route stored a version the loader refuses, which only the hub checked.

The hub could not use metaseed's editor. Its state came from a callable that receives no request (`get_state`), so it could not tell one draft or account from another. Edits had no point at which a host could store them, refuse a conflicting write, or refuse a viewer. The templates named `/spec-builder/...` themselves. The routes lived in `metaseed.ui`, which the hub may not import (hub #413).

`spec-builder-core.js` was already built this way: it takes every URL from its host's configuration, and both applications load it.

## Considered Alternatives

### Alternative 1: Fix the hub's copy route by route

**Rejected because:** the copy would keep drifting, and every editor fix would have to land twice. It is the fork the separation rules forbid.

### Alternative 2: Declare `metaseed.ui.spec_builder` for the hub

**Rejected because:** `metaseed.ui` is metaseed's application, and its spec builder holds application decisions: the start page, saving to the user's specs directory, notes beside the file. A host importing it would import those too. The editor is the reusable part, and only the editor moves.

### Alternative 3: A store that receives the draft key rather than the request

**Rejected because:** what a host needs to decide differs. The hub reads the draft id from the path and the account from the session cookie; metaseed's web interface has one draft and no accounts. The request carries both, and the store reads what it needs.

## Consequences

- `metaseed.web.spec_editor` holds the editing routes that were in `metaseed.ui.spec_builder` (`routes_entities`, `routes_fields`, `routes_rules`, the profile metadata and notes, the diagram data, the preview and its *Apply*, and the downloads). `metaseed.ui.spec_builder` keeps metaseed's own pages, which decide which draft exists and where it is stored (start, new, clone, repair, reset, save, import, delete a saved specification). It mounts the editor at `/spec-builder` with `SessionDraftStore`, which holds the one draft in the session's `AppState` and marks it changed on commit, so edits stay in memory until **Save**, as before.
- Each editing route edits a copy of the specification through `SpecBuilder` and commits the copy, so an edit `SpecBuilder` refuses changes nothing, and a host's store sees only whole edits.
- The editor partials post to `{{ editor_url }}`, and a gate fails on a template under `spec_builder/partials/` that names `/spec-builder` itself.
- `tests/test_modularity.py` fails when `metaseed.web` imports an application package or the core imports `metaseed.web`; `tests/test_ui_is_an_optional_extra.py` lets only `metaseed.ui` and `metaseed.web` import the web stack.
- metaseed-hub implements `DraftStore` on its draft table, with its revision check and edit roles. It mounts the editor and deletes its own editing routes and their partials.
