# Command reference

Generated from the commands by `scripts/cli_reference.py` (`make cli-reference`); do not edit by hand. Each entry is the command's own `--help`. [CLI Reference](cli.md) explains how the commands work together. `tests/test_cli_reference.py` fails when this page differs from what the commands generate, and when a command, argument or option has no help text.

Groups contributed by a plugin (`seek`, `hub`, `dcat`) are listed by `metaseed --help` only while the plugin is installed and enabled.

## `metaseed`

Create, edit and validate research metadata against a chosen standard (MIAPPE, ISA, Darwin Core, DiSSCo, ENA, MetaboLights, PRIDE and others).

| Argument or option | Description |
|---|---|
| `--verbose`, `-V` | Enable verbose logging |
| `--install-completion` | Install completion for the current shell. |
| `--show-completion` | Show completion for the current shell, to copy it or customize the installation. |

### `metaseed version`

Show the version.

### `metaseed profiles`

List available profiles and versions.

| Argument or option | Description |
|---|---|
| `--verbose`, `-V` | Show detailed information |

### `metaseed validate`

Validate a metadata file against a profile.

| Argument or option | Description |
|---|---|
| `FILE` | Path to the file to validate (required) |
| `--entity`, `-e` | Entity type (default `investigation`) |
| `--profile`, `-p` | Profile name |
| `--version`, `-v` | Profile version |

### `metaseed template`

Generate a template file for an entity.

| Argument or option | Description |
|---|---|
| `ENTITY` | Entity type to generate template for (required) |
| `--output`, `-o` | Output file path |
| `--format`, `-f` | Output format (default `yaml`) |
| `--profile`, `-p` | Profile name |
| `--version`, `-v` | Profile version |

### `metaseed convert`

Convert between YAML and JSON formats.

| Argument or option | Description |
|---|---|
| `INPUT_FILE` | Input file path (required) |
| `OUTPUT_FILE` | Output file path (required) |
| `--entity`, `-e` | Entity type (default `investigation`) |
| `--profile`, `-p` | Profile name |
| `--version`, `-v` | Profile version |

### `metaseed entities`

List available entities for a profile.

| Argument or option | Description |
|---|---|
| `--profile`, `-p` | Profile name |
| `--version`, `-v` | Profile version |

### `metaseed check`

Validate dataset with reference integrity checking.

Checks a file or directory for:
- Entity structure validation
- Required field presence
- Reference integrity (cross-entity references exist)

| Argument or option | Description |
|---|---|
| `PATH` | Path to file or directory to check (required) |
| `--profile`, `-p` | Profile name |
| `--version`, `-v` | Profile version |
| `--verbose` | Show detailed information |
| `--quiet`, `-q` | Suppress non-error output |

### `metaseed ui`

Launch the web interface (the `ui` extra).

| Argument or option | Description |
|---|---|
| `--host`, `-h` | Host to bind to (default `127.0.0.1`) |
| `--port`, `-p` | Port to bind to (default `8080`) |
| `--reload` | Restart when a file of the package changes (development) |

### `metaseed example`

Export example data for a profile.

Examples are fully populated sample datasets demonstrating each profile's
entity types and relationships.

Usage:
    metaseed example --list              # List available examples
    metaseed example miappe -o out.xlsx  # Export MIAPPE example to Excel
    metaseed example isa -o out.yaml     # Export ISA example to YAML

`.xlsx` writes the workbook the web interface's Export Excel writes, for
every profile; its Import reads it back.

| Argument or option | Description |
|---|---|
| `PROFILE` | Profile name (miappe, isa, darwin-core) |
| `--output`, `-o` | Output file path (.xlsx or .yaml) |
| `--list`, `-l` | List available examples |

### `metaseed compare`

Compare multiple profile specifications.

Shows differences in entities, fields, and constraints across profiles.

Examples:
    metaseed compare miappe/1.1 isa/1.0
    metaseed compare miappe/1.1 miappe/1.2 -o diff.md -f markdown
    metaseed compare miappe/1.1 isa/1.0 cropxr-phenotyping/0.0.5

| Argument or option | Description |
|---|---|
| `PROFILES` | Profiles to compare (format: profile/version) (required) |
| `--output`, `-o` | Output file path |
| `--format`, `-f` | Output format: markdown, csv, html (default `markdown`) |

### `metaseed merge`

Merge multiple profile specifications into one.

Combines entities and fields from multiple profiles with conflict resolution.

Strategies:
    first_wins: Use first profile's values for conflicts
    last_wins: Use last profile's values for conflicts
    most_restrictive: required=True wins, tighter constraints
    least_restrictive: required=False wins, looser constraints
    prefer_<profile>: Always prefer specific profile (e.g., prefer_miappe/1.1)

Examples:
    metaseed merge miappe/1.1 isa/1.0 -o combined.yaml
    metaseed merge miappe/1.1 cropxr-phenotyping/0.0.5 -s most_restrictive -o strict.yaml
    metaseed merge miappe/1.1 isa/1.0 -s prefer_miappe/1.1 -n miappe-extended

| Argument or option | Description |
|---|---|
| `PROFILES` | Profiles to merge (format: profile/version) (required) |
| `--output`, `-o` | Output YAML file path (default `merged.yaml`) |
| `--strategy`, `-s` | Merge strategy (default `first_wins`) |
| `--name`, `-n` | Name for merged profile |
| `--version`, `-v` | Version for merged profile (default `1.0`) |

### `metaseed mcp`

Start the MCP (Model Context Protocol) server.

The MCP server exposes metaseed functionality to MCP-compatible clients
like Claude Desktop. It provides tools for parsing files, analyzing
column mappings, extracting metadata, and validating results.

Use 'stdio' transport for Claude Desktop integration.
Use 'http' transport for debugging or web-based clients.

| Argument or option | Description |
|---|---|
| `--transport`, `-t` | Transport type (stdio or http) (default `stdio`) |
| `--host`, `-h` | Host for HTTP transport (default `127.0.0.1`) |
| `--port`, `-p` | Port for HTTP transport (default `8000`) |

### `metaseed migrate`

Migrate datasets to use unique_id for entity references.

By default runs in dry-run mode showing what would change.
Use --apply to actually save the changes.

This migrates:
- _parent_id (node ID) -> _parent_unique_id
- Entity reference fields (e.g., material_source) from node IDs to unique_ids

| Argument or option | Description |
|---|---|
| `--apply` | Apply changes (default is dry run) |

### `metaseed migrate-specs`

Repair profile specs whose version is not MAJOR.MINOR[.PATCH].

Since 0.22 a spec version must be MAJOR.MINOR or MAJOR.MINOR.PATCH, so a spec written by an
earlier release (for example version '1.2-dev-a1b2c3') is listed but cannot
be loaded. This scans the built-in and user spec directories and normalizes
those values, rewriting the version and nothing else.

Values with no derivable version, and repairs that would put two specs at
the same name+version path, are reported rather than guessed or overwritten.

| Argument or option | Description |
|---|---|
| `--apply` | Write changes (default is dry run) |

## `metaseed dataset`

Saved datasets.

### `metaseed dataset list`

List the saved datasets, newest first.

### `metaseed dataset show`

Print a dataset's entities.

| Argument or option | Description |
|---|---|
| `NAME` | Dataset name (required) |
| `--tree` | As a nested tree |

### `metaseed dataset create`

Create an empty dataset bound to a profile version.

| Argument or option | Description |
|---|---|
| `NAME` | Dataset name (required) |
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |

### `metaseed dataset delete`

Delete a saved dataset.

| Argument or option | Description |
|---|---|
| `NAME` | Dataset name (required) |

### `metaseed dataset import`

Save the entities of a JSON or YAML file as a dataset.

The file is a dataset saved earlier (with ``profile``, ``version`` and an
``entities`` list) or a bare list of entities, for which ``--profile`` names
the profile. A profile given without a version takes its latest version.

The file is loaded through the client and what loaded is stored, in the
flat form ``serialize()`` writes. An Investigation with its Studies and
Samples written inside it is stored as one entity each, and the count
reported includes them.

| Argument or option | Description |
|---|---|
| `NAME` | Name to save the dataset under, as `dataset list` shows it; a dataset of that name is replaced (required) |
| `SOURCE` | JSON or YAML file of entities (required) |
| `--profile`, `-p` | Profile of a bare list of entities |
| `--version`, `-v` | Profile version; the latest when omitted |

### `metaseed dataset import-record`

Fetch a public record through an import adapter and save it.

The adapter is chosen by profile, from the same registry the web interface
and the MCP server use, so all three import the same way.

The dataset takes the profile and version of the record the adapter
returns. A profile no installed adapter imports into, and a record that
holds no metadata, write nothing and exit with an error.

| Argument or option | Description |
|---|---|
| `NAME` | Dataset name to write (required) |
| `ACCESSION` | Accession or URL of the record (required) |
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |

### `metaseed dataset validate`

Validate every entity of a dataset against its profile.

| Argument or option | Description |
|---|---|
| `NAME` | Dataset name (required) |

### `metaseed dataset validate-links`

Report a dataset's links: entities not placed, and links left unset.

`unplaced` lists entities at the top of the dataset whose type the
profile places under a parent; any of them fails the command. `warnings`
lists links the profile makes possible and the dataset leaves unset (an
empty list of references, an entity nothing refers to, a container with
no child); they are advice. The MCP tool `validate_relationships` prints
the same report.

| Argument or option | Description |
|---|---|
| `NAME` | Dataset name (required) |

### `metaseed dataset export`

Write a dataset out as JSON, YAML, Excel, or through an export adapter.

`xlsx` writes the workbook the web interface's Export Excel writes, which
its Import reads back; it needs `--output`. `metaseed plugin list` shows
which adapter formats are installed.

| Argument or option | Description |
|---|---|
| `NAME` | Dataset name (required) |
| `--format`, `-f` | json, yaml, xlsx (the web interface's Excel workbook), or an adapter key (default `json`) |
| `--output`, `-o` | File to write, or the directory for an export of several files; standard output when omitted |

### `metaseed dataset upgrade`

Move a dataset to a newer version of its profile, in place.

Reports the values the upgrade drops, because the newer version has no
field for them, and how many records will not pass its checks; writes the
upgrade only with ``--apply``. Records the newer version has no place for
refuse it (docs/guides/spec-builder.md).

| Argument or option | Description |
|---|---|
| `NAME` | Dataset name (required) |
| `--to` | The version to upgrade to; the newest if omitted |
| `--apply` | Write the upgrade (default: report only) |

### `metaseed dataset info`

Profile, version and entity counts of a dataset.

| Argument or option | Description |
|---|---|
| `NAME` | Dataset name (required) |

## `metaseed entity`

Entities inside a dataset.

### `metaseed entity list`

List a dataset's entities, optionally of one type.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |
| `--type`, `-t` | List only entities of this type |

### `metaseed entity show`

Print one entity's stored values.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |
| `ENTITY_ID` | Entity id (required) |

### `metaseed entity tree`

Print the dataset's entities as a nested tree.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |

### `metaseed entity create`

Add one entity, optionally under a parent.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |
| `ENTITY_TYPE` | Entity type (required) |
| `--set`, `-s` | Field as name=value; repeatable. A JSON value is read as JSON. (repeatable) |
| `--parent` | Parent entity id |

### `metaseed entity update`

Change named fields of one entity; unnamed fields keep their values.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |
| `ENTITY_ID` | Entity id (required) |
| `--set`, `-s` | Field as name=value; repeatable. A JSON value is read as JSON. (repeatable) |

### `metaseed entity delete`

Remove one entity.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |
| `ENTITY_ID` | Entity id (required) |

### `metaseed entity remove-undeclared`

Remove a stored value under a field the entity's profile does not define.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |
| `ENTITY_ID` | Entity id (required) |
| `FIELD` | A field the profile does not define (required) |

### `metaseed entity bulk-update`

Set the same fields on every entity of one type.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |
| `--type`, `-t` | Entity type to change (required) |
| `--set`, `-s` | Field as name=value; repeatable. A JSON value is read as JSON. (repeatable) |

### `metaseed entity batch-create`

Add several entities from a file, root-first.

Each item names its ``_type`` and its fields; ``_parent`` names an earlier
item's index or an existing entity id, so a parent and its children can
land together. An index that names no earlier item is an input error, and
nothing is saved.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |
| `SOURCE` | JSON or YAML list of entities (required) |

## `metaseed profile`

What a profile defines.

### `metaseed profile schema`

Every entity type of a profile with its fields.

| Argument or option | Description |
|---|---|
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |

### `metaseed profile relationships`

Which entity types nest under which, and by what field.

| Argument or option | Description |
|---|---|
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |

### `metaseed profile fields`

Every field of one entity type.

| Argument or option | Description |
|---|---|
| `ENTITY_TYPE` | Entity type (required) |
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |

### `metaseed profile required`

The fields an entity of this type must carry.

| Argument or option | Description |
|---|---|
| `ENTITY_TYPE` | Entity type (required) |
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |

### `metaseed profile field`

One field's full specification.

| Argument or option | Description |
|---|---|
| `ENTITY_TYPE` | Entity type (required) |
| `FIELD_NAME` | Field name (required) |
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |

### `metaseed profile linkml`

The profile as a LinkML schema in YAML, for LinkML's generators.

For example ``gen-shacl`` or ``gen-json-schema`` on the output. Lossless:
what LinkML cannot hold is kept as annotations. See docs/architecture/linkml.md.

| Argument or option | Description |
|---|---|
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |

## `metaseed ontology`

Ontology terms.

### `metaseed ontology search`

Search the ontologies for a term.

| Argument or option | Description |
|---|---|
| `QUERY` | What to search for (required) |
| `--ontology`, `-o` | Restrict to one |
| `--limit`, `-n` | Most terms to return (default `10`) |

### `metaseed ontology term`

Look one term up by its identifier.

| Argument or option | Description |
|---|---|
| `TERM_ID` | Term id, e.g. PO:0007113 (required) |

### `metaseed ontology suggest`

Suggest terms for a free-text value.

| Argument or option | Description |
|---|---|
| `TEXT` | The value to find a term for (required) |
| `--ontology`, `-o` | Restrict to one |
| `--limit`, `-n` | Most terms to return (default `5`) |

### `metaseed ontology list`

List the ontologies the lookup service offers.

| Argument or option | Description |
|---|---|
| `--limit`, `-n` | Most ontologies to return (default `50`) |

### `metaseed ontology validate`

Check every value in a dataset's ontology_term fields.

Each value is checked against the ontologies its field declares. Exits
with status 1 when a value is demonstrably wrong. A term source that cannot
be reached is reported as *not checked* and does not fail the command:
someone else's downtime must not invalidate the data.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |

## `metaseed extract`

Extract metadata from files.

### `metaseed extract parse`

Show what a source file holds: its tables, columns and first rows.

| Argument or option | Description |
|---|---|
| `SOURCE` | The file to read (required) |

### `metaseed extract analyze`

Suggest which column feeds which field, with a confidence for each.

| Argument or option | Description |
|---|---|
| `SOURCE` | The file to read (required) |
| `--entity`, `-e` | Entity type to map onto (required) |
| `--table` | Which table in the file (default `0`) |
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |

### `metaseed extract run`

Extract entity records from a file, through a suggested or given mapping.

A mapping that names a column the table does not have, or a field the
entity does not have, is refused before any row is read.

| Argument or option | Description |
|---|---|
| `SOURCE` | The file to read (required) |
| `--entity`, `-e` | Entity type to extract (required) |
| `--table` | Which table in the file (default `0`) |
| `--mapping`, `-m` | A mapping from `extract analyze` |
| `--output`, `-o` | Write the records here |
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |

### `metaseed extract validate`

Check extracted records against the profile before they become entities.

| Argument or option | Description |
|---|---|
| `RECORDS` | Records from `extract run` (required) |
| `--entity`, `-e` | Entity type of the records (required) |
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |

### `metaseed extract export`

Write extracted records out as JSON or YAML.

| Argument or option | Description |
|---|---|
| `RECORDS` | Records from `extract run` (required) |
| `OUTPUT` | Where to write them (required) |
| `--format`, `-f` | json or yaml (default `json`) |

## `metaseed spec`

Author a profile specification.

### `metaseed spec create`

Start a new draft.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `--name`, `-n` | Profile name (required) |
| `--version`, `-v` | Version of the new profile (default `1.0`) |
| `--display-name` | Name shown to people |
| `--description` | What the profile is for |

### `metaseed spec clone`

Start a draft from an existing profile.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `PROFILE` | Profile to copy (required) |
| `VERSION` | Its version (required) |

### `metaseed spec import`

Start a draft from a specification document written elsewhere.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `SOURCE` | A specification YAML document (required) |

### `metaseed spec status`

Name, version, root entity, entity and rule counts.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |

### `metaseed spec preview`

Print the draft as the profile YAML it would become.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |

### `metaseed spec export`

Write the specification as documentation: Markdown, an Excel workbook or a fields CSV.

The documentation the web interface downloads and the ``spec_export`` MCP
tool returns. Markdown and CSV are printed without ``--output``.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file; or give --profile |
| `--format`, `-f` | markdown, xlsx or csv (default `markdown`) |
| `--profile`, `-p` | A built-in or saved profile |
| `--version`, `-v` | The profile's version |
| `--output`, `-o` | File to write; never overwritten |

### `metaseed spec validate`

Report what is wrong with the draft, and what merely looks unintended.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |

### `metaseed spec save`

Save the draft as a profile in the user specs directory.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `--name`, `-n` | Save under another name |

### `metaseed spec delete`

Remove a profile from the user specs directory.

| Argument or option | Description |
|---|---|
| `NAME` | Profile name (required) |
| `VERSION` | Version; all if omitted |

### `metaseed spec set-metadata`

Change profile-level fields: name, version, display_name, description, ontology.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `--set`, `-s` | Attribute as name=value; repeatable. (repeatable) |

### `metaseed spec set-root`

Set the entity a dataset starts from.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `ENTITY` | Entity type (required) |

### `metaseed spec add-entity`

Add an entity type.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `NAME` | Entity type name (required) |
| `--set`, `-s` | Attribute as name=value; repeatable. (repeatable) |

### `metaseed spec update-entity`

Change an entity's description or ontology term.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `NAME` | Entity type name (required) |
| `--set`, `-s` | Attribute as name=value; repeatable. (repeatable) |

### `metaseed spec rename-entity`

Rename an entity type, following every reference to it.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `OLD` | Current name (required) |
| `NEW` | New name (required) |

### `metaseed spec delete-entity`

Remove an entity type.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `NAME` | Entity type (required) |

### `metaseed spec add-field`

Add a field to an entity.

``--set items=Child`` on a ``list`` or ``entity`` field is what nests one
entity type under another, which is how a dataset ever reaches the child.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `ENTITY` | Entity type (required) |
| `NAME` | Field name (required) |
| `--type`, `-t` | string, integer, float, boolean, date, datetime, uri, ontology_term, list or entity (default `string`) |
| `--set`, `-s` | Attribute as name=value; repeatable. (repeatable) |

### `metaseed spec update-field`

Change a field's attributes; unnamed ones keep their values.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `ENTITY` | Entity type (required) |
| `NAME` | Field name (required) |
| `--set`, `-s` | Attribute as name=value; repeatable. (repeatable) |

### `metaseed spec delete-field`

Remove a field.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `ENTITY` | Entity type (required) |
| `NAME` | Field name (required) |

### `metaseed spec move-field`

Move a field one position up or down.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `ENTITY` | Entity type (required) |
| `NAME` | Field name (required) |
| `DIRECTION` | up or down (required) |

### `metaseed spec add-rule`

Add a validation rule.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `NAME` | Rule name (required) |
| `--set`, `-s` | Attribute as name=value; repeatable. (repeatable) |

### `metaseed spec update-rule`

Change a validation rule.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `NAME` | Rule name (required) |
| `--set`, `-s` | Attribute as name=value; repeatable. (repeatable) |

### `metaseed spec delete-rule`

Remove a validation rule.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `NAME` | Rule name (required) |

### `metaseed spec notes`

Read or set the draft's notes.

Notes live beside the draft in ``<draft>.notes``: they are the author's
working comments, not part of the profile the specification produces.

| Argument or option | Description |
|---|---|
| `DRAFT` | The draft YAML file (required) |
| `TEXT` | Note text; omit to read |

## `metaseed plugin`

Optional integration adapters.

### `metaseed plugin list`

Every adapter: what it does, whether it is installed, enabled, configured.

A plugin that could not be loaded is named with its reason, so an adapter
missing from the list is never mistaken for one that was not installed.

### `metaseed plugin enable`

Enable an adapter in this instance.

| Argument or option | Description |
|---|---|
| `KEY` | Adapter key (required) |

### `metaseed plugin disable`

Disable an adapter in this instance.

Its command group, pages, imports, exports and checks are no longer offered.

| Argument or option | Description |
|---|---|
| `KEY` | Adapter key (required) |

### `metaseed plugin config`

Show or change an adapter's settings.

A secret is never printed back; ``(set)`` says one is stored.

| Argument or option | Description |
|---|---|
| `KEY` | Adapter key (required) |
| `--set`, `-s` | Setting as name=value; repeatable (repeatable) |

### `metaseed plugin check`

Run an adapter's connection check against its stored settings.

| Argument or option | Description |
|---|---|
| `KEY` | Adapter key (required) |

## `metaseed dcat`

Catalogue records.

### `metaseed dcat show`

Print a dataset's catalogue card.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |
| `--format`, `-f` | jsonld, turtle, or fields (default `jsonld`) |

### `metaseed dcat set`

Set the catalogue fields a profile cannot derive from its entities.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |
| `--title` | dct:title of the dataset |
| `--description` | dct:description of the dataset |
| `--publisher` | dct:publisher: who makes the dataset available |
| `--license` | dct:license: the licence URI |
| `--landing-page` | dcat:landingPage: the web page about the dataset |
| `--keyword` | Repeatable (repeatable) |
| `--theme` | Repeatable (repeatable) |

## `metaseed seek`

FAIRDOM-SEEK.

### `metaseed seek check`

Say whether the stored URL and key reach a SEEK instance.

### `metaseed seek preview`

Show the SEEK model a profile would create, without touching an instance.

| Argument or option | Description |
|---|---|
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |

### `metaseed seek provision`

Create the Sample Types and controlled vocabularies a profile needs.

| Argument or option | Description |
|---|---|
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |
| `--project` | SEEK project id |

### `metaseed seek sync`

Push a dataset into SEEK as Investigations, Studies, Assays and Samples.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |
| `--project` | SEEK project id |

### `metaseed seek isa-rdf`

Write a dataset as FAIR Data Station ISA RDF.

| Argument or option | Description |
|---|---|
| `DATASET` | Dataset name (required) |
| `--output`, `-o` | File to write; standard output when omitted |

### `metaseed seek isa-templates`

Write a profile as SEEK ISA Template JSON, ready to populate an instance.

Refused, writing nothing, when the templates break a SEEK rule: SEEK would
reject them on upload with a message that names no field. Also refused when
two columns of one name list different terms, since SEEK would give both
the vocabulary titled like the column.

| Argument or option | Description |
|---|---|
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |
| `--output`, `-o` | File to write; standard output when omitted |

### `metaseed seek extended-metadata`

Write the profile's Extended Metadata Type files for the connected SEEK.

One file per type that is ready to upload, carrying the instance's ids for
its vocabularies and nested types; the others are listed as installed or
waiting. An administrator uploads the files under Server administration ->
Extended Metadata Types -> New, nested types first, then runs this again.

| Argument or option | Description |
|---|---|
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |
| `--output`, `-o` | Directory to write the type files into (default `.`) |

### `metaseed seek model-ttl`

Write a profile as the FAIR Data Station model, in Turtle.

| Argument or option | Description |
|---|---|
| `--profile`, `-p` | Profile name (`metaseed profiles` lists them); the default profile when omitted |
| `--version`, `-v` | Profile version; the latest when omitted |
| `--output`, `-o` | File to write; standard output when omitted |

### `metaseed seek import-templates`

Re-derive a profile's template-bound entities from SEEK template files.

Every entity whose ``seek.template`` names one of the templates gets that
template's attributes as its fields, column for column: attribute type,
required flag, title attribute, ISA tag and vocabulary. What only the
profile knows (an Input field's reference, ontology terms, identity
markers) is kept. The file is the source of truth SEEK's API does not
expose once a template is installed.

| Argument or option | Description |
|---|---|
| `PROFILE` | Profile YAML to update (required) |
| `TEMPLATES` | SEEK ISA Template JSON files (required) |
| `--write` | Rewrite the profile (default: report) |

## `metaseed hub`

Push to and pull from a metaseed-hub.

### `metaseed hub check`

Say which hub account and tenant the stored token acts in.

### `metaseed hub list`

List your datasets on the hub, and where a pull would land.

### `metaseed hub push-dataset`

Push a dataset to the hub.

Without ``--replace`` a hub dataset of the same name that differs is left
alone and the difference is printed.

| Argument or option | Description |
|---|---|
| `NAME` | Local dataset name (required) |
| `--replace` | Replace a differing hub dataset |
| `--plan` | Show what would happen, send nothing |

### `metaseed hub pull-dataset`

Pull one hub dataset.

A local dataset of the same name that differs is never overwritten: the
copy lands beside it as ``<name>-hub``.

| Argument or option | Description |
|---|---|
| `DATASET_ID` | Hub dataset id, from `hub list` (required) |

### `metaseed hub profiles`

List your local profiles and the hub's published ones.

### `metaseed hub push-profile`

Push one of your profiles to the hub, as a private draft unless --publish.

| Argument or option | Description |
|---|---|
| `NAME` | Profile name (required) |
| `VERSION` | Profile version (required) |
| `--publish` | Release it, rather than keeping your draft |
| `--to` | With --publish, the collaboration to release it to (a SRAM URN, or a name as `metaseed hub collaborations` lists it). Left out, it reaches every hub user. |

### `metaseed hub collaborations`

List the collaborations you may publish a profile to.

### `metaseed hub unpublish-profile`

Withdraw a profile you published back to a private draft.

| Argument or option | Description |
|---|---|
| `NAME` | Profile name (required) |
| `VERSION` | Profile version (required) |

### `metaseed hub delete-profile`

Delete your private draft of a profile on the hub.

| Argument or option | Description |
|---|---|
| `NAME` | Profile name (required) |
| `VERSION` | Profile version (required) |

### `metaseed hub pull-profile`

Fetch a published profile into your specs directory.

A local profile of that name and version is never replaced.

| Argument or option | Description |
|---|---|
| `NAME` | Profile name (required) |
| `VERSION` | Profile version (required) |
