# ADR 009: The Editing Session Is a Core Layer

**Date:** 2026-12-18
**Status:** Accepted; amends [ADR 004](004-core-does-not-import-the-web-app.md)
**Context:** Issue #795 (part of the library/application separation, #791-#795)

## Decision

The editing session lives in the core package `metaseed.session`:

| Module | Holds |
|--------|-------|
| `metaseed.session.state` | `AppState` (the open dataset's facade, its name, the entity-tree cache and the form-editing state) and `TreeNode` |
| `metaseed.session.spec_builder` | `SpecBuilderState`, the Spec Builder page's draft and editing position |
| `metaseed.session.datasets` | Opening, saving, importing and validating the session's dataset |
| `metaseed.session.dataset_manager` | `DatasetManager` and `DatasetManagerFactory`, which save and load a session's dataset through a repository |
| `metaseed.session.entities` | `EntityService`, entity editing on the session's repository |

None of them imports a web framework, the MCP SDK or an application package. The local web interface, the MCP server and metaseed-hub's editor build on them; a plugin's pages receive the session through `get_state()` and import `AppState` only to annotate.

`metaseed.agent.mcp.ui_session`, the seam ADR 004 declared for the MCP server's dependency on the web interface, is removed: the MCP server imports the session from the core, and no module outside `metaseed.ui` imports `metaseed.ui` except the `ui` command, which starts the web interface.

`metaseed.ui.state` stays as a re-export of `AppState` and `TreeNode` until metaseed-hub imports them from `metaseed.session.state` (hub #405); it is listed as pending in `metaseed.integration_surface.PENDING`.

## Context

ADR 004 considered this move and deferred it: `metaseed.ui.state` had 85 references and the tests patched module attributes by path. Measured on 2026-12-17, three applications used the session (the web interface, the MCP server and the hub's editor, plus the SEEK plugin's pages), while the API contract named `AppState` and `TreeNode` as the hub's one dependency outside the public API and pointed to a closed issue. The class every editing route of two codebases renders from had no declared contract and lived in one application's package.

## Considered Alternatives

### Alternative 1: Declare `metaseed.ui.state` part of the host interface and leave the modules in place

**Rejected because:** the MCP server and the hub would still import the web interface's package to reach a framework-free layer, which is the shape `tests/test_application_packages_hold_no_library_code.py` exists to fail.

### Alternative 2: Move `AppState` but leave the form-editing fields (`editing_node_id`, `nested_edit_stack`, `spec_builder`) in the web interface

**Rejected because:** metaseed-hub's editor renders the same forms from the same fields, so they are shared session state, not one application's. Splitting them would give a session two halves that every route has to keep in step.

## Consequences

- `metaseed.session` is in `tests/test_modularity.py`'s headless modules: importing it in a fresh interpreter loads no FastAPI, Starlette or `metaseed.ui.app`, and no module of it names `metaseed.ui`, even under `TYPE_CHECKING`.
- The modularity gate's exception for `ui_session` is gone; `metaseed.agent` imports nothing of `metaseed.ui`.
- `AppState` and `TreeNode` are declared integration surface (`metaseed.integration_surface.DECLARED`) under the change policy of the API contract.
