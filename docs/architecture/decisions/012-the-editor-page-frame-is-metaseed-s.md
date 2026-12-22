# ADR 012: The editor's page frame is metaseed's

## Status

Accepted (2026-12-22, metaseed-hub #426)

## Context

[ADR 010](010-reusable-web-elements.md) made the Spec Builder's editing routes and their partials a reusable element, `metaseed.web.spec_editor`, and left the page around them to the host. That page holds more than the host's chrome. It holds the editor's frame: the sidebar tabs and the panels the partials load into, the diagram canvas and its toolbar, the entity panel, the preview overlay, the add-entity and rule dialogs, the data the scripts read, and the scripts themselves. metaseed-hub kept its own copy of that frame (`spec_builder/base.html`, 334 lines against metaseed's 264), and the copy drifted:

- The hub's script published only some of the editor core's functions and rewrote the entity form for its pre-ADR 010 routes, so **Apply** and **Delete Entity** saved nothing in the hub (hub #429).
- metaseed's YAML preview calls `copyYamlToClipboard`, which only the hub's script defined, so **Copy** did nothing in metaseed.
- metaseed's page loaded its panels from `/spec-builder/...` instead of `editor_url`, and the hub's from `/hub/...`, so neither page worked under another mount point.
- The hub built the diagram's data with its own template loop, a second implementation of `diagram_entities`, which the refresh route returns; the two must agree (#750).
- The editor core accepted two markups for its sidebar tabs and a hub-only form body, one for each copy.

## Decision

metaseed ships the frame, and a host's page fills it.

| Name | What it is |
|------|------------|
| `metaseed.web.spec_editor.page_context(request, prefix, state, *, static_url)` | The context a page that holds the editor renders with: the specification, its diagram data, the field types, the clone source, `editor_url` and `static_url`. |
| `spec_builder/frame.html`, macro `editor_frame` | The frame's markup. It takes the host's parts as arguments: `sidebar_top` above the tabs, `tabs` and `panels` after metaseed's Profile, Rules and Notes, and `actions` at the end of the diagram's toolbar. |
| `spec_builder/frame.html`, macro `editor_scripts` | The data the scripts read and the scripts, in order: the editor core, its wiring (`spec-builder.js`), the help markers. |

Every address in the frame comes from `editor_url` and `static_url`. The wiring addresses the editor as `EDITOR_URL`, which `editor_scripts` writes from `editor_url`, and publishes every function of the core, so the partials' inline handlers find each one on both pages. The frame's look is metaseed's stylesheet (`style.css`, which the hub's layout already loads).

metaseed's own page (`spec_builder/base.html`) is its header around the frame, with **Save** and **New Spec** as its actions. metaseed-hub's is its layout around the frame, with **Share** above the tabs, **Checks** and **Comments** as tabs, and **New**, **Save** and **Publish** as actions.

## Considered Alternatives

### Alternative 1: Keep the host's copy and port changes by hand

**Rejected because:** that is the arrangement that produced hub #429. A copy drifts, and the drift is found by a user.

### Alternative 2: A frame template the host extends

**Rejected because:** a Jinja template extends one parent. The hub's page already extends the hub's layout, so it could not also extend metaseed's frame, and the frame would have to name the blocks of each host's layout.

### Alternative 3: One frame, each host styles it

**Rejected because:** the frame's styles would exist twice and drift as the markup did (the owner chose metaseed's look, 2026-12-22).

## Consequences

- metaseed-hub's `spec_builder/base.html` holds only what is the hub's, and its `spec-builder.js` is gone; the ontology lookup on the hub's term inputs stays the hub's (`spec-builder-lookup.js`), because it asks a hub endpoint.
- The hub's builder looks like metaseed's. The **New Entity** box opens the add-entity dialog when clicked as well as when dragged, the entity panel's **Hide** and the preview's **Copy** work on both pages, and the toolbar offers the CSV download on both.
- The editor core accepts one markup for the sidebar tabs (`tab-<name>`) and posts the entity form whole; `updateEntityBody` is gone.
- `tests/test_web/test_spec_editor_frame.py` fails on a template under `spec_builder/` that names `/spec-builder` or `/static` itself, and the hub's `tests/test_the_draft_editor_is_metaseed_s.py` fails on a hub page that defines the frame's elements.
