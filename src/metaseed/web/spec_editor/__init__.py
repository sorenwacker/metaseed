"""The Spec Builder editor, a router a host mounts with its own draft store (ADR 010).

It edits the draft a request names: its entities, fields, validation rules,
profile metadata and notes, and offers the draft's diagram data, YAML and
downloads. Creating, opening, saving and deleting drafts stay with the host.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter

from .editor import Editor, editor_url, page_context
from .routes_entities import register_entity_routes
from .routes_export import register_export_routes
from .routes_fields import register_field_routes
from .routes_profile import register_profile_routes
from .routes_rules import register_rule_routes
from .store import DraftStore

if TYPE_CHECKING:
    from fastapi.templating import Jinja2Templates

__all__ = ["DraftStore", "create_spec_editor_router", "editor_url", "page_context"]


def create_spec_editor_router(
    templates: Jinja2Templates, store: DraftStore, *, prefix: str
) -> APIRouter:
    """The editor's routes under ``prefix``, editing the drafts ``store`` opens.

    Args:
        templates: Templates that find metaseed's ``spec_builder/partials``
            (``metaseed.ui_assets.TEMPLATES_DIR``), before or after the host's.
        store: Opens the draft a request names and stores each applied edit.
        prefix: Where the routes are mounted, such as ``/spec-builder`` or
            ``/spec-builder/{draft_id}``; its path parameters reach the store
            through the request, and the partials post back under it.

    Returns:
        The router, for ``app.include_router``.
    """
    router = APIRouter(prefix=prefix, tags=["spec-editor"])
    editor = Editor(templates=templates, store=store, prefix=prefix)
    register_profile_routes(router, editor)
    register_entity_routes(router, editor)
    register_field_routes(router, editor)
    register_rule_routes(router, editor)
    register_export_routes(router, editor)
    return router
