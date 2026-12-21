"""Where the Spec Builder MCP tools keep the drafts they edit (ADR 011).

The tools are defined once, in :mod:`metaseed.agent.mcp.tools.spec_builder`, and
a host registers them with a :class:`SpecDraftStore` of its own: metaseed's MCP
server with :class:`SessionSpecDrafts`, which keeps drafts in the session's
``AppState``; metaseed-hub with a store on its draft table.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from metaseed.specs.builder import SpecBuilder

if TYPE_CHECKING:
    from metaseed.session.state import AppState
    from metaseed.specs.schema import ProfileSpec


@dataclass(frozen=True)
class DraftEntry:
    """One draft as ``list_spec_drafts`` reports it.

    Attributes:
        name: The specification's name.
        version: The specification's version.
        address: What a tool's ``draft`` argument takes to reach it.
    """

    name: str
    version: str
    address: str


@runtime_checkable
class SpecDraftStore(Protocol):
    """The drafts one caller may edit, as the host keeps them.

    Every method raises ``ValueError`` with a message for the caller when it
    refuses; the tools return that message as the call's error.
    """

    async def create(
        self,
        name: str,
        spec: ProfileSpec,
        *,
        template_source: tuple[str, str] | None = None,
    ) -> str:
        """Store ``spec`` as a new draft named ``name`` and return its address.

        Args:
            name: The draft's name, which ``spec`` already carries.
            spec: The new draft's specification.
            template_source: The profile and version it was cloned from, if any.
        """
        ...

    async def open(self, draft: str) -> SpecBuilder:
        """A builder over a copy of the specification ``draft`` addresses."""
        ...

    async def commit(self, draft: str, builder: SpecBuilder) -> str:
        """Store the edited copy as ``draft`` and return the draft's address now."""
        ...

    async def delete(self, draft: str) -> None:
        """Remove the draft ``draft`` addresses."""
        ...

    async def drafts(self) -> list[DraftEntry]:
        """The caller's drafts."""
        ...

    async def profile(self, profile: str, version: str) -> ProfileSpec:
        """A profile version the caller may clone, compare with or export."""
        ...


def load_profile(profile: str, version: str) -> ProfileSpec:
    """A built-in, plugin or user profile, as metaseed's own loader finds it.

    Raises:
        ValueError: If the profile or version cannot be loaded.
    """
    from metaseed.specs.loader import SpecLoader, SpecLoadError

    try:
        return SpecLoader(profile=profile).load_profile(
            version=version, profile=profile
        )
    except SpecLoadError as exc:
        raise ValueError(f"Cannot load profile {profile} v{version}: {exc}") from exc


class SessionSpecDrafts:
    """Drafts kept by name in one session's ``AppState``, until the session ends.

    A draft's address is its specification's name, so a rename moves it.
    """

    def __init__(self, state: AppState) -> None:
        self._drafts = state.spec_drafts

    def _spec(self, draft: str) -> ProfileSpec:
        try:
            return self._drafts[draft]
        except KeyError:
            raise ValueError(
                f"No draft named {draft!r}. Start one with spec_create, "
                "spec_clone or spec_import_yaml, or see list_spec_drafts."
            ) from None

    def _refuse_taken(self, name: str) -> None:
        if name in self._drafts:
            raise ValueError(f"A draft named {name!r} is already in progress")

    async def create(
        self,
        name: str,
        spec: ProfileSpec,
        *,
        template_source: tuple[str, str] | None = None,  # noqa: ARG002 - the session records no origin; the hub's store does
    ) -> str:
        self._refuse_taken(name)
        self._drafts[name] = spec
        return name

    async def open(self, draft: str) -> SpecBuilder:
        return SpecBuilder.from_spec(copy.deepcopy(self._spec(draft)))

    async def commit(self, draft: str, builder: SpecBuilder) -> str:
        self._spec(draft)
        name = builder.spec.name
        if name != draft:
            self._refuse_taken(name)
            del self._drafts[draft]
        self._drafts[name] = builder.spec
        return name

    async def delete(self, draft: str) -> None:
        self._spec(draft)
        del self._drafts[draft]

    async def drafts(self) -> list[DraftEntry]:
        return [
            DraftEntry(name=spec.name, version=spec.version, address=address)
            for address, spec in self._drafts.items()
        ]

    async def profile(self, profile: str, version: str) -> ProfileSpec:
        return load_profile(profile, version)
