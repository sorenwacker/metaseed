"""The metabolights profile and its example, as a metaseed plugin (ADR 007).

The adapter itself is declared in ``metaseed.adapters``; this names the
directories this distribution publishes. Loading it imports the
``metaseed.metabolights`` package, which needs nothing beyond metaseed and the standard
library.
"""

from pathlib import Path

from metaseed.adapters import Plugin

_HERE = Path(__file__).parent

PLUGIN = Plugin(
    name="metabolights", specs_dir=_HERE / "specs", examples_dir=_HERE / "examples"
)
