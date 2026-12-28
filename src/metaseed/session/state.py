"""The editing session a host renders from (ADR 009).

``AppState`` holds the open dataset's records in a ``MetaseedClient`` (ADR 008)
and the state of the forms being edited. ``TreeNode`` is one record of the
session's tree, carrying its stored values as a read-only mapping.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Self

if TYPE_CHECKING:
    from collections.abc import Iterable

    from metaseed.api import EntityNode, MetaseedClient
    from metaseed.repositories.dataset_repository import CatalogMetadata
    from metaseed.session.spec_builder import SpecBuilderState
    from metaseed.specs.schema import ProfileSpec


def _get_default_profile() -> str:
    """Get the default profile using ProfileFactory."""
    from metaseed.profiles import ProfileFactory

    return ProfileFactory().get_default_profile()


@dataclass
class TreeNode:
    """One record of the session's tree.

    Attributes:
        id: The record's id.
        entity_type: Its entity type.
        data: Its stored values, read-only: a change goes through the client.
        label: Its display label.
        children: The records under it.
        parent_id: The record it sits under, or None for a root.
        parent_field: The parent's field that holds it (ADR 006).
    """

    id: str
    entity_type: str
    data: Mapping[str, Any]
    label: str
    children: list[TreeNode] = field(default_factory=list)
    parent_id: str | None = None
    parent_field: str | None = None

    @classmethod
    def from_client_node(cls, node: EntityNode) -> TreeNode:
        """The session's node for a node of ``MetaseedClient.get_tree()``, with its subtree."""
        return cls(
            id=node.id,
            entity_type=node.entity_type,
            data=node.data,
            label=node.label,
            children=[cls.from_client_node(child) for child in node.children],
            parent_id=node.parent_id,
            parent_field=node.parent_field,
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert node to dictionary for template rendering."""
        return {
            "id": self.id,
            "entity_type": self.entity_type,
            "label": self.label,
            "has_children": bool(self.children),
            "children": [c.to_dict() for c in self.children],
        }


@dataclass
class NestedEditContext:
    """Context for editing a nested item."""

    field_name: str  # The field containing this item (e.g., "studies")
    row_idx: int  # Index in the parent's list
    entity_type: str  # Entity type being edited (e.g., "Study")
    parent_entity_type: str  # Parent entity type (e.g., "Investigation")
    nested_items: dict[str, list[Any]] = field(
        default_factory=dict
    )  # This item's nested fields


@dataclass
class AppState:
    """The editing session: the open dataset's records and the forms' state.

    The records live in ``client`` (ADR 008); ``entity_tree`` and
    ``nodes_by_id`` are read from it in one call and cached until a change.

    UI-only state:
    - editing_node_id: Currently selected node for editing
    - current_nested_items: Form editing state for nested entities
    - nested_edit_stack: Navigation stack for nested entity editing
    - spec_builder: Spec Builder UI state
    """

    profile: str = field(default_factory=_get_default_profile)
    version: str | None = None  # None means use latest
    client: MetaseedClient | None = None
    # The name the open dataset is saved under; None before its first save.
    # The one record of which dataset is open (#689, #794).
    dataset_name: str | None = None

    # UI-only state (not delegated to facade)
    editing_node_id: str | None = None
    current_nested_items: dict[str, list[Any]] = field(default_factory=dict)
    nested_edit_stack: list[NestedEditContext] = field(default_factory=list)
    spec_builder: SpecBuilderState | None = None
    # The MCP Spec Builder tools' drafts in progress, by name (ADR 011).
    spec_drafts: dict[str, ProfileSpec] = field(default_factory=dict)
    # Explicit dataset-level catalog metadata (DCAT title/description/publisher/…).
    catalog_metadata: CatalogMetadata | None = None
    # The stored entities the last load could not place, each as "Type (why)".
    # A save writes what loaded, so it is refused while any are held (#513).
    unplaced: list[str] = field(default_factory=list)
    # The SEEK sync running in the background, if any: the page polls it for
    # progress and, once finished, for the result. See ``ui/routes/seek.py``.
    seek_sync: Any | None = None

    _tree_cache: list[TreeNode] = field(default_factory=list)
    _nodes_cache: dict[str, TreeNode] = field(default_factory=dict)
    _cache_valid: bool = field(default=False)

    def invalidate_cache(self: Self) -> None:
        """Read the tree from the client again on next access.

        Call this after changing records through the client directly.
        """
        self._cache_valid = False

    def _rebuild_cache(self: Self) -> None:
        """Read the tree from the client, in one call."""
        if self._cache_valid:
            return
        self._tree_cache = [
            TreeNode.from_client_node(node)
            for node in self.get_or_create_client().get_tree()
        ]
        self._nodes_cache = {}
        for node in self._tree_cache:
            self._index_tree_node(node)
        self._cache_valid = True

    def _index_tree_node(self: Self, node: TreeNode) -> None:
        """Index a TreeNode and its children."""
        self._nodes_cache[node.id] = node
        for child in node.children:
            self._index_tree_node(child)

    @property
    def entity_tree(self: Self) -> list[TreeNode]:
        """The root records, each with its subtree.

        A snapshot of the client's tree: a write replaces it, so read it again
        after one rather than holding a node across it.
        """
        self._rebuild_cache()
        return self._tree_cache

    @property
    def nodes_by_id(self: Self) -> dict[str, TreeNode]:
        """Every record of the tree, by id; a snapshot, as ``entity_tree``."""
        self._rebuild_cache()
        return self._nodes_cache

    def get_or_create_client(self: Self) -> MetaseedClient:
        """The client holding the open dataset; an empty one for the session's profile."""
        from metaseed.api import MetaseedClient

        # Case-insensitive: the client lowercases profile names.
        if self.client is None or self.client.profile.lower() != self.profile.lower():
            self.client = MetaseedClient(self.profile, self.version)
            self.invalidate_cache()
        return self.client

    def get_root_entity_types(self: Self) -> list[str]:
        """The entity types a record at the root of the tree may have.

        The profile's declared root entity; else Investigation where the
        profile has one.
        """
        client = self.get_or_create_client()
        types = client.list_entity_types()
        root = client.root_entity
        if root and root in types:
            return [root]
        if "Investigation" in types:
            return ["Investigation"]
        return []

    def add_node(
        self: Self,
        entity_type: str,
        record: Mapping[str, Any],
        parent_id: str | None = None,
        skip_validation: bool = False,
        parent_field: str | None = None,
    ) -> TreeNode:
        """Store a new record and return its node.

        Args:
            entity_type: Type of entity.
            record: Its values.
            parent_id: The record it goes under, if any.
            skip_validation: Store an incomplete draft without validating it.
            parent_field: The parent field the record goes into; required when
                the parent holds its type in several fields (ADR 006).

        Raises:
            MetaseedError: As ``MetaseedClient.create_entity`` raises it.
        """
        entity = self.get_or_create_client().create_entity(
            entity_type,
            dict(record),
            parent_id=parent_id,
            skip_validation=skip_validation,
            parent_field=parent_field,
        )
        self.invalidate_cache()
        return self.nodes_by_id[entity.id]

    def update_node(
        self: Self,
        node_id: str,
        record: Mapping[str, Any],
        skip_validation: bool = False,
    ) -> TreeNode | None:
        """Replace a record's values and return its node; None if it does not exist.

        Args:
            node_id: The record's id.
            record: Its new values.
            skip_validation: Store an incomplete draft without validating it.
        """
        from metaseed.api.errors import EntityNotFoundError

        try:
            self.get_or_create_client().update_entity(
                node_id, dict(record), skip_validation=skip_validation
            )
        except EntityNotFoundError:
            return None
        self.invalidate_cache()
        return self.nodes_by_id.get(node_id)

    def delete_node(self: Self, node_id: str) -> bool:
        """Delete a record and everything under it; False if it does not exist."""
        from metaseed.api.errors import EntityNotFoundError

        try:
            self.get_or_create_client().delete_entity(node_id)
        except EntityNotFoundError:
            return False
        self.invalidate_cache()
        if self.editing_node_id == node_id:
            self.editing_node_id = None
        return True

    def get_tree_data(self: Self) -> list[dict[str, Any]]:
        """The tree as the templates render it."""
        return [node.to_dict() for node in self.get_or_create_client().get_tree()]

    def open_dataset(
        self: Self,
        profile: str,
        version: str | None = None,
        *,
        client: MetaseedClient | None = None,
        catalog_metadata: CatalogMetadata | None = None,
        name: str | None = None,
        unplaced: Iterable[str] = (),
    ) -> None:
        """Put a dataset into the session, leaving nothing of the one before.

        The one way a dataset enters the session: loading a saved one,
        importing a record, loading an example, creating one. Each once set the
        fields itself, each a different subset, and an import kept the previous
        dataset's catalogue card (#693).

        Args:
            profile: The dataset's profile.
            version: Its profile version; ``None`` (or empty) means the latest.
            client: Its records, already loaded; ``None`` for a dataset with
                none yet, whose client is created on first use.
            catalog_metadata: Its DCAT card, if it has one.
            name: The saved dataset it is, if any.
            unplaced: The stored entities a load could not place (#513).
        """
        if self.client is not None and self.client is not client:
            self.client.clear()
        self.client = None
        self.reset()
        self.profile = profile
        self.version = version or None
        self.client = client
        self.catalog_metadata = catalog_metadata
        self.unplaced = list(unplaced)
        self.dataset_name = name
        self.invalidate_cache()

    def reset(self: Self) -> None:
        """Reset the working entity state to a clean datasets overview.

        Clears the records, the tree cache, editing and nested-edit state, the
        selected dataset, and the catalog metadata. ``profile`` and ``version``
        are deliberately left intact so callers such as the New Dataset step can
        set them and then reset without losing the choice.
        """
        if self.client:
            self.client.clear()
        self._tree_cache = []
        self._nodes_cache = {}
        self._cache_valid = True
        self.editing_node_id = None
        self.current_nested_items = {}
        self.nested_edit_stack = []
        # Return to a clean datasets overview: forget the current dataset so a
        # reset does not leave a previously loaded/saved dataset selected.
        self.dataset_name = None
        # Catalog metadata is dataset-specific display state; a reset back to the
        # overview must not carry a previous dataset's catalog forward.
        self.catalog_metadata = None
        self.unplaced = []
