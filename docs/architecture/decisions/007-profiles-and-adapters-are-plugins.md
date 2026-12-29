# ADR 007: Shipped Profiles and Archive Adapters Are Plugin Packages

**Date:** 261201
**Status:** Accepted (261201), amended 261201 (adapter declarations stay in the core); steps 1 and 2 implemented (released in 0.78.0), step 3 designed 261210 (below), step 4 open; amended 261229 (#888): a plugin requires `metaseed` by a range, no longer at exactly its own version
**Context:** Issue #482

## Decision

`pip install metaseed` installs the core and nothing domain-specific: no profiles, no examples, no archive adapters. Profiles and adapters are separate distributions that register through the existing entry point group `metaseed.plugins` (see [Integration Adapters](../integration-adapters.md)), exactly as a third-party plugin does. Each is installed by an extra of the same name.

| Distribution | Contains | Extra |
|---|---|---|
| `metaseed` | Engine (spec loader, model factory, validators, term sources), `MetaseedClient`, CLI, MCP server, spec builder, local web UI (extra `ui`), LinkML converter, DCAT writer (extra `dcat`), ISA-Tab writer, hub client (extra `hub`) | — |
| `metaseed-profiles` | The standards no adapter owns: MIAPPE, ISA, Darwin Core, DiSSCo, REMBI, Health-RI core, with their examples | `metaseed[profiles]` |
| `metaseed-ena` | The `ena` profile and example, the ENA importer and SRA XML exporter | `metaseed[ena]` |
| `metaseed-pride` | The `pride` profiles and examples, the PRIDE importer and `submission.px` + SDRF exporter | `metaseed[pride]` |
| `metaseed-metabolights` | The `metabolights` profile and example, the MetaboLights importer and ISA-Tab + MAF exporter | `metaseed[metabolights]` |
| `metaseed-brapi` | The BrAPI importer and exporter; depends on `metaseed-profiles`, because it fills the MIAPPE profile | `metaseed[brapi]` |
| `metaseed-seek` | The `seek` and `seek-ready-template` profiles and examples, SEEK provisioning, sync and export | `metaseed[seek]` |

`metaseed[all]` installs every distribution above. An archive's profile travels with its adapter because the two change together: a mapper reads and writes the profile's field names, and a profile change that breaks the mapper is caught by the same package's tests.

DCAT and ISA-Tab stay in the core. Neither describes one archive: DCAT describes any dataset (the local UI, the CLI and the hub's public records use it, and every importer records its origin through it), and ISA-Tab is a file format the ISA and MetaboLights profiles share.

## Context

Today every profile and every adapter ships inside the `metaseed` wheel. The extras only add the adapters' network and parsing dependencies; the code and 1.9 MB of specs and examples are always installed. A deployment that uses one profile, as plan07 does, carries all seventeen profile versions, and a profile cannot be released without releasing the engine.

The plugin mechanism needed for the split exists: a `Plugin` can contribute adapters, a `specs_dir` and an `examples_dir`, and `SpecLoader`, the example lookup and the action registry already read all plugins through one list. What does not exist yet is a core that works with none of them installed.

Coupling measured on 261201, by which modules outside an adapter package import it:

| Package | Imported from outside by |
|---|---|
| `metaseed.ena`, `metaseed.pride`, `metaseed.brapi` | only the registry in `metaseed.adapters` |
| `metaseed.metabolights` | only the registry |
| `metaseed.isatab` | `metaseed.metabolights` |
| `metaseed.dcat` | the CLI `dcat` command, the local UI's DCAT route, the ENA, PRIDE and MetaboLights importers; metaseed-hub's public records and release routes |
| `metaseed.seek` | `metaseed.specs.schema` (the `seek` entity key validates its role against `metaseed.seek.roles`), the spec builder's entity form, the local UI's SEEK routes, the CLI `seek` command; metaseed-hub's SEEK routes and spec builder |

## Order of work

Each step is released on its own and leaves every install working.

1. **Packaging.** Make the repository a uv workspace with one directory per distribution under `packages/`. All distributions release together from one `v*` tag with one version number, and each plugin requires `metaseed` at that version or later, below the next major (exactly that version until 0.91.2; see *Mechanism*). Move the standards into `metaseed-profiles` and add the `profiles` extra.
2. **ENA, PRIDE, MetaboLights, BrAPI.** Move each package with its profile, example and tests. Their declarations stay in `metaseed.adapters` (see *Amendment*).
3. **SEEK.** First give the core the extension points SEEK needs: the vocabulary of the schema's `seek` keys moves into `metaseed.specs.schema`, which owns those keys, and a plugin gains a way to contribute web routes and CLI commands to the local UI and the CLI. Then move the package. This step has the most unknowns and is designed in its own change.
4. **MIxS**, imported from LinkML, ships in `metaseed-profiles`.

## Amendment: first-party adapters stay declared in the core

Decided 261201. The `AdapterInfo` declarations of the adapters published from this repository (name, description, extra, configuration fields, actions with their lazy `"module:function"` refs) stay in `metaseed.adapters.ADAPTERS`; the distribution ships the code, the profile and the example. Each declaration's `requires` names the distribution's package (for example `metaseed.ena`), so an adapter whose distribution is not installed is listed as unavailable with the extra that installs it, on the Plugins page, by `metaseed plugin list` and in the MCP import tool, as before the split. Moving the declarations into the plugins would have removed uninstalled adapters from those lists. The declarations are data: the core still imports no plugin, and a third-party plugin still declares its adapters in its own `Plugin`.

## Step 3: SEEK

Designed 261210. Until this step SEEK was a plugin only on the Plugins page: its package, CLI commands, web routes, page templates and the `seek` and `seek-ready-template` profiles shipped inside the `metaseed` wheel. After it, they ship in `metaseed-seek`, installed by `metaseed[seek]`, and the core imports none of them.

The core gains four extension points; a third-party plugin can use the same ones.

| What SEEK needs from the core | Extension point |
|---|---|
| The roles an entity's `seek.role` may name | `SEEK_ROLES` moves into `metaseed.specs.schema`, which owns the `seek` key |
| Its commands under `metaseed seek` | `AdapterInfo.commands_ref` (exists), now `metaseed.seek.cli:app` |
| Its pages under `/seek` in the local web UI | `AdapterInfo.routes_ref`: a lazy `"module:function"` the web app calls with `(app, templates, get_state, base_url=...)` when the adapter's distribution is installed; `Plugin.templates_dir`: a directory the web app adds to its template search path |
| Its warnings in the Spec Builder (a template-bound entity that breaks a SEEK rule) | `AdapterInfo.spec_warnings_ref`: a lazy `"module:function"` taking a profile and returning advisories, collected by `SpecBuilder.warnings` from every installed adapter |

`metaseed-seek` installs `metaseed/seek/`, with the CLI in `metaseed.seek.cli`, the routes in `metaseed.seek.ui.routes`, their templates in `metaseed/seek/ui/templates/seek/`, the profiles and examples in `metaseed/seek/specs/` and `metaseed/seek/examples/`, and its tests in `packages/metaseed-seek/tests/`. Its dependencies are the ones the `seek` extra carried: `httpx` and `rdflib`.

## Mechanism

- The repository is a uv workspace. `metaseed` stays at the root; each plugin distribution is a member under `packages/<distribution>/`, with its package under `src/<package>/` and its tests under `tests/`. `metaseed-profiles` is the package `metaseed_profiles`; its profiles are under `src/metaseed_profiles/specs/` and its examples under `src/metaseed_profiles/examples/`, laid out as the core's.
- Every distribution takes its version from the same `v*` tag through hatch-vcs. A plugin's dependency on `metaseed` is set at build time by a hatch metadata hook (`packages/<distribution>/hatch_build.py`) to `metaseed>=<its own version>,<<next major>` (`metaseed>=0.92.0,<1` for 0.92.0), so the requirement needs no edit per release and the lockfile does not change with each commit. Until 0.91.2 it was `metaseed==<its own version>`. The exact pin kept every plugin in step with the core, but a plugin held back by its service's outage then made `metaseed[all]` at the new release unresolvable: in 0.91.1 the expired certificate of BrAPI's public test server did, and the hub could not lock to it (#888).
- The core's extra names the plugin with a range, `metaseed-profiles>=0.77,<1`, whose lower bound admits the development builds (`0.77.2.devN`) the fresh-install smoke installs before the first release. With ranges on both sides a resolver may pair a release's core with an older plugin. The release proves the pairing it can produce: a plugin it holds back is installed at its last published version with the new wheels and that version's unit tests run, and the core is published only when they pass (docs/development/contributing.md, *Which plugins a release publishes*). A user who upgrades `metaseed` alone keeps the plugins installed, which the range now allows without a warning; `pip install -U metaseed[all]` upgrades them together.
- A distribution with profiles declares itself under the entry point group `metaseed.plugins`, named after its extra, with a `Plugin` carrying its `specs_dir` and `examples_dir`. `metaseed-brapi` publishes no profile and declares no entry point.
- An adapter distribution keeps its import path: `metaseed-ena` installs `metaseed/ena/`, with its profile and example under `metaseed/ena/specs/` and `metaseed/ena/examples/`, and its `Plugin` in `metaseed.ena.plugin`. In a wheel install the files land in the one `metaseed` directory; in the editable workspace install each distribution's `src/` is a separate path entry, and `metaseed/__init__.py` extends the package's `__path__` over them (`pkgutil.extend_path`). A plugin's portion of `metaseed/` has no `__init__.py`.
- Every plugin's `hatch_build.py` is the same file, kept identical by a test; its configuration in `[tool.hatch.metadata.hooks.custom]` lists the distributions required from the release version up (`pinned`) and the other dependencies (`dependencies`, bounded).
- A plugin's tests live in `packages/<distribution>/tests/test_<name>/` and run in the one suite (`testpaths`); the shared fixtures are in the repository's root `conftest.py`.
- The release workflow builds every distribution (`uv build --all-packages`), runs the gates below against the built wheels, and publishes them together. `metaseed` and `metaseed-profiles` are published from the GitHub environment `pypi`; each adapter distribution from its own environment, `pypi-<name>`, in a job of its own. PyPI accepts only one pending trusted publisher per repository, workflow and environment, so distributions that do not exist on PyPI yet cannot share one; and only three pending publishers per account at once. A new distribution therefore needs its environment and a pending publisher before the release that first publishes it; where more than three are new, the release publishes the first three, the rest are registered once those exist, and their failed jobs are re-run from the same workflow run.

## Gates

- An import-scanning test fails when a module in `metaseed` imports a plugin distribution's package, at module level, in a function body or under `TYPE_CHECKING`, as the gate of [ADR 004](004-core-does-not-import-the-web-app.md) does for the web app.
- The release workflow installs the built `metaseed` wheel alone into a clean environment with a fresh resolution and checks that it imports, that `metaseed --help` and `metaseed profile list` run, that the profile list is empty, and that `metaseed.miappe()` raises an error naming `metaseed[profiles]`.
- The same workflow installs `metaseed[all]` from the built wheels and checks that every profile listed in the docs loads.
- A test fails when an extra named in the [API contract](../../specification/api-contract.md) has no distribution behind it, or a distribution under `packages/` has no extra.

## Consequences

- A bare install lists no profiles. `miappe()`, `isa()`, `ena()` and every lookup of a missing profile raise `ProfileNotFoundError` naming the distribution and extra that provide it. The CLI, the MCP server and the local web UI say the same where they list profiles.
- metaseed-hub depends on `metaseed[all]` and stays unchanged in what it offers.
- Code that imports `metaseed.ena`, `metaseed.pride`, `metaseed.metabolights`, `metaseed.brapi` or `metaseed.seek` keeps working: the distributions keep those import paths. A user upgrading with a plain `pip install -U metaseed` loses the profiles until they add the extra; the changelog of the first release says so.
- The core test suite runs with the workspace installed, so tests that load shipped profiles keep working; each plugin's tests live with the plugin.
- A profile can be fixed and released with the engine unchanged, though while versions are shared the release still carries every distribution.

## Considered Alternatives

### One `metaseed-profiles` distribution for every profile, adapters left in the core

Smaller change. **Rejected because** the ENA, PRIDE and MetaboLights mappers are written against their profiles' field names; splitting the profile from its adapter puts the two halves of one contract in different packages with different tests.

### Independent versions per distribution

**Deferred.** It lets a profile release without the others, at the cost of a compatibility range per plugin and a test matrix over them. Shared versions can be relaxed later without breaking anyone; the reverse cannot.

### Separate repositories

**Rejected for now.** A change that touches the engine and a profile, such as the taxon fields of 261201, would need coordinated pull requests and releases in two repositories.
