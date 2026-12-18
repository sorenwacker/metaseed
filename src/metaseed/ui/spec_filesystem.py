"""Filesystem implementations of spec persistence and provider interfaces.

This module provides concrete implementations of SpecPersistence and SpecProvider
that use the local filesystem for storage, leveraging existing logic from
spec_builder_helpers.py and SpecLoader.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING, Any, Self

from metaseed.specs.loader import SpecLoader, SpecLoadError
from metaseed.ui.spec_persistence import SpecPersistence
from metaseed.ui.spec_provider import SpecProvider

if TYPE_CHECKING:
    from metaseed.specs.schema import ProfileSpec


class FilesystemSpecPersistence(SpecPersistence):
    """Filesystem-based implementation of spec persistence.

    Uses the user specs directory (~/.local/share/metaseed/specs/) for storing
    user-created specifications. Built-in specs are read-only and loaded
    via SpecLoader.
    """

    def __init__(self) -> None:
        """Initialize the filesystem persistence layer."""
        self._loader = SpecLoader()

    async def save(
        self: Self,
        spec: ProfileSpec,
        name: str | None = None,
        notes: str | None = None,
    ) -> str:
        """Save a spec to the filesystem.

        Saves to specs/<name>/<version>/profile.yaml structure in the user
        specs directory; notes, when given, land in ``notes.md`` beside it.

        Args:
            spec: The ProfileSpec to save.
            name: Optional name override. If not provided, uses spec.name.
            notes: Working notes to store beside the spec; ``None`` removes
                any previously stored notes.

        Returns:
            The file path where the spec was saved.

        Raises:
            ValueError: If the name is empty or conflicts with a built-in spec.
        """
        from metaseed.ui.helpers.spec_builder_helpers import save_spec

        path = save_spec(spec, name)
        notes_path = path.parent / "notes.md"
        if notes:
            notes_path.write_text(notes, encoding="utf-8")
        elif notes_path.exists():
            notes_path.unlink()
        return str(path)

    async def delete(self: Self, name: str, version: str | None = None) -> bool:
        """Delete a user-created spec from the filesystem.

        Args:
            name: The spec name to delete.
            version: Optional specific version to delete. If None, deletes all
                versions of the named spec.

        Returns:
            True if the spec was deleted, False if it did not exist.

        Raises:
            ValueError: If attempting to delete a built-in spec.
        """
        from metaseed.ui.helpers.spec_builder_helpers import delete_user_spec

        return delete_user_spec(name, version)

    async def list_user_specs(self: Self) -> list[dict[str, Any]]:
        """List all user-created specs from the filesystem.

        Returns:
            List of dictionaries containing spec metadata:
                - name: The spec identifier
                - display_name: Human-readable name
                - versions: List of available version strings
                - description: Brief description of the spec
        """
        from metaseed.ui.helpers.spec_builder_helpers import list_user_specs

        return list_user_specs()

    async def list_templates(self: Self) -> list[dict[str, Any]]:
        """List available built-in templates from the filesystem.

        Returns:
            List of dictionaries containing template metadata:
                - name: The template identifier
                - display_name: Human-readable name
                - versions: List of available version strings
                - description: Brief description of the template
        """
        from metaseed.ui.helpers.spec_builder_helpers import list_available_templates

        return list_available_templates()

    async def load_template(self: Self, profile: str, version: str) -> ProfileSpec:
        """Load a template spec for cloning.

        Args:
            profile: The template profile name.
            version: The specific version to load.

        Returns:
            A deep copy of the ProfileSpec ready for modification.

        Raises:
            FileNotFoundError: If the template does not exist.
            ValueError: If the template cannot be parsed.
        """
        try:
            spec = self._loader.load_profile(version=version, profile=profile)
            return copy.deepcopy(spec)
        except SpecLoadError as e:
            raise FileNotFoundError(str(e)) from e

    async def load_notes(self: Self, profile: str, version: str) -> str | None:
        """The ``notes.md`` beside the spec's file, if there is one.

        Args:
            profile: The spec's name.
            version: The spec's version.

        Returns:
            The notes, or ``None`` when the spec has none.
        """
        spec_path = self._loader.find_profile_file(version, profile)
        if spec_path is None:
            return None
        notes_path = spec_path.parent / "notes.md"
        if not notes_path.exists():
            return None
        return notes_path.read_text(encoding="utf-8")

    def is_builtin_name(self: Self, name: str) -> bool:
        """Check if a name conflicts with a built-in spec.

        Args:
            name: The name to check.

        Returns:
            True if the name matches a built-in spec, False otherwise.
        """
        safe_name = name.lower().strip()
        builtin_profiles = [
            p.lower()
            for p in self._loader.list_profiles()
            if not self._loader.is_user_defined(p)
        ]
        return safe_name in builtin_profiles


class FilesystemSpecProvider(SpecProvider):
    """Filesystem-based implementation of spec provider.

    Provides read-only access to specifications using SpecLoader. Combines
    built-in and user-defined specs into a unified interface.
    """

    def __init__(self) -> None:
        """Initialize the filesystem provider."""
        self._loader = SpecLoader()

    async def list_profiles(self: Self) -> list[str]:
        """List all available profile names from the filesystem.

        Returns:
            List of profile name strings, sorted alphabetically.
        """
        return self._loader.list_profiles()

    async def list_versions(self: Self, profile: str) -> list[str]:
        """List available versions for a profile.

        Args:
            profile: The profile name to query.

        Returns:
            List of version strings, sorted in descending order
            (newest first).

        Raises:
            FileNotFoundError: If the profile does not exist.
        """
        versions = self._loader.list_versions(profile)
        if not versions:
            raise FileNotFoundError(f"Profile not found: {profile}")
        # Newest first, numerically: a text sort put "1.9" above "1.10".
        from metaseed.specs.versioning import version_sort_key

        return sorted(versions, key=version_sort_key, reverse=True)

    async def get_spec(self: Self, profile: str, version: str) -> ProfileSpec:
        """Load a specific spec from the filesystem.

        Args:
            profile: The profile name.
            version: The version string.

        Returns:
            The loaded ProfileSpec.

        Raises:
            FileNotFoundError: If the spec does not exist.
            ValueError: If the spec cannot be parsed.
        """
        try:
            return self._loader.load_profile(version=version, profile=profile)
        except SpecLoadError as e:
            raise FileNotFoundError(str(e)) from e

    async def get_display_name(self: Self, profile: str) -> str:
        """Get the display name for a profile.

        Loads the latest version of the profile and returns its display_name.
        Falls back to the profile name if no display name is defined.

        Args:
            profile: The profile name.

        Returns:
            The human-readable display name.

        Raises:
            FileNotFoundError: If the profile does not exist.
        """
        # Through list_versions, which orders numerically and raises for an
        # unknown profile: sorting the raw strings here made 1.9 look newer
        # than 1.10.
        latest_version = (await self.list_versions(profile))[0]
        try:
            spec = self._loader.load_profile(version=latest_version, profile=profile)
        except SpecLoadError:
            return profile
        return spec.display_name or profile
