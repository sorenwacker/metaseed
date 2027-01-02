# Embedding the entity graph

`metaseed/ui/static/js/graph.js` draws the entity graph: the network canvas, the legend with per-entity-type counts, click-a-type-to-hide filtering, and the layout and physics controls. It is meant to be reused by other applications rather than reimplemented, so the drawing is separate from where the data comes from.

## The DOM contract

The script looks up these elements by id. Only `graph-view` is required; the rest enable the controls they name.

| Element id | Purpose |
| --- | --- |
| `graph-view` | The canvas the network is drawn into. Required. |
| `graph-legend` | Container for the entity-type legend and its counts. |
| `graph-container` | Wrapper used to decide whether the graph is currently visible. |
| `graph-layout-btn` | Toggles hierarchical and free layout. |
| `graph-physics-btn` | Toggles physics simulation. |
| `graph-spacing` | Range input for spring length between nodes. |
| `graph-repulsion` | Range input for how strongly nodes push apart. |
| `graph-gravity` | Range input for the pull toward the centre. |

## Supplying the data

The graph expects the shape `MetaseedClient.to_graph()` returns: `{"nodes": [...], "edges": [...], "entity_types": [...]}`. `entity_types` lists every entity type of the profile in specification order, so the legend shows a type that has no record yet. There are two ways to get it there; pick whichever suits the host.

### Hand it the data (no transport involved)

```js
renderGraphData(myGraphData);
```

`renderGraphData(data)` is the public drawing entry point. It does everything the built-in fetch path does once the response arrives — first-load versus incremental update, legend state, and the bookkeeping that keeps a type the user hid from reappearing. A host that already has the data, from its own endpoint or a websocket, never has to touch the transport.

### Let it fetch

```js
window.METASEED_GRAPH_URL = '/api/graph/DigitalSpecimen/DS-B05909DA52/data';
loadGraph();
```

`loadGraph()` reads `window.METASEED_GRAPH_URL` **at call time**, so a host can set or change it after the script has loaded. `loadGraph(url)` takes an explicit URL, which wins over the global. With neither, it falls back to metaseed's own `BASE_URL + '/api/graph'`, which is what metaseed's UI uses.

## The hierarchical layout

**Hierarchical** lays the dataset out as its containment tree: the root at the top, each record below the record that holds it. The records a parent holds that hold records themselves stand side by side one row beneath it, so a subtree occupies its own columns. The records it holds that hold nothing (a study's events, variables and contacts) stand beside them in one stack, type by type in the legend's order, five to a column. Side by side, the MIAPPE example's study put 28 records in one row, and the fitted tree was drawn at a tenth of its size. Only parent-child edges place a node. Reference edges (the dashed ones, such as a sample's link to its source) are drawn over the finished tree and do not move anything: a reference crosses between branches, and laying out by every edge pulled referenced nodes out of their subtree. A poll that adds or removes a record lays the tree out again; one that changes nothing leaves it in place. While the tree is shown, the physics button and the **Spacing**, **Repulsion** and **Gravity** sliders are disabled: they drive the free layout, and starting the simulation on the tree pulled its records out of their rows.

## Drawing on a plain page load

When the page contains `graph-view` at load time, the script draws once on `DOMContentLoaded` by itself — a host that sets `window.METASEED_GRAPH_URL` before loading the file needs no init call.

It stays out of the way of applications that manage this themselves: set `window.METASEED_GRAPH_AUTOLOAD = false` before loading the script to suppress the automatic draw, then call `loadGraph()` or `renderGraphData()` when ready. Metaseed's own UI reveals the graph through htmx rather than on load, and refreshes it after entity operations.

## While the graph is not visible

The graph does no work while it cannot be seen. When `graph-container` is hidden or the browser tab is in the background, the script stops polling `/api/graph` and stops the layout simulation. When the graph becomes visible again it fetches once, resumes polling every 2 s, and resumes the simulation if it was running. A colour-scheme change redraws only a visible graph.

`graphIsVisible()` reports that state, and `pauseGraph()` and `resumeGraph()` apply it. A host driving its own visibility — a tab strip, an accordion — calls them when its own container shows or hides.

## Hiding an entity type

Unticking a type in the legend hides its nodes and their edges without redrawing the graph. The hidden nodes leave the layout simulation: they neither push the visible nodes nor pull on them through their edges, and they do not move. The visible nodes keep their positions and settle from there. Ticking the type again shows its nodes where they were hidden, and they rejoin the simulation. A poll keeps a hidden type hidden, including nodes of that type added since.

## What the host still owns

Styling beyond the canvas background, when the graph becomes visible, and how often it refreshes. While a visible graph is open, the script polls `/api/graph` every 2 s so that changes made outside the browser (an MCP agent editing the dataset) appear. Each poll reloads the open dataset from disk, and the reload keeps an edit in progress as long as the record open in the form still exists in the file. The rows of its nested tables are reconciled with the file rather than restored as they were: a row whose record was deleted from the file is dropped, a row whose record changed in the file takes the file's values, and a record added to the file gains a row; rows added or edited in the browser and not yet saved are kept, and a row deleted in the browser stays deleted. The nested-edit chain is cut at the first row that did not survive unchanged. A reload is a load of the dataset the state names as open; loading any other dataset clears the edit. It also redraws on `htmx:afterSwap` when `graph-container` is visible and on a colour-scheme change; a host without htmx simply never triggers the former.
