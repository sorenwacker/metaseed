# Contributing to Metaseed

Thank you for your interest in contributing to Metaseed. This document provides guidelines for contributing.

## Development Setup

### Prerequisites

- Python 3.11 or higher
- [uv](https://github.com/astral-sh/uv) for dependency management

### Setup

```bash
# Clone the repository
git clone https://github.com/sorenwacker/metaseed.git
cd metaseed

# Install dependencies
uv sync

# Install pre-commit hooks
uv run pre-commit install
```

### Running the Application

```bash
# Start the web UI
make dev

# Start documentation server
make docs
```

## Code Style

- **Formatter**: ruff (enforced by pre-commit)
- **Linter**: ruff
- **Type hints**: Required for all public functions
- **Docstrings**: Google style
- **Max file length**: 1000 lines per source file (Python, stylesheet, script, template), in the core and in every plugin package under `packages/` (`tests/test_source_files_stay_within_the_size_limit.py`). The one exception is `ui/static/css/style.css`, capped at its current length until it is split (#632). Profile specifications are data, not code, and are not counted.
- **Lint exceptions**: a rule is switched off only where it cannot be followed, and the place says why. An inline suppression names the rule and the reason on the same line (`# noqa: BLE001 - importers are plugins that may raise anything`); a rule ignored in `pyproject.toml` carries its reason in the comment beside it and must still hide at least one hit, or it is removed. `tests/test_lint_exceptions_state_a_reason.py` enforces both (#626).
- **No `assert` in library code**: `python -O` removes it, so a check that must hold is an `if` that raises, or a type that carries the guarantee (a parameter that cannot be `None`, a `TypeGuard`). Tests assert freely. ruff's `S101` enforces it outside the tests (#626).
- **Paths**: `pathlib` in source, tests and scripts (`Path.open`, `Path.read_text`, `Path.parent`), never `os.path` or a bare `open()`. ruff's `PTH` rules enforce it with no exemption (#624).
- **Exceptions**: library code catches the exceptions it expects. Catching every exception (`except Exception`) belongs at a boundary, where any failure has to become a message: an MCP tool (`agent/mcp/tools/`), a web route (`ui/routes/`, the SEEK plugin's `seek/ui/`) or a CLI command (`cli/commands/`). Elsewhere a blind catch is allowed only where the code cannot know what may be raised, such as a call into a plugin or another service, and then it reports the failure (an error in the result, a log entry with the traceback, or a *not checked* verdict) and carries `# noqa: BLE001` with the reason. ruff's `BLE` rule enforces this outside the boundary modules (#620).

### Pre-commit Hooks

The repository uses pre-commit hooks to enforce code quality:

```bash
# Run hooks manually
uv run pre-commit run --all-files
```

## Testing

All changes must include tests. We use pytest.

```bash
# Run all tests
uv run pytest

# Run specific test file
uv run pytest tests/test_validators/test_rules.py

# Run with coverage
uv run pytest --cov=metaseed
```

### Test Guidelines

- Write unit tests for new functionality
- Update existing tests when modifying behavior
- Aim for meaningful coverage, not 100%

## Pull Request Process

1. **Fork** the repository
2. **Create a branch** from `main` with a descriptive name
3. **Make changes** following the code style guidelines
4. **Write tests** for new functionality
5. **Run tests** locally to ensure they pass
6. **Commit** with clear, concise messages
7. **Push** to your fork
8. **Open a PR** against `main`

### PR Requirements

- All tests pass
- Pre-commit hooks pass
- Clear description of changes
- Link to related issues (if applicable)

### Commit Messages

- Use present tense ("Add feature" not "Added feature")
- Keep the first line under 72 characters
- Reference issues when relevant

## Reporting Issues

### Bug Reports

Include:
- Steps to reproduce
- Expected behavior
- Actual behavior
- Python version and OS
- Relevant error messages

### Feature Requests

Include:
- Use case description
- Proposed solution (if any)
- Alternatives considered

## Documentation

Documentation lives in `docs/` and uses MkDocs with Material theme.

```bash
# Preview docs locally
make docs
```

When adding features:
- Update relevant documentation
- Add docstrings to new functions/classes
- Include examples where helpful

## Questions

Open an issue for questions about contributing or the codebase.
