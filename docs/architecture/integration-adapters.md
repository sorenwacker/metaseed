# Integration Adapters: Approach and Decisions

metaseed is a two-way bridge to scientific data repositories: **importers** pull
public metadata into a validated profile dataset, and **exporters** render a
dataset back into a repository's submission format. This page records the
approach, what worked, what didn't, and why these choices were made — so the
next adapter (and the next contributor) starts from the rationale, not a blank
page.

## The shape

Every adapter follows one seam, in one of two directions:

- **Import:** `accession/server → fetch metadata → map (spec-driven) → validate → dataset`
- **Export:** `dataset → render → submission documents`

Each repository lives in its own distribution, `metaseed-<repo>` under `packages/`, importable as `metaseed.<repo>` and installed by the extra `metaseed[<repo>]` ([ADR 007](decisions/007-profiles-and-adapters-are-plugins.md)); the distribution also carries the repository's profile and example. The package has at most three
parts: a `client` (network I/O), a `mapper` (pure import logic), and an `export`
(pure render logic). ENA, BrAPI, PRIDE, and MetaboLights all implement this; ENA
was built first as the reference and the rest mirror it.

| Repo | Import target | Export format |
|------|---------------|---------------|
| ENA | `ena` profile | SRA submission XML |
| BrAPI | `miappe` profile | BrAPI v2 JSON |
| PRIDE | `pride` profile | `submission.px` + SDRF |
| MetaboLights | `metabolights` profile | ISA-Tab + MAF |

## The action registry

`metaseed.adapters` is the single declarative list of what each adapter offers.
An `Action` names a `kind` (`import`, `export`, `push`, `validate`), a lazy
`"module:function"` `ref`, and a `surface` telling a host where to group its
control. `actions_for_profile(profile, kind=..., surface=...)` is the only call a
host needs: a new adapter capability appears in the web UI and in the hub by
declaring itself here, never by editing a host.

A `validate` action is a profile-specific check with the shape
`fn(client: MetaseedClient) -> list[ValidationError]`; a CV-term check also names a keyword parameter `service`, the term sources to look its accessions up in. `MetaseedClient.validate()` runs every enabled `validate` action registered for the client's profile after its own checks, through `metaseed.api.validation.profile_check_findings`, which runs each through `metaseed.adapters.run_check` as exports run through `run_export`, so a check like PRIDE's submission.px rules is reported by the web interface's **Validate**, MCP `validate_dataset`, `metaseed dataset validate` and `metaseed validate <file>` alike (#825). No other module looks these actions up (`tests/test_validators/test_every_host_runs_the_profile_checks.py`).

An `export` action has the shape `fn(client: MetaseedClient) -> dict[str, str | bytes]`, file name to content. An export that renders a catalogue card (DCAT) also names the keyword parameters `catalog_metadata` (the dataset's stored `CatalogMetadata`: title, publisher and the rest set on the DCAT page or by `metaseed dcat set`) and `identifier` (the dataset's name). Every host runs an export through `metaseed.adapters.run_export(action, client, catalog_metadata=..., identifier=...)`, which passes the context the function names and raises `EmptyExportError` when it produced no file (an empty dataset, or one without the structure the format needs). The web UI answers that with 400 and the CLI `dataset export` with exit code 2, writing nothing; the CLI once called the function with the client alone, so its DCAT card lacked the stored title and publisher, and it reported an empty export as written (#762).

| Action | Kind | Profile | Takes |
|--------|------|---------|-------|
| `ena-import` | import | `ena` | ENA accession |
| `pride-import` | import | `pride` | ProteomeXchange accession |
| `metabolights-import` | import | `metabolights` | MetaboLights study accession |
| `brapi-import` | import | `miappe` | BrAPI v2 server base URL, or a trial's or a study's address on it |
| `ena` | export | `ena` | — |
| `pride` | export | `pride` | — |
| `metabolights` | export | `metabolights` | — |

Every import action takes exactly one string, so a host renders one text input
and calls `action.resolve()(value)`. What that string *means* differs — an
accession for the three archives, an address for BrAPI (the server's base URL for every study it holds, `<base>/trials/<trialDbId>` for one trial's studies, `<base>/studies/<studyDbId>` for one study; any other resource is refused with those three forms named) — so each action
carries an `input_label` and `input_placeholder` for the prompt. Without them a
host would have to hard-code per-adapter wording, which is the coupling the
registry exists to remove.

An import action also takes an optional keyword `http_client`, an `httpx.Client`, and makes every request through it: `action.resolve()(value, http_client=client)`. A host that must decide which addresses metaseed may contact, such as the hub refusing private networks for a BrAPI URL a user typed, checks the address inside that client's transport, so the check covers every request the import makes and the name is not resolved again outside it (#495). Without it each importer opens its own connections. Each plugin's `test_import.py` imports a whole record through a given client with outside connections blocked, so a request around it fails the test; `tests/test_import_actions_take_the_http_client.py` holds every declared import action, a new plugin's included, to the keyword and its first request.

## Adapters from outside metaseed

A profile can come from outside metaseed (`SpecLoader` reads the user specs
directory beside the built-in one), and so can an adapter. A package declares a
plugin under the entry point group `metaseed.plugins`:

```toml
[project.entry-points."metaseed.plugins"]
demo = "demo_plugin.registry:PLUGIN"
```

The entry point names a `metaseed.adapters.Plugin`: its `adapters` (the same
`AdapterInfo` and `Action` declarations the built-in list uses, with the same
lazy `"module:function"` refs), and optionally a `specs_dir`, an
`examples_dir` and a `templates_dir` (web UI page templates), laid out as metaseed's own are
(`specs/<profile>/<version>/profile.yaml` or `profile.linkml.yaml`,
`examples/<profile>/<version>/*.yaml`). The three parts of one integration —
the profile, the adapter and the example — travel in one package, and the
profile loads, the example is offered, and the actions appear in every host
beside the built-in ones.

An adapter can also reach into the core's own surfaces, each through a lazy reference on its `AdapterInfo`, used only while the adapter's distribution is installed:

- `commands_ref` (`"module:attribute"`): a Typer app registered as the command group `metaseed <key>`. The core adds the group when the command line first looks up a command, not when `metaseed.cli` is imported, so the plugin's command module may import the core's CLI helpers and be imported before the core command line. It imports them from `metaseed.cli.plugin_host`, the one module of the command line a plugin uses: the option types `ProfileOption` and `VersionOption`, the exit codes `ExitCode`, the output helpers `echo_error`, `echo_success` and `emit`, and `load_profile_spec` and `open_dataset`, which read the user's workspace as every core command does. The rest of `metaseed.cli` can change without notice (#794).
- `routes_ref` (`"module:function"`): called by the local web UI with `(app, templates, get_state, base_url=...)` to add the adapter's pages; the page templates come from the plugin's `templates_dir`, which the web UI adds to its template search path. The pages reach the session only through `get_state()`, which returns the session's `AppState`: its `profile`, `version`, `facade` (the open dataset's entities) and `dataset_name` (the name the open dataset is saved under, `None` before the first save). The host's settings and term source are `request.app.state.settings` and `request.app.state.term_source`. A plugin imports `AppState` only to annotate, under `TYPE_CHECKING`; it imports nothing else from `metaseed.ui`.
- `spec_warnings_ref` (`"module:function"`): called with a profile; its advisories join the Spec Builder's warnings.

`metaseed-seek` uses all three; the core names no SEEK module. `tests/test_integration_surface.py` fails when a plugin imports `metaseed.cli` other than `metaseed.cli.plugin_host`, or `metaseed.ui` or `metaseed.agent` at run time.

The registry module an entry point points at must stay light: loading it is
what enumerating adapters costs, so it declares and imports nothing heavy, and
the implementation behind each `ref` is imported only when the action runs —
the same promise `metaseed.adapters` makes for the built-in list.

`metaseed.adapters.plugins()` is the one list: the built-in plugin (metaseed's
own adapters, specs and examples) followed by every discovered entry point, so
there is one code path rather than a built-in one and a plugin one.
`all_adapters()`, `actions_for_profile()`, `find_action()`, the spec loader's
search path and the example lookup are all derived from it. Discovery runs once
per process and is cached; `reload()` discards the cache.

The action lookup (`actions_for_profile()`, `import_action_for_profile()`,
`importable_profiles()`, `fetch_record()`) takes the host's enable switch as
`enabled`, a callable from adapter key to bool. The web interface passes its
`Settings.adapter_enabled`, the command line and the MCP server theirs, so an
adapter disabled with `metaseed plugin disable` or on the Plugins page offers
no import, export or check anywhere. Left out, every installed adapter counts
as enabled; that is for a host with no per-instance switch, such as
metaseed-hub. `tests/test_a_disabled_adapter_offers_nothing.py` fails when code in
`metaseed` calls the lookup without `enabled`.

A plugin that cannot be loaded is reported, never silently absent: an entry
point whose module fails to import, whose object is not a `Plugin`, or whose
adapter reuses a key already registered is listed by `broken_plugins()` with
its reason, shown on the Plugins page and printed by `metaseed plugin list`.
The other plugins still load.

## Running an import

Resolving the action is only half of an import: the returned `MetaseedClient`
has to replace what the host is editing. `metaseed.session.datasets.import_from_source`
does both — it looks the action up with `adapters.import_action_for_profile`,
calls it, installs the resulting facade on the `AppState`, and returns the
imported profile, version and root count. Every host in this repository goes
through it, so an importer cannot behave differently depending on where it was
started from.

Two failures are distinguished, because the fix differs:

- `NoImporterError` — the profile declares no import action. The message lists
  the profiles that do.
- `EmptyImportError` — the importer ran and returned nothing. The accession is
  wrong or has no public metadata; the dataset is left untouched.

`ModuleNotFoundError` is left to propagate: it means the adapter's extra
(`metaseed[pride]`) is not installed, which no host can resolve on the user's
behalf.

### Origin and license

Every importer sets `client.origin` on the `MetaseedClient` it returns: an `ImportOrigin` (`metaseed.provenance`) naming the repository, the identifier that was imported, a link to the record, the license, the record's creators, and when the record was retrieved (UTC). A dataset built any other way has `origin` `None`. The origin is what lets a host say later that a dataset was derived from a public record, and under which terms; nothing in the entities themselves can say that, because a dataset authored for submission carries an accession too.

The license is attached automatically, never chosen, because the data is already public under the source's terms. Each importer decides it in this order:

1. The license the record names, where the repository records one per dataset.
2. Otherwise the repository's own terms, declared once by the importer for every record it imports.
3. Otherwise `None`.

| Importer | Record field | Repository terms |
|---|---|---|
| ENA | none | `https://www.insdc.org/policy/` (the INSDC policy) |
| PRIDE | `license` on the project | `https://www.ebi.ac.uk/about/terms-of-use/` |
| MetaboLights | `datasetLicenseUrl`, else `datasetLicense`, on the study | `https://www.ebi.ac.uk/about/terms-of-use/` |
| BrAPI | `license` on each study | none: a BrAPI server can be run by anyone |

A BrAPI import can hold several studies. The license is attached only when every imported study names the same one; studies that disagree or name none leave it `None`, because one dataset-level license cannot state terms the records do not share.

`metaseed.provenance.normalize_license` turns what a record says into the value stored: a name or URL of a known license becomes its SPDX identifier (`Creative Commons Public Domain (CC0)` and `https://creativecommons.org/licenses/by/4.0` become `CC0-1.0` and `CC-BY-4.0`), the EMBL-EBI terms of use become their URL under either of the names PRIDE and MetaboLights use, any other URL is kept as given, and any other text becomes `None`, because a license nobody can resolve states nothing. The values in the table were read from live records on 261128.

The creators are the people or organisations the record credits with the data, in the record's order, each a `Creator` with a name and an ORCID iD where the record gives one. A host cites an imported dataset by them, not by whoever imported it.

| Importer | Creators |
|---|---|
| ENA | The study's submitting centre (`center_name`), an organisation: ENA records name no people |
| PRIDE | The project's submitters, then its lab heads, each once |
| MetaboLights | The study's people, in the study's order |
| BrAPI | The contacts of every imported study, each once, in study order |

A record that names nobody gives no creators.

The local web UI does not store the origin with a saved dataset; metaseed-hub stores it and shows it in the dataset overview.

### The hosts

| Host | Entry point |
|------|-------------|
| Web UI | On the New Dataset screen, one button per importer from `import_options`: `POST /import/new` with `key` and `values` (identifiers, one per line, up to 20) answers with one pending row each, and each row posts its identifier to `POST /import/new/record`, in turn and on a worker thread, which saves it as a dataset named by the title its record carries, or by the identifier where it has none; a taken name gets the identifier appended. Into an existing dataset: `POST /import/source` with `key` and `value` form fields; the control is rendered from `import_options_for_profile` on the page of a dataset that has no entities, and the route answers 409 for one that has, because the import replaces the whole dataset |
| MCP | the `import_from_database` tool (`profile`, `accession`, `name`); a name that is not a valid dataset name or is already a dataset's is refused before anything is fetched |
| CLI | `metaseed dataset import-record NAME ACCESSION --profile P`: saves the record as dataset `NAME` |
| Library | `metaseed.adapters.fetch_record(profile, value)`, or `metaseed.<repo>.import_accession(...)` directly |

The web UI renders one import control per action the active profile offers, next
to the adapter exports, and saves nothing until the import succeeds. The MCP
tool additionally saves the result under a dataset name, because an agent has no
page to leave the result sitting on.

Every host fetches through `metaseed.adapters.fetch_record(profile, value)`: it finds the profile's importer, runs it and refuses a record that holds no metadata (`EmptyImportError`), or a profile no installed adapter imports into (`NoImporterError`). The importer returns a `MetaseedClient`; the CLI's `import-record` once read it as a list of entities and failed for every importer (#682).

An import into a new dataset (the New Dataset screen, the MCP tool) installs the
fetched record in the session before saving it. If it is not saved, because the
record is already imported, the name is refused or the save fails, the dataset
that was open before is opened again. Left in the session under the previous
dataset's name, the record was written over that dataset by the next edit's
auto-save (#674).

### A repository that did not answer

A failed request either says something about what was asked (an accession that does not exist, credentials that were refused) or says only that the service did not answer. The second must never be reported as the first: someone else's downtime is not a verdict on the user's identifier or credentials. `metaseed.availability.service_did_not_answer(exc)` is the one rule for telling them apart: a transport failure (a name that did not resolve, a refused connection, a timeout), `429` (rate limited) or any `5xx`. It is used by:

- `metaseed.http_retry.request_json` and `request_text`, which retry exactly those failures. Every GET an importer client makes goes through one of them; `tests/test_http.py` fails when an importer client calls `httpx` or its injected client directly. The MetaboLights client fetched the ISA-Tab files around the helper, so one dropped connection discarded every table of the study (#808);
- importing a list of identifiers into new datasets, which reports *not checked* for them and *failed* for the rest;
- the connection checks of the hub, SEEK and ENA adapters, which say the service is not answering right now and that the token, key or credentials were not judged.

Before #708 the importer outcome and the connection checks counted only `5xx`, so a rate-limited repository reported the identifier as failed and the credentials as refused, while the retry loop treated the same answer as transient.

## Decisions (and why)

- **Optional distributions, not core code.** Each adapter is its own distribution installed with
  `metaseed[<repo>]`, so core stays lean and
  single-user-foundation-focused. Its declaration stays in `metaseed.adapters` and names the package in `requires`, so a host lists an adapter that is not installed together with the extra that installs it. Importing `metaseed.<repo>` pulls in **no web
  stack** — a guard test enforces this. Consumers take only what they need.
- **Spec-driven mapping.** The existing profiles *are* the contract; adapters map
  to/from profile entities rather than inventing a parallel schema. The
  `metaseed.isatab` writer is shared by the `metabolights` and `isa` profiles
  (and is the head start for FAIRDOM-SEEK) because ISA-Tab is their common
  backbone.
- **Reference-adapter-first.** Build one vertical (ENA) end to end, prove the
  seam, then replicate. This made the other three cheap — built largely by
  parallel agents copying the ENA files.
- **Metadata, not data.** Adapters reference raw files (FASTQ, RAW/mzML, spectra)
  by URL/name; they never download them. "Import all of an accession" means all
  of its *metadata*.
- **Pure mappers/writers + injectable clients.** The mapper and exporter take
  plain dicts / a `MetaseedClient` and touch no network, so they are unit-tested
  from fixtures. The client accepts an injected `httpx.Client`, so request
  shaping is tested with a mock transport. The network call itself is one
  `@network`-marked smoke test.
- **Lenient build.** Entities are created with `skip_validation` during import,
  so a record missing a field never aborts the import; `client.validate()`
  reports gaps afterward.

## What worked

- **The seam replicated cleanly.** Six parallel subagents (in isolated git
  worktrees) built 7 of the 8 adapters by mirroring the ENA reference; each was
  then reviewed and live-tested by hand.
- **Shared helpers removed duplication.** `metaseed.http_retry.request_json`
  (retry/backoff) and `metaseed.isatab.to_isatab` are written once and reused by
  all the relevant adapters.
- **Every exporter has a conformance test.** The ENA export **validates against
  ENA's official SRA XSDs** (external schema — the gold standard); the PRIDE,
  MetaboLights, and BrAPI exports have structural/shape conformance tests
  (required px `MTD`/`FMH`/`FME` lines, the ISA-Tab sections + study/assay/MAF
  files, and the BrAPI v2 object shape via jsonschema). All are `@network`
  round-trips against a real record.
- **Importers tested across diverse accessions.** Each importer was run against
  several real, varied accessions (ENA run/sample/study incl. a 495-file study;
  four PXD projects incl. a 2384-file one; four MTBLS studies) without surfacing
  new mapping gaps.

## What didn't work (and the lessons)

- **Hermetic tests passed against wrong assumptions.** Agents wrote fixtures
  encoding *guessed* API shapes; the hermetic tests then passed trivially.
  Live data exposed the gaps:
  - MetaboLights records people/publications on the **study**, not the
    investigation — the importer read the (empty) investigation level and
    silently dropped every study's contributors. Caught only by importing real
    `MTBLS1`. Fixed; the fixture now matches the real API and guards it.
  - The PRIDE dataset is a single **composed** `Dataset` with nested lists, not
    flat ref-linked entities — inspecting the flat entity list looked empty until
    we read the nested fields.
  - **Lesson:** a live smoke test per adapter is non-negotiable; fixtures must be
    derived from real responses, not invented.
- **BrAPI servers page at ten by default.** FAIDARE made a study of 1737 observation units 174 requests. Every list request asks for a thousand (`pageSize=1000`), and a study's observations are asked for in one request (`/observations?studyDbId=`) where the server honours the filter, falling back to one request per observation unit where it answers with nothing, as the reference server does, or fails part way, as FAIDARE does past the 20,000th record of a study.
- **Pagination was silently dropped.** The first cut of the PRIDE and BrAPI
  clients fetched a single page, truncating large datasets (PXD000561: 100 of
  2384 files). Only visible by testing a *large* accession. Both now page
  through; tests guard it.
- **A subagent hit a session limit mid-task.** The ISA-Tab exporter agent stopped
  after writing the writer; the work was salvaged and finished by hand.
- **The commit hook can silently abort.** `ruff format` running in pre-commit can
  reformat a staged file and abort the commit while a script's echo claims
  success — always verify `git log` and pre-format before committing.

## Honest status

The eight adapters now page and retry, each importer has been exercised across
several diverse live accessions, and every exporter has a conformance test
(ENA against the official XSD; the rest structural/shape). The one remaining
unknown is **acceptance by the live submission systems** — no export has yet
been round-tripped through a real ENA/PRIDE/MetaboLights/BrAPI submission
endpoint. Tracking: umbrella #75, importers epic #76.
