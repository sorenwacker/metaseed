"""Options many commands share, with their help text written once.

``--profile`` and ``--version`` were declared afresh in each command, most of
them without help, so ``--help`` and the command reference said nothing about
what an omitted value means (#512).
"""

from __future__ import annotations

from typing import Annotated

import typer

#: The profile a command works with; omitted, the default profile.
ProfileOption = Annotated[
    str | None,
    typer.Option(
        "--profile",
        "-p",
        help="Profile name (`metaseed profiles` lists them); the default profile when omitted",
    ),
]

#: The profile version; omitted, the profile's latest.
VersionOption = Annotated[
    str | None,
    typer.Option("--version", "-v", help="Profile version; the latest when omitted"),
]
