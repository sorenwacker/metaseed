# Profile Comparison

Metaseed provides tools for comparing profile specifications. This is useful for understanding differences between metadata standards and identifying common elements.

## Web Interface

Access the comparison UI at `/explore/` when running the web interface:

```bash
metaseed ui
# Then visit http://127.0.0.1:8080/explore/
```

### Using the Compare Tool

1. **Select Base Profile**: Choose the reference profile and version from the first dropdown
2. **Select Compare Profile**: Choose the profile to compare against
3. **Click Compare**: View the differences in the ERD visualization

The first profile selected is treated as the **base/reference**. Differences are shown relative to this base:

- **Unchanged** (green): Elements identical in both profiles
- **Added** (blue): Elements in the compare profile but not in the base
- **Removed** (red): Elements in the base profile but not in compare
- **Modified** (amber): Elements in both but with different attributes
- **Conflict** (purple): Elements in both with incompatible attributes

Green means the two profiles agree, which is the first thing a comparison is asked. Added and removed are a hue apart rather than green against red, and every state also carries a glyph (`=` `+` `-` `~` `!`) so the distinction does not depend on colour vision. The canvas, the legend and the entity panel use the same five colours.

After a comparison, *Show/Hide* in the sidebar filters the canvas by the same states. **Only in MIAPPE 1.1** shows or hides what only the base profile has (removed), **Only in MIAPPE 1.2** what only the compare profile has (added), and **Unchanged** what both profiles hold alike. An entity that both profiles hold but differently, modified or in conflict, stays on the canvas: it is what a comparison is asked for. The page names each profile by its display name and version, here and wherever else it names one (the canvas heading, *Present in*, the field tags and the profile a field is missing from in the entity panel, the rule cards), so two versions of one profile can be told apart.

The server decides every colour. Each node in the graph data carries its complete vis.js colour (background, border, highlight, hover), font colour and border width (thicker for a `conflict` entity), and each edge carries its colour and a `diff_type` (`unchanged`, `added` or `removed`; `nested` or `reference` when a single profile is explored). The page draws what it is sent and filters edges by `diff_type`; it keeps no colour table of its own, so a host that renders the graph cannot drift from the legend. When one profile is explored, nodes take the builder's white-and-moss style.

### ERD Visualization

The comparison displays an interactive entity-relationship diagram. **Tree** lays the entities out as the containment tree they describe, root at the top; **Layout** arranges them by force direction again, spread so that no entity lies on top of another, whether or not the tree was shown before.

**Entity Colors:**

| Color | Meaning |
|-------|---------|
| Green | Entity exists in both profiles (unchanged) |
| Blue | Entity only in compare profile (added) |
| Red | Entity only in base profile (removed) |
| Amber | Entity in both but fields differ (modified) |
| Purple | Entity in both with incompatible field attributes (conflict) |

**Edge Colors:**

| Color | Meaning |
|-------|---------|
| Green | Relationship exists in both profiles |
| Blue | Relationship only in the compare profile (added) |
| Red | Relationship only in the base profile (removed) |

**Field Indicators:**

| Symbol | Meaning |
|--------|---------|
| `+` | Field added (in compare, not in base) |
| `-` | Field removed (in base, not in compare) |
| `~` | Field modified (different attributes) |
| `!` | Field conflict (incompatible differences) |
| `*` | Required field |

**Both sides of a change:**

A field whose type, required marker or nested target differs is drawn on one line, carrying the old value and the new one separated by an arrow:

```
~  protocol: string, optional → required
~  parameter_accession_number: ontology_term → string
~→ observations: list, Observation → ObservationUnit
```

The marker is `~`, which the legend already explains as modified, so `-` and `+` keep meaning only removed and added. Drawing a change the way git does — the old version on a `-` line above the new one on a `+` line — misreads here: those two glyphs are the legend's, not a diff's, so a field that merely became required looked like one field removed and another added, and every changed field cost two lines of node height.

A field can also be modified in an attribute the line has no column for: an example, a description, an ontology term. The line then names those attributes after the type, so a `~` always says what changed: `~  age: string (example)`. The entity panel shows each changed attribute with its old value on a `-` line and its new value on a `+` line, `(none)` where a side has no value; the type line is drawn as `-`/`+` only when the type, the required marker or the nested target changed.

A removed field keeps its `-` line and an added field its `+` line, each showing the version held by the profile that has it. The removed field's line is what the field was before it was dropped, and the panel spells out that the compare profile does not have it.

Each node carries every profile's version of each field (`sides` in the graph payload, ordered as the profiles were selected), not the first one found; the entity panel lists both sides under the field, with the changed attributes named.

**Entity panel:**

Clicking an entity opens a panel with everything the profile says about it: the entity's description and ontology term, its SEEK mapping when the profile declares one (role, template, extended metadata), and for every field its nested target (the entity a `list` or `entity` field holds), its type, whether it is required, its description, ontology term, constraints (pattern, length, range, item counts), controlled vocabulary, unit, example, identifier/label markers, tier, and any SEEK or ISA markers (`isa_tag`, `seek_attribute_type`, `seek_controlled_vocab`). A field shows only the attributes it has set, so a plain string field is one line and a vocabulary-bound identifier is several.

**Validation rules:**

The panel lists the validation rules that apply to the entity — those whose `applies_to` names it or is `all` — with the rule's name, type, description and its parameters (field, condition, pattern, bounds, reference, message). A rule that references another entity (`reference: Study.identifier`) is also drawn on the graph, as a dashed amber edge from the entity it applies to toward the entity it references, labelled with the rule's name; hovering it shows the field and the target. The sidebar's *Validation rules* section lists every rule of the base profile, so cross-entity rules are visible without opening each entity, and its *Profile* section shows what the builder's profile form holds: display name, description, ontology, and root entity.

When the compared profiles define a rule differently, or only some of them define it, the rule is shown once per profile, side by side, each labelled with its profile; a profile that lacks the rule shows *not defined*. This applies in the entity panel and in the sidebar, where a rule missing from the base profile is listed too. Two profiles whose `id_format` rules set the patterns `^A` and `^B` therefore show both patterns, not only the first.

The panel is one script, `static/js/explore-panel.js`, that metaseed serves; metaseed-hub renders the same panel from it rather than keeping a copy.

### Export Reports

After comparing, export the results with the buttons in the canvas toolbar, next to the zoom, Fit, Layout and Tree controls:

- **MD**: the comparison report, described below, as Markdown
- **CSV**: the same report, one row per change (two profiles) or per field (three or more)
- **HTML**: the same report as a web page, each status coloured as the canvas colours it
- **PNG**: The graph as an image. The image holds every entity shown on the canvas, whatever part of the graph is in view, at two pixels per graph unit (at most 8192 pixels on a side; a larger graph is scaled down to fit), on a white background, with the legend shown under the canvas drawn as a band below the graph. Hidden entities and filtered edges are left out, as on the canvas; the entity panel and the sidebar are not part of the image. The view is restored afterwards.

### Specification Documentation

With one profile open (explore mode), the export buttons in the canvas toolbar, after PNG, offer the profile's documentation instead of a comparison, which has nothing to compare (HTML is a comparison format only and is hidden):

- **MD**: A `.md` file download: the entities in containment order, root first. Each entity has its description, its ontology term, the entities it is contained in and contains, and a table of its fields: name, type, whether it is required, description, constraints (pattern, length and value bounds, allowed values, ontologies, references, uniqueness, and the validation rules that name the field) and the example value from the specification. The profile's validation rules follow as a table.
- **CSV**: The *Fields* sheet of the workbook below, one row per field.
- **XLSX**: The same content as a workbook for reading or annotating the model: an *Entities* sheet (one row per entity, in the same order) and a *Fields* sheet (one row per field, with the entity it belongs to), and a *Rules* sheet. Header rows are frozen and filterable. It describes the model only and holds no dataset values; the dataset template is the Excel export of a dataset.

The constraints text is the field's note in the dataset editor, which opens on a table heading or a field label from the mouse, a tap or the keyboard, so the documentation and the editor describe a field the same way. In Python: `from metaseed.specs.documentation import profile_markdown, profile_workbook`.

#### The report for two profiles

Two profiles are compared as an old and a new version: the report says what a dataset built for the first would meet under the second. It is rendered from `compare_specs`, the comparison `save_spec`'s breaking-change check and the MCP `spec_compare` tool use (classification in [Profile Specifications](../api/schema-specs.md#classification)), so every surface describes a change in the same words. In this order:

1. **Version bump.** For two versions of the same profile: the bump the changes require (`major`, `minor`, `patch` or `none`), the bump the version numbers declare, and whether the second version is enough. For two different profiles a version bump has no meaning, and the report says so instead.
2. **Breaking changes**, each on its own line with its target (`Entity` or `Entity.field`) and what changed, for example `Environment.parameter_accession_number type changed from ontology_term to string`. A dataset valid under the first profile can fail under the second for each of these.
3. **Compatible changes** grouped by entity: added entities and optional fields, loosened constraints, removed rules.
4. **Metadata changes**, which cannot invalidate a dataset (descriptions, labels, examples, codenames, ontology terms and the other attributes in the last compatible row of the classification), collapsed into a table of counts per attribute (`codename` 150, `description` 3); the CSV lists each one. The compatible changes above them are the ones a dataset's author may want to act on.

The CSV has one row per change: target, kind, breaking or compatible, attribute, old value, new value.

#### The report for three or more profiles

Three or more profiles are compared as a matrix against the first: summary counts, one row per entity and one per field that differs, each with a status and a column per profile. A legend under the first table explains the statuses: `=` the same in every profile; `-` in the first profile and missing from another; `+` missing from the first profile and present in another; `~` present with different documentation or in only some of the later profiles; `!` a conflict, the profiles that have it disagreeing on its type, whether it is required, what it holds or its constraints. A field present in some profiles only says which ones have it rather than `-`, and the summary counts it under *Fields not in every profile*. A validation rule section lists each rule the profiles define differently, with each profile's rule type and parameters, and `-` where a profile does not define it.

In both reports the CLI writes only the report to standard output; the line naming what was compared goes to standard error, so `metaseed compare a/1 b/1 > report.md` holds the report alone (#768).

## Python API

### Comparing Profiles

`compare` takes one profile or more: with one it describes that profile, which the web interface's Explore view draws on its own; with more it reports how they differ from the first. Merging, and the CLI's `metaseed compare`, which reports differences, need at least two.

```python
from metaseed.specs.merge import compare

# Compare ISA with JERM (ISA is the base)
result = compare([
    ("isa", "1.0"),
    ("seek", "1.0"),
])

# Access statistics
print(f"Total entities: {result.statistics.total_entities}")
print(f"Common entities: {result.statistics.common_entities}")
print(f"Conflicting fields: {result.statistics.conflicting_fields}")

# Iterate through entity differences
for entity_diff in result.entity_diffs:
    print(f"{entity_diff.entity_name}: {entity_diff.diff_type.value}")

    for field_diff in entity_diff.field_diffs:
        if field_diff.diff_type.value != "unchanged":
            print(f"  {field_diff.field_name}: {field_diff.diff_type.value}")
```

### Generating Reports

`comparison_report` gives the report `metaseed compare` and the web downloads give: the change report for two profiles, the matrix for three or more.

```python
from metaseed.specs.merge import comparison_report

report = comparison_report([("miappe", "1.1"), ("miappe", "1.2")], "markdown")
print(report)

csv_report = comparison_report([("miappe", "1.1"), ("miappe", "1.2")], "csv")
```

`ChangeReport.of(old_spec, new_spec)` reports on two `ProfileSpec` objects held in memory, such as a draft, with `.markdown()`, `.csv()` and `.html()`. The matrix generators render a `compare()` result for any number of profiles:

```python
from metaseed.specs.merge import (
    CSVReportGenerator,
    HTMLReportGenerator,
    MarkdownReportGenerator,
    compare,
)

result = compare([("isa", "1.0"), ("miappe", "1.1"), ("miappe", "1.2")])
matrix = MarkdownReportGenerator(result).generate()
csv_matrix = CSVReportGenerator(result).generate()
html_matrix = HTMLReportGenerator(result).generate()
```

### Visualization Data

Generate vis.js compatible graph data:

```python
from metaseed.specs.merge import compare, DiffVisualizer

result = compare([("isa", "1.0"), ("seek", "1.0")])

visualizer = DiffVisualizer()
graph_data = visualizer.build_diff_graph(result)

# graph_data contains:
# - nodes: Entity nodes with their vis.js colours, font colour and field data
# - edges: Relationships with their colour and diff_type
# - legend: Color legend for diff types
# - statistics: Summary statistics
```

## Available Profiles

| Profile | Description |
|---------|-------------|
| `isa/1.0` | Investigation-Study-Assay framework |
| `miappe/1.1`, `miappe/1.2` | Plant phenotyping metadata |
| `seek/1.0` | The model FAIRDOM-SEEK stores research in, built on JERM |
| `darwin-core/1.0` | Biodiversity data standard |
| `dissco/0.4` | Digital Specimen standard |
| `ena/1.0` | European Nucleotide Archive submissions |
| `metabolights/1.0`, `metabolights/1.1` | Metabolomics studies |
| `pride/1.0` | Proteomics (ProteomeXchange) datasets |

## Diff Types

| Type | Description |
|------|-------------|
| `unchanged` | Identical in all compared profiles |
| `added` | Present in compare profile, absent in base |
| `removed` | Present in base profile, absent in compare |
| `modified` | Present in both but with different attributes |
| `conflict` | Incompatible differences (e.g., different field types) |

With three or more profiles, a field's attributes are compared across every profile that has it, whether or not all of them do. A field that the base lacks but two later profiles define with different types is a `conflict`, not `added`; presence decides between `added`, `removed` and `modified` only when the profiles that have the field agree.

An entity is `added` or `removed` by its presence. An entity in the base and another profile is `conflict` when any of its fields is a `conflict`, `modified` when its fields, ontology term or description otherwise differ, and `unchanged` otherwise (#785).

## Data Models

### ComparisonResult

Contains the full comparison between profiles:

- `profiles`: List of profile identifiers compared
- `entity_diffs`: List of `EntityDiff` objects
- `statistics`: `ComparisonStatistics` with counts
- `metadata_diffs`: Differences in profile metadata
- `validation_rule_diffs`: Differences in validation rules

### EntityDiff

Represents differences for a single entity:

- `entity_name`: Name of the entity
- `diff_type`: `DiffType` enum value
- `profiles`: Dict mapping profile ID to presence (bool)
- `field_diffs`: List of `FieldDiff` objects
- `has_conflicts`: Whether any fields have conflicts

### FieldDiff

Represents differences for a single field:

- `field_name`: Name of the field
- `diff_type`: `DiffType` enum value
- `profiles`: Dict mapping profile ID to `FieldSpec` or None
- `attributes_changed`: List of attribute names that differ
- `values`: For each attribute that differs, each profile's value: `{"required": {"a/1.0": True, "b/1.0": False}}`; a constraint is keyed `constraints.<name>`
- `is_conflict`: Whether this is a conflict

### ComparisonStatistics

Summary counts:

- `total_entities`: Total unique entities across all profiles
- `common_entities`: Entities present in all profiles
- `unique_entities`: Entities in only one profile
- `modified_entities`: Entities in more than one profile that differ, `modified` and `conflict` alike
- `total_fields`: Total unique fields
- `common_fields`: Fields identical across profiles
- `conflicting_fields`: Fields with conflicts

## Profile Merging

Metaseed also supports merging multiple profiles into a single combined profile.

### CLI Usage

```bash
# Basic merge with default strategy (first_wins)
metaseed merge miappe/1.1 isa/1.0 -o combined.yaml

# Merge with most restrictive strategy
metaseed merge miappe/1.1 seek/1.0 -s most_restrictive -o strict.yaml

# Merge with custom name and version
metaseed merge miappe/1.1 isa/1.0 -n miappe-extended -v 2.0 -o extended.yaml

# Prefer a specific profile for conflicts
metaseed merge miappe/1.1 isa/1.0 -s prefer_miappe/1.1 -o miappe-based.yaml
```

### Python API

```python
from metaseed.specs.merge import merge

# Basic merge
result = merge(
    profiles=[("miappe", "1.1"), ("isa", "1.0")],
    strategy="first_wins",
    output_name="combined",
    output_version="1.0",
)

# Export to YAML
yaml_output = result.to_yaml()

# Export to dict
dict_output = result.to_dict()

# Check for warnings
for warning in result.warnings:
    print(f"{warning.entity_name}.{warning.field_name}: {warning.message}")
```

`compare` and `merge` read the profiles through the filesystem `SpecLoader` unless a `loader` is passed: `merge(profiles=..., loader=my_loader)` merges the profiles that loader serves, as `compare(profiles, loader=my_loader)` compares them (#783).

The merged profile's `spec_version` (its format version) is the highest of its sources', compared as numbers, so `0.10` is above `0.9`.

### Merge Strategies

| Strategy | Behavior |
|----------|----------|
| `first_wins` | Use first profile's value for conflicts |
| `last_wins` | Use last profile's value for conflicts |
| `most_restrictive` | `required=True` wins, tighter constraints |
| `least_restrictive` | `required=False` wins, looser constraints |
| `prefer_<profile>` | Always prefer specific profile (e.g., `prefer_miappe/1.1`). The profile is written `name/version` and must be one of the profiles merged; otherwise the merge is refused and the message names them (#779). |

The strategy chooses the definition of every field present in more than one profile, including a field absent from the base (added) or from some later profile (removed). A field present in one profile only is taken from that profile. A strategy refuses a field by raising `ValueError` from `resolve_field`; a refused field is left out of the merged profile and listed in `unresolved_conflicts`, whether it conflicts, is identical, or is present in one profile only (#783).

An entity designates at most one `is_identifier` field and one `is_label` field. When the merged profiles mark different fields, the marker stays on the first marked field in the merged entity and is removed from the others, and a warning names the field that lost it.

### MergeResult

Contains the merged profile and metadata:

- `merged_profile`: The resulting `ProfileSpec`
- `source_profiles`: List of profile identifiers merged
- `strategy_used`: Name of the merge strategy applied
- `resolutions_applied`: List of conflict resolutions
- `warnings`: List of warnings generated
- `unresolved_conflicts`: The fields the strategy refused, left out of the merged profile
- `has_unresolved_conflicts`: Whether any remain

### ConflictResolution

Manual resolution for a specific conflict:

- `entity_name`: Entity containing the conflict
- `field_name`: Field with the conflict
- `attribute`: Attribute in conflict (e.g., "required", "type")
- `resolved_value`: Value to use for resolution
- `source_profile`: Profile the value was taken from (or None if custom)

### MergeWarning

Warning generated during merge:

- `entity_name`: Entity where warning occurred
- `field_name`: Field where warning occurred
- `message`: Warning message
- `resolution_applied`: Description of automatic resolution

## Strategy Functions

```python
from metaseed.specs.merge import list_strategies, get_strategy

# List all available strategies
strategies = list_strategies()
# Returns: ['first_wins', 'last_wins', 'most_restrictive', 'least_restrictive', 'prefer_<profile>']

# Get a specific strategy instance
strategy = get_strategy("most_restrictive")
```

## Manual Conflict Resolution

Override automatic conflict resolution with manual resolutions. The strategy resolves the field first, and each manual resolution then replaces one attribute of that result, so an attribute you do not answer keeps the strategy's value. A resolution applies to any field it names, whether the comparison classed it as a conflict or as modified.

```python
from metaseed.specs.merge import merge, ConflictResolution

# Define manual resolution
resolution = ConflictResolution(
    entity_name="Study",
    field_name="title",
    attribute="required",
    resolved_value=True,
    source_profile="miappe/1.1",
)

# Apply during merge
result = merge(
    profiles=[("miappe", "1.1"), ("isa", "1.0")],
    strategy="first_wins",
    manual_resolutions=[resolution],
)

# Check applied resolutions
for res in result.resolutions_applied:
    print(f"Resolved {res.entity_name}.{res.field_name}: {res.resolved_value}")
```
