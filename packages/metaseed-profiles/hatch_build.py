"""Pin a plugin's metaseed dependencies to its own version at build time (ADR 007).

Every distribution under ``packages/`` carries this same file; a test keeps
the copies identical.
"""

from hatchling.metadata.plugin.interface import MetadataHookInterface


class PinToRelease(MetadataHookInterface):
    """Set the dependencies from ``[tool.hatch.metadata.hooks.custom]``.

    ``pinned`` names the distributions required at exactly the version this
    build carries (``metaseed`` when omitted); ``dependencies`` lists the others,
    each bounded below its next major version.
    """

    def update(self, metadata: dict) -> None:
        """Write ``dependencies`` from the version hatch-vcs derived from the tag."""
        version = metadata["version"]
        pinned = self.config.get("pinned", ["metaseed"])
        metadata["dependencies"] = [f"{name}=={version}" for name in pinned] + list(
            self.config.get("dependencies", [])
        )
