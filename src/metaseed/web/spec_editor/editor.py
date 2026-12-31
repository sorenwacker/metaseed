"""What every editing route shares: the store, the copy it edits, the page context.

The editing routes were registered with a ``get_builder_state`` callable that
took no request, so a host could not tell one draft from another, store an
edit, or refuse a viewer (#857). Each route now opens its state through the
host's :class:`~metaseed.web.spec_editor.store.DraftStore`, edits a copy, and
commits it.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from fastapi import HTTPException

from metaseed.specs.builder import SpecBuilder
from metaseed.specs.naming import PROFILE_NAME_PATTERN
from metaseed.specs.schema import ISA_TAGS, SEEK_ROLES, FieldType
from metaseed.specs.versioning import PROFILE_VERSION_PATTERN

from .diagram import diagram_entities

if TYPE_CHECKING:
    from fastapi import Request
    from fastapi.responses import HTMLResponse
    from fastapi.templating import Jinja2Templates

    from metaseed.session.spec_builder import SpecBuilderState
    from metaseed.specs.schema import EntityDefSpec, ProfileSpec

    from .store import DraftStore

#: Methods that read; every other one asks the store for a draft to edit.
_READ_METHODS = frozenset({"GET", "HEAD"})


def editor_url(request: Request, prefix: str) -> str:
    """Where the editor mounted at ``prefix`` edits the draft ``request`` names.

    The mount's root path, then ``prefix`` with its path parameters filled
    from the request. The router's templates post to it, and a host's page
    around them asks it with the prefix it mounted the router at, so the two
    cannot address different places.

    Args:
        request: A request to the editor or to the host's page, whose path
            parameters fill those of ``prefix``.
        prefix: The prefix given to ``create_spec_editor_router``.

    Returns:
        The address, without a trailing slash.
    """
    root = str(request.scope.get("root_path", "")).rstrip("/")
    return root + prefix.format(**request.path_params)


def page_context(
    request: Request, prefix: str, state: SpecBuilderState, *, static_url: str
) -> dict[str, Any]:
    """What a page that holds the editor's frame renders with (ADR 012).

    ``spec_builder/frame.html`` reads it: ``editor_frame`` the specification,
    the clone source and the addresses, ``editor_scripts`` the diagram data,
    the field types and the addresses. The diagram data is what the refresh
    route returns, so the page and a refresh draw the same entities.

    Args:
        request: The request for the host's page.
        prefix: The prefix the host mounted the editor's router at.
        state: The draft the page shows; its specification must be set.
        static_url: Where the host serves metaseed's static files
            (``metaseed.ui_assets.STATIC_DIR``), without a trailing slash.

    Returns:
        ``spec``, ``diagram``, ``field_types``, ``template_source``,
        ``editing_entity``, ``has_unsaved_changes``, ``editor_url`` and
        ``static_url``.
    """
    spec = spec_in_progress(state)
    return {
        "spec": spec,
        "diagram": diagram_entities(spec),
        "field_types": [t.value for t in FieldType],
        "template_source": state.template_source,
        "editing_entity": state.editing_entity,
        "has_unsaved_changes": state.has_unsaved_changes,
        "editor_url": editor_url(request, prefix),
        "static_url": static_url,
    }


def spec_in_progress(builder: SpecBuilderState) -> ProfileSpec:
    """The spec being edited, or 400 if none is in progress."""
    if builder.spec is None:
        raise HTTPException(status_code=400, detail="No spec in progress")
    return builder.spec


def require_entity(builder: SpecBuilderState, name: str) -> EntityDefSpec:
    """The named entity, or 404."""
    spec = spec_in_progress(builder)
    if name not in spec.entities:
        raise HTTPException(status_code=404, detail=f"Entity '{name}' not found")
    return spec.entities[name]


@dataclass(frozen=True)
class Editor:
    """The templates, the host's store and the prefix the routes are mounted under."""

    templates: Jinja2Templates
    store: DraftStore
    prefix: str

    async def open(self, request: Request) -> SpecBuilderState:
        """The request's state, from the store; 400 when it holds no specification.

        The store is asked for a draft to edit on every method but GET and
        HEAD, so a host refuses a viewer's change before anything runs.
        """
        for_edit = request.method not in _READ_METHODS
        state = await self.store.open(request, for_edit=for_edit)
        spec_in_progress(state)
        return state

    @contextmanager
    def editing(self, state: SpecBuilderState) -> Iterator[SpecBuilder]:
        """Edit a copy of the state's specification; it replaces the state's on success.

        A ``ValueError`` the builder raises leaves the specification as it
        was, so an edit of several steps never half-applies to state a host
        keeps between requests.

        Yields:
            The builder over the copy.
        """
        working = spec_in_progress(state).model_copy(deep=True)
        yield SpecBuilder(working)
        state.spec = working

    async def commit(self, request: Request, state: SpecBuilderState) -> None:
        """Hand an applied edit to the store, which stores it or raises."""
        await self.store.commit(request, state)

    def render(
        self,
        request: Request,
        template: str,
        context: dict[str, Any],
        *,
        status_code: int = 200,
    ) -> HTMLResponse:
        """Render a partial with the editor's own context beside the route's."""
        return self.templates.TemplateResponse(
            request,
            template,
            {
                "editor_url": editor_url(request, self.prefix),
                "seek_roles": SEEK_ROLES,
                "isa_tags": ISA_TAGS,
                "field_types": [t.value for t in FieldType],
                # An HTML pattern is anchored implicitly, so the anchors go.
                "profile_name_pattern": PROFILE_NAME_PATTERN.pattern.strip("^$"),
                "profile_version_pattern": PROFILE_VERSION_PATTERN.pattern.strip("^$"),
                **context,
            },
            status_code=status_code,
        )

    def entity_editor(
        self,
        request: Request,
        builder: SpecBuilderState,
        entity_name: str,
        error: str | None = None,
        confirmation: str | None = None,
    ) -> HTMLResponse:
        """The entity editor panel, for the entity and the field routes alike.

        ``confirmation`` answers the button that was pressed: *Applied* for the
        entity's **Apply**, *Saved* for **Save Field**. Either changes the
        specification held in the editor; only the toolbar's **Save** stores it.
        """
        spec = spec_in_progress(builder)
        return self.render(
            request,
            "spec_builder/partials/entity_editor.html",
            {
                "spec": spec,
                "entity_name": entity_name,
                "entity": spec.entities[entity_name],
                "editing_field_idx": builder.editing_field_idx,
                "error": error,
                "confirmation": confirmation,
            },
        )
