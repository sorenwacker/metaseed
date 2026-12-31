.PHONY: install setup test seek-live brapi-live test-ui test-cov demo test-export test-validation lint typecheck format stylesheet docs docs-build tutorial-screenshots seek-tutorial-screenshots cli-reference ui dev clean help

help:
	@echo "Available targets:"
	@echo "  install         - Install dependencies"
	@echo "  setup           - Install dev + docs dependencies and pre-commit hooks"
	@echo "  dev             - Run web UI with hot reload (for development)"
	@echo "  test            - Run tests (excluding UI tests)"
	@echo "  test-ui         - Run UI tests (requires Chrome)"
	@echo "  test-cov        - Run tests with coverage"
	@echo "  demo            - Run demo test creating all MIAPPE entities (visible browser)"
	@echo "  test-export     - Run Excel export tests (visible browser)"
	@echo "  test-validation - Run validation UI tests (visible browser)"
	@echo "  lint            - Run linter"
	@echo "  typecheck       - Run mypy strict type checking"
	@echo "  format          - Format code"
	@echo "  docs            - Serve documentation locally with hot reload"
	@echo "  docs-build      - Build documentation"
	@echo "  tutorial-screenshots - Walk the web-interface tutorials in Chrome and save their screenshots into docs/images/tutorials"
	@echo "  seek-tutorial-screenshots - Walk the SEEK tutorial against a throwaway SEEK (Docker) and save its screenshots"
	@echo "  ui              - Launch web interface"
	@echo "  clean           - Remove build artifacts"

install:
	uv sync --extra ui

setup:
	uv sync --extra dev --extra docs --extra ui
	uv run pre-commit install

# The marker expression must match CI (.github/workflows/ci.yml), and
# tests/test_local_test_markers_match_ci.py fails when it does not. Network tests
# hit live third-party APIs; one of them (test_example_accessions.py) also
# poisons the model caches for later tests when it runs.
test:
	uv run pytest -m "not selenium and not network"

seek-live: ## Run the SEEK plugin's tests against a throwaway SEEK (Docker; the release's instance)
	packages/metaseed-seek/tests/seek_instance/run.sh

brapi-live: ## Run the BrAPI plugin's tests against a throwaway BrAPI test server (Docker; the release's instance)
	packages/metaseed-brapi/tests/brapi_instance/run.sh

test-ui:
	uv run pytest -m ui

test-cov:
	uv run pytest --cov --cov-report=term-missing

demo:
	uv run pytest tests/test_ui/test_selenium.py::TestCreateAllEntityTypes::test_create_all_entities -v

test-export:
	uv run pytest tests/test_ui/test_selenium.py::TestExcelExport -v

test-validation:
	uv run pytest tests/test_ui/test_selenium.py::TestValidation -v

lint:
	uv run ruff check src tests

typecheck:
	uv run python -m mypy

format:
	uv run ruff format src tests
	uv run ruff check --fix src tests

stylesheet: ## Write each stylesheet part's content hash into its import in style.css
	uv run python scripts/stamp_stylesheet.py || true

docs:
	uv run python -m mkdocs serve --livereload

docs-build:
	uv run python -m mkdocs build

tutorial-screenshots: ## Walk the web-interface tutorials in Chrome and save their screenshots into docs/images/tutorials
	METASEED_TUTORIAL_SCREENSHOTS=$(CURDIR)/docs/images/tutorials uv run pytest -m selenium tests/test_ui -k tutorial_selenium -q

seek-tutorial-screenshots: ## Walk the SEEK tutorial against a throwaway SEEK (Docker) and save its screenshots into docs/images/tutorials
	SEEK_LIVE_TESTS="-m selenium tests/test_ui/test_publish_to_seek_tutorial_selenium.py" \
	METASEED_TUTORIAL_SCREENSHOTS=$(CURDIR)/docs/images/tutorials \
		packages/metaseed-seek/tests/seek_instance/run.sh

cli-reference:
	uv run python scripts/cli_reference.py

ui:
	uv run metaseed ui

dev:
	# --reload-dir scopes the watcher to the source. Without it uvicorn
	# watches the whole working tree, which here is 664 MB.
	uv run python -m uvicorn metaseed.ui.app:app --host 127.0.0.1 --port 8765 --reload --reload-dir src

clean:
	rm -rf .pytest_cache .coverage htmlcov site build dist *.egg-info
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
