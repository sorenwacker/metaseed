"""Generating the ISA Template file SEEK needs before it can export ISA-JSON.

``ISAExporter`` reads each Sample Type's ISA Template to decide whether an assay
material is a ``data_file`` or an ``other_material``
(``isa_exporter.rb:750``), and ``SampleType#is_isa_json_compliant?`` requires a
template to be present. A Sample Type built attribute-by-attribute has none, so a
structurally correct push still fails to export.

Templates are installed by an administrator: ``POST /templates/populate_template``
is admin-only and takes a ``template_json_file``. metaseed emits that file here,
the same division as the Extended Metadata Types flow
(:func:`metaseed.seek.fairds.to_fair_data_station_model_rdf`).

The attribute rules are not restated here. They come from
:func:`metaseed.seek.isa_types.sample_type_attribute_plans`, the same projection
the ISA form bodies are rendered from; this module only renders those plans in
the file's own vocabulary, where the attribute type and ISA tag are named by
title and the title flag is ``title`` rather than ``is_title``.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from metaseed.seek.isa_types import (
    entity_level,
    is_template_bound,
    sample_type_attribute_plans,
)
from metaseed.seek.roles import sample_role_entities
from metaseed.specs.ordering import child_entity_types

if TYPE_CHECKING:
    from metaseed.seek.isa_types import AttributePlan
    from metaseed.specs.schema import EntityDefSpec, ProfileSpec

# metaseed's internal level name -> the ``level`` SEEK stores on a Template.
# The assay level is not in here: it is always "assay - data file", which
# seek_level_for explains.
_SEEK_LEVELS: dict[str, str] = {
    "source": "study source",
    "sample_collection": "study sample",
    "material": "assay - material",
}

# The depth levels of a nested (untagged) material chain, in order. Only the
# first heads the chain. A tagged profile may add a ``material`` level between
# the last two; ``LEVEL_ORDER`` is the placement order over all four.
CHAIN_LEVELS: tuple[str, ...] = ("source", "sample_collection", "assay")
LEVEL_ORDER: tuple[str, ...] = ("source", "sample_collection", "material", "assay")


def template_title(
    profile: ProfileSpec, seek_level: str, entity: EntityDefSpec | None = None
) -> str:
    """The Template title an entity's Sample Types are built from.

    A template-bound entity names the template installed on the target
    instance; anything else uses a name derivable from the profile alone, the
    one *Download ISA Templates* writes, so the sync can find it again.
    """
    if entity is not None and entity.seek and entity.seek.template:
        return entity.seek.template
    # The version is in the title because SEEK shows a Template's version only
    # on its web page, and a Template cannot be deleted: corrected Templates
    # are installed next to the old ones and must be told apart (#499).
    return f"{profile.name} {seek_level} ({profile.version})"


def template_titles(
    profile: ProfileSpec, seek_level: str, entity: EntityDefSpec | None = None
) -> tuple[str, ...]:
    """The titles the sync accepts for one Template, preferred first.

    A generated Template is looked up by its versioned title, then by the
    title downloads carried before the version was added, so Templates
    installed from such a download keep working. A template-bound entity's
    title is the one the instance installed it under.
    """
    title = template_title(profile, seek_level, entity)
    if entity is not None and entity.seek and entity.seek.template:
        return (title,)
    return (title, f"{profile.name} {seek_level}")


class AmbiguousTemplateError(ValueError):
    """Several installed Templates carry the title the sync looks up.

    Attributes:
        title: The title.
        ids: The ids of the Templates carrying it.
    """

    def __init__(self, title: str, ids: Sequence[str]) -> None:
        """Name the title and the Templates that carry it."""
        self.title = title
        self.ids = tuple(ids)
        super().__init__(
            f"{len(self.ids)} ISA Templates on this SEEK are titled {title!r} "
            f"(ids {', '.join(self.ids)}); rename all but one under Templates, "
            "for example by adding the version they belong to, then re-run"
        )


def find_template_id(
    ids_per_title: Mapping[str, Sequence[str]], titles: Iterable[str]
) -> str | None:
    """The id of the installed Template with the first of ``titles`` present.

    Args:
        ids_per_title: Installed Template ids per title.
        titles: Acceptable titles, preferred first, as :func:`template_titles`
            gives them.

    Returns:
        The Template id, or None when no title is installed.

    Raises:
        AmbiguousTemplateError: When the first title present belongs to more
            than one Template. One is never chosen among several.
    """
    for title in titles:
        ids = list(ids_per_title.get(title) or [])
        if len(ids) > 1:
            raise AmbiguousTemplateError(title, ids)
        if ids:
            return ids[0]
    return None


@dataclass(frozen=True)
class InstalledTemplate:
    """One Template of a profile's download, as the push finds it on an instance.

    Attributes:
        title: The Template's title in the download.
        template_id: The installed Template the push uses, or None.
        ambiguous: Set when the title the push looks up belongs to several
            installed Templates; the push refuses it rather than choose.
        missing_columns: The download's columns the installed Template lacks,
            as when the profile changed after it was installed: SEEK keeps an
            installed Template when the file is uploaded again.
    """

    title: str
    template_id: str | None
    ambiguous: AmbiguousTemplateError | None = None
    missing_columns: tuple[str, ...] = ()


def installed_templates(
    profile: ProfileSpec,
    ids_per_title: Mapping[str, Sequence[str]],
    columns_of: Callable[[str], Collection[str]] | None = None,
) -> list[InstalledTemplate]:
    """Each Template the download writes, found on an instance as the push finds it.

    A Template is looked up by its title and, for a generated one, by the title
    without the version that downloads carried before it was added, so a host
    asking which Templates are installed gets the push's answer (hub #350).

    Args:
        profile: The profile.
        ids_per_title: Installed Template ids per title, as
            :meth:`~metaseed.seek.client.SeekClient.template_ids_per_title`
            reads them.
        columns_of: An installed Template's column names by its id, as
            :meth:`~metaseed.seek.client.SeekClient.template_attribute_ids`
            reads them; given, each installed Template names the download's
            columns it lacks.

    Returns:
        One entry per Template of the download, in its order.
    """
    found: list[InstalledTemplate] = []
    suffix = f" ({profile.version})"
    for template in to_isa_template_json(profile)["data"]:
        name = template["metadata"]["name"]
        titles = [name]
        if name.endswith(suffix):
            titles.append(name.removesuffix(suffix))
        try:
            template_id = find_template_id(ids_per_title, titles)
        except AmbiguousTemplateError as exc:
            found.append(InstalledTemplate(name, None, exc))
            continue
        missing: tuple[str, ...] = ()
        if template_id is not None and columns_of is not None:
            installed = set(columns_of(template_id))
            missing = tuple(
                column["name"]
                for column in template["data"]
                if column["name"] not in installed
            )
        found.append(InstalledTemplate(name, template_id, missing_columns=missing))
    return found


def ambiguous_templates(
    profile: ProfileSpec, ids_per_title: Mapping[str, Sequence[str]]
) -> list[AmbiguousTemplateError]:
    """The profile's Templates whose lookup would be ambiguous on this instance.

    Checked over the Templates the download writes, so a sync can refuse before
    it creates anything.
    """
    return [
        t.ambiguous for t in installed_templates(profile, ids_per_title) if t.ambiguous
    ]


def sample_chain_entities(profile: ProfileSpec) -> list[str]:
    """Sample-role entity names down the material chain, Source level first.

    Followed through the profile's own nesting rather than guessed, because the
    chain is what SEEK's ISA-JSON exporter walks: a Source yields Samples, a
    Sample yields the materials measured from it.
    """
    roles = {
        name: entity.seek.role
        for name, entity in profile.entities.items()
        if entity.seek and entity.seek.role
    }
    sample_roles = sample_role_entities(profile)

    # A tagged profile says where each entity sits; the chain is the first
    # entity at each Study level, in the profile's own order.
    by_level = entities_by_level(profile)
    if by_level:
        # Positional: index 0 is always the Source level and 1 the Sample
        # Collection level, an empty name standing for a level no entity fills.
        return [
            by_level.get(level, [""])[0] for level in ("source", "sample_collection")
        ]

    def first_sample_child(entity_name: str) -> str | None:
        entity = profile.entities.get(entity_name)
        if entity is None:
            return None
        for f in entity.fields:
            if f.items in sample_roles:
                return f.items
        return None

    start = next(
        (name for name, role in roles.items() if role == "Study"),
        profile.root_entity,
    )
    chain: list[str] = []
    current = first_sample_child(start)
    while current is not None and current not in chain:
        chain.append(current)
        current = first_sample_child(current)
    return chain


def entities_by_level(profile: ProfileSpec) -> dict[str, list[str]]:
    """Template-bound Sample-role entities grouped by chain level.

    Within a level, in the order the profile declares them. Empty for an
    untagged profile, whose levels follow from nesting instead.
    """
    grouped: dict[str, list[str]] = {}
    sample_roles = sample_role_entities(profile)
    # In declaration order: the role set's own order follows string hashing,
    # which made two downloads of one profile differ (#521).
    for name, entity in profile.entities.items():
        if name not in sample_roles:
            continue
        level = entity_level(entity)
        if level is not None:
            grouped.setdefault(level, []).append(name)
    return grouped


def declared_data_file_entity(profile: ProfileSpec, entity_type: str) -> str | None:
    """The first template-bound data-file entity an Assay entity declares.

    An Assay record with nothing under it takes an empty Sample Type of this
    template. Not a material template: SEEK's ISA-JSON exporter raises "There
    are no samples in ..." on an assay whose material type is empty, and lists
    an empty data-file type as no data files. Only an Assay entity declaring no
    data-file template needs the generated ``assay - data file`` one (#544).
    """
    for name in child_entity_types(profile).get(entity_type, []):
        entity = profile.entities.get(name)
        if is_template_bound(entity) and entity_level(entity) == "assay":
            return name
    return None


def needs_generated_assay_template(profile: ProfileSpec) -> bool:
    """Whether an Assay entity of ``profile`` declares no data-file template."""
    return any(
        declared_data_file_entity(profile, name) is None
        for name, entity in profile.entities.items()
        if entity.seek and entity.seek.role == "Assay"
    )


def seek_level_for(level: str, plans: list[AttributePlan]) -> str:
    """The SEEK template ``level`` for one level of the chain.

    The level is named by the internal chain level alone: a ``material`` level
    is ``assay - material``, the (data-file) assay level ``assay - data file``.
    Which of the two an entity is at follows from its title tag
    (:func:`~metaseed.seek.isa_types.entity_level`), so the plans carry nothing
    the level name does not already say.

    Args:
        level: The chain level.
        plans: The level's attribute plans, kept so callers need not know that
            no level consults them.

    Returns:
        The ``level`` string SEEK stores on a Template.
    """
    del plans
    if level in _SEEK_LEVELS:
        return _SEEK_LEVELS[level]
    return "assay - data file"


def _attribute(plan: AttributePlan) -> dict[str, Any]:
    """Render one attribute plan in the template file's vocabulary."""
    attribute: dict[str, Any] = {
        "name": plan.title,
        "description": plan.description,
        "dataType": plan.attribute_type_title,
        "required": plan.required,
        "isaTag": plan.isa_tag,
    }
    if plan.is_title:
        attribute["title"] = True
    if plan.enum:
        # A closed vocabulary is inline here, so an enum field needs no
        # separately provisioned Controlled Vocabulary on this route.
        attribute["CVList"] = list(plan.enum)
    if plan.allow_cv_free_text:
        attribute["allowCVFreeText"] = True
    return attribute


def template_group(profile: ProfileSpec) -> str:
    """The group SEEK lists the profile's templates under.

    ``<seek.template_group>-<version>`` when the profile names one, so every
    model version forms its own group; else the profile name.
    """
    if profile.seek is not None and profile.seek.template_group:
        return f"{profile.seek.template_group}-{profile.version}"
    return profile.name


def to_isa_template_json(profile: ProfileSpec) -> dict[str, Any]:
    """Build the ``template_json_file`` document for ``profile``.

    One template per level of the profile's material chain, named so the sync can
    find it again with :func:`template_title`.

    Args:
        profile: The profile whose Sample-role entities describe the chain.

    Returns:
        A document ready to serialise as the file an administrator uploads
        through *Add default Templates* (*Enable/disable features* in SEEK's
        server administration).
    """
    return {"data": [template for _, template in templates_by_entity(profile)]}


def templates_by_entity(
    profile: ProfileSpec,
) -> list[tuple[str | None, dict[str, Any]]]:
    """The profile's ISA Templates, each with the entity it is built from.

    The entity is ``None`` for a chain level the profile has no entity for.
    :func:`to_isa_template_json` writes the templates; the SEEK rule check
    reads them with their entities, so a problem can name the entity.
    """
    templates: list[tuple[str | None, dict[str, Any]]] = []

    def add(order: int, level: str, name: str | None) -> None:
        entity = profile.entities.get(name) if name else None
        plans = sample_type_attribute_plans(
            entity, level=level, linked=level != "source"
        )
        seek_level = seek_level_for(level, plans)
        metadata: dict[str, Any] = {
            "name": template_title(profile, seek_level, entity),
            "group": template_group(profile),
            "group_order": order,
            "temporary_name": f"{order}_{profile.name}_{level}",
            "version": profile.version,
        }
        config = entity.seek if entity is not None else None
        if config is not None and config.measurement_type:
            metadata["isa_measurement_type"] = config.measurement_type
        if config is not None and config.technology_type:
            metadata["isa_technology_type"] = config.technology_type
        metadata.update(organism="any", level=seek_level)
        template = {"metadata": metadata, "data": [_attribute(plan) for plan in plans]}
        templates.append((name if entity is not None else None, template))

    by_level = entities_by_level(profile)
    if by_level:
        # One template per template-bound entity, in chain order: the file
        # reproduces what the profile expects to find installed.
        order = 1
        for level in LEVEL_ORDER:
            for name in by_level.get(level, []):
                add(order, level, name)
                order += 1
        if needs_generated_assay_template(profile):
            # SEEK gives every assay that is not a stream a Sample Type. An
            # Assay record with nothing under it takes the data-file template
            # its Assay entity declares; one whose entity declares none takes
            # the generated assay template (``place_assay``). Without it here the
            # download lacked a Template the sync then asked for (#497); with
            # it always, CropXR's files carried one nobody uses (#544).
            add(order, "assay", None)
        return templates

    chain = sample_chain_entities(profile)
    for order, level in enumerate(CHAIN_LEVELS, start=1):
        add(order, level, chain[order - 1] if order - 1 < len(chain) else None)
    return templates
