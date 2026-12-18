"""What a plugin's commands may use of the core command line (#794).

A plugin contributes a Typer app through ``AdapterInfo.commands_ref``. Its
commands take the same profile options, report through the same output helpers
and exit codes, and read the user's workspace the same way as the core's
commands, by importing them from here. This module is the only part of
``metaseed.cli`` a plugin imports; the rest can change without notice, and
``tests/test_integration_surface.py`` fails when a plugin imports it.
"""

from __future__ import annotations

from metaseed.cli.options import ProfileOption, VersionOption
from metaseed.cli.output import ExitCode, echo_error, echo_success
from metaseed.cli.workspace import emit, load_profile_spec, open_dataset

__all__ = [
    "ExitCode",
    "ProfileOption",
    "VersionOption",
    "echo_error",
    "echo_success",
    "emit",
    "load_profile_spec",
    "open_dataset",
]
