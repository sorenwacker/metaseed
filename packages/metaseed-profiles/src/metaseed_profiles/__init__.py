"""The standard profiles and their examples, as a metaseed plugin (ADR 007).

Loading this module is what discovering the plugin costs, so it declares the
two directories and imports nothing else from metaseed but the ``Plugin`` type.
"""

from pathlib import Path

from metaseed.adapters import Plugin

_HERE = Path(__file__).parent

PLUGIN = Plugin(
    name="profiles",
    specs_dir=_HERE / "specs",
    examples_dir=_HERE / "examples",
)
