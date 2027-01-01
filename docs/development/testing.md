# Testing

Metaseed uses pytest for testing with a multi-layered approach covering unit tests, integration tests, and end-to-end UI tests.

## Running Tests

```bash
# Run all tests
uv run pytest

# Run tests with coverage
uv run pytest --cov=metaseed

# Run only UI tests
uv run pytest tests/test_ui/ -v

# Run Selenium tests (visible browser)
uv run pytest tests/test_ui/test_selenium.py -v
```

## Test Structure

```
tests/
├── test_api/           # REST API endpoint tests
├── test_cli/           # CLI command tests
├── test_facade.py      # ProfileFacade tests
├── test_models/        # Pydantic model factory tests
├── test_specs/         # YAML spec loading tests
├── test_storage/       # JSON/YAML storage tests
├── test_validators/    # Validation rule tests
├── test_ui/            # UI tests
│   ├── test_htmx.py    # HTMX route tests (FastAPI TestClient)
│   └── test_selenium.py # Selenium E2E tests (visible browser)
└── test_version.py
```

## A test never touches the user's own data

The suite runs on the machine a person also uses metaseed on, so anything it
writes to a default location lands in their real work. Two directories are
therefore redirected for every test by an autouse fixture in the repository's root `conftest.py`, which also covers the plugin distributions' tests under `packages/*/tests/`:

| Directory | Redirected by | Default it must never reach |
| --- | --- | --- |
| Datasets | `METASEED_DATASETS_DIR` | `~/.local/share/metaseed/datasets` |
| Specifications | `XDG_DATA_HOME` | `~/.local/share/metaseed/specs` |

Specifications resolve under the data directory rather than through an override
of their own, so redirecting `XDG_DATA_HOME` covers them and anything else that
directory grows. A test that sets `XDG_DATA_HOME` itself still wins, because its
own `monkeypatch` runs after the fixture.

Both were learned rather than designed. A test that saved through the app wrote
into the real datasets directory, and one run's cleanup deleted a person's own
datasets while the UI was open. Specifications then repeated it more quietly:
tests that saved or published one left `selenium-test` and `selenium-user-test`
in the user's real specs directory, where `metaseed profiles` lists them beside
the profiles their work depends on, indistinguishable from something they wrote.

`tests/test_tests_never_touch_the_user_datasets.py` holds both to it: it
resolves each directory the way the application does and fails if the answer is,
or sits under, the user's real one. A new store that reads or writes user data
needs its redirection set in the fixture and a case added there — a directory
with no gate is the one that quietly fills up with fixtures.

## A test's own inputs come from the repository

Parametrisation runs at collection time, before any fixture, so a test that
enumerates profiles through `SpecLoader.list_profiles` builds its case list from
whatever the developer happens to have installed. `test_marker_roundtrip.py` did
exactly that: locally it generated cases for the maintainer's own cropxr
profiles and on CI it did not, so the two runs were not testing the same thing.

Enumerate through `tests/builtin_specs.py` instead (`shipped_profile_files()`, `shipped_example_files()`), which reads the specs and examples of every distribution in this repository. What such a test asserts is a
promise about what the library ships; a person's own specification is not the
library's to guarantee, and cannot be, since it is not there to check.

Selenium tests start the server as a subprocess, and the fixture does not reach it: the server fixture is module-scoped, so pytest sets it up before the function-scoped redirection, and the subprocess inherited the real environment. Browser tests wrote File rows into a person's own ENA dataset, created datasets beside theirs and read their stored hub token and SEEK key (#661). Every browser test therefore starts its server through `ui_server(port, data_dir)` in `tests/test_ui/ui_server.py`, which sets `XDG_DATA_HOME` to `data_dir` and the datasets folder to `data_dir/datasets` itself, whatever the calling environment holds. `tests/test_ui/test_browser_test_servers_run_on_their_own_data.py` fails on a test that starts the server any other way.

## A test fails when the code is wrong

A passing test is evidence only if the same test fails on broken code. Each way a test can pass regardless of what the code does is held by a gate:

- A test checks something. `tests/test_every_test_can_fail.py` fails on an unconditional `pytest.mark.skip` and on a test with no `assert`, `raise`, `pytest.raises`, `pytest.warns`, `pytest.fail` or mock `assert_*` call.
- A test runs one of its checks. An assert in a loop over a collection that turns out empty, or behind a branch the run does not take, never executes, and the test passes whatever the code does; 84 test cases did this, among them a profile check that ran once per shipped profile but held entries for one. `tests/executed_asserts.py` counts the asserts each test passes (pytest's `pytest_assertion_pass` hook, switched on by `enable_assertion_pass_hook` in `pyproject.toml`) and fails a passing test that contains an `assert` yet executed none. Parametrise over the cases that have something to check, not over every profile with a filter inside the test.
- An assertion does not accept the failure it is meant to rule out. `assert "entities" in data or "error" in data` passes when the tool answers with an error, so the same gate fails on an assertion that offers `"error" in ...` as an alternative.
- A failure is not turned into a skip. `pytest.skip` is for an environment that cannot run the test: an optional package that is not installed (`pytest.importorskip`), a live service whose address or credentials are not set or that did not answer, or a program such as `node` that is not on the path. A term check reports a term nobody could look up as *not checked*, so a live test of one passes its findings through `tests/live_ols.py`, which skips the test when the Ontology Lookup Service did not answer; before it, such a test failed on the outage as if the plugin were broken, and the release held metaseed-metabolights back from 0.97.0 that way. The release holds a plugin back on a skipped test as on a failed one. Catching an exception, or reading an `error` key, and skipping because of it hides the failure the test exists to report. The gate lists the files allowed to call `pytest.skip`, each with that reason; a helper module the tests import is listed like a test file, since its skip skips every test that calls it.
- An expected exception is named precisely. `pytest.raises(ValueError)` also passes on the `ValidationError` a mistyped setup line raises, so `ValueError`, `Exception` and the other broad types need `match=`. Ruff's `PT011` enforces this.

## Unit Tests

Unit tests cover individual components in isolation:

- **Models**: Test Pydantic model generation from specs
- **Validators**: Test validation rules (required fields, date ranges, entity references)
- **Storage**: Test JSON/YAML serialization and loading
- **Specs**: Test YAML spec parsing and entity loading

## Integration Tests

Integration tests verify component interactions:

- **CLI**: Test command execution with real file I/O
- **API**: Test REST endpoints with TestClient
- **Facade**: Test entity creation through the facade pattern

## UI Tests

The UI is built with HTMX + FastAPI + Jinja2 templates. Two test approaches are used:

### The stylesheet

The stylesheet (`style.css` and the parts it imports, see [the stylesheet](../architecture/ui-helpers.md#the-stylesheet)) defines each selector once at the top level, across all its parts. Two rules for one selector both apply, merged by the cascade, so a property only the earlier rule sets reaches the place the later rule styles: a `.notes-container` rule left over from a removed notes page drew a card inside the Spec Builder's Notes tab (#861). Vulture cannot see CSS, so `tests/test_ui/test_stylesheet.py` fails on a selector defined twice outside an at-rule. A rule inside `@media` refines its top-level rule and is not counted. Tests that read the stylesheet read `metaseed.ui_assets.stylesheet_text()`, never one file.

### HTMX Route Tests (TestClient)

Fast, headless tests using FastAPI's TestClient to verify route behavior and HTML responses.

```python
from fastapi.testclient import TestClient
from metaseed.ui.app import create_app
from metaseed.session.state import AppState

def test_create_entity(client):
    response = client.post(
        "/entity",
        data={
            "_entity_type": "Investigation",
            "unique_id": "INV-001",
            "title": "Test Investigation",
        },
    )
    assert response.status_code == 200
    assert "Created Investigation" in response.text
```

### Selenium E2E Tests (Visible Browser)

End-to-end tests with a visible Chrome browser for demonstrating and verifying UI interactions.

#### Prerequisites

- Chrome browser installed
- ChromeDriver (managed by selenium)

#### Waiting for elements

Wait for an element to be shown (`visibility_of_element_located`, `element_to_be_clickable`, `wait_visible` in `tests/test_ui/browser_page.py`) before clicking or typing into it. An element can be in the DOM before the page shows it, and a test that acts on it after a presence wait passes on an idle machine and fails under `-n 8` with "element not interactable" (#826). A presence wait is kept only where nothing acts on the element as a person would, such as a click through JavaScript or a page-loaded marker; `tests/test_ui/test_browser_tests_wait_for_what_they_touch.py` lists each one with its reason and fails on any other. In an inline table cell, type over the text the click selected instead of calling `clear()`: `clear()` blurs the input, and the page closes the cell editor 100 ms after a blur, so the next keystroke finds the cell closed whenever the machine is busy. `fill_inline_cell` in `tests/test_ui/browser_page.py` fills a cell this way, and `tests/test_ui/test_browser_tests_type_over_a_cell.py` fails on a browser-test function that handles a cell and calls `clear()`.

#### Running Selenium Tests

```bash
# Run all Selenium tests
uv run pytest tests/test_ui/test_selenium.py -v

# Stop on first failure
uv run pytest tests/test_ui/test_selenium.py -v -x --tb=short
```

#### Test Configuration

Each test module starts one server through `ui_server`, on a port chosen at run time (#552) and with a data directory of its own:

```python
from .ui_server import free_port, ui_server

PORT = free_port()
BASE_URL = f"http://127.0.0.1:{PORT}"


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    with ui_server(PORT, tmp_path_factory.mktemp("my-feature")) as proc:
        yield proc
```

The server writes its output to `server.log` in that data directory, not to a pipe: a pipe nobody reads fills up, the server then blocks on its next log line, and at shutdown it blocks again, so the run never ended (#658). The server is started with `metaseed ui`, the command researchers run, so it logs through metaseed's handler; started as `uvicorn metaseed.ui.app:app` it skipped that set-up, and the MCP SDK's root handler rendered every logged traceback with highlighted source, 45 ms each (#910). If the server does not start, the error carries the log. At the end of the module the server is stopped, and killed if it has not exited within ten seconds.

The server does not reach the public OLS4 service: `server_env` points `METASEED_OLS_BASE_URL` at a local port nothing listens on, so every term lookup fails at once and is reported as not checked. With the public service, a Validate call on an example with ontology terms waited 30 seconds per slow OLS4 request and outlasted the browser's script timeout, so browser tests failed whenever OLS4 was slow (#773). A test that needs a source sets `METASEED_OLS_BASE_URL` itself, and a test that needs the public service is marked `network`.

A test that edits existing data writes that data into its own data directory first, from a fixture in the repository; it never loads a dataset it expects to find on the machine.

#### Test ID Convention

All interactive UI elements have `data-testid` attributes for reliable selection:

| Element | Pattern | Example |
|---------|---------|---------|
| Create entity button | `btn-create-{EntityType}` | `btn-create-Investigation` |
| Tree node | `tree-node-{node_id}` | `tree-node-abc123` |
| Delete node button | `btn-delete-{node_id}` | `btn-delete-abc123` |
| Entity form | `form-entity` | `form-entity` |
| Input field | `input-{field-name}` | `input-unique-id` |
| Create button | `btn-create` | `btn-create` |
| Update button | `btn-update` | `btn-update` |
| Optional fields toggle | `section-optional-toggle` | `section-optional-toggle` |
| Nested field button | `btn-nested-{field-name}` | `btn-nested-contacts` |
| Table add row | `table-add-row` | `table-add-row` |
| Table save | `table-save` | `table-save` |
| Table count | `table-count` | `table-count` |
| Table cell | `cell-{row}-{column}` | `cell-0-name` |
| Table row (clickable) | `row-{idx}` | `row-0` |
| Breadcrumb | `breadcrumb` | `breadcrumb` |
| Back button | `btn-back` | `btn-back` |
| Notification | `notification` | `notification` |

#### Helper Functions

The test file provides helper functions for common operations:

```python
def fill_field(driver, testid: str, value: str, trigger_change: bool = False):
    """Fill a form field by data-testid."""

def click_button(driver, testid: str):
    """Click a button by data-testid and wait."""

def element_exists(driver, testid: str) -> bool:
    """Check if an element with given data-testid exists."""

def expand_optional_fields(driver):
    """Expand the optional fields section if collapsed."""
```

#### Example Test

```python
@pytest.mark.ui
class TestCreateInvestigation:
    def test_create_investigation(self, browser):
        browser.get(BASE_URL)

        # Click create button
        click_button(browser, "btn-create-Investigation")

        # Fill required fields
        fill_field(browser, "input-unique-id", "INV-001")
        fill_field(browser, "input-title", "Test Investigation")

        # Submit
        click_button(browser, "btn-create")

        # Verify entity appears in sidebar
        sidebar = browser.find_element(By.ID, "sidebar")
        assert "Test Investigation" in sidebar.text
```

#### Date Input Handling

For date inputs, JavaScript is used to set values directly (avoids locale-specific formatting issues):

```python
if element.get_attribute("type") == "date":
    driver.execute_script("arguments[0].value = arguments[1]", element, "2024-03-15")
```

#### Triggering HTMX Events

When filling table cells that have HTMX handlers, trigger the change event:

```python
fill_field(browser, "cell-0-name", "Dr. Smith", trigger_change=True)
```

## Nested Entity Editing

The UI supports deep nesting of entities. When viewing a table of nested entities (e.g., Studies within an Investigation), users can click on a table row to edit that nested entity in a full form view.

### Behavior

1. **Click row to edit**: Clicking a table row opens a form for editing that nested entity
2. **Breadcrumb navigation**: A breadcrumb trail shows the navigation path (e.g., "Investigation > studies > Study[0]"). An entity opened directly for editing — from the graph, a link, or a table row — shows the same path, built from its containment chain: each ancestor and the field it sits in, every ancestor a link, so the parent is reachable without returning to the entity list
3. **Deep nesting**: Nested entities can contain their own nested entities (e.g., Study > biological_materials > BiologicalMaterial)
4. **Save & Back**: Saves changes and returns to the parent table, rendered as opening the table renders it: the same cell controls, required markers and Back target
5. **Cancel**: Returns to parent without saving

### Test IDs for Nested Editing

| Element | Pattern | Example |
|---------|---------|---------|
| Table row (clickable) | `row-{idx}` | `row-0` |
| Breadcrumb | `breadcrumb` | `breadcrumb` |
| Back button | `btn-back` | `btn-back` |

### Example Flow

```
Investigation (root form)
  └─ Click "studies" button → Table view
      └─ Click row 0 → Study form
          └─ Click "biological_materials" button → Table view
              └─ Click row 0 → BiologicalMaterial form
```

## Selenium Test Coverage

The following end-to-end tests are implemented:

| Test Class | Test Method | Description |
|------------|-------------|-------------|
| `TestCreateInvestigationRequiredFields` | `test_create_investigation_required_fields` | Create Investigation with only required fields |
| `TestCreateInvestigationAllFields` | `test_create_investigation_all_fields` | Create Investigation with all optional fields |
| `TestAddNestedContacts` | `test_add_nested_contacts` | Add contacts through nested table |
| `TestEditInvestigation` | `test_edit_investigation` | Edit existing entity and verify persistence |
| `TestDeleteInvestigation` | `test_delete_investigation` | Delete entity and verify removal |
| `TestAddNestedStudy` | `test_add_nested_study` | Add Study through nested table |
| `TestValidationError` | `test_validation_error_missing_required` | Verify HTML5 validation on required fields |
| `TestNestedEntityEditing` | `test_edit_nested_study` | Click Study row to edit, verify form shows |
| `TestNestedEntityEditing` | `test_deep_nesting_navigation` | Navigate Investigation > Study > BiologicalMaterial |

## Tutorial walks

Each tutorial of the web interface has a walk, `tests/test_ui/test_*_tutorial_selenium.py`, that follows the page in Chrome with the clicks and keystrokes a reader makes (`tests/test_ui/tutorial_reader.py`). It names its page in `SLUG` and its screenshots in `SHOTS`; `make tutorial-screenshots` saves them into `docs/images/tutorials`, and a walk run without it saves none.

A walk finds each control by the name its tutorial gives it. The tutorial sets the names of controls, tabs, fields and records in bold, and `tests/test_docs/test_tutorials_run.py` fails when a bold name is spelled nowhere in the walk: a walk that found a button by its test id passed while the button read otherwise than the page says. `Reader.named` finds a control by its selector and fails when its text is not the tutorial's name; `Reader.labelled` finds a Builder field by its label. A name the walk does not reach, such as a repository the page mentions but does not pull from, is listed in the walk's `UNWALKED` with the reason, and the gate fails on an entry the page no longer names or the walk now spells.

A walk that needs an outside service, such as *Pull a study from a public repository*, skips when the service does not answer and names it in the skip, so a run reports which service was down rather than passing without it.

## Markers

Tests are marked for selective execution:

- `@pytest.mark.selenium` - drives a real browser against a live server
- `@pytest.mark.ui` - a subset of the Selenium tests, run by `make test-ui`
- `@pytest.mark.network` - calls a live third-party API

`make test`, the pre-push hook, the CI `test` job and the release gate all run `-m "not selenium and not network"`; `tests/test_local_test_markers_match_ci.py` fails when one of them spells a different expression.

A test not marked `network` neither reaches an outside host nor waits for one. The root `conftest.py` blocks outbound connections, and it makes the pause between retries of the importer clients' shared helper (`metaseed.http_retry.request_json`) return at once: a client tested against a mocked `500` or a dropped connection still goes through every retry, without the seconds of backoff a real service gets. A `network` test keeps the real pauses. `tests/test_http.py` fails when a retry in a unit test waits.

The SEEK live tests need a SEEK instance. `make seek-live` starts the same throwaway instance the release uses (`packages/metaseed-seek/tests/seek_instance/`, port 3344, Docker required), runs every SEEK test against it and removes it; `KEEP_SEEK=1` leaves it running. The first start loads SEEK's schema and takes several minutes. `.github/workflows/plugin-live.yml` runs the same script on GitHub's runners for every pull request that changes an instance's files, and on demand (**Actions > Plugin live suites > Run workflow**), so a change to the instance is proven before a release depends on it. Against another instance, set `SEEK_URL` and `SEEK_API_KEY` (an administrator's token) or `SEEK_AUTH=login:password` and run `uv run pytest packages/metaseed-seek/tests -m network`. `make seek-tutorial-screenshots` walks the SEEK tutorial (`tests/test_ui/test_publish_to_seek_tutorial_selenium.py`) in Chrome against the same throwaway instance and saves its screenshots into `docs/images/tutorials`; the script runs other tests than the plugin's when `SEEK_LIVE_TESTS` names them with their markers. No workflow may set it, or a plugin would be published on another suite than its own (`tests/test_repo/test_plugins_are_published_only_when_proven.py`). `make tutorial-screenshots` skips that walk unless `SEEK_URL` and `SEEK_API_KEY` name a SEEK.

Each SEEK live test deletes what it pushed (the `created_in_seek` fixture), children before parents, because the sync reuses an Investigation, Study or Assay it finds by title, and a record one test leaves behind changes what the next test with the same titles pushes. SEEK decides a delete from an authorisation lookup table that a background job writes, so a delete sent seconds after the push can be refused with a 403 even to the record's own contributor; a refused Sample then keeps its Assay, Study and Investigation in place. In the v0.91.2 release this left a Study without its Sample Types, and the next test's Sample under that Study was reported as unlinked and not created (#889). `SeekClient.delete` therefore sends a delete SEEK forbids again, on the schedule of a refused create (docs/architecture/seek-isa-compliance.md, *Authorization that lags behind a write*), and a test whose first push reuses an Investigation fails, naming it: such an Investigation was left by an earlier test or run, and the test would check the leftover rather than its own push.

A create SEEK completes after the client has stopped waiting is on SEEK and in no push result. On a fresh throwaway SEEK the first ISA Assay took 32.7 s against the client's 30 s; the Assay the push never heard of kept its Study and Investigation from being deleted, and the next test failed on the leftover (v0.95.0 failed the same way, there with a 422 from the Study's delete). The live tests therefore wait 120 s for an answer (`LIVE_TIMEOUT`), and the fixture deletes, besides what the push reported, every Study, Assay and Sample SEEK lists under the records the test created, and the Sample Types SEEK lists as owned by its Studies and Assays, newest first. The client, the cleanup (`CreatedInSeek`) and the administrator's Templates upload are in `tests/live_seek.py`, which the live suite and the SEEK tutorial's walk share. An Investigation that still cannot be deleted is retitled *left behind by a live test (id)*, so no later push reuses it by title; the warning names it, as it names every record left behind.

The BrAPI live tests run against `BRAPI_URL`, and against the public `https://test-server.brapi.org/brapi/v2` when it is unset. `make brapi-live` starts the throwaway BrAPI test server the release uses (`packages/metaseed-brapi/tests/brapi_instance/`, port 8099, Docker required; about a minute to start), runs every BrAPI test against it and removes it; `KEEP_BRAPI=1` leaves it running. `plugin-live.yml` runs it too.

A SEEK live test that SEEK refuses fails with the refused request's body in its report: `SeekApiError` carries it as an exception note ("SEEK refused this request: ..."), which pytest prints and the one-line message does not repeat, because a refusal that depends on the instance's state can rarely be repeated on demand (#645). `packages/metaseed-seek/tests/test_seek/test_refusals_are_reported_with_the_request.py` covers this.

```bash
uv run pytest -m ui           # Only UI tests
uv run pytest -m selenium     # All browser tests
```
