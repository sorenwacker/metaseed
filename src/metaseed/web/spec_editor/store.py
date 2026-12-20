"""The port through which a host supplies the draft a request edits (ADR 010)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from fastapi import Request

    from metaseed.session.spec_builder import SpecBuilderState


@runtime_checkable
class DraftStore(Protocol):
    """Where the drafts the Spec Builder editor edits live, and who may change them.

    metaseed's web interface keeps one draft in its session
    (``metaseed.ui.spec_builder.store.SessionDraftStore``); metaseed-hub keeps
    one per row of its draft table and checks the account's role on it.
    """

    async def open(self, request: Request, *, for_edit: bool) -> SpecBuilderState:
        """The state ``request`` reads or edits.

        Args:
            request: The request, from which the host reads what identifies
                the draft (a path parameter, the session).
            for_edit: Whether the request changes the draft, so a host can
                refuse someone who may only read it.

        Raises:
            HTTPException: 404 for a draft that does not exist, 403 for one
                the caller may not open, or may not change when ``for_edit``.
        """
        ...

    async def commit(self, request: Request, state: SpecBuilderState) -> None:
        """Store an edit that is already applied to ``state``.

        The router does not catch what this raises, so a host's exception
        handlers render its refusals (a conflicting write, a specification
        that does not load back).
        """
        ...
