"""`metaseed ontology` — looking terms up and checking the ones a dataset uses.

Every command goes through :func:`metaseed.services.terms.get_term_source`, the
router the web interface and the MCP tools use, so a term found here is the term
they find: local vocabularies first, then the configured lookup service.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, Annotated

import typer

from metaseed.cli.output import ExitCode, echo_error
from metaseed.cli.workspace import emit, open_dataset

if TYPE_CHECKING:
    from collections.abc import Iterator

app = typer.Typer(name="ontology", no_args_is_help=True, help="Ontology terms.")


@contextmanager
def _asking_the_sources(not_answered: str) -> Iterator[None]:
    """The one rule for what a term-source failure means to a script (#704).

    No source could be asked: exit 4, which says nothing about the input. No
    source can answer this kind of question at all: exit 3, the configuration.
    Anything else is a fault in metaseed or a plugin, not in what the user
    typed, so it is not caught and read as bad input.

    Args:
        not_answered: What to call an outage, e.g. ``"Not searched"``.
    """
    from metaseed.services.term_check import TermSourceUnavailableError

    try:
        yield
    except TermSourceUnavailableError as exc:
        echo_error(f"{not_answered}: {exc}")
        raise typer.Exit(ExitCode.UNAVAILABLE) from exc
    except LookupError as exc:
        echo_error(str(exc))
        raise typer.Exit(ExitCode.CONFIG_ERROR) from exc


@app.command("search")
def search(
    query: Annotated[str, typer.Argument(help="What to search for")],
    ontology: Annotated[
        str | None, typer.Option("--ontology", "-o", help="Restrict to one")
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", "-n", help="Most terms to return")
    ] = 10,
) -> None:
    """Search the ontologies for a term."""
    from metaseed.services.terms import get_term_source

    with _asking_the_sources("Not searched"):
        results = get_term_source().search_sync(query, ontology=ontology, limit=limit)
    emit([term.__dict__ if hasattr(term, "__dict__") else term for term in results])


@app.command("term")
def term(
    term_id: Annotated[str, typer.Argument(help="Term id, e.g. PO:0007113")],
) -> None:
    """Look one term up by its identifier."""
    from metaseed.services.terms import get_term_source

    with _asking_the_sources(f"'{term_id}' not checked"):
        found = get_term_source().get_term_sync(term_id)
    if found is None:
        echo_error(f"No term '{term_id}'.")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    emit(found.__dict__ if hasattr(found, "__dict__") else found)


@app.command("suggest")
def suggest(
    text: Annotated[str, typer.Argument(help="The value to find a term for")],
    ontology: Annotated[
        str | None, typer.Option("--ontology", "-o", help="Restrict to one")
    ] = None,
    limit: Annotated[
        int, typer.Option("--limit", "-n", help="Most terms to return")
    ] = 5,
) -> None:
    """Suggest terms for a free-text value."""
    from metaseed.services.terms import get_term_source

    with _asking_the_sources("Not searched"):
        results = get_term_source().search_sync(text, ontology=ontology, limit=limit)
    emit([term.__dict__ if hasattr(term, "__dict__") else term for term in results])


@app.command("list")
def list_ontologies(
    limit: Annotated[
        int, typer.Option("--limit", "-n", help="Most ontologies to return")
    ] = 50,
) -> None:
    """List the ontologies the lookup service offers."""
    from metaseed.services.terms import get_term_source

    with _asking_the_sources("Ontologies not listed"):
        listed = get_term_source().list_ontologies_sync(limit=limit)
    emit(listed)


@app.command("validate")
def validate_terms(
    dataset: Annotated[str, typer.Argument(help="Dataset name")],
) -> None:
    """Check every value in a dataset's ontology_term fields.

    Each value is checked against the ontologies its field declares. Exits
    with status 1 when a value is demonstrably wrong. A term source that cannot
    be reached is reported as *not checked* and does not fail the command:
    someone else's downtime must not invalidate the data.
    """
    from metaseed.services.term_check import check_entity_terms
    from metaseed.services.terms import get_term_source

    source = get_term_source()
    client, _data = open_dataset(dataset)
    checked: list[dict[str, object]] = []
    wrong = False
    profile = client.profile_spec
    for entity in client.serialize()["entities"]:
        entity_type = str(entity.get("_type", "?"))
        entity_spec = profile.entities.get(entity_type)
        if entity_spec is None:
            continue
        for field_name, verdict in check_entity_terms(
            entity_spec.fields, entity, source
        ).items():
            wrong = wrong or verdict.is_problem
            checked.append(
                {
                    "entity": entity_type,
                    "field": field_name,
                    "term": entity.get(field_name),
                    "outcome": verdict.outcome.value,
                    "message": verdict.message,
                }
            )
    emit({"dataset": dataset, "terms": checked})
    if wrong:
        raise typer.Exit(ExitCode.VALIDATION_ERROR)
