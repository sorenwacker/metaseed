"""The draft store of metaseed's web interface: one draft, in the session (ADR 010)."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from metaseed.session.spec_builder import SpecBuilderState

if TYPE_CHECKING:
    from fastapi import Request

    from metaseed.session.state import AppState


class SessionDraftStore:
    """The one draft of the single-user interface, kept in its ``AppState``.

    It refuses nobody, and an edit is stored by marking it unsaved: the
    *Save* button writes the draft through ``SpecPersistence``.
    """

    def __init__(self, get_state: Callable[[], AppState]) -> None:
        """Keep the state's getter.

        Args:
            get_state: Returns the interface's ``AppState``.
        """
        self._get_state = get_state

    def state(self) -> SpecBuilderState:
        """The session's draft state, created on first use."""
        app_state = self._get_state()
        if app_state.spec_builder is None:
            app_state.spec_builder = SpecBuilderState()
        return app_state.spec_builder

    async def open(self, request: Request, *, for_edit: bool) -> SpecBuilderState:  # noqa: ARG002 - the session has one draft and one user, so neither argument selects or refuses anything
        """The session's draft, whatever the request."""
        return self.state()

    async def commit(self, request: Request, state: SpecBuilderState) -> None:  # noqa: ARG002 - the draft lives in the session, so nothing but the unsaved flag is stored
        """Mark the draft as changed since it was last saved."""
        state.mark_changed()
