# CLI Reference

Metaseed provides a command-line interface built with [Typer](https://typer.tiangolo.com/).

## Installation

The CLI is available after installing the package:

```bash
uv sync
uv run metaseed --help
```

## Command groups

Everything the MCP server and the web interface can do is reachable here too;
[Capability parity](../specification/capability-parity.md) records which command
serves which capability, and a test fails when the three surfaces drift apart.

The groups are `dataset`, `entity`, `profile`, `ontology`, `extract`, `spec`, `plugin`, and the plugins' `seek`, `hub` and `dcat`. [Command reference](cli-reference.md) lists every command with its arguments and options; it is generated from the commands, so it is the same text `--help` prints.

Each group prints its own help: `metaseed dataset --help`.

Exit codes are shared by every command: `1` the data failed validation, `2` the input was unusable (a missing or unreadable file, a malformed argument), `3` the configuration was (an unknown profile, a profile that fails to load, missing adapter settings), `4` an outside service could not be reached, which says nothing about the input.

A command checks its profile, version and entity type before it reads any data, in one place for every command: an unknown profile or version, named or left to the default, is `3`; an entity type the profile does not have is `2`, and the message lists the types it has. Entity types are matched as the profile matches them, so `investigation` names `Investigation`. A file that is read but holds the wrong shape (a records file that is not a list of records, a metadata file whose top level is not a mapping of field names) is `2` for a command reading one file; `check` on a directory reports such a file as an error of that file and checks the rest.

`seek`, `hub` and `dcat` are contributed by plugins, not by the core command line. A plugin's adapter names its command group (`AdapterInfo.commands_ref`, a lazy `"module:attribute"` reference to a Typer app), and the core registers every group the installed plugins declare under the adapter's key; it names no plugin itself. `metaseed --help` lists a group only while its plugin is installed and enabled, as the web interface's Plugins page shows it. A disabled adapter's formats are also gone from `dataset export --format`, its importer from `dataset import-record`, and its checks from `validate`, as they are from the web interface and the MCP server. Run without its plugin, a group names what is missing instead of running: the install command for the plugin's extra (`uv tool install 'metaseed[dcat]'`, or `pip install 'metaseed[dcat]'` in a virtual environment) when it is not installed, and `metaseed plugin enable <name>` when it is disabled.

### How a dataset command works

The web interface and the MCP server act on one editing session; the command
line has none, so every command names the dataset it acts on, loads it, changes
it and writes it back:

```bash
metaseed dataset create test-drought --profile isa --version 1.0
metaseed entity create test-drought Investigation --set identifier=I1 --set title="Drought trial"
metaseed entity list test-drought
metaseed dataset validate test-drought
```

`--set name=value` is repeatable, and a value that parses as JSON is kept as
JSON, so `--set comments='[{"name":"a","value":"b"}]'` sets a list.

A profile a command cannot load ends it with exit code 3 and a message saying which of three cases it is: the profile is not installed (with the extra that installs it, such as `Install metaseed[pride] to use it.`, when a plugin provides it), the version is not one it has (naming those it has), or the profile is there and fails the current rules (naming the problem, not "not found"). The hint comes from the same function the library's `ProfileNotFoundError` uses (#664).

Output is JSON, so a script reads what a person reads:

```bash
metaseed dataset list | jq '.[].name'
```

`entity show` prints a stored value under a field the profile does not define under `undeclared`, apart from `data`; `entity remove-undeclared <dataset> <entity id> <field>` removes one ([Fields the profile does not define](client.md#fields-the-profile-does-not-define)).

### Authoring a specification

A draft is a file rather than a session:

```bash
metaseed spec create draft.yaml --name my-profile --version 1.0
metaseed spec add-entity draft.yaml Study
metaseed spec add-field draft.yaml Study identifier --type string --set required=true --set is_identifier=true
metaseed spec set-root draft.yaml Study
metaseed spec validate draft.yaml
metaseed spec save draft.yaml
```

### Pushing to a hub

```bash
metaseed plugin config hub --set url=https://hub.example.org --set token=...
metaseed hub check
metaseed hub push-dataset test-drought --plan   # what would happen
metaseed hub push-dataset test-drought          # do it
metaseed hub list
```

`plugin config --set name=value` stores the value exactly as typed: every adapter setting is a string, so a password such as `12.50` or `true` is not read as a number or a boolean first (#833). A secret is shown only as `(set)`.

A hub dataset of the same name that differs is not replaced unless `--replace`
is given, and a pulled dataset never overwrites a differing local one.

## Commands

Every command's arguments and options are in the [Command reference](cli-reference.md). This section adds examples and behaviour the help text does not cover.

### version

Show the package version:

```bash
metaseed version
```

### entities

List available MIAPPE entities for a version:

```bash
metaseed entities --version 1.1
```

### validate

Validate a metadata file:

```bash
metaseed validate <file> --entity investigation --version 1.1
```

When the profile's adapter registers `validate` actions, they run after the
entity validation, here as in `metaseed dataset validate`, the web interface's **Validate** and MCP `validate_dataset`; a plugin disabled with `metaseed plugin disable` runs none: `--profile pride` also applies the ProteomeXchange
submission rules (mandatory MTD fields, RAW/RESULT/SEARCH file mapping) and
resolves CV terms; `--profile metabolights` resolves its CV terms. Their
findings count toward the exit code like any other validation error, except a
CV term the ontology service could not be asked about: it is listed under "Not
checked" and does not fail the command.

The file holds one entity as a mapping of field names. A file that is not valid YAML, is not a mapping, or names an entity type the profile does not define exits with code 2 (input error).

### template

Generate an empty template for an entity:

```bash
metaseed template investigation --output my_investigation.yaml --format yaml
```

Options:

| Option | Description |
|--------|-------------|
| `--output`, `-o` | Output file path (prints to stdout if not specified) |
| `--format`, `-f` | Output format: `yaml` (default) or `json` |
| `--profile`, `-p` | Profile name (default: the configured profile) |
| `--version`, `-v` | Profile version (default: the profile's latest) |

The template holds every field of the entity. A required field carries a placeholder valid for its type: `<field_name>` for text, `0`, `0.0`, `false`, `2024-01-01`, `2024-01-01T00:00:00`, `https://example.com`, `[]`; a required nested entity and every optional field are `null`. The MCP tool `get_entity_template` returns the same template, and `get_example_dataset` fills its required fields with the same placeholders (`metaseed.specs.templates`).

### convert

Convert between YAML and JSON formats:

```bash
metaseed convert input.yaml output.json --entity investigation
```

The format is determined by file extension (`.yaml`, `.yml`, or `.json`).

### ui

Launch the web interface:

```bash
metaseed ui --host 127.0.0.1 --port 8080
```

The web interface is the `ui` extra. Without it, the command exits with code 3 and prints the install command: `uv tool install 'metaseed[ui]'`, or `pip install 'metaseed[ui]'` in a virtual environment.

Options:

| Option | Description |
|--------|-------------|
| `--host`, `-h` | Host to bind to (default: 127.0.0.1) |
| `--port`, `-p` | Port to bind to (default: 8080) |

The web interface has no sign-in: it acts as whoever can send it a request, with the hub token and SEEK key stored in your settings. Two checks keep that to you. A request must name the interface itself as its host: `localhost`, `127.0.0.1` or `[::1]`, the `--host` address, or a name listed, comma-separated, in `METASEED_UI_ALLOWED_HOSTS`. Any other host is refused with 400, which stops a web page that has made its own name resolve to your machine (DNS rebinding). A request that changes something (`POST`, `PUT`, `PATCH`, `DELETE`) or opens the live-update connection, and names a web page as its origin, is refused with 403 unless that page is the interface's own, so a site open in another tab cannot submit forms to it. A browser also sends a `GET` from any page without asking (an image tag is enough), and a `GET` is not always free of effects: opening a form or a nested table moves the session's editing position, and opening a dataset replaces the one that is open. So every request a browser marks, in its `Sec-Fetch-Site` header, as coming from another site (`cross-site` or `same-site`, which includes another port on `localhost`) is refused with 403, whatever its method. The one exception is following a link to the interface's start page (`/`), which only reads, so a link elsewhere still opens it. A request without that header (`curl`, a script) or from the interface itself (`same-origin`, or `none` for a typed address or a bookmark) is not affected. Browsers have sent the header since 2023 (Safari 16.4); an older browser gets only the `Origin` check (#706). Creating a dataset (the only way to choose another profile), *Load Example*, and starting, cloning or resetting a Spec Builder draft are posted as well; `tests/test_ui/test_a_get_changes_nothing.py` fails on a `GET` route that resets the session or saves a dataset (#656). Binding `--host` to an address other machines can reach lets them in, with your stored credentials; with `0.0.0.0` they also need the machine's name or address in `METASEED_UI_ALLOWED_HOSTS`.

The web interface provides:

- Visual entity browser organized by hierarchy
- Dynamic forms generated from YAML specifications
- Nested entity creation (e.g., add Studies to an Investigation)
- Validation feedback
- Support for both MIAPPE and ISA profiles

### profiles

List available profiles and their versions:

```bash
metaseed profiles
```

Output shows all installed profiles (miappe, isa, seek, darwin-core, dissco, ena, etc.) with their available versions.

### compare

Compare multiple profile specifications to see differences in entities, fields, and constraints:

```bash
# Compare two profiles (outputs markdown to stdout)
metaseed compare miappe/1.1 isa/1.0

# Compare with output file
metaseed compare miappe/1.1 isa/1.0 -o comparison.md

# Different output formats
metaseed compare miappe/1.1 isa/1.0 -f csv -o comparison.csv
metaseed compare miappe/1.1 isa/1.0 -f html -o comparison.html

# Compare multiple profiles
metaseed compare miappe/1.1 isa/1.0 seek/1.0
```

Options:

| Option | Description |
|--------|-------------|
| `--output`, `-o` | Output file path (prints to stdout if not specified) |
| `--format`, `-f` | Output format: `markdown` (default), `csv`, or `html` |

With two profiles the report gives the required version bump, the breaking changes, the compatible changes by entity, and documentation changes as counts; with three or more, a matrix of entities and fields with a status legend. Both are described in [Profile Comparison](../guides/spec-merge.md#the-report-for-two-profiles). Only the report goes to standard output.

### merge

Merge multiple profile specifications into a single combined profile:

```bash
# Basic merge (uses first_wins strategy)
metaseed merge miappe/1.1 isa/1.0 -o combined.yaml

# Merge with specific strategy
metaseed merge miappe/1.1 seek/1.0 -s most_restrictive -o strict.yaml

# Custom name and version
metaseed merge miappe/1.1 isa/1.0 -n my-profile -v 2.0 -o my-profile.yaml
```

Options:

| Option | Description |
|--------|-------------|
| `--output`, `-o` | Output YAML file path (default: merged.yaml) |
| `--strategy`, `-s` | Merge strategy (default: first_wins) |
| `--name`, `-n` | Name for the merged profile |
| `--version`, `-v` | Version for the merged profile (default: 1.0) |

Available merge strategies:

| Strategy | Behavior |
|----------|----------|
| `first_wins` | Use the first profile's value for conflicts |
| `last_wins` | Use the last profile's value for conflicts |
| `most_restrictive` | required=True wins, tighter constraints |
| `least_restrictive` | required=False wins, looser constraints |
| `prefer_<profile>` | Always prefer a specific profile (e.g., `prefer_miappe/1.1`). It must name one of the merged profiles as `name/version`; `prefer_miappe` or a misspelled profile exits with code 2 and lists them, where it once merged as `first_wins` and reported success (#779). |

### check

Validate a dataset with cross-entity reference-integrity checking (stricter than
`validate`, which checks a single entity).

```bash
metaseed check dataset.json
```

A dataset file the web interface, the MCP server or `metaseed hub pull-dataset` saved (one that records `profile`, `version` and `entities`) is checked against the profile version it records, unless `--profile` or `--version` is given, and each issue names the entity it belongs to; the result is the one the web interface's Validate gives for the same dataset (#548). An entity the profile cannot place (no `_type`, a type the profile does not define, values its model cannot be built from) is an error of the file, named with its reason, so a file is never reported valid on the entities that loaded alone (#513). A profile that cannot be loaded (one `--profile` names, or a plugin's profile the file records that is not installed) is reported by name with exit code 3, as when any other command opens a saved dataset; it ended in a traceback (#835). Any other file is read as one record of the root entity of `--profile` (the default profile when omitted). A directory is checked as one dataset: every YAML or JSON file in it, references resolved across files. Either way the profile's plugin checks (such as PRIDE's submission rules) run on the records read, through the same function `MetaseedClient.validate()` runs them with, and a disabled plugin's checks do not run; before, they ran only on a saved dataset file, so the same records passed `metaseed check` as a document and failed it as a saved dataset (#830).

### example

Export the example dataset bundled with a profile. Every published profile version has one, under `examples/<profile>/<version>/` in the distribution that publishes the profile, and the command lists the examples of every installed one; the same file is behind the UI's Load Example control (both find and read it through `metaseed.examples`), and `tests/test_examples.py` fails when a profile version ships without one.

```bash
metaseed example miappe
metaseed example ena -o ena-example.xlsx
```

Without `-o` the example is printed as YAML; `-o` with `.yaml` or `.json` writes it in that format, and with `.xlsx` writes it as the workbook the web interface's **Export Excel** writes, for every profile, which **Import** reads back ([Editing a Dataset in Excel](../guides/excel.md)).

### mcp

Start the MCP (Model Context Protocol) server, exposing metaseed's tools to an
MCP client.

```bash
metaseed mcp
```

### migrate

Migrate stored datasets to use `unique_id` for entity references.

```bash
metaseed migrate
```

### migrate-specs

Repair profile specs whose `version` is not `MAJOR.MINOR` or `MAJOR.MINOR.PATCH`. Since 0.22 a `version` that does not match the format is rejected on load (see [Profile Versioning](schema-specs.md#profile-versioning)), so a spec written by an earlier release is listed but cannot be loaded. This command finds those files and rewrites the offending value.

```bash
# Report what would change; writes nothing (default)
metaseed migrate-specs

# Write the changes
metaseed migrate-specs --apply
```

Both the built-in specs directory and the user specs directory (`~/.local/share/metaseed/specs/`) are scanned.

#### Normalization rules

The rules combine: in `v1.2.3.4-rc1` the `v` is stripped, the `-rc1` suffix dropped and the fourth component truncated, giving `1.2.3` (LOSSY).

| Stored `version` | Rule | Result |
|------------------|------|--------|
| `'1.2'`, `'1.2.3'` | already `MAJOR.MINOR` or `MAJOR.MINOR.PATCH` | unchanged, not reported as a change |
| `v1.2` | a leading `v` is not part of the version | `'1.2'` |
| `1` | a single integer names a MAJOR only; MINOR is `0` | `'1.0'` |
| `1.2-dev-a1b2c3`, `1.2-rc1`, `1.2+build.5` | a pre-release or build suffix is not a profile version component | `'1.2'` |
| `1.2.3.4` | only three components exist; the rest is discarded | `'1.2.3'`, reported **LOSSY** |
| `1.0` unquoted | YAML reads it as a number, and `version` is a string | `'1.0'` |
| `draft`, `latest`, `` (empty) | no leading integer, so no version is derivable | unchanged, reported **NEEDS MANUAL FIX** |

The value is always written quoted, which is also what `SpecBuilder.to_yaml()` produces. That is what the unquoted-number row is about: `version: 1` is an integer to YAML and `version: 1.0` a float, and a `version` that is not a string fails to load for that reason alone, digits notwithstanding.

`1.2.3.4 -> 1.2.3` is flagged LOSSY because the fourth component is discarded: two files that differed only there normalize to the same version, and nothing records which was which. A value with no leading integer is never guessed — the file is left alone and the report names it, its path, and the rule it failed.

#### What is written

Only the `version:` value is rewritten. The rest of the file — key order, comments, quoting, blank lines — is left byte-for-byte as it was, so a hand-maintained spec survives the migration unchanged apart from that one value.

A spec's version is also its directory name (`specs/<name>/<version>/profile.yaml`), and `metaseed profiles` and the loader address a spec by that directory name. When the directory name is the same non-conforming string as the file's `version`, it is renamed alongside the value, so the repaired spec is addressable by the version it declares. When the directory name and the declared version already disagree, the directory is left alone and the report notes the mismatch; renaming it would change the version users address the spec by.

A saved dataset records the profile version it was created against, and that reference is not rewritten here. After a rename, edit the `version` field of any dataset naming the old string — the report says so whenever it renames anything.

#### Collisions

A rename is refused, not resolved, when it would put two specs at the same `<name>/<version>` path: two directories normalizing to the same target (`cinema/1.2-rc1` and `cinema/1.2-dev-a1b2c3` both become `cinema/1.2`), or a target directory that already exists. Both files are reported as **COLLISION** with the target path and are left untouched, including their `version:` value — a partial repair would leave two specs claiming one identity, which is the state a published profile identity must not silently reach. Resolve it by choosing distinct versions by hand and re-running.

A repair that leaves two specs *declaring* the same name and version without sharing a path — repairing `cinema/0.9` to declare `1.2` while `cinema/1.2` exists — is carried out but noted in the report. Nothing is overwritten and both stay addressable by their own directory, and [two specs may legitimately declare one version and differ in content](schema-specs.md#content-hash); `content_hash` is what distinguishes them. The note is there so the duplication is not something you discover later.

#### Report and exit code

One entry per non-conforming spec — its path, the old version, either the new version or the reason no repair was made, and any directory rename — then a summary counting the non-conforming specs, those repaired (`WOULD REPAIR` in a dry run), and those lossy, colliding or needing a manual fix. Conforming specs are not listed. Each entry is labelled:

| Label | Meaning |
|-------|---------|
| `[WOULD REPAIR]` / `[REPAIRED]` | the version was normalized; the two words distinguish a dry run from a write |
| `[LOSSY]` | added to a repair that discarded a component beyond PATCH |
| `[NEEDS MANUAL FIX]` | no version derivable, or the value is not on a top-level `version:` line and so cannot be replaced without reformatting; file untouched |
| `[COLLISION]` | repair refused to avoid two specs at one name+version |
| `[ERROR]` | the file could not be read, parsed, or written |

| Situation | `--apply` exit code |
|-----------|--------------------|
| Nothing to do, or every non-conforming spec repaired | 0 |
| Specs reported NEEDS MANUAL FIX or LOSSY | 0 — findings, not failures |
| A repair was attempted and did not complete: a refused collision, or a filesystem error | 1 |

A dry run always exits 0; it reports, it does not judge.

## Configuration

The CLI reads configuration from:

1. Command-line arguments
2. Environment variables (prefixed with `METASEED_`)
3. Configuration file (`metaseed.yaml` in current directory)
