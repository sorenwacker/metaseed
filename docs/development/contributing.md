# Contributing

Guidelines for contributing to Metaseed.

## Development Setup

1. Clone the repository:

    ```bash
    git clone <repository-url>
    cd metaseed
    ```

2. Install dependencies and pre-commit hooks:

    ```bash
    make setup
    ```

    `make dev` then starts the web interface on port 8765 with `metaseed ui --reload`, which restarts it when a file under `src/metaseed` changes and logs through metaseed's handler, as `metaseed ui` does.

## Development Workflow

### Running Tests

```bash
# Run all tests
make test

# Run with coverage
make test-cov

# Run specific test file
uv run pytest tests/test_version.py
```

### Code Quality

A push runs the fast core of the suite before it leaves the machine (`scripts/pre_push_tests.py`: the specification language, validators, models, facade, API and services — about 1,700 tests in a few seconds), plus the duplicate-code check. The pull request's CI runs the whole suite and is the gate for merging, so the full fifteen-minute run is not paid twice per push. A push of a release tag runs the full suite locally, because nothing downstream checks a tag before it is published; `METASEED_PUSH_FULL=1 git push` asks for the full suite on any push. Prefer that to `--no-verify`, which disables every hook. `tests/test_pre_push_runs_the_core_not_the_suite.py` pins this.

Pre-commit hooks run automatically on commit; one of them is gitleaks, which refuses a commit whose staged changes hold a key, token or password. The pull request's CI scans every commit of the history with the same gitleaks version (`secret-scan` in `.github/workflows/ci.yml`), so a secret committed and deleted since is still found. A finding checked by hand and found not to be a secret, such as a checksum in a field named `accession`, is listed by its fingerprint in `.gitleaksignore` with the reason above it. `tests/test_repo/test_secrets_are_scanned.py` fails when the hook or the CI scan is removed, or when they run different gitleaks versions.

Pre-commit hooks run automatically on commit. To run manually:

```bash
# Run all hooks
uv run pre-commit run --all-files

# Run ruff linter only
make lint

# Format code
make format
```

### Documentation

```bash
# Serve docs locally
make docs-serve

# Build docs
make docs
```

## Code Style

- Follow [PEP 8](https://pep8.org/) conventions
- Use [Google style docstrings](https://google.github.io/styleguide/pyguide.html#38-comments-and-docstrings)
- Maximum line length: 100 characters
- Use type hints for all function signatures

### Lint exceptions

An inline exception names its rule and its reason: `# noqa: CODE - reason`. A rule in the `ignore` array of `pyproject.toml` carries its reason in the comment beside it and must still hide at least one finding, or it is removed. A function over the cyclomatic complexity limit (ruff `C901`, `max-complexity = 15`) is split; the one exception is a route or tool registrar (`register_*`), whose count is the sum of the handlers defined inside it. `tests/test_lint_exceptions_state_a_reason.py` enforces all three rules.

## Commit Messages

- Use present tense ("add feature" not "added feature")
- Keep the first line under 72 characters
- Reference issues where applicable

## Pull Requests

1. Create a feature branch from `main`
2. Make your changes with tests
3. Ensure all tests pass
4. Update documentation if needed
5. Submit a pull request

### Linking a pull request to its issue

A pull request's description names its issue in one of three ways:

- `Closes #N` when the pull request finishes issue N. GitHub closes the issue when the pull request merges. `Fixes #N` and `Resolves #N` work the same way.
- `Part of #N` when it completes one step of a multi-step issue. The issue stays open, and the last step's pull request uses `Closes #N`.
- `No issue` on a line of its own when there is none, for example a release or a changelog date.

The workflow `.github/workflows/issue-link.yml` runs `scripts/check_pr_issue_link.py` and fails a pull request whose description contains none of these; it re-runs when the description is edited. Pull requests from the `renovate/` and `dependabot/` branches are exempt, because their bots do not write descriptions; Renovate pushes with a personal token, so its pull requests cannot be told apart by author, only by branch. `tests/test_pr_issue_link.py` pins the check and the job.

## Project Structure

```
metaseed/
├── src/metaseed/       # Main package
│   ├── api/            # FastAPI routes
│   ├── cli/            # Typer commands
│   ├── core/           # Shared utilities
│   ├── models/         # Pydantic models
│   ├── specs/          # YAML schemas
│   ├── storage/        # Persistence
│   └── validators/     # Validation logic
├── tests/              # Test suite
└── docs/               # Documentation
```

## Exception Handling

Exceptions API consumers must catch inherit from `MetaseedError` in `api/errors.py`; modules below the API define their own exceptions locally, and the API layer translates them at its boundary. See [Exceptions](../architecture/exceptions.md) for details.

## Declaring a dependency

Every third-party package a distribution's source imports is declared in that distribution's own `pyproject.toml`: in its dependencies, or in the extra that serves the code importing it (the web interface's imports in `ui`). A package that arrives only through another one, such as `starlette` through FastAPI or `httpx` through `mcp`, is not declared until it is listed; the day the other package drops it, a fresh install cannot import the code. The plugin distributions under `packages/` declare theirs in `[tool.hatch.metadata.hooks.custom]`, beside the metaseed pin `hatch_build.py` adds. Each requirement shipped to users is bounded below the next major version.

`tests/test_dependencies_are_declared_and_bounded.py` reads every import in `src/` and `packages/*/src/`, maps each module to the distribution that installs it, and fails on one no requirement of that distribution names, and on a requirement with no upper bound.

A requirement's lower bound is the oldest version the code works with, not the oldest that installs. `uv.lock` resolves once for every Python metaseed supports, and when a newer version of one package cannot be installed on some of those Pythons, the resolver satisfies the others with the oldest version the bound allows. In December 2026 a docutils update did this to the development requirement `linkml>=1.9,<2`: Python 3.11 and 3.12 got linkml 1.9.1, which fails to import against the current `linkml-runtime`, while 3.13 kept 1.11.1. The same test therefore fails when the lockfile holds two versions of a package that a `pyproject.toml` here names, development requirements included: each Python the project supports then runs a version the others never tested. Raise the lower bound to the version that works instead. Packages that arrive only through others, such as `beautifulsoup4` through `nbconvert`, may differ by Python, as their own requirements decide.

A package that arrives only through others is raised past a version with a known vulnerability by an override in `[tool.uv] override-dependencies`, when no version of the package that brings it allows the fixed one; each override names its reason beside it. docutils is the one there: linkml requires `sphinx-click` and with it Sphinx, every Sphinx release for Python 3.11 and 3.12 requires `docutils<0.23`, and 0.23.1 fixes an XSS in its HTML writer (GHSA-v94f-35v7-v735) and a TeX injection in its LaTeX writer (GHSA-c3cf-rq9c-2hg9). Nothing here imports Sphinx or docutils, and both reach only the `dev` extra, so the override cannot break code metaseed runs. `tests/test_dependencies_are_declared_and_bounded.py` fails when the lockfile holds a docutils older than 0.23.1. The override goes when the Sphinx that Python 3.11 resolves accepts the fixed docutils.

## Where Renovate runs

Renovate runs from this repository's own workflow, `.github/workflows/renovate.yml`: weekly (early Monday, UTC) and on demand from the Actions tab (**Renovate > Run workflow**), reading `renovate.json`. The hosted Mend app is installed but has never run on this repository; a workflow here has a visible log and needs nothing enabled elsewhere.

The workflow needs one secret, `RENOVATE_TOKEN`: a fine-grained personal access token for this repository with read and write access to *Contents*, *Pull requests*, *Issues*, and *Workflows*. It can't use the workflow's own `GITHUB_TOKEN`, because pull requests opened with that token trigger no other workflows — the CI gate would never run on an update and nothing could auto-merge. If the hosted app starts running as well, disable one of the two, or every update arrives twice.

Renovate refuses a configuration with an invalid setting and ends the run without updating anything, and the run still finishes green. That is how this repository went without a single Renovate update from 2026-08-25 to 2026-12-12: two rules named a manager, `uv`, that Renovate does not have (it reads `pyproject.toml` and `uv.lock` with `pep621`) (sorenwacker/metaseed-hub#145). The configuration is therefore checked with Renovate's own `renovate-config-validator --strict`: by `.github/workflows/renovate-config.yml` on every pull request that changes it, and as the first step of the scheduled run, which fails instead of passing quietly. `tests/test_repo/test_renovate_config.py` fails when either check is removed.

A token that may not write fails the same way, after the configuration has been read: from 2026-12-12 the runs here and in metaseed-hub could not create the Dependency Dashboard (`Could not ensure issue`, a 403 on `POST /repos/.../issues`), and the hub's could not push a branch (`Error updating branch`, `Permission to ... denied`), and every run finished green (sorenwacker/metaseed-hub#386). The workflow therefore has Renovate write its warnings and errors to `/tmp/renovate.log` (`LOG_FILE`, `LOG_FILE_LEVEL: warn`; the action passes them on through `env-regex` and mounts `/tmp` into Renovate's container), and a last step fails the run when that file is missing or names a branch it could not update, a dashboard it could not write, or a 403. The same test fails when that step is removed. Fixing such a run means fixing the token: the fine-grained token behind `RENOVATE_TOKEN` needs read and write access to *Contents*, *Pull requests*, *Issues* and *Workflows*, and read access to *Dependabot alerts*.

## Where the fresh-install smoke test runs

`.github/workflows/fresh-install-smoke.yml` builds the wheel from the commit, installs it into a clean environment with a fresh dependency resolution and all feature extras, and runs the entry points and the imports users hit first. The locked test suite cannot see a dependency bound that resolves to a breaking upstream release; this job can, and it caught one. It runs in three places: before publishing a release (`release.yml`, which gates `publish` on it), on every pull request that changes `pyproject.toml` or `uv.lock`, and weekly (`smoke.yml`), because a new upstream release can break a bound nobody touched. `tests/test_the_fresh_install_smoke_does_not_wait_for_a_release.py` pins all three.

## Which plugins a release publishes

A release publishes an adapter plugin only when that plugin is proven in the same release run: its unit tests and its live suite (its tests marked `network`, against the real service) pass from the tagged commit, with no test skipped. Each leg of `publish-adapter` in `.github/workflows/release.yml` runs the plugin's tests first and publishes only if they pass. A plugin that fails is held back, and the other plugins still publish. Each plugin requires `metaseed` (and `metaseed-profiles`) from its own version up to the next major, and metaseed's extras name plugins by a range (`metaseed-ena>=0.77,<1`), so while a plugin is held back, `metaseed[all]` installs the new release with that plugin's last published version. That pairing is proven before metaseed is published: the leg of a held-back plugin installs this release's wheels, the other plugins included, with the plugin's last published version from PyPI in place of its own wheel, which is the set `metaseed[all]` installs, and runs that version's tests, taken from its tag, without the live and browser tests (`-m "not network and not selenium"`). Those tests run against the installed plugin, not against the files of the checkout, so a plugin's test reaches its own examples, specs and templates through the installed module (`Path(metaseed.seek.__file__).parent`), never through a path into `packages/` of the repository: v0.95.0's pairing of metaseed-seek 0.94.1 failed because a test looked for the examples under `packages/metaseed-seek/src` and found none of the installed ones there (`tests/test_repo/test_plugins_are_published_only_when_proven.py`). `metaseed` and `metaseed-profiles` are published only after every leg has either published its plugin or proved that pairing; a leg that did neither holds metaseed back as well, since `metaseed[all]` would install a pair that fails. A failed leg can be run again (*Re-run failed jobs*, which reruns `publish` too); its new outcome replaces the first attempt's, so a plugin held back by a failure that does not recur is published, with metaseed, from the same run. Plugins published from 0.78.0 to 0.91.2 require exactly their own metaseed version, so a held-back plugin holds metaseed back until it has been published once with the range. An outage of a service therefore delays that service's plugin, and metaseed only while its pairing is unproven; a plugin whose service the release can run itself is tested against a throwaway instance.

A plugin's live suite covers every action it declares (`AdapterInfo.actions`: import, export, validate). For each action, at least one test runs it against the real service and checks what came back, such as an import that yields a dataset that validates, or an export the service's own schema accepts. A smoke test that a request answers does not count.

A plugin whose live suite does not pass reliably is held back, out of the publish matrix, with an issue naming the condition for its return. No plugin is held back now.

SEEK is not a public service the release can call, so the `seek` leg starts one: `packages/metaseed-seek/tests/seek_instance/run.sh` brings up a throwaway FAIRDOM-SEEK 1.18.3 (PostgreSQL, the SEEK server and its workers, no search) on the runner, creates its one administrator, project and API token, runs the plugin's tests against it, and removes it. The passwords are generated for each run and kept in no file. `metaseed-seek` was held back from 2026-12-12 until its live suite passed five serial runs in a row (#645).

BrAPI is tested the same way. `packages/metaseed-brapi/tests/brapi_instance/run.sh` starts the BrAPI project's reference test server, the software behind `test-server.brapi.org` (`brapicoordinatorselby/brapi-java-server`, pinned by digest, with a PostgreSQL that holds the seed data it loads on start), runs the plugin's tests against it with `BRAPI_URL` set, and removes it. The public server's certificate expired on 2026-12-25 and held `metaseed-brapi` 0.91.1 back, so the release no longer depends on it. Its database password is generated for each run and kept in no file.

`metaseed-profiles` holds data, not a service adapter. It is published with metaseed and is proven by metaseed's own suite, which validates every shipped example. `tests/test_repo/test_plugins_are_published_only_when_proven.py` fails when a publish leg stops running its plugin's tests before publishing, when a declared action has no live test, or when a held-back plugin is back in the matrix.
