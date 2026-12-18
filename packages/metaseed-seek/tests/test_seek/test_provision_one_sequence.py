"""The terminal and the SEEK page provision through one function (#805).

``metaseed seek provision`` built its plan without a term source while the
page passed the configured one, so a terminal run created vocabularies whose
terms carry no ontology IRI, and a later run from the page reused them as they
were (review R017). See docs/guides/seek-export.md (the *Set up Sample Types*
paragraph).
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

import metaseed.seek.cli as seek_cli
from metaseed.cli import app

from .test_provision import _FakeSeek, _profile, _StubOntology


class _ConfiguredSource:
    """A configured term source that knows every label, under an id of its own.

    The router keeps only hits that carry a term id.
    """

    def search_sync(
        self, query: str, ontology: str | None = None, limit: int = 20
    ) -> list[Any]:
        return [
            type(
                "R",
                (),
                {"id": f"X:{query}", "label": query, "iri": f"http://x/{query}"},
            )()
        ]


def _created_terms(seek: _FakeSeek) -> list[dict[str, Any]]:
    (cv,) = [kwargs for kind, kwargs in seek.calls if kind == "create_cv"]
    return list(cv["terms"])


def test_the_function_enriches_terms_from_the_given_source() -> None:
    from metaseed.seek.provision import provision_profile

    seek = _FakeSeek(existing_cvs={}, existing_sample_types={})

    provision_profile(seek, _profile(), project_id="1", term_source=_StubOntology())  # type: ignore[arg-type]

    assert [t["iri"] for t in _created_terms(seek)] == [
        "http://x/human",
        "http://x/mouse",
    ]


def test_the_cli_enriches_terms_from_the_configured_sources(
    monkeypatch: pytest.MonkeyPatch, term_sources: Any
) -> None:
    term_sources(_ConfiguredSource())
    seek = _FakeSeek(existing_cvs={}, existing_sample_types={})
    monkeypatch.setattr(seek_cli, "_client", lambda: seek)
    monkeypatch.setattr(seek_cli, "load_profile_spec", lambda *_: _profile())

    result = CliRunner().invoke(app, ["seek", "provision", "--project", "1"])

    assert result.exit_code == 0, result.output
    assert [t["iri"] for t in _created_terms(seek)] == [
        "http://x/human",
        "http://x/mouse",
    ]


_SRC = Path(__file__).resolve().parents[2] / "src" / "metaseed" / "seek"


def _callers(name: str) -> list[str]:
    """``module.function`` of every call to ``name`` in the plugin's source."""
    return sorted(
        f"{path.relative_to(_SRC).with_suffix('').as_posix()}.{func.name}"
        for path in _SRC.rglob("*.py")
        for func in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(func, ast.FunctionDef | ast.AsyncFunctionDef)
        for node in ast.walk(func)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", getattr(node.func, "attr", None)) == name
    )


def test_only_the_shared_function_provisions_an_instance() -> None:
    # A second sequence is how the terminal came to provision without IRIs.
    assert _callers("execute_provisioning_plan") == ["provision.provision_profile"]


def test_a_plan_without_a_term_source_is_built_only_for_the_preview() -> None:
    # The preview renders the plan without a network round trip per term and
    # writes nothing; every plan that reaches an instance is built in
    # provision_profile with the caller's term source.
    callers = _callers("build_provisioning_plan")
    assert [c for c in callers if not c.startswith("preview.")] == [
        "provision.provision_profile"
    ]


class _Instance:
    """A SEEK instance whose first project is 7."""

    def default_project_id(self) -> str:
        return "7"


@pytest.mark.parametrize(
    ("requested", "configured", "expected"),
    [
        ("3", "5", "3"),
        (None, "5", "5"),
        ("", "5", "5"),
        (None, None, "7"),
        ("", "", "7"),
    ],
)
def test_the_target_project_is_the_given_then_the_saved_then_the_first(
    requested: str | None, configured: str | None, expected: str
) -> None:
    from metaseed.seek import target_project_id

    assert (
        target_project_id(_Instance(), requested=requested, configured=configured)
        == expected
    )


def test_only_the_shared_function_falls_back_to_the_first_project() -> None:
    # The CLI and the page each wrote the rule out, twice apiece (#805).
    assert _callers("default_project_id") == ["client.target_project_id"]
