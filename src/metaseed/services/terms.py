"""Where a term is looked up, and in what order.

OLS4 is the default and covers most of what the shipped profiles name. It is
not the only place a term can live: it hosts ``to`` but not ``co_321``, which
MIAPPE names beside it, a consortium's own list exists nowhere public, and a
laptop in a glasshouse has no network at all.

So OLS is one adapter among several, and the application asks a router rather
than a service. The router's rule is that a source claiming an ontology is
authoritative for it — a term missing from a vocabulary we hold is missing, and
falling through to a public service would silently widen a list somebody
narrowed on purpose. When nobody can say — every source unreachable rather than
answering — the router raises ``TermSourceUnavailableError`` instead of
returning ``None``, because ``None`` means *asked, and it is not there*; the
check turns that into *not checked* rather than invalid.

See ``docs/architecture/term-sources.md``.
"""

from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass, field
from typing import Any, NoReturn

from metaseed.services.term_check import (
    _MATERIALISATION_ORDER,
    Materialisation,
    SourceCapabilities,
    TermSourceUnavailableError,
    log_source_failure,
)

logger = logging.getLogger(__name__)

#: Directory of local vocabulary files loaded at first use. Unset means OLS
#: alone, which is the behaviour that existed before local vocabularies.
VOCABULARY_DIR_ENV = "METASEED_VOCABULARIES"


@dataclass(frozen=True)
class TermHit:
    """One search result, whichever source produced it.

    Attributes:
        id: The term identifier as the source writes it.
        label: Its human-readable name.
        ontology: The ontology it belongs to, where the source says.
        description: A definition, where the source has one.
        source: Which adapter answered, so a local addition is distinguishable
            from a public term in a picker.
    """

    id: str
    label: str = ""
    ontology: str | None = None
    description: str | None = None
    iri: str | None = None
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        """The shape the pickers consume."""
        return {
            "value": self.id,
            "label": self.label,
            "ontology": self.ontology,
            "description": self.description,
            "source": self.source,
        }


def _capabilities_of(source: object) -> SourceCapabilities:
    """What a source declares, or the defaults when it declares nothing."""
    asks = getattr(source, "capabilities", None)
    if callable(asks):
        try:
            declared = asks()
        except Exception as exc:  # noqa: BLE001 - a plugin's source may raise anything; logged
            log_source_failure(
                logger,
                exc,
                "term source %s failed to describe itself",
                type(source).__name__,
            )
            declared = None
        if isinstance(declared, SourceCapabilities):
            return (
                declared
                if declared.name
                else SourceCapabilities(
                    name=type(source).__name__,
                    interactive=declared.interactive,
                    materialisation=declared.materialisation,
                    note=declared.note,
                )
            )
    return SourceCapabilities(name=type(source).__name__)


def _owns(source: object, ontology_id: str | None) -> bool:
    """Whether ``source`` claims to carry ``ontology_id``.

    Only an explicit ``True`` counts. A source that cannot say — an outage, an
    adapter that does not implement the question — has not claimed anything,
    and must not be treated as the last word on a term.
    """
    if not ontology_id:
        return False
    asks = getattr(source, "has_ontology_sync", None)
    if not callable(asks):
        return False
    try:
        return asks(ontology_id) is True
    except Exception as exc:  # noqa: BLE001 - a plugin's source may raise anything; logged
        log_source_failure(
            logger,
            exc,
            "term source %s failed to say whether it holds %s",
            type(source).__name__,
            ontology_id,
        )
        return False


def _as_hit(result: object, source_name: str) -> TermHit:
    """Normalise whatever an adapter returns into a :class:`TermHit`."""
    term_id = getattr(result, "term_id", None) or getattr(result, "id", "")
    return TermHit(
        id=str(term_id),
        label=str(getattr(result, "label", "") or ""),
        ontology=getattr(result, "ontology", None),
        description=getattr(result, "description", None),
        iri=getattr(result, "iri", None),
        # A result that names its own origin — the file a local term came from —
        # says more than the adapter's class name, so it wins.
        source=str(getattr(result, "source", "") or source_name),
    )


@dataclass
class TermRouter:
    """Several term sources asked as one, in order.

    Implements :class:`~metaseed.services.term_check.TermSource` itself, so a
    router can be handed anywhere a single source is expected — including to
    another router.
    """

    sources: list[Any] = field(default_factory=list)

    def get_term_sync(self, term_id: str) -> object | None:
        """The term from the first source that has it, or ``None``.

        The first source claiming the term's ontology answers alone: if it
        says the term is not there, the term is not in that vocabulary, and
        asking anything else afterwards would answer about a different one.
        Later claimants do not get a say — two sources holding the same
        ontology is exactly the case where order has to decide.

        That applies to an answer, not to a failure. A claimant that could not
        be reached has not spoken, so the remaining sources are asked.

        Raises:
            TermSourceUnavailableError: No source answered and at least one
                could not be asked. Returning ``None`` would say the term does
                not exist, which is a verdict on the user's data that an
                outage does not support.
        """
        from metaseed.services.term_check import ontology_of

        prefix = ontology_of(term_id)
        owner = next((s for s in self.sources if _owns(s, prefix)), None)
        ordered = (
            [owner, *(s for s in self.sources if s is not owner)]
            if owner is not None
            else list(self.sources)
        )

        unreachable = False
        for source in ordered:
            try:
                term: object | None = source.get_term_sync(term_id)
            except Exception as exc:  # noqa: BLE001 - a plugin's source may raise anything; logged
                # Logged rather than swallowed: a source that always fails is a
                # misconfiguration, and silence is how it survives.
                log_source_failure(
                    logger,
                    exc,
                    "term source %s failed on %s",
                    type(source).__name__,
                    term_id,
                )
                unreachable = True
                continue
            if term is not None:
                return term
            if source is owner:
                return None

        if unreachable:
            raise TermSourceUnavailableError(
                f"no term source could be asked about {term_id}"
            )
        return None

    def describe(self) -> list[SourceCapabilities]:
        """What each source says about itself, in the order they are asked.

        A source that declares nothing is reported as the defaults rather than
        omitted: a consumer choosing where to send a typeahead needs the whole
        list, and an adapter written before capabilities existed is still one
        of the sources answering.
        """
        return [_capabilities_of(source) for source in self.sources]

    def not_interactive(self) -> list[str]:
        """The sources a typeahead leaves out, by name.

        For reporting: a shorter list of results is indistinguishable from
        there being less to find, so a consumer that skipped a source has to be
        able to say which (#247).
        """
        return [c.name for c in self.describe() if not c.interactive]

    def cannot_restrict(self, within: str | None) -> list[str]:
        """The sources a branch-scoped search leaves out, by name.

        The same reporting rule as :meth:`not_interactive`, for the other way
        a source is skipped: no local vocabulary implements ``within``, so a
        branch-scoped picker silently excluded every local source and nothing
        could say so.
        """
        if not within:
            return []
        import inspect

        left_out = []
        for source in self.sources:
            searches = getattr(source, "search_sync", None)
            if not callable(searches):
                continue
            try:
                inspect.signature(searches).bind("q", None, 1, within=within)
            except (TypeError, ValueError):
                left_out.append(_capabilities_of(source).name)
        return left_out

    def list_ontologies_sync(self, limit: int = 50) -> list[dict[str, Any]]:
        """The ontologies the first source that can list them offers.

        Raises:
            LookupError: If no configured source can list ontologies.
            TermSourceUnavailableError: If that source failed, whatever it
                raised: a listing nobody could get is "not checked", as a
                lookup or a search nobody could make is (#704).
        """
        for source in self.sources:
            lister = getattr(source, "list_ontologies_sync", None)
            if lister is None:
                continue
            try:
                listed: list[dict[str, Any]] = lister(limit=limit)
            except TermSourceUnavailableError:
                raise
            except Exception as exc:
                log_source_failure(
                    logger,
                    exc,
                    "term source %s failed listing ontologies",
                    type(source).__name__,
                )
                raise TermSourceUnavailableError(
                    f"{type(source).__name__} could not list ontologies: {exc}"
                ) from exc
            return listed
        raise LookupError("No configured term source can list ontologies")

    def capabilities(self) -> SourceCapabilities:
        """What the router as a whole can do.

        Interactive when any source is -- a picker can still be served. The
        cost is the worst case it holds, because a consumer deciding whether to
        materialise needs that rather than an average.
        """
        declared = self.describe()
        worst = Materialisation.NONE
        for capability in declared:
            if _MATERIALISATION_ORDER.index(
                capability.materialisation
            ) > _MATERIALISATION_ORDER.index(worst):
                worst = capability.materialisation
        return SourceCapabilities(
            name="router",
            interactive=any(c.interactive for c in declared),
            materialisation=worst if declared else Materialisation.UNKNOWN,
        )

    def is_within_sync(self, term_id: str, ancestor: str) -> bool | None:
        """Whether a source that can see the hierarchy places the term beneath it.

        The same rule as :meth:`get_term_sync`: a source claiming the term's
        ontology answers alone, because a vocabulary someone narrowed on
        purpose must not be widened by a public service that happens to know
        the same identifier. A source with no hierarchy is skipped rather than
        allowed to answer ``False`` -- it has not looked -- and when nobody can
        say the answer is ``None``, reported as *not checked*.
        """
        from metaseed.services.term_check import ontology_of

        prefix = ontology_of(term_id)
        owner = next((s for s in self.sources if _owns(s, prefix)), None)
        for source in [owner] if owner is not None else self.sources:
            asks = getattr(source, "is_within_sync", None)
            if not callable(asks):
                continue
            try:
                answer: bool | None = asks(term_id, ancestor)
            except Exception as exc:  # noqa: BLE001 - a plugin's source may raise anything; logged
                log_source_failure(
                    logger,
                    exc,
                    "term source %s failed placing %s under %s",
                    type(source).__name__,
                    term_id,
                    ancestor,
                )
                continue
            if answer is not None:
                return answer
        return None

    def has_ontology_sync(self, ontology_id: str) -> bool | None:
        """Whether any source carries the ontology.

        ``False`` only when every source said so plainly. If any could not
        answer, the honest result is ``None``: we do not know.
        """
        unknown = False
        for source in self.sources:
            asks = getattr(source, "has_ontology_sync", None)
            if not callable(asks):
                continue
            try:
                answer = asks(ontology_id)
            except Exception as exc:  # noqa: BLE001 - a plugin's source may raise anything; logged
                log_source_failure(
                    logger,
                    exc,
                    "term source %s failed to say whether it holds %s",
                    type(source).__name__,
                    ontology_id,
                )
                unknown = True
                continue
            if answer is True:
                return True
            if answer is None:
                unknown = True
        if unknown:
            return None
        return False if self.sources else None

    def search_sync(
        self,
        query: str,
        ontology: str | None = None,
        limit: int = 20,
        within: str | None = None,
        interactive: bool = False,
    ) -> list[TermHit]:
        """Search every source that can search, nearest first.

        Local results come first because they are the ones a public service
        cannot offer at all. Duplicates are dropped by term id, keeping the
        earlier — and therefore more local — answer.

        Args:
            query: What the person typed.
            ontology: Restrict to this ontology.
            limit: Most results to return.
            within: Restrict to terms beneath this one. A source that cannot
                honour a subtree is **skipped** rather than allowed to answer
                unrestricted: offering the whole ontology to a column that asked
                for one branch of it is the thing the restriction exists to
                prevent.
            interactive: Whether the answer is wanted inside a typeahead's
                budget. A source that declares it cannot serve one is left out
                — 51 seconds is not slow for a picker, it is unusable — and
                :meth:`not_interactive` names what was left out, because a
                shorter list looks exactly like there being less to find
                (#247). Validation asks with this off: a slow source is still
                the right source to ask whether a term exists.

        Raises:
            TermSourceUnavailableError: If no hit was found and at least one
                source could not be searched: an empty list would claim that
                nothing matches.
        """
        hits: list[TermHit] = []
        seen: set[str] = set()
        unreachable: list[str] = []
        for source in self.sources:
            searches = getattr(source, "search_sync", None)
            if not callable(searches):
                continue
            if interactive and not _capabilities_of(source).interactive:
                logger.debug(
                    "term source %s does not serve interactive lookup; skipped",
                    type(source).__name__,
                )
                continue
            try:
                if within:
                    results = self._search_within(
                        searches, query, ontology, limit, within
                    )
                    if results is None:
                        logger.debug(
                            "term source %s cannot restrict to a branch; skipped",
                            type(source).__name__,
                        )
                        continue
                else:
                    results = searches(query, ontology, limit)
            except Exception as exc:  # noqa: BLE001 - a plugin's source may raise anything; logged
                log_source_failure(
                    logger,
                    exc,
                    "term source %s failed searching %r",
                    type(source).__name__,
                    query,
                )
                unreachable.append(f"{type(source).__name__}: {exc}")
                continue
            for result in results or []:
                hit = _as_hit(result, type(source).__name__)
                if not hit.id or hit.id in seen:
                    continue
                seen.add(hit.id)
                hits.append(hit)
                if len(hits) >= limit:
                    return hits
        if unreachable and not hits:
            raise TermSourceUnavailableError(
                f"no term source could be searched for {query!r} "
                f"({'; '.join(unreachable)})"
            )
        return hits

    @staticmethod
    def _search_within(
        searches: Any, query: str, ontology: str | None, limit: int, within: str
    ) -> list[Any] | None:
        """Search with a subtree restriction, or ``None`` if unsupported.

        Duck-typed rather than declared on the protocol: an adapter written
        before branches existed keeps working, and simply does not answer
        branch-scoped queries.
        """
        import inspect

        # Asked of the signature, not of a raised TypeError: catching the
        # exception also swallowed a TypeError raised INSIDE a supporting
        # adapter, reporting a real bug as "this source cannot restrict to a
        # branch" and silently widening the search.
        try:
            inspect.signature(searches).bind(query, ontology, limit, within=within)
        except (TypeError, ValueError):
            return None
        return list(searches(query, ontology, limit, within=within))

    async def get_term(self, term_id: str) -> object | None:
        """:meth:`get_term_sync` off the event loop.

        Adapters are synchronous by contract — the simplest ones are a dict in
        a file — so an async caller must not resolve a term inline: one
        unreachable service would stall every other request in the process.
        """
        import anyio.to_thread

        return await anyio.to_thread.run_sync(self.get_term_sync, term_id)

    async def search(
        self,
        query: str,
        ontology: str | None = None,
        limit: int = 20,
        within: str | None = None,
        interactive: bool = False,
    ) -> list[TermHit]:
        """:meth:`search_sync` off the event loop."""
        from functools import partial

        import anyio.to_thread

        return await anyio.to_thread.run_sync(
            partial(self.search_sync, query, ontology, limit, within, interactive)
        )


class _UnloadedSources:
    """Stands in for term sources whose configuration could not be loaded.

    Every question is answered "could not be asked", so each value is reported
    not checked. OLS is not asked in their place: a local vocabulary may narrow
    a public ontology, and the public one would widen it again.
    """

    def __init__(self, reason: str) -> None:
        self._reason = reason

    def _unavailable(self, *_args: object, **_kwargs: object) -> NoReturn:
        raise TermSourceUnavailableError(
            f"the term sources could not be loaded ({self._reason})"
        )

    get_term_sync = _unavailable
    has_ontology_sync = _unavailable
    is_within_sync = _unavailable
    search_sync = _unavailable
    list_ontologies_sync = _unavailable


@dataclass
class _ConfiguredSources:
    """The router this process asks, built on first use.

    A holder rather than a module global, so binding it is an attribute write.
    Process scope is the scope of what configures it: ``METASEED_VOCABULARIES``
    and ``METASEED_OLS_BASE_URL`` are read once, and the OLS client's cache and
    rate limiter must cover every request the process makes. A context
    variable here was rebuilt on every web request (#697).
    """

    router: TermRouter | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)


_configured = _ConfiguredSources()


def _configured_sources() -> list[Any]:
    """Local vocabularies if any are configured, then OLS.

    Ordering is the whole configuration: local first means offline work
    resolves without a network round trip, and a vocabulary held locally
    answers for itself rather than being second-guessed by a public service.

    Raises:
        ValueError: If a vocabulary file or an OLS setting cannot be read.
    """
    from metaseed.services.local_terms import VocabularyStore
    from metaseed.services.ontology import get_ontology_service

    sources: list[Any] = []
    directory = os.environ.get(VOCABULARY_DIR_ENV, "").strip()
    if directory:
        store = VocabularyStore.from_directory(directory)
        if store.vocabularies:
            sources.append(store)
    sources.append(get_ontology_service())
    return sources


def _configured_router() -> TermRouter:
    """The router over the configured sources, or one that reports why there is none."""
    try:
        return TermRouter(sources=_configured_sources())
    except ValueError as exc:
        # A configuration mistake, not a verdict on anyone's values: said once
        # here, and every check reports "not checked" until it is fixed.
        logger.error("%s; terms are not checked until it is fixed", exc)  # noqa: TRY400 - the message names the file or setting; a traceback points at the loader
        return TermRouter(sources=[_UnloadedSources(str(exc))])


def get_term_source() -> TermRouter:
    """The term sources this process is configured with.

    Called where an application is composed (the web app, the MCP context, a
    command) and by the library entry points; everything else is handed the
    router by its caller. Built once per process, so the OLS cache and rate
    limit apply to all of it.
    """
    with _configured.lock:
        if _configured.router is None:
            _configured.router = _configured_router()
        return _configured.router


def reset_term_sources() -> None:
    """Forget the configured router, so the next call reads the configuration again."""
    with _configured.lock:
        _configured.router = None
