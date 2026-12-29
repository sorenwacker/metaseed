"""``ProfileFacade``: conveniences for interactive use, built on a client (ADR 008).

Tab completion of entity types (``m.Investigation``), help and search. The
records a facade stores are in its client, ``m.client``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Self

from metaseed.api import MetaseedClient
from metaseed.facade.entity_type import EntityType
from metaseed.wording import count_of

if TYPE_CHECKING:
    from metaseed.specs.schema import ProfileSpec

__all__ = ["ProfileFacade"]


class ProfileFacade:
    """Interactive facade for a profile (MIAPPE, ISA, etc.).

    Provides tab completion and help for all entities in the profile.

    Example:
        >>> from metaseed.facade import ProfileFacade
        >>> miappe = ProfileFacade("miappe", "1.1")
        >>> miappe.entities  # List all entities
        >>> miappe.Investigation.help()  # Show help for Investigation
        >>> inv = miappe.Investigation(unique_id="INV-001", title="My Investigation")
        >>> miappe.client.get_tree()  # inv is stored in the facade's client
    """

    def __init__(
        self: Self,
        profile: str | MetaseedClient = "miappe",
        version: str | None = None,
        *,
        spec: ProfileSpec | None = None,
    ) -> None:
        """A facade on a new client for ``profile``, or on the client given.

        Args:
            profile: A profile name, or the client to build the facade on.
            version: The profile version; the latest when ``None``.
            spec: The profile as a spec, in place of the installed one.

        Raises:
            TypeError: If a client is given with a version or a spec.
            ProfileNotFoundError: If the profile or version is not installed.
            InvalidSpecError: If the profile cannot be read.
        """
        if isinstance(profile, MetaseedClient):
            if version is not None or spec is not None:
                raise TypeError("A facade on a client takes no version or spec")
            self._client = profile
        elif spec is not None:
            self._client = MetaseedClient.from_spec(
                spec.model_copy(update={"name": profile})
            )
        else:
            self._client = MetaseedClient(profile, version)
        self._spec: ProfileSpec | None = None
        self._types: dict[str, EntityType] = {}

    @property
    def client(self: Self) -> MetaseedClient:
        """The client the facade is built on; it holds the records stored here."""
        return self._client

    @property
    def profile(self: Self) -> str:
        """Profile name."""
        return self._client.profile

    @property
    def version(self: Self) -> str:
        """Profile version."""
        return self._client.version

    @property
    def entities(self: Self) -> list[str]:
        """List of available entity names in hierarchical order."""
        return self._client.list_entity_types()

    def __getattr__(self: Self, name: str) -> EntityType:
        """Get an entity type by name (enables tab completion).

        Args:
            name: Entity name (e.g., "Investigation", "Study"), matched
                case-insensitively.

        Returns:
            The :class:`EntityType`.

        Raises:
            AttributeError: If entity not found.
        """
        if name.startswith("_"):
            raise AttributeError(name)
        for entity_name in self.entities:
            if entity_name.lower() == name.lower():
                return self._entity_type(entity_name)
        raise AttributeError(
            f"Entity '{name}' not found in {self.profile} v{self.version}. "
            f"Available: {', '.join(self.entities)}"
        )

    def _entity_type(self: Self, name: str) -> EntityType:
        """The :class:`EntityType` of ``name``, made once.

        Each reads its spec from one copy of the client's ``profile_spec``:
        every read of it is a copy of the whole profile.
        """
        if name not in self._types:
            if self._spec is None:
                self._spec = self._client.profile_spec
            self._types[name] = EntityType(
                self._client, name, self._spec.entities[name]
            )
        return self._types[name]

    def __dir__(self: Self) -> list[str]:
        """Enable tab completion for entities."""
        return [
            *self.entities,
            "client",
            "profile",
            "version",
            "entities",
            "help",
            "help_text",
            "search",
        ]

    def __repr__(self: Self) -> str:
        return (
            f"<{type(self).__name__}: {self.profile} v{self.version} "
            f"({count_of(len(self.entities), 'entity', 'entities')})>"
        )

    def help(self: Self, entity_name: str | None = None) -> None:
        """Print help for the profile or a specific entity.

        Args:
            entity_name: If provided, show help for that entity.
                        If None, show profile overview.
        """
        if entity_name:
            getattr(self, entity_name).help()
            return
        print(self.help_text())  # noqa: T201 - interactive help: printing is its output

    def help_text(self: Self) -> str:
        """The profile overview: its entities with field counts, and usage."""
        names = self.entities
        lines = [f"\n{'=' * 60}", f"{self.profile.upper()} Profile v{self.version}"]
        lines.append("=" * 60)
        lines.append(f"\nEntities ({len(names)}):")
        for name in sorted(names):
            schema = self._client.get_entity_schema(name)
            req = len(schema.required_fields)
            opt = len(schema.optional_fields)
            lines.append(f"  {name}: {req} required, {opt} optional fields")
        lines.extend(
            [
                "\nUsage:",
                "  profile.Investigation.help()    # Show Investigation fields",
                "  profile.Investigation.example() # Show example code",
                "  inv = profile.Investigation(    # Create an instance",
                "      unique_id='...', title='...'",
                "  )",
                "",
            ]
        )
        return "\n".join(lines)

    def search(self: Self, query: str) -> list[str]:
        """Search for entities or fields containing the query string.

        Args:
            query: Search string (case-insensitive).

        Returns:
            List of matching entity or field names.
        """
        query = query.lower()
        results = []

        for name in self.entities:
            if query in name.lower():
                results.append(f"{name} (entity)")
            results.extend(
                f"{name}.{field_name}"
                for field_name in self._client.get_entity_schema(name).all_field_names
                if query in field_name.lower()
            )

        return sorted(set(results))
