"""Require a plugin's metaseed dependencies from its own version at build time (ADR 007).

Every distribution under ``packages/`` carries this same file; a test keeps
the copies identical.
"""

from hatchling.metadata.plugin.interface import MetadataHookInterface


class PinToRelease(MetadataHookInterface):
    """Set the dependencies from ``[tool.hatch.metadata.hooks.custom]``.

    ``pinned`` names the distributions required from the version this build
    carries up to the next major (``metaseed`` when omitted): a range, so that a
    plugin a release holds back still installs with the new core (#888).
    ``dependencies`` lists the others, each bounded below its next major version.
    """

    def update(self, metadata: dict) -> None:
        """Write ``dependencies`` from the version hatch-vcs derived from the tag."""
        version = metadata["version"]
        next_major = int(version.split(".", 1)[0]) + 1
        pinned = self.config.get("pinned", ["metaseed"])
        metadata["dependencies"] = [
            f"{name}>={version},<{next_major}" for name in pinned
        ] + list(self.config.get("dependencies", []))
