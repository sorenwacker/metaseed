"""The seek profiles, examples and web page templates, as a metaseed plugin (ADR 007).

The adapter itself is declared in ``metaseed.adapters``, with the references
through which this distribution adds its commands, web pages and Spec Builder
warnings; this names the directories it publishes. Loading it imports the
``metaseed.seek`` package, which needs nothing beyond metaseed and the standard
library at import time.
"""

from pathlib import Path

from metaseed.adapters import Plugin

_HERE = Path(__file__).parent

PLUGIN = Plugin(
    name="seek",
    specs_dir=_HERE / "specs",
    examples_dir=_HERE / "examples",
    templates_dir=_HERE / "ui" / "templates",
)
