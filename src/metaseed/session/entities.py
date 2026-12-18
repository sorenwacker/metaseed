"""Entity service - single source of truth for entity operations.

All entity CRUD operations go through this service.
Both UI routes and MCP tools use this service via dependency injection.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, Self

from metaseed.repositories.base import EntityData, EntityRepository

logger = logging.getLogger(__name__)


class EntityService:
    """Service for entity operations with repository-based storage.

    This service provides a unified API for entity CRUD operations.
    It uses dependency injection to support different storage backends
    (memory, file, database) via the EntityRepository interface.
    """

    def __init__(
        self: Self,
        repository: EntityRepository,
        notifier: Callable[..., None] | None = None,
    ) -> None:
        """Initialize with a repository.

        Args:
            repository: EntityRepository implementation for storage.
            notifier: Called after each change with ``(event, entity_type=...,
                entity_id=...)``. The web app passes the websocket broadcast;
                headless composition passes nothing. Injected rather than
                discovered — the service used to try-import the websocket
                module itself, a hidden dependency no caller could substitute
                and no boundary test could see.
        """
        self._repo = repository
        self._notifier = notifier

    @property
    def repository(self: Self) -> EntityRepository:
        """Get the underlying repository."""
        return self._repo

    def list_entities(self: Self, entity_type: str | None = None) -> dict[str, Any]:
        """List all entities.

        Args:
            entity_type: Optional filter by type.

        Returns:
            Dict with profile, version, entities by type, and total count.
        """
        entities = self._repo.list_entities(entity_type)

        # Group by type
        by_type: dict[str, list[Any]] = {}
        for e in entities:
            if e.entity_type not in by_type:
                by_type[e.entity_type] = []
            by_type[e.entity_type].append(
                {
                    "id": e.id,
                    "label": e.label,
                    "data": e.data,
                }
            )

        return {
            "profile": self._repo.get_profile(),
            "version": self._repo.get_version(),
            "entities": by_type,
            "total": len(entities),
        }

    def get_entity(self: Self, entity_id: str) -> dict[str, Any] | None:
        """Get entity by ID.

        Args:
            entity_id: Entity ID.

        Returns:
            Entity data or None if not found.
        """
        entity = self._repo.get_entity(entity_id)
        if not entity:
            return None

        return {
            "id": entity.id,
            "entity_type": entity.entity_type,
            "label": entity.label,
            "parent_id": entity.parent_id,
            "data": entity.data,
        }

    def create_entity(
        self: Self,
        entity_type: str,
        data: dict[str, Any],
        parent_id: str | None = None,
        parent_field: str | None = None,
    ) -> dict[str, Any]:
        """Create a new entity.

        Args:
            entity_type: Type of entity to create.
            data: Entity field data.
            parent_id: Optional parent entity ID.
            parent_field: The parent field the entity goes into (ADR 006).

        Returns:
            Created entity info.

        Raises:
            ValueError: If entity type unknown or parent not found.
        """
        entity = self._repo.create_entity(entity_type, data, parent_id, parent_field)

        result = {
            "status": "created",
            "id": entity.id,
            "entity_type": entity.entity_type,
            "label": entity.label,
        }

        # The parent the entity went under: the one named, or the one its
        # references name, which the repository found.
        if entity.parent_id:
            result["parent_id"] = entity.parent_id
            if entity.parent_field:
                result["parent_field"] = entity.parent_field
            parent = self._repo.get_entity(entity.parent_id)
            if parent:
                result["parent_type"] = parent.entity_type

        self._notify_change("created", entity)
        return result

    def update_entity(
        self: Self, entity_id: str, data: dict[str, Any]
    ) -> dict[str, Any]:
        """Update an existing entity.

        Args:
            entity_id: Entity ID.
            data: Fields to update (merged with existing).

        Returns:
            Updated entity info.

        Raises:
            ValueError: If entity not found.
        """
        entity = self._repo.update_entity(entity_id, data)

        self._notify_change("updated", entity)

        return {
            "status": "updated",
            "id": entity.id,
            "entity_type": entity.entity_type,
            "label": entity.label,
        }

    def delete_entity(self: Self, entity_id: str) -> dict[str, Any]:
        """Delete an entity.

        Args:
            entity_id: Entity ID.

        Returns:
            Deletion status.

        Raises:
            ValueError: If entity not found.
        """
        entity = self._repo.get_entity(entity_id)
        if not entity:
            raise ValueError(f"Entity not found: {entity_id}")

        entity_type = entity.entity_type
        label = entity.label

        self._repo.delete_entity(entity_id)

        self._notify_change("deleted", entity)

        return {
            "status": "deleted",
            "entity_type": entity_type,
            "label": label,
        }

    def get_tree(self: Self) -> dict[str, Any]:
        """Get entity tree structure.

        Returns:
            Tree with nested children.
        """
        tree = self._repo.get_tree()

        def entity_to_dict(e: EntityData) -> dict[str, Any]:
            return {
                "id": e.id,
                "entity_type": e.entity_type,
                "label": e.label,
                "has_children": bool(e.children),
                "children": [entity_to_dict(c) for c in e.children],
            }

        tree_data = [entity_to_dict(e) for e in tree]

        return {
            "profile": self._repo.get_profile(),
            "tree": tree_data,
            "root_count": len(tree),
            "total_count": len(self._repo.list_entities()),
        }

    def _notify_change(self: Self, event: str, entity: EntityData) -> None:
        """Notify listeners of entity changes.

        Args:
            event: Event type (created, updated, deleted).
            entity: The affected entity.
        """
        if self._notifier is None:
            return
        self._notifier(
            event=event,
            entity_type=entity.entity_type,
            entity_id=entity.id,
        )
