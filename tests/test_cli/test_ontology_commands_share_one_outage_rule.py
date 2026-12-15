"""Every `metaseed ontology` lookup reports an outage the same way (#704).

`search` and `suggest` exited with code 4 when no term source could be asked;
`term` exited with code 2, telling a script the term id was wrong; `list`
printed `checked: false` and exited with code 0. One rule, three answers. The
router's listing also let a source's own exception through where its lookup
and search turn any source failure into `TermSourceUnavailableError`.
"""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from metaseed.cli.app import app
from metaseed.cli.output import ExitCode
from metaseed.services.term_check import TermSourceUnavailableError
from metaseed.services.terms import TermRouter


class _Unreachable:
    """A source whose service does not answer, raising what a plugin might."""

    def get_term_sync(self, term_id: str) -> None:
        raise ConnectionError("the ontology service did not answer")

    def search_sync(self, query: str, ontology: str | None = None, limit: int = 10):
        raise ConnectionError("the ontology service did not answer")

    def list_ontologies_sync(self, limit: int = 50) -> list[dict[str, str]]:
        raise ConnectionError("the ontology service did not answer")


@pytest.mark.parametrize(
    "arguments",
    [
        ["ontology", "term", "PO:0007113"],
        ["ontology", "search", "leaf"],
        ["ontology", "suggest", "leaf"],
        ["ontology", "list"],
    ],
    ids=["term", "search", "suggest", "list"],
)
def test_an_outage_exits_unavailable(arguments, term_sources) -> None:
    term_sources(_Unreachable())

    result = CliRunner().invoke(app, arguments)

    assert result.exit_code == ExitCode.UNAVAILABLE, result.output


def test_the_router_reports_a_failing_listing_as_unavailable() -> None:
    with pytest.raises(TermSourceUnavailableError):
        TermRouter([_Unreachable()]).list_ontologies_sync()


def test_no_command_reads_any_failure_as_bad_input() -> None:
    """A catch-all is how `term` came to call an outage a wrong term id."""
    from pathlib import Path

    import metaseed.cli.commands.ontology as commands

    assert "except Exception" not in Path(commands.__file__).read_text()
