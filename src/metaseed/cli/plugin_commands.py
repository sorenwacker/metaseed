"""Registering the command groups that plugins contribute.

The core command line names no plugin. Each adapter that adds commands says so
with :attr:`metaseed.adapters.AdapterInfo.commands_ref`, and this module adds
that group under the adapter's key. A group is listed only while its plugin is
enabled and usable, the state the Plugins page shows; run otherwise, it names
what is missing instead of failing on an absent module.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import typer
from typer.core import TyperGroup

from metaseed import adapters
from metaseed.cli.output import ExitCode, echo_error
from metaseed.settings import Settings


def register_plugin_groups(app: typer.Typer, settings: Settings) -> None:
    """Add every plugin's command group to ``app``.

    Args:
        app: The command line to extend.
        settings: Where each plugin's enabled state is read.
    """
    for info in adapters.all_adapters():
        if info.commands_ref is None:
            continue
        # A plugin that is not installed may have taken its command module with
        # it (ADR 007): a placeholder group then carries the install hint.
        group = (
            info.resolve_commands()
            if adapters.is_available(info)
            else typer.Typer(
                cls=_AbsentPluginGroup, help=f"{info.name} (not installed)."
            )
        )
        app.add_typer(
            group,
            name=info.key,
            hidden=not settings.adapter_enabled(info.key),
            callback=_require_enabled(info, settings),
        )


class WithPluginGroups(TyperGroup):
    """The root group: the core's commands, then the plugins' groups.

    The plugin groups are added when the command line first lists or looks up
    a command, not when it is built. Building it at import imported every
    plugin's command module from inside ``metaseed.cli``, so a plugin module
    that imports ``metaseed.cli.output`` could not be imported first (#538).
    """

    _plugins: Any = None

    def _plugin_groups(self) -> Any:
        if self._plugins is None:
            holder = typer.Typer()
            register_plugin_groups(holder, Settings())
            self._plugins = typer.main.get_command(holder)
        return self._plugins

    def list_commands(self, ctx: Any) -> list[str]:
        own = list(super().list_commands(ctx))
        return own + [
            n for n in self._plugin_groups().list_commands(ctx) if n not in own
        ]

    def get_command(self, ctx: Any, cmd_name: str) -> Any:
        return super().get_command(ctx, cmd_name) or self._plugin_groups().get_command(
            ctx, cmd_name
        )


class _AbsentPluginGroup(TyperGroup):
    """The group of a plugin that is not installed: it holds no commands.

    Click resolves the command before running the group's callback, so a
    command of the absent plugin would be reported as unknown; this runs the
    callback first, which names the install command.
    """

    # Any: typer 0.27 carries its own click, earlier versions the click package.
    def resolve_command(self, ctx: Any, args: list[str]) -> Any:
        if self.callback is not None:
            ctx.invoke(self.callback, **ctx.params)
        return super().resolve_command(ctx, args)


def _require_enabled(
    info: adapters.AdapterInfo, settings: Settings
) -> Callable[[], None]:
    """A group callback that stops with the missing step when the plugin is unusable."""

    def callback() -> None:
        if settings.adapter_enabled(info.key):
            return
        if not adapters.is_available(info):
            echo_error(
                f"the {info.name} plugin is not installed: "
                f"uv tool install 'metaseed[{info.extra}]' "
                f"(or pip install 'metaseed[{info.extra}]' in a virtual environment)"
            )
        else:
            echo_error(
                f"the {info.name} plugin is disabled: metaseed plugin enable {info.key}"
            )
        raise typer.Exit(ExitCode.CONFIG_ERROR)

    return callback
