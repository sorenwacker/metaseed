"""``ProfileFacade``: conveniences for interactive use (ADR 008).

Tab completion of entity types (``m.Investigation``), help and search on top
of the engine. Step 1 of ADR 008 keeps it a subclass of ``EntityGraph`` so the
hosts keep working while they move to ``MetaseedClient``; step 2 rebuilds it
on the client.
"""

from __future__ import annotations

from typing import Self

from metaseed.engine.entity_graph import EntityGraph
from metaseed.engine.helper import EntityHelper

__all__ = ["ProfileFacade"]


class ProfileFacade(EntityGraph):
    """Interactive facade for a profile (MIAPPE, ISA, etc.).

    Provides tab completion and help for all entities in the profile.

    Example:
        >>> from metaseed.facade import ProfileFacade
        >>> miappe = ProfileFacade("miappe", "1.1")
        >>> miappe.entities  # List all entities
        >>> miappe.Investigation.help()  # Show help for Investigation
        >>> inv = miappe.Investigation(unique_id="INV-001", title="My Investigation")
    """

    def __getattr__(self: Self, name: str) -> EntityHelper:
        """Get an entity helper by name (enables tab completion).

        Args:
            name: Entity name (e.g., "Investigation", "Study").

        Returns:
            EntityHelper for the entity.

        Raises:
            AttributeError: If entity not found.
        """
        if name.startswith("_"):
            raise AttributeError(name)

        # Try exact match
        if name in self._entities:
            return self._entities[name]

        # Try case-insensitive match
        for entity_name, helper in self._entities.items():
            if entity_name.lower() == name.lower():
                return helper

        raise AttributeError(
            f"Entity '{name}' not found in {self._profile} v{self._version}. "
            f"Available: {', '.join(self.entities)}"
        )

    def __dir__(self: Self) -> list[str]:
        """Enable tab completion for entities."""
        return [
            *list(self._entities.keys()),
            "profile",
            "version",
            "entities",
            "help",
            "search",
        ]

    def help(self: Self, entity_name: str | None = None) -> None:
        """Print help for the profile or a specific entity.

        Args:
            entity_name: If provided, show help for that entity.
                        If None, show profile overview.
        """
        if entity_name:
            helper = getattr(self, entity_name)
            helper.help()
            return
        print(self.help_text())  # noqa: T201 - interactive help: printing is its output

    def help_text(self: Self) -> str:
        """The profile overview: its entities with field counts, and usage."""
        lines = [f"\n{'=' * 60}", f"{self._profile.upper()} Profile v{self._version}"]
        lines.append("=" * 60)
        lines.append(f"\nEntities ({len(self._entities)}):")
        for name in sorted(self._entities.keys()):
            helper = self._entities[name]
            req = len(helper.required_fields)
            opt = len(helper.optional_fields)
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

        for name, helper in self._entities.items():
            # Check entity name
            if query in name.lower():
                results.append(f"{name} (entity)")

            # Check field names
            results.extend(
                f"{name}.{field_name}"
                for field_name in helper.all_fields
                if query in field_name.lower()
            )

        return sorted(set(results))
