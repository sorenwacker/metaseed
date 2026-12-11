"""A browsable projection of what a profile becomes in SEEK, before any upload.

The SEEK page shows this so a user can see, for the profile and version they
picked, exactly which **Sample Types** (with their columns) provisioning will
create and which **Extended Metadata** attributes the Investigation, Study and
Assay records will carry — without writing anything to SEEK.

Sample Types are read from the same :func:`~metaseed.seek.provision.build_provisioning_plan`
that provisioning executes, so the preview cannot drift from what is created.
A template-bound profile (its entities name installed ISA Templates) has no
provisioned Sample Types; its preview lists each entity's template, level and
tagged columns from the same plan the sync builds the types from.
Extended Metadata is derived from the non-core fields of the ISA-native
entities, matching what the model TTL carries for the admin flow.
"""

from __future__ import annotations

from dataclasses import dataclass

from metaseed.seek.isa_types import sample_type_attribute_plans
from metaseed.seek.provision import build_provisioning_plan
from metaseed.seek.roles import SEEK_RECORD_ATTRIBUTES, entity_jerm_class
from metaseed.seek.templates import (
    LEVEL_ORDER,
    entities_by_level,
    needs_generated_assay_template,
    seek_level_for,
    template_title,
)
from metaseed.seek.values import is_seek_attribute
from metaseed.specs.schema import FieldSpec, ProfileSpec

# ISA-native records that carry Extended Metadata rather than becoming Sample
# Types. ObservationUnit is included: when it keeps its native role it is an ISA
# record, and when a profile re-roles it to Sample it appears under Sample Types
# instead (it is never both, because the role decides which list it lands in).
_EXTENDED_METADATA_ROLES = ("Investigation", "Study", "ObservationUnit", "Assay")


@dataclass(frozen=True)
class PreviewAttribute:
    """One column/attribute as it will appear in SEEK."""

    name: str
    type: str
    required: bool
    controlled_vocabulary: bool = False
    isa_tag: str | None = None


@dataclass(frozen=True)
class PreviewSampleType:
    """A Sample Type and its columns.

    Provisioned from the profile, or -- for a template-bound entity -- built at
    sync time from the installed ``template`` at ISA ``level``.
    """

    entity_type: str
    title: str
    attributes: tuple[PreviewAttribute, ...]
    template: str | None = None
    level: str | None = None


@dataclass(frozen=True)
class PreviewExtendedMetadata:
    """An ISA record (Investigation/Study/Assay/ObservationUnit) and the custom
    attributes it carries as SEEK Extended Metadata."""

    role: str
    entity_type: str
    attributes: tuple[PreviewAttribute, ...]


@dataclass(frozen=True)
class ModelPreview:
    """What a profile becomes in SEEK: Sample Types and Extended Metadata."""

    sample_types: tuple[PreviewSampleType, ...]
    extended_metadata: tuple[PreviewExtendedMetadata, ...]
    # Whether the Sample Types come from installed templates rather than from
    # provisioning; the page words its actions accordingly.
    template_bound: bool = False
    # The SEEK rules the profile's ISA Templates break, one line each; the page
    # and `seek preview` list them before anyone downloads or syncs.
    template_problems: tuple[str, ...] = ()
    # Template columns of one name with different terms, one line each: the
    # download refuses them, the sync does not (#521).
    vocabulary_clashes: tuple[str, ...] = ()
    # The generated Template the templates file adds for an Assay record with
    # no template-bound material or data file under it, named on the page so
    # the file holds nothing the page does not list (#531).
    generated_template: str | None = None


def _field_is_cv(field: FieldSpec) -> bool:
    constraints = field.constraints
    return bool(constraints and getattr(constraints, "enum", None))


def _type_name(field_type: object) -> str:
    """Plain string for a field's type, whether a FieldType enum or a str."""
    return str(getattr(field_type, "value", field_type))


def _extended_metadata(profile: ProfileSpec) -> list[PreviewExtendedMetadata]:
    records: list[PreviewExtendedMetadata] = []
    for name in sorted(profile.entities):
        entity = profile.entities[name]
        role = entity.seek.role if entity.seek else None
        jerm = entity_jerm_class(name, role, entity.ontology_term)
        if jerm not in _EXTENDED_METADATA_ROLES:
            continue
        # Core identity fields are SEEK's own record fields; nested fields are
        # structure. Neither is Extended Metadata.
        attributes = tuple(
            PreviewAttribute(
                name=f.name,
                type=_type_name(f.type),
                required=f.required,
                controlled_vocabulary=_field_is_cv(f),
            )
            for f in entity.fields
            if is_seek_attribute(f)
            and f.name not in SEEK_RECORD_ATTRIBUTES.get(jerm, frozenset())
        )
        records.append(
            PreviewExtendedMetadata(role=jerm, entity_type=name, attributes=attributes)
        )
    return records


def _template_bound_types(
    profile: ProfileSpec, by_level: dict[str, list[str]]
) -> list[PreviewSampleType]:
    """One entry per template-bound entity, in chain order."""
    types: list[PreviewSampleType] = []
    for level in LEVEL_ORDER:
        for name in by_level.get(level, []):
            entity = profile.entities[name]
            plans = sample_type_attribute_plans(
                entity, level=level, linked=level != "source"
            )
            seek_level = seek_level_for(level, plans)
            types.append(
                PreviewSampleType(
                    entity_type=name,
                    title=template_title(profile, seek_level, entity),
                    template=template_title(profile, seek_level, entity),
                    level=seek_level,
                    attributes=tuple(
                        PreviewAttribute(
                            name=a.title,
                            type=a.attribute_type_title,
                            required=a.required,
                            controlled_vocabulary=bool(a.enum),
                            isa_tag=a.isa_tag,
                        )
                        for a in plans
                    ),
                )
            )
    return types


def build_model_preview(profile: ProfileSpec) -> ModelPreview:
    """Project a profile into the SEEK model a user can browse before uploading.

    Args:
        profile: The loaded profile specification.

    Returns:
        The Sample Types (with columns) and Extended Metadata records SEEK will
        hold once the profile is provisioned.
    """
    by_level = entities_by_level(profile)
    if by_level:
        return ModelPreview(
            sample_types=tuple(_template_bound_types(profile, by_level)),
            extended_metadata=tuple(_extended_metadata(profile)),
            template_bound=True,
            template_problems=_template_problems(profile),
            vocabulary_clashes=_vocabulary_clashes(profile),
            generated_template=(
                template_title(profile, "assay - data file")
                if needs_generated_assay_template(profile)
                else None
            ),
        )
    plan = build_provisioning_plan(profile)
    sample_types = tuple(
        PreviewSampleType(
            entity_type=st.entity_type,
            title=st.title,
            attributes=tuple(
                PreviewAttribute(
                    name=a.title,
                    type=a.attribute_type_title,
                    required=a.required,
                    controlled_vocabulary=a.cv_title is not None,
                )
                for a in st.attributes
            ),
        )
        for st in plan.sample_types
    )
    return ModelPreview(
        sample_types=sample_types,
        extended_metadata=tuple(_extended_metadata(profile)),
        template_problems=_template_problems(profile),
        vocabulary_clashes=_vocabulary_clashes(profile),
    )


def _template_problems(profile: ProfileSpec) -> tuple[str, ...]:
    """The SEEK rules the profile's ISA Templates break, as lines."""
    from metaseed.seek.template_rules import template_problems

    return tuple(str(problem) for problem in template_problems(profile))


def _vocabulary_clashes(profile: ProfileSpec) -> tuple[str, ...]:
    """Template columns of one name with different terms, as lines."""
    from metaseed.seek.template_rules import vocabulary_clashes

    return tuple(str(clash) for clash in vocabulary_clashes(profile))
