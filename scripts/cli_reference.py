"""Write the command-line reference page from the commands themselves.

Each command's help text is the single source for ``--help`` and for
``docs/api/cli-reference.md``; the page was a hand-kept table that named 37 of
96 commands and had drifted from them (#512). Every installed plugin's group is
included whether or not it is enabled, so the page does not depend on the
settings of the machine that writes it.

Usage::

    uv run python scripts/cli_reference.py          # rewrite the page
    uv run python scripts/cli_reference.py --check  # exit 1 if it is stale
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_GROUP_DEPTH = 2
"""``metaseed <group>``: a group at this depth gets its own section."""

PAGE = Path(__file__).resolve().parents[1] / "docs" / "api" / "cli-reference.md"

HEADER = """# Command reference

Generated from the commands by `scripts/cli_reference.py` (`make cli-reference`); do not edit by hand. Each entry is the command's own `--help`. [CLI Reference](cli.md) explains how the commands work together. `tests/test_cli_reference.py` fails when this page differs from what the commands generate, and when a command, argument or option has no help text.

Groups contributed by a plugin (`seek`, `hub`, `dcat`) are listed by `metaseed --help` only while the plugin is installed and enabled.
"""


def _root() -> tuple[Any, Any]:
    """The root command and a context to list its subcommands with."""
    import typer

    from metaseed.cli import app

    command = typer.main.get_command(app)
    return command, command.context_class(command, info_name="metaseed")


def iter_commands(command: Any = None, ctx: Any = None, path: tuple[str, ...] = ()):
    """Yield ``(path, command, is_group)`` for the root and every command below it, in order."""
    if command is None:
        command, ctx = _root()
        path = ("metaseed",)
    is_group = hasattr(command, "list_commands")
    yield path, command, is_group
    if is_group:
        for name in command.list_commands(ctx):
            sub = command.get_command(ctx, name)
            if sub is not None:
                yield from iter_commands(sub, ctx, (*path, name))


def parameters(command: Any) -> list[Any]:
    """The command's arguments and options, without ``--help``."""
    return [
        p
        for p in command.params
        if p.name != "help" and not getattr(p, "hidden", False)
    ]


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def _parameter_row(param: Any) -> str:
    if param.param_type_name == "argument":
        name = f"`{param.human_readable_name.upper()}`"
    else:
        flags = [*param.opts, *param.secondary_opts]
        name = ", ".join(f"`{flag}`" for flag in flags)
    notes = []
    if param.required:
        notes.append("required")
    if param.multiple:
        notes.append("repeatable")
    default = param.default
    if (
        param.param_type_name == "option"
        and not param.is_flag
        and default not in (None, (), [], "")
        and not callable(default)
    ):
        notes.append(f"default `{default}`")
    detail = _cell(getattr(param, "help", None) or "")
    if notes:
        detail = f"{detail} ({', '.join(notes)})" if detail else f"({', '.join(notes)})"
    return f"| {name} | {detail} |"


def render() -> str:
    """The reference page as the installed commands describe themselves."""
    blocks = [HEADER.strip()]
    for path, command, is_group in iter_commands():
        level = "##" if len(path) <= _GROUP_DEPTH and is_group else "###"
        blocks.append(f"{level} `{' '.join(path)}`")
        help_text = (command.help or "").split("\f")[0].strip()
        if help_text:
            blocks.append(help_text)
        params = parameters(command)
        if params:
            rows = [_parameter_row(p) for p in params]
            blocks.append(
                "\n".join(["| Argument or option | Description |", "|---|---|", *rows])
            )
    return "\n\n".join(blocks) + "\n"


def main(argv: list[str]) -> int:
    """Rewrite the page, or with ``--check`` report whether it is current."""
    text = render()
    if "--check" in argv:
        if PAGE.read_text() != text:
            print(f"{PAGE} is stale; run: make cli-reference", file=sys.stderr)
            return 1
        return 0
    PAGE.write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
