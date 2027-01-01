# Public API Contract

This document defines metaseed's public surface — the symbols a consumer may
import and rely on — and the policy governing how that surface changes across
releases.

## What is public

The public API is exactly the set of names exported from the top-level
`metaseed` package (its `__all__`). Anything reachable only through a submodule,
and any name prefixed with an underscore, is an implementation detail and is
**not** covered by the guarantees below.

```python
import metaseed

print(metaseed.__all__)
```

### Stable surface

| Symbol | Kind | Contract |
|--------|------|----------|
| `MetaseedClient` | class | The primary boundary: create/edit/validate/serialize a dataset for one profile. |
| `ProfileFacade` | class | The interactive/notebook entry point, built on a `MetaseedClient` (`facade.client`), which holds the records. |
| `get_model` | function | Return the generated Pydantic model for an entity type. |
| `SpecLoader` | class | Load and cache profile specifications. |
| `validate` | function | Validate a dataset and return a `ValidationResult`. |
| `Entity`, `EntityNode`, `EntitySchema`, `FieldInfo` | classes | Immutable domain objects returned by the client. |
| `SkippedNode` | class | A payload node a permissive `MetaseedClient.load` dropped, passed to its `on_skip` callback. |
| `ValidationResult`, `ValidationIssue` | classes | Structured validation output. |
| `JsonStorage`, `YamlStorage` | classes | Default storage adapters. |
| `MetaseedError`, `EntityNotFoundError`, `EntityTypeNotFoundError`, `ProfileNotFoundError`, `ParentFieldError` | exceptions | The exception hierarchy; all library errors derive from `MetaseedError`. |
| `list_profiles` | function | Discover installed profile names. |
| `miappe`, `isa`, `darwin_core`, `dissco`, `ena`, `pride`, `metabolights`, `rembi`, `health_ri_core` | functions | Convenience constructors for a profile facade. The SEEK profile has none: `metaseed.seek` is the adapter that talks to a SEEK instance, so a facade named `seek` would shadow it. Use `ProfileFacade("seek")`. |
| `__version__` | attribute | The installed version string. |

Every symbol above resolves from the top-level package:

```python
from metaseed import (
    MetaseedClient,
    ProfileFacade,
    SpecLoader,
    get_model,
    validate,
    Entity,
    EntityNode,
    EntitySchema,
    FieldInfo,
    SkippedNode,
    ValidationResult,
    ValidationIssue,
    JsonStorage,
    YamlStorage,
    MetaseedError,
    EntityNotFoundError,
    EntityTypeNotFoundError,
    ProfileNotFoundError,
    ParentFieldError,
    list_profiles,
)
```

### The client contract

`MetaseedClient` MUST:

- return immutable domain objects (`Entity`, `EntityNode`, `FieldInfo`) rather
  than internal types, so callers cannot mutate engine state through a result;
- raise only exceptions derived from `MetaseedError` for its own error
  conditions; and
- report ordinary validation failures as a `ValidationResult`, not as an
  exception.

### Not public

- Any submodule path (`metaseed.facade.store`, `metaseed.repositories.memory`, …)
  that the [integration surface](#integration-surface) does not declare. These
  move and change without notice; import from the top-level package.
- Underscore-prefixed names and members.
- The adapter internals. The supported entry point for each adapter is its
  documented `import_accession` / export function under the corresponding extra,
  not the modules beneath it. The types a plugin declares itself with —
  `metaseed.adapters.Plugin`, `AdapterInfo`, `Action` and `ConfigField` — and
  the entry point group `metaseed.plugins` are public (see
  [Integration Adapters](../architecture/integration-adapters.md)).

## Integration surface

metaseed-hub and the plugin distributions need more than `metaseed.__all__`: the specification model, the loader, the term sources, the DCAT builders. The modules and names below are declared for them, in `metaseed.integration_surface.DECLARED`, and the change policy above applies to them as to `__all__`: a change goes into the changelog and a removal is deprecated first. Anything else beneath the top-level package stays an implementation detail.

| Module | Names |
|--------|-------|
| `metaseed.adapters` | `Action`, `Plugin` |
| `metaseed.agent.mcp.caller` | `current_request` |
| `metaseed.agent.mcp.server` | `SPEC_BUILDING_INSTRUCTIONS` |
| `metaseed.agent.mcp.spec_drafts` | `DraftEntry`, `SpecDraftStore` |
| `metaseed.agent.mcp.tools.spec_builder` | `register_spec_builder_tools` |
| `metaseed.api.client` | `MetaseedClient` |
| `metaseed.availability` | `service_did_not_answer` |
| `metaseed.cli.plugin_host` | `ExitCode`, `ProfileOption`, `VersionOption`, `echo_error`, `echo_success`, `emit`, `load_profile_spec`, `open_dataset` |
| `metaseed.connection` | `PROBE_TIMEOUT`, `ConnectionCheck` |
| `metaseed.dcat` | `DcatAgent`, `DcatCatalog`, `DcatCatalogPage`, `DcatContactPoint`, `DcatDataset`, `PublicationContext`, `build_published_dataset`, `spdx_license_uri` |
| `metaseed.dcat.export` | `build_card` |
| `metaseed.dcat.publication` | `origin_url` |
| `metaseed.dcat.resolver` | `build_dcat_dataset_from_entities` |
| `metaseed.dcat.serialize` | `to_jsonld`, `to_turtle` |
| `metaseed.facade` | `ProfileFacade` |
| `metaseed.facade.profiles` | `make_package_callable` |
| `metaseed.forms` | `cell_value`, `form_value` |
| `metaseed.http_retry` | `request_json`, `request_text` |
| `metaseed.isatab` | `file_type_of_column`, `read_data_files`, `read_metabolites`, `read_rows`, `read_samples`, `read_table`, `to_isatab`, `write_table` |
| `metaseed.logging` | `OneLineFormatter` |
| `metaseed.mapping` | `clean`, `clean_all` |
| `metaseed.profiles` | `ProfileFactory` |
| `metaseed.provenance` | `EBI_TERMS_OF_USE`, `INSDC_POLICY`, `creators_from`, `imported_now`, `normalize_license` |
| `metaseed.repositories` | `AsyncDatasetRepository` |
| `metaseed.seek` | `build_provisioning_plan`, `client_from_settings`, `execute_provisioning_plan`, `provision_profile`, `sync_dataset_to_seek`, `target_project_id` |
| `metaseed.seek.provision` | `resolve_cv_ids` |
| `metaseed.seek.templates` | `installed_templates`, `to_isa_template_json` |
| `metaseed.services` | `get_ontology_service` |
| `metaseed.services.ontology` | `OntologyServiceError` |
| `metaseed.services.term_check` | `SourceCapabilities`, `TermSource`, `TermSourceUnavailableError`, `check_entity_terms`, `ontology_of` |
| `metaseed.services.terms` | `get_term_source` |
| `metaseed.session.state` | `AppState`, `TreeNode` |
| `metaseed.session.spec_builder` | `SpecBuilderState` |
| `metaseed.settings` | `Settings` |
| `metaseed.specs` | `compare_specs`, `content_hash`, `declared_bump`, `required_bump`, `short_hash` |
| `metaseed.specs.builder` | `CONSTRAINT_NAMES`, `FIELD_MARKER_NAMES`, `RULE_ATTRIBUTE_NAMES`, `SpecBuilder`, `normalize_markers`, `validate_constraint_names`, `validate_marker_values` |
| `metaseed.specs.field_form` | `FieldForm` |
| `metaseed.specs.documentation` | `DOCUMENTATION_FORMATS`, `documentation_file` |
| `metaseed.specs.heading_note` | `heading_note` |
| `metaseed.specs.linkml` | `profile_from_document`, `schema_id`, `to_linkml_yaml` |
| `metaseed.specs.loader` | `SpecLoadError`, `SpecLoader` |
| `metaseed.specs.merge` | `DiffVisualizer`, `SpecComparator`, `comparison_report` |
| `metaseed.specs.ordering` | `child_entity_types` |
| `metaseed.specs.naming` | `validate_entity_name`, `validate_field_name` |
| `metaseed.specs.persistence` | `list_available_templates` |
| `metaseed.specs.schema` | `ISA_TAGS`, `SEEK_ROLES`, `Constraints`, `EntityDefSpec`, `FieldSpec`, `FieldType`, `ProfileSpec`, `SeekEntityConfig`, `ValidationRuleSpec`, `applies_to_entity`, `identifying_field` |
| `metaseed.specs.spec_yaml` | `load_spec_yaml` |
| `metaseed.specs.taxon` | `export_values`, `is_taxon_field`, `taxon_number`, `taxon_term` |
| `metaseed.specs.versioning` | `HASH_ALGORITHM`, `PROFILE_VERSION_PATTERN`, `SHORT_HASH_DIGITS`, `bump_satisfies`, `check_profile_version`, `other_spelling`, `parse_profile_version`, `version_sort_key` |
| `metaseed.ui_assets` | `STATIC_DIR`, `TEMPLATES_DIR`, `stamp_stylesheet`, `stylesheet_text` |
| `metaseed.validators.base` | `Kind`, `ValidationError` |
| `metaseed.validators.cv` | `validate_cv_terms` |
| `metaseed.validators.term_finding` | `term_finding` |
| `metaseed.web.downloads` | `attachment_headers` |
| `metaseed.web.spec_editor` | `DraftStore`, `create_spec_editor_router`, `editor_url`, `page_context` |
| `metaseed.web.standards` | `standard_choices` |
| `metaseed.web.tables` | `build_inline_tables`, `field_notes`, `inline_table`, `parent_reference_values`, `stored_rows`, `table_columns`, `table_rows`, `values_table` |
| `metaseed.wording` | `count_of` |
| `metaseed.workbook.export` | `build_workbook_from_client`, `workbook_bytes` |
| `metaseed.workbook.reader` | `workbook_to_payload` |

`metaseed.agent.mcp.caller.current_request` and `metaseed.agent.mcp.server.SPEC_BUILDING_INSTRUCTIONS` are declared for a host that builds its own MCP server, as metaseed-hub does: the request of the tool call being served, and the instructions for authoring a specification. `metaseed.agent.mcp.tools.spec_builder.register_spec_builder_tools(mcp, open_store, *, local_files=False)` registers the Spec Builder tools on such a server, and `metaseed.agent.mcp.spec_drafts.SpecDraftStore` is the port through which the host keeps the drafts they edit; `DraftEntry` is what its `drafts()` lists ([ADR 011](../architecture/decisions/011-spec-tools-on-a-host-store.md)). metaseed-hub registers them with a store on its draft table (hub #423).

`metaseed.validators.term_finding.term_finding` is the one rule from a term verdict (`check_entity_terms`) to a finding: an error for a value that is not a term it may be, a finding of kind `Kind.NOT_CHECKED` when no source could say, nothing for a valid term. It is declared for a host that checks a record's terms itself, as metaseed-hub's form validation does, so the host reports what metaseed's validators report (hub #393).

`metaseed.web.spec_editor` is the Spec Builder editor as a reusable element: `create_spec_editor_router(templates, store, *, prefix)` returns the editing routes, `editor_url(request, prefix)` is the address its templates post to, `page_context(request, prefix, state, *, static_url)` is the context the host's page renders the editor's frame with (`spec_builder/frame.html`, [ADR 012](../architecture/decisions/012-the-editor-page-frame-is-metaseed-s.md)), and `DraftStore` is the port through which the host supplies the draft a request edits and stores each edit ([ADR 010](../architecture/decisions/010-reusable-web-elements.md)). `metaseed.specs.field_form.FieldForm` maps the field editor's form to `FieldSpec` attributes. metaseed-hub mounts the editor with a store on its draft table (hub #395).

`metaseed.web.standards.standard_choices()` lists the installed standards a new dataset can be started from, each with its versions newest first, `latest_version` and `example_versions`; a host draws each standard's versions with the template macro `version_choices` (`components/version_choices.html`), as metaseed's and the hub's New Dataset do ([Choosing a standard](../architecture/ui-helpers.md#choosing-a-standard)).

`metaseed.web.tables` builds the context of a record's inline tables, the tables under **Related Entities** ([ADR 013](../architecture/decisions/013-inline-tables-take-their-rows-from-the-host.md)). The host passes the rows: `build_inline_tables(client, entity_type, rows_by_field)` builds one table per field it names, and `inline_table` and `values_table` build one. `table_columns` is a table's column metadata, `table_rows` and `stored_rows` make rows from records or from a record's stored children, `parent_reference_values` gives a new row the values of its columns naming the parent, and `field_notes` the note each field's label and heading show. metaseed's editor passes the rows in its session; metaseed-hub passes stored children (hub #397).

A host that implements a declared port builds what the port's methods return, so every metaseed type a declared `Protocol` returns is declared with it: `SpecBuilderState` for `DraftStore.open`, `SourceCapabilities` for `TermSource.capabilities`. `tests/test_integration_surface.py` fails on a port that returns an undeclared type.

`metaseed.ui_assets.STATIC_DIR` and `TEMPLATES_DIR` are the directories of the templates and static files packaged with the web interface, the ones it mounts itself, for a host that serves metaseed's pages and scripts beside its own. The module is in the core: it imports neither a web framework nor `metaseed.ui`, so reading the paths does not load the web interface (#849). `stylesheet_text()` is the stylesheet's rules as a browser applies them, its parts joined in import order, for a host whose own stylesheet overrides metaseed's rules and is tested against them. Both it and `stamp_stylesheet()`, which writes each part's content hash into its import, take the entry stylesheet as an argument, so a host that splits its own stylesheet the same way uses them on it ([the stylesheet](../architecture/ui-helpers.md#the-stylesheet)).

`metaseed.session.state.AppState` and `TreeNode` are the editing session a host renders from: its public fields (`profile`, `version`, `client`, `dataset_name`, the form-editing state) are declared with the class ([ADR 009](../architecture/decisions/009-the-editing-session-is-a-core-layer.md)); underscore fields such as the tree cache are not. `client` is the `MetaseedClient` holding the open dataset's records, and a `TreeNode` carries a record's stored values as `data`, a read-only mapping ([ADR 008](../architecture/decisions/008-engine-behind-the-client.md)).

An import that exists without being meant to stay is listed in `metaseed.integration_surface.PENDING` with the issue that removes the need. A consumer's new need is never added there; it asks for the name to be declared. The one entry that may be added is a declared name metaseed moves while the hub's `main` still imports it from the old module: the name resolves there until the hub follows, and the entry goes when the regenerated contract no longer shows the import. It is empty: the last entry, `validate_entity_name` and `validate_field_name` on `metaseed.specs.builder` after they moved to `metaseed.specs.naming`, ended when the hub mounted metaseed's editor (hub #395).

| Module | Names | Why it is imported, and the issue that ends it |
|--------|-------|------------------------------------------------|

`tests/test_integration_surface.py` fails when a plugin under `packages/`, or the hub as recorded in `tests/hub_contract.py`, imports a metaseed module or name that is neither in `__all__` nor in one of these two lists, when a listed name does not resolve, when a pending import is no longer made (its re-export then goes), and when these tables differ from the lists. Both apply `metaseed.integration_surface.allows(module, name)`, so metaseed's gate and metaseed-hub's coupling gate, which asks it from the installed package, hold one rule: a name in `__all__`, a declared module or name, or a pending name, also in a module that holds declared names.

## Extras

The core installs with no web or network dependencies. Adapters are optional
extras and MUST import without pulling in the web framework:

| Extra | Adds |
|-------|------|
| `metaseed[profiles]` | The `metaseed-profiles` distribution: MIAPPE, ISA, Darwin Core, DiSSCo, REMBI and Health-RI core, with their examples |
| `metaseed[ena]` | The `metaseed-ena` distribution: ENA import/export and the `ena` profile |
| `metaseed[brapi]` | The `metaseed-brapi` distribution: BrAPI v2 import/export into MIAPPE; installs `metaseed-profiles` |
| `metaseed[pride]` | The `metaseed-pride` distribution: PRIDE / ProteomeXchange import/export and the `pride` profiles |
| `metaseed[metabolights]` | The `metaseed-metabolights` distribution: MetaboLights import/export and the `metabolights` profile |
| `metaseed[seek]` | The `metaseed-seek` distribution: FAIRDOM-SEEK provisioning, sync and export, its CLI commands and web pages, and the `seek` and `seek-ready-template` profiles |
| `metaseed[dcat]` | DCAT catalog export |
| `metaseed[hub]` | metaseed-hub push/pull client |
| `metaseed[all]` | Every extra above; excludes `docs` and `dev` |
| `metaseed[docs]`, `metaseed[dev]` | Documentation and development tooling |

Importing an adapter without its extra MUST fail with a clear message naming the
extra to install, not an opaque `ModuleNotFoundError`. Asking for a profile that
a distribution publishes but is not installed (for example `miappe()` without
`metaseed[profiles]`) MUST raise `ProfileNotFoundError` naming that extra.

A plugin distribution published from this repository requires `metaseed` from
its own version up to the next major, `metaseed>=0.92.0,<1` for 0.92.0
([ADR 007](../architecture/decisions/007-profiles-and-adapters-are-plugins.md),
amended for #888); until 0.91.2 it required exactly its own version.

## Versioning and compatibility

metaseed follows Semantic Versioning. The version is derived from the Git tag at
build time (`hatch-vcs`); a `v*` tag is the single source of release truth and
publishes the release to PyPI.

**Pre-1.0 status.** While the version is `0.y.z`, the public surface is still
settling: a minor bump (`0.y`) MAY include a breaking change to the public API.
Such changes MUST be recorded in the [changelog](https://github.com/sorenwacker/metaseed/blob/main/CHANGELOG.md).
Patch bumps (`0.y.z`) MUST NOT break the public API.

After 1.0, breaking changes to the public API will be confined to major bumps.

Requires Python 3.11 or newer.

## Deprecation policy

When a public symbol is to be removed, it SHOULD first be marked deprecated in a
release — kept working, documented as deprecated in the changelog — before removal
in a later release. Because the project is pre-1.0, a deprecation-then-removal
cycle MAY span minor versions rather than requiring a major bump.

### How to deprecate

A deprecation MUST be machine-visible, not only prose: mark the callable with `@deprecated` so consumers see it at runtime rather than at removal.

```python
from metaseed.deprecation import deprecated


@deprecated(since="0.23", removed_in="1.0", use_instead="MetaseedClient.load")
def load_dataset(path: str) -> None:
    """Load a dataset from a file."""
```

Calling it emits a `DeprecationWarning` naming the callable, the version that deprecated it, the replacement, and the version scheduled for removal, reported against the caller's line. The decorator also appends the same note to the docstring, so `help()` and the rendered API docs carry it.

`deprecated` is a maintenance tool, not consumer surface: it is imported from `metaseed.deprecation` and is deliberately absent from the top-level `__all__`, so decorating a symbol never enlarges the public API it governs.

`since` and `removed_in` are both required. `removed_in` gives the consumer a deadline instead of an open-ended warning, and it is what makes the policy enforceable — the removal release is decided when the deprecation ships, not when someone remembers. `use_instead` is optional, for a symbol that goes away with no replacement.

Deprecating a symbol is a change to the public surface and MUST be recorded in the changelog for the release that introduces the warning, and again for the release that removes the symbol.

## Consumer contract

metaseed-hub is a first-class downstream consumer. Changes that remove or rename
a public or declared symbol MUST be checked against metaseed-hub before release.

The table above is the snapshot: `tests/test_public_api.py` compares it against
`metaseed.__all__` and fails when they disagree in either direction, so a symbol
cannot become public without the promise being written down, and a documented
symbol cannot quietly stop being exported. It also checks that every promised
name resolves and that the import example above still runs.

metaseed-hub imports from the top-level package and from the [integration surface](#integration-surface); what it imports beyond the declared names is listed there as pending, each with the issue that ends it. `tests/hub_contract.py` records every name the hub imports on its `main` branch, and `tests/test_hub_contract.py` resolves each one, so renaming one fails metaseed's CI before the hub's next upgrade. `scripts/regenerate_hub_contract.py` reads the hub's `origin/main` from git, not the files checked out, and writes the commit it read into `HUB_COMMIT`: a hub branch that is not merged would otherwise drop names the deployed hub still imports. `tests/test_hub_contract.py` fails on a contract that names no hub commit.

A name that resolves can still be called the wrong way: when `check_entity_terms` made its `source` argument required, the contract passed and the hub's entity form failed with a `TypeError` (#699). The list also fell more than 30 names behind, because nothing regenerated it. Both are therefore checked when metaseed is released. The `hub-suite` job of `.github/workflows/release.yml` checks out metaseed-hub's `main`, or, when the hub has a branch named after the release's tag (`metaseed-v0.91.1` for `v0.91.1`), that branch, installs the hub's locked dependencies with the wheels this release built in place of the published metaseed, and runs the hub's test suite (without its browser tests) against a Postgres service. It then runs `scripts/regenerate_hub_contract.py --check` on that checkout, which reads the names the hub imports and fails, listing them, when they differ from those in the committed `tests/hub_contract.py`; the hub commit the file names may be older, since a hub commit that changes no import does not make the contract stale. `publish` and `publish-adapter` wait for it, so a release that breaks the hub, or whose contract is out of date, is not published; regenerate the contract after the hub merges a change that adopts new metaseed surface. A release that removes a name hub `main` uses cannot pass against `main`, and the hub cannot adopt the replacement before it is published: the hub's change goes on the branch named after the tag, with its pull request open, the release's job tests that branch, the contract check reads the commit checked out, and once the release is published the hub locks the branch to it and merges. The job falls back to `main` when no such branch exists. `tests/test_repo/test_the_release_runs_the_hub_suite.py` fails when the job, its two checks, or the wait is removed.
