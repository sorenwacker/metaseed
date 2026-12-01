"""Pin metaseed to this distribution's own version at build time (ADR 007)."""

from hatchling.metadata.plugin.interface import MetadataHookInterface


class PinMetaseed(MetadataHookInterface):
    """Require ``metaseed`` at exactly the version this build carries."""

    def update(self, metadata: dict) -> None:
        """Set the dependencies from the version hatch-vcs derived from the tag."""
        metadata["dependencies"] = [f"metaseed=={metadata['version']}"]
