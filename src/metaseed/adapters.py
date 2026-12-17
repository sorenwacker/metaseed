"""Registry of metaseed's integration adapters ("plugins").

Each built-in adapter is an optional package installed via a pip extra (e.g.
``metaseed[seek]``), and a package outside metaseed can contribute one through
the ``metaseed.plugins`` entry point group (see :func:`plugins`). Either way
the registry can be enumerated, described and toggled by the UI and the
settings layer without importing an adapter's implementation: availability (is
the extra installed?) is checked with ``importlib.util.find_spec``, and an
action's target is imported only when it runs.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import importlib.util
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, cast


@dataclass(frozen=True)
class ConfigField:
    """A configurable setting for an adapter (e.g. a service URL or API key)."""

    key: str
    """Stable identifier stored in settings (e.g. ``url``, ``api_key``)."""
    label: str
    """Human-readable label shown in the UI."""
    secret: bool = False
    """Whether the value is sensitive (rendered masked, e.g. an API key)."""
    placeholder: str = ""
    """Optional input placeholder."""
    from_check: bool = False
    """Offered as a choice from the adapter's connection check (e.g. a project),
    rather than typed. Requires the adapter to declare ``check_ref``."""


ActionKind = Literal["import", "export", "push", "validate"]


@dataclass(frozen=True)
class Action:
    """A capability a plugin exposes to a host application.

    An adapter declares its capabilities as actions so a host (the web UI, the
    hub, a CLI) can enumerate, place, and invoke them from data alone.

    ``ref`` is a lazy ``"module:function"`` path resolved only when the action is
    invoked (:meth:`resolve`), so listing the registry never imports a plugin's
    implementation or its optional dependencies — preserving this module's
    no-heavy-imports guarantee.

    ``surface`` names *where* a host should group the action's UI (e.g.
    ``"export-menu"`` vs ``"import-menu"`` vs a dataset toolbar), making placement
    data-driven instead of hard-coded per host. ``kind`` says what the action does
    (``export`` returns ``{filename: text}``; ``import`` builds a dataset; ``push``
    writes to a live service; ``validate`` is a profile-specific structural
    check ``fn(client) -> list[ValidationError]`` run by the CLI validate
    command).
    """

    kind: ActionKind
    key: str
    """Stable identifier for the action (e.g. ``ena``, ``pride-sdrf``)."""
    label: str
    """Human-readable label shown on the control."""
    ref: str
    """Lazy target as ``"module:function"`` (e.g. ``metaseed.ena.export:to_ena_xml``)."""
    surface: str = "export-menu"
    """UI surface a host groups this action under."""
    profiles: tuple[str, ...] = ()
    """Profiles the action applies to; empty means the adapter's own ``key``."""
    input_label: str = ""
    """For an ``import`` action, what the single string argument is.

    Import actions share one call shape -- ``fn(value)`` -- but not one meaning:
    ENA/PRIDE/MetaboLights take an accession, BrAPI a server URL. A host renders
    this as the field label so the prompt is honest about which it wants.
    """
    input_placeholder: str = ""
    """Example value for ``input_label`` (e.g. ``PXD000001``)."""

    def __post_init__(self) -> None:
        """Reject a malformed ``ref`` at construction rather than at dispatch.

        Without this a ref missing its ``:`` resolves to ``getattr(mod, "")``,
        surfacing as a 500 the first time a user clicks the control.
        """
        module_name, separator, attribute = self.ref.partition(":")
        if not (module_name and separator and attribute):
            msg = (
                f"Action {self.key!r}: ref must be 'module:function', got {self.ref!r}"
            )
            raise ValueError(msg)

    def resolve(self) -> Callable[..., Any]:
        """Import and return the action's callable (only when invoked).

        Only ever called on registry-owned instances: ``Action`` must not be
        constructed from user input, since ``resolve`` imports by name.
        """
        module_name, _, attribute = self.ref.partition(":")
        return cast(
            "Callable[..., Any]",
            getattr(importlib.import_module(module_name), attribute),
        )

    def applies_to(self, profile: str, *, adapter_key: str | None = None) -> bool:
        """Whether this action is offered for ``profile``.

        An explicit ``profiles`` tuple wins, and ``"*"`` in it means every
        profile — needed by an action like the DCAT card that describes any
        dataset, including Spec-Builder profiles whose names cannot be listed
        here. Otherwise the action is offered for the profile its adapter
        serves, by the convention that an adapter's ``key`` names that profile.
        ``adapter_key`` is omitted only when the caller has already established
        the adapter matches.
        """
        if self.profiles:
            return "*" in self.profiles or profile in self.profiles
        return adapter_key is None or adapter_key == profile


@dataclass(frozen=True)
class AdapterInfo:
    """Static description of an optional integration adapter."""

    key: str
    """Stable identifier, matching the package name and pip extra (e.g. ``seek``)."""
    name: str
    """Human-readable name."""
    description: str
    """One-line summary of what the adapter does."""
    direction: str
    """``import`` (fetch into metaseed), ``export`` (emit a file), or ``push``
    (write to a live service)."""
    extra: str
    """The pip extra that installs it (``pip install 'metaseed[<extra>]'``)."""
    requires: tuple[str, ...]
    """Modules whose presence means the extra is installed: third-party
    libraries, and for an adapter published as its own distribution the
    package that distribution installs (``metaseed.ena``)."""
    config_fields: tuple[ConfigField, ...] = ()
    """Per-instance configuration this adapter accepts (URLs, keys)."""
    action_path: str | None = None
    """UI path to the adapter's action page, if it has one (e.g. ``/seek``)."""
    actions: tuple[Action, ...] = field(default_factory=tuple)
    """Capabilities (imports/exports/pushes) this adapter exposes to hosts."""
    check_ref: str | None = None
    """Lazy ``"module:function"`` of a read-only connection check taking the
    stored config and returning an object with ``ok``, ``message`` and
    ``projects``; ``None`` when the adapter has nothing to connect to."""

    commands_ref: str | None = None
    """Lazy ``"module:attribute"`` of the Typer app the adapter adds to the
    command line, registered under ``key``; ``None`` when it adds none."""

    routes_ref: str | None = None
    """Lazy ``"module:function"`` the local web UI calls with ``(app, templates,
    get_state, base_url=...)`` to add the adapter's pages; ``None`` when it adds
    none. Its templates come from its plugin's ``templates_dir``."""

    spec_warnings_ref: str | None = None
    """Lazy ``"module:function"`` taking a profile and returning advisories the
    Spec Builder shows with its own; ``None`` when it has none."""

    def resolve_check(self) -> Callable[..., Any]:
        """Import and return the connection check (only when invoked)."""
        if self.check_ref is None:
            raise LookupError(f"Adapter {self.key!r} declares no connection check")
        return cast("Callable[..., Any]", _resolve(self.check_ref))

    def resolve_routes(self) -> Callable[..., None]:
        """Import and return the function that adds the adapter's web pages."""
        if self.routes_ref is None:
            raise LookupError(f"Adapter {self.key!r} declares no web routes")
        return cast("Callable[..., None]", _resolve(self.routes_ref))

    def resolve_spec_warnings(self) -> Callable[..., list[str]]:
        """Import and return the adapter's profile advisories."""
        if self.spec_warnings_ref is None:
            raise LookupError(f"Adapter {self.key!r} declares no spec warnings")
        return cast("Callable[..., list[str]]", _resolve(self.spec_warnings_ref))

    def resolve_commands(self) -> Any:
        """Import and return the adapter's command group (a ``typer.Typer``)."""
        if self.commands_ref is None:
            raise LookupError(f"Adapter {self.key!r} declares no command group")
        return _resolve(self.commands_ref)


def _resolve(ref: str) -> Any:
    """Import the module of a ``"module:attribute"`` reference and return the attribute."""
    module_name, _, attribute = ref.partition(":")
    return getattr(importlib.import_module(module_name), attribute)


ADAPTERS: tuple[AdapterInfo, ...] = (
    AdapterInfo(
        key="ena",
        name="ENA",
        description="Import public metadata for a European Nucleotide Archive accession.",
        direction="import",
        extra="ena",
        requires=("httpx", "metaseed.ena"),
        # Submitting to ENA needs a Webin account. The credentials are stored so
        # the connection check can answer whether they work -- checked against
        # ENA's test service, so confirming a password never reaches the live
        # archive.
        config_fields=(
            ConfigField("webin_username", "Webin username", placeholder="Webin-12345"),
            ConfigField("webin_password", "Webin password", secret=True),
        ),
        check_ref="metaseed.ena.connection:check_connection",
        actions=(
            Action("export", "ena", "ENA XML", "metaseed.ena.export:to_ena_xml"),
            Action(
                "import",
                "ena-import",
                "Import ENA accession",
                "metaseed.ena:import_accession",
                surface="import-menu",
                input_label="ENA accession",
                input_placeholder="PRJDA51199",
            ),
        ),
    ),
    AdapterInfo(
        key="pride",
        name="PRIDE",
        description="Import a PRIDE Archive proteomics project; export submission.px + SDRF.",
        direction="import",
        extra="pride",
        requires=("httpx", "metaseed.pride"),
        actions=(
            # One export, not two: the px file and its SDRF table are parts of a
            # single ProteomeXchange submission, so they travel together.
            Action(
                "export",
                "pride",
                "PRIDE submission",
                "metaseed.pride.export:to_pride_bundle",
            ),
            Action(
                "import",
                "pride-import",
                "Import PRIDE project",
                "metaseed.pride:import_accession",
                surface="import-menu",
                input_label="ProteomeXchange accession",
                input_placeholder="PXD000001",
            ),
            Action(
                "validate",
                "pride-submission",
                "PX submission rules",
                "metaseed.pride.validate:validate_submission",
                surface="validation",
            ),
            Action(
                "validate",
                "pride-cv",
                "PRIDE CV terms",
                "metaseed.pride.validate:validate_cv",
                surface="validation",
            ),
        ),
    ),
    AdapterInfo(
        key="brapi",
        name="BrAPI",
        # Import only, by design: BrAPI servers are read sources here, and
        # writing back would need per-server credentials and write endpoints
        # most deployments do not expose. ``to_brapi`` stays available as a
        # library call but declares no export action, so no host offers one.
        description="Import a BrAPI v2 plant-breeding server's studies into the miappe profile.",
        direction="import",
        extra="brapi",
        requires=("httpx", "metaseed.brapi"),
        actions=(
            Action(
                "import",
                "brapi-import",
                "Import from BrAPI",
                "metaseed.brapi:import_brapi",
                surface="import-menu",
                # BrAPI reads a breeding server into the miappe profile, so the
                # adapter-key-names-the-profile convention does not apply.
                profiles=("miappe",),
                input_label="BrAPI v2 server, trial or study URL",
                input_placeholder="https://test-server.brapi.org/brapi/v2",
            ),
        ),
    ),
    AdapterInfo(
        key="metabolights",
        name="MetaboLights",
        description="Import a MetaboLights metabolomics study document.",
        direction="import",
        extra="metabolights",
        requires=("httpx", "metaseed.metabolights"),
        actions=(
            Action(
                "export",
                "metabolights",
                "MetaboLights ISA-Tab",
                "metaseed.metabolights.export:to_metabolights",
            ),
            Action(
                "import",
                "metabolights-import",
                "Import MetaboLights study",
                "metaseed.metabolights:import_accession",
                surface="import-menu",
                input_label="MetaboLights study accession",
                input_placeholder="MTBLS1",
            ),
            Action(
                "validate",
                "metabolights-cv",
                "MetaboLights CV terms",
                "metaseed.metabolights.validate:validate_cv",
                surface="validation",
            ),
        ),
    ),
    AdapterInfo(
        key="dcat",
        name="DCAT",
        description="Export a dataset's catalogue record as DCAT (JSON-LD / Turtle).",
        direction="export",
        extra="dcat",
        requires=("rdflib",),
        actions=(
            # One action per serialization, each one file, so the record
            # downloads as that file rather than in a zip of both (#480).
            # Every profile: a catalogue record describes any dataset, and the
            # adapter key names a vocabulary rather than a profile, so the
            # usual key-names-the-profile convention offers it to none.
            Action(
                "export",
                "dcat-turtle",
                "DCAT record (Turtle)",
                "metaseed.dcat.export:to_dcat_turtle",
                profiles=("*",),
            ),
            Action(
                "export",
                "dcat-jsonld",
                "DCAT record (JSON-LD)",
                "metaseed.dcat.export:to_dcat_jsonld",
                profiles=("*",),
            ),
        ),
        commands_ref="metaseed.cli.commands.dcat:app",
    ),
    AdapterInfo(
        key="seek",
        name="FAIRDOM-SEEK",
        description="Export a dataset as SEEK-importable ISA RDF; push ISA content over the API.",
        direction="export",
        extra="seek",
        # httpx for the JSON:API client, rdflib for the ISA RDF export; the
        # code, profiles and pages ship in metaseed-seek (ADR 007, step 3).
        requires=("httpx", "rdflib", "metaseed.seek"),
        config_fields=(
            ConfigField("url", "SEEK URL", placeholder="http://localhost:3001"),
            ConfigField("api_key", "API key", secret=True),
            ConfigField("project_id", "Project", from_check=True),
        ),
        action_path="/seek",
        check_ref="metaseed.seek.connection:check_connection",
        commands_ref="metaseed.seek.cli:app",
        routes_ref="metaseed.seek.ui.routes:register_seek_routes",
        spec_warnings_ref="metaseed.seek.template_rules:seek_template_warnings",
    ),
    AdapterInfo(
        key="hub",
        name="Metaseed Hub",
        description="Push datasets and profiles to a metaseed-hub, and pull them back.",
        direction="push",
        extra="hub",
        requires=("httpx",),
        config_fields=(
            ConfigField("url", "Hub URL", placeholder="https://hub.example.org"),
            ConfigField("token", "Access token", secret=True),
        ),
        check_ref="metaseed.hub.connection:check_connection",
        commands_ref="metaseed.cli.commands.hub:app",
    ),
)


@dataclass(frozen=True)
class Plugin:
    """What one package contributes: adapters, and the profiles and examples
    that go with them.

    The built-in plugin is metaseed itself; any other comes from a package
    that names a ``Plugin`` under the ``metaseed.plugins`` entry point group.
    ``specs_dir`` and ``examples_dir`` are laid out as metaseed's own
    (``specs/<profile>/<version>/profile.yaml``,
    ``examples/<profile>/<version>/*.yaml``), so the three parts of one
    integration travel together.
    """

    name: str
    """The plugin's name (the entry point name, or ``metaseed``)."""
    adapters: tuple[AdapterInfo, ...] = ()
    specs_dir: Path | None = None
    examples_dir: Path | None = None
    templates_dir: Path | None = None
    """Page templates the plugin's web routes render, added to the web UI's
    template search path."""


@dataclass(frozen=True)
class BrokenPlugin:
    """An entry point that could not be loaded, and why.

    A plugin that does not appear must say so: an adapter missing from the
    list because its module failed to import looks exactly like one that was
    never installed.
    """

    name: str
    value: str
    reason: str


ENTRY_POINT_GROUP = "metaseed.plugins"

BUILTIN = Plugin(
    name="metaseed",
    adapters=ADAPTERS,
    specs_dir=Path(__file__).parent / "specs",
    examples_dir=Path(__file__).parent / "examples",
)

_discovered: tuple[tuple[Plugin, ...], tuple[BrokenPlugin, ...]] | None = None


def _entry_points() -> Iterable[importlib.metadata.EntryPoint]:
    """The ``metaseed.plugins`` entry points of the installed distributions.

    A module-level seam, so tests can announce a plugin without installing
    one.
    """
    return importlib.metadata.entry_points(group=ENTRY_POINT_GROUP)


def _load(point: importlib.metadata.EntryPoint, taken: set[str]) -> Plugin:
    """Load one entry point, or raise with the reason it is unusable."""
    try:
        plugin = point.load()
    except Exception as exc:
        raise ValueError(f"{type(exc).__name__}: {exc}") from exc
    if not isinstance(plugin, Plugin):
        raise TypeError(f"{point.value} is not a Plugin, it is {type(plugin).__name__}")
    for info in plugin.adapters:
        if info.key in taken:
            raise ValueError(f"adapter key {info.key!r} is already registered")
    return plugin


def _discover() -> tuple[tuple[Plugin, ...], tuple[BrokenPlugin, ...]]:
    global _discovered  # noqa: PLW0603 - the one process-wide cache
    if _discovered is None:
        loaded: list[Plugin] = [BUILTIN]
        broken: list[BrokenPlugin] = []
        taken = {info.key for info in BUILTIN.adapters}
        for point in _entry_points():
            try:
                plugin = _load(point, taken)
            except (TypeError, ValueError) as exc:
                broken.append(BrokenPlugin(point.name, point.value, str(exc)))
                continue
            taken.update(info.key for info in plugin.adapters)
            loaded.append(plugin)
        _discovered = (tuple(loaded), tuple(broken))
    return _discovered


def reload() -> None:
    """Discard the discovered plugins so the next call discovers again."""
    global _discovered  # noqa: PLW0603 - the one process-wide cache
    _discovered = None


def plugins() -> tuple[Plugin, ...]:
    """Every loadable plugin: the built-in one first, then each entry point.

    Discovery runs once per process; loading an entry point imports the
    registry module it names, which a plugin keeps as light as this one.
    """
    return _discover()[0]


def broken_plugins() -> tuple[BrokenPlugin, ...]:
    """The entry points that could not be loaded, each with its reason."""
    return _discover()[1]


#: The profiles a plugin distribution published from this repository
#: provides, each with the metaseed extra that installs it (ADR 007). The core
#: names them only to say what to install when one is asked for and missing; a
#: test fails when this disagrees with what the distributions publish.
PROFILE_EXTRAS: dict[str, str] = {
    "darwin-core": "profiles",
    "dissco": "profiles",
    "health-ri-core": "profiles",
    "isa": "profiles",
    "miappe": "profiles",
    "rembi": "profiles",
    "ena": "ena",
    "pride": "pride",
    "metabolights": "metabolights",
    "seek": "seek",
    "seek-ready-template": "seek",
}


def install_hint(profile: str) -> str:
    """What to install to get ``profile``, as a sentence, or ``""`` if unknown.

    Args:
        profile: The profile name that was asked for and not found.

    Returns:
        For example ``"Install metaseed[profiles] to use it."`` for ``miappe``.
    """
    extra = PROFILE_EXTRAS.get(profile.lower())
    return f"Install metaseed[{extra}] to use it." if extra else ""


def all_adapters() -> tuple[AdapterInfo, ...]:
    """Every adapter of every loadable plugin, built-in ones first."""
    return tuple(info for plugin in plugins() for info in plugin.adapters)


def specs_dirs() -> tuple[Path, ...]:
    """The specification directories the plugins carry, built-in first."""
    return tuple(p.specs_dir for p in plugins() if p.specs_dir is not None)


def examples_dirs() -> tuple[Path, ...]:
    """The example directories the plugins carry, built-in first."""
    return tuple(p.examples_dir for p in plugins() if p.examples_dir is not None)


def templates_dirs() -> tuple[Path, ...]:
    """The page-template directories the plugins carry."""
    return tuple(p.templates_dir for p in plugins() if p.templates_dir is not None)


def available_adapters() -> tuple[AdapterInfo, ...]:
    """Every adapter whose distribution and dependencies are installed."""
    return tuple(info for info in all_adapters() if is_available(info))


def spec_warnings(profile: Any) -> list[str]:
    """The advisories the installed plugins give on ``profile``.

    Each adapter contributes through its ``spec_warnings_ref`` (ADR 007); the
    Spec Builder shows them with its own, and the core names no plugin.
    """
    return [
        warning
        for info in available_adapters()
        if info.spec_warnings_ref is not None
        for warning in info.resolve_spec_warnings()(profile)
    ]


def get_adapter(key: str) -> AdapterInfo:
    """Return the adapter with ``key`` or raise ``KeyError``."""
    for info in all_adapters():
        if info.key == key:
            return info
    raise KeyError(key)


def is_known(key: str) -> bool:
    """Return whether ``key`` names a registered adapter."""
    return any(info.key == key for info in all_adapters())


def _module_present(module: str) -> bool:
    # find_spec raises (not returns None) for a dotted path whose parent package
    # is missing, so guard it — keeps `requires` free to list submodules later.
    try:
        return importlib.util.find_spec(module) is not None
    except ModuleNotFoundError:
        return False


def is_available(info: AdapterInfo) -> bool:
    """Return whether the adapter's pip extra is installed (deps importable)."""
    return all(_module_present(module) for module in info.requires)


AdapterSwitch = Callable[[str], bool]
"""A host's enable switch: adapter key to whether this instance uses it.

The web interface, the command line and the MCP server pass
``Settings.adapter_enabled``; a host with no per-instance switch passes nothing.
"""


def _offered(adapter: AdapterInfo, enabled: AdapterSwitch | None) -> bool:
    """Whether ``adapter`` is installed and, where a switch is given, enabled."""
    return is_available(adapter) and (enabled is None or enabled(adapter.key))


def actions_for_profile(
    profile: str,
    *,
    kind: ActionKind | None = None,
    surface: str | None = None,
    enabled: AdapterSwitch | None = None,
) -> tuple[Action, ...]:
    """Actions a host should offer for ``profile``, from installed adapters.

    Every installed adapter is consulted, and each action decides for itself via
    ``applies_to``: an action with an explicit ``profiles`` tuple is offered for
    those profiles, otherwise it falls back to the convention that an adapter's
    ``key`` names the profile it serves (``ena`` adapter → ``ena`` profile).
    Scanning all adapters is what makes ``profiles`` meaningful — restricting the
    search to ``_BY_KEY[profile]`` would mean an action could only ever narrow to
    nothing, never be offered for another profile. Optionally filter by ``kind``
    (import/export/push) and ``surface`` so a host can populate one UI area.

    ``enabled`` is the host's enable switch (``Settings.adapter_enabled``): an
    adapter it reports disabled offers nothing (#798). ``None`` counts every
    installed adapter as enabled, for a host with no per-instance switch.
    """
    return tuple(
        action
        for adapter in all_adapters()
        if _offered(adapter, enabled)
        for action in adapter.actions
        if action.applies_to(profile, adapter_key=adapter.key)
        and (kind is None or action.kind == kind)
        and (surface is None or action.surface == surface)
    )


def import_action_for_profile(
    profile: str, *, enabled: AdapterSwitch | None = None
) -> Action | None:
    """The importer a host should offer for ``profile``, or None.

    Every host that offers "fill this dataset from an archive" needs the same
    lookup — an ``import`` action on the ``import-menu`` surface — and each one
    filtering for itself is how the web UI and an agent tool come to disagree
    about what is on offer.

    Args:
        profile: Profile name the dataset uses (e.g. ``"pride"``).
        enabled: The host's enable switch, as for :func:`actions_for_profile`.

    Returns:
        The action to run, or None when the profile has no installed and
        enabled importer.
    """
    return next(
        iter(
            actions_for_profile(
                profile, kind="import", surface="import-menu", enabled=enabled
            )
        ),
        None,
    )


def importable_profiles(*, enabled: AdapterSwitch | None = None) -> tuple[str, ...]:
    """Profiles an installed and enabled adapter can import into, sorted.

    Names profiles rather than adapter keys, because that is what a caller was
    asked for and what it would retry with: BrAPI's adapter key is ``brapi`` but
    it imports into ``miappe``.

    Args:
        enabled: The host's enable switch, as for :func:`actions_for_profile`.

    Returns:
        Sorted, de-duplicated profile names.
    """
    profiles: set[str] = set()
    for adapter in all_adapters():
        if not _offered(adapter, enabled):
            continue
        for action in adapter.actions:
            if action.kind != "import" or action.surface != "import-menu":
                continue
            profiles.update(action.profiles or (adapter.key,))
    return tuple(sorted(profiles))


class ImportSourceError(ValueError):
    """A source-database import could not be completed."""


class NoImporterError(ImportSourceError):
    """The profile declares no importer, so nothing could be fetched."""


class EmptyImportError(ImportSourceError):
    """The importer ran but the record held no metadata.

    Separate from :class:`NoImporterError` because the remedy differs: retype
    the accession rather than choose another profile.
    """


def fetch_record(
    profile: str, value: str, *, enabled: AdapterSwitch | None = None
) -> Any:
    """Fetch one public record through ``profile``'s importer.

    The one fetch every host runs (web UI, MCP tool, CLI), so an import cannot
    behave differently depending on where it started. The CLI once read the
    result itself, as a list of entities, and failed for every importer (#682).

    Args:
        profile: Profile to import into (e.g. ``"pride"``, ``"miappe"``).
        value: The single string the importer takes: an accession for the
            archives, a server URL for BrAPI.
        enabled: The host's enable switch, as for :func:`actions_for_profile`.

    Returns:
        The ``MetaseedClient`` the importer built, holding at least one root.

    Raises:
        NoImporterError: If no installed and enabled adapter imports into
            ``profile``.
        EmptyImportError: If the importer returned no entities.
        ModuleNotFoundError: If the adapter's extra is not installed. Left to
            propagate: no host can install a package on the user's behalf.
    """
    action = import_action_for_profile(profile, enabled=enabled)
    if action is None:
        importable = ", ".join(importable_profiles(enabled=enabled)) or "none"
        raise NoImporterError(
            f"No importer for profile '{profile}'. Importable profiles: {importable}."
        )
    client = action.resolve()(value)
    if not client.get_roots():
        raise EmptyImportError(
            f"'{value}' returned no {profile} metadata; nothing was imported."
        )
    return client


class EmptyExportError(ValueError):
    """An export ran and produced no file: nothing to write or download."""


def run_export(
    action: Action,
    client: Any,
    *,
    catalog_metadata: Any = None,
    identifier: str | None = None,
) -> dict[str, str | bytes]:
    """Run one ``export`` action as every host runs it (#762).

    An export that names ``catalog_metadata`` or ``identifier`` receives them,
    so a DCAT card carries the dataset's stored title and publisher wherever it
    is exported; every other export is called with the client alone.

    Args:
        action: An action of kind ``export``.
        client: The ``MetaseedClient`` holding the dataset.
        catalog_metadata: The dataset's stored ``CatalogMetadata``, if any.
        identifier: The dataset's name.

    Returns:
        File name to content.

    Raises:
        EmptyExportError: If the export produced no file.
        ModuleNotFoundError: If the adapter's extra is not installed.
    """
    import inspect

    export_fn = action.resolve()
    context = {"catalog_metadata": catalog_metadata, "identifier": identifier}
    accepted = inspect.signature(export_fn).parameters
    files = cast(
        "dict[str, str | bytes]",
        export_fn(client, **{k: v for k, v in context.items() if k in accepted}),
    )
    if not files:
        raise EmptyExportError(
            f"Nothing to export as {action.key}: the dataset is empty or does "
            "not have the structure this format needs."
        )
    return files


def run_check(action: Action, client: Any, *, service: Any = None) -> list[Any]:
    """Run one ``validate`` action as every host runs it (#825).

    A check that names ``service`` receives the term sources to look its
    accessions up in; every other check is called with the client alone.

    Args:
        action: An action of kind ``validate``.
        client: The ``MetaseedClient`` holding the records to check.
        service: The term sources, or ``None`` for the configured ones.

    Returns:
        The check's ``ValidationError`` findings.

    Raises:
        ModuleNotFoundError: If the adapter's extra is not installed.
    """
    import inspect

    check = action.resolve()
    if "service" in inspect.signature(check).parameters:
        return list(check(client, service=service))
    return list(check(client))


def find_action(key: str) -> Action | None:
    """Return the :class:`Action` with ``key`` across all adapters, or None."""
    for adapter in all_adapters():
        for action in adapter.actions:
            if action.key == key:
                return action
    return None
