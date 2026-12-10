"""SEEK's rules for ISA Templates, checked before SEEK sees them (#496).

SEEK validates a Template's attributes by their ISA tags only once it installs
the Template or builds a Study or Assay from it, and its messages do not name
the profile's entity or field. The rules here are SEEK 1.18's own
(``app/forms/isa_study.rb``, ``app/forms/isa_assay.rb``,
``TemplateAttribute#input_attribute?``), applied to the templates
:func:`~metaseed.seek.templates.to_isa_template_json` writes. See
docs/guides/seek-ready-profiles.md, *SEEK's rules for ISA Templates*.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from metaseed.seek.templates import templates_by_entity

if TYPE_CHECKING:
    from metaseed.specs.schema import EntityDefSpec, ProfileSpec

#: SEEK's attribute type for a list of linked samples, the only one an input can be.
SAMPLE_LIST = "Registered Sample List"


@dataclass(frozen=True)
class TemplateProblem:
    """One way a profile's ISA Template breaks a SEEK rule.

    Attributes:
        template: The Template's title.
        entity: The profile entity the Template is built from, if any.
        field: The entity's field the attribute comes from, if any.
        rule: What is wrong, in SEEK's terms.
    """

    template: str
    entity: str | None
    field: str | None
    rule: str

    def __str__(self) -> str:
        """The problem as one line naming entity and field."""
        where = ".".join(part for part in (self.entity, self.field) if part)
        return f"{where or self.template}: {self.rule}"


def template_problems(profile: ProfileSpec) -> list[TemplateProblem]:
    """Every SEEK rule the profile's ISA Templates break.

    Args:
        profile: The profile.

    Returns:
        The problems, in template order; empty when SEEK accepts them all.
    """
    problems: list[TemplateProblem] = []
    for entity_name, template in templates_by_entity(profile):
        entity = profile.entities.get(entity_name) if entity_name else None
        broken = _input_rules(template["data"]) + _level_rules(
            template["metadata"]["level"], template["data"]
        )
        problems.extend(
            TemplateProblem(
                template=template["metadata"]["name"],
                entity=entity_name,
                field=_field_of(entity, attribute),
                rule=rule,
            )
            for rule, attribute in broken
        )
    return problems


def seek_template_warnings(profile: ProfileSpec) -> list[str]:
    """The problems as warnings for ``spec validate``, for a SEEK-mapped profile.

    A warning, not a defect: the profile works without SEEK. The download of
    the ISA Templates and the sync refuse such a profile instead.
    """
    if not any(e.seek for e in profile.entities.values()):
        return []
    try:
        problems = template_problems(profile)
    except Exception:  # a draft that does not build is validate()'s to report
        return []
    return [f"SEEK ISA Template: {problem}" for problem in problems] + (
        _unversioned_template_titles(profile)
    )


def _unversioned_template_titles(profile: ProfileSpec) -> list[str]:
    """A warning per profile-named template title without the profile version.

    SEEK's API returns neither a Template's group nor its version, so the sync
    finds a Template by title alone, and two model versions installed under one
    title make it stop on the duplicates (#533).
    """
    return [
        f"SEEK ISA Template: {name} names the template {entity.seek.template!r}, "
        f"whose title lacks the profile version {profile.version}; write "
        f"{entity.seek.template + ' (' + profile.version + ')'!r}, or the sync "
        "cannot tell it from another version's template of the same title"
        for name, entity in profile.entities.items()
        if entity.seek
        and entity.seek.template
        and profile.version not in entity.seek.template
    ]


def _input_rules(
    attributes: list[dict[str, Any]],
) -> list[tuple[str, dict[str, Any] | None]]:
    """What SEEK needs of any attribute tagged ``input``."""
    broken: list[tuple[str, dict[str, Any] | None]] = []
    for attribute in attributes:
        if attribute.get("isaTag") != "input":
            continue
        if "input" not in str(attribute.get("name", "")).lower():
            broken.append(
                (
                    f"tagged 'input', but its title {attribute.get('name')!r} does "
                    "not contain 'input', which SEEK requires to recognise an "
                    "input (SEEK's Add default Templates upload fails on it)",
                    attribute,
                )
            )
        if attribute.get("dataType") != SAMPLE_LIST:
            broken.append(
                (f"tagged 'input', but its type is not a {SAMPLE_LIST}", attribute)
            )
    return broken


def _level_rules(
    level: str, attributes: list[dict[str, Any]]
) -> list[tuple[str, dict[str, Any] | None]]:
    """The per-level rules a Template's attributes break."""
    broken: list[tuple[str, dict[str, Any] | None]] = []

    def exactly_one(*tags: str) -> None:
        found = [a for a in attributes if a.get("isaTag") in tags]
        if len(found) != 1:
            named = " or ".join(repr(t) for t in tags)
            broken.append(
                (f"needs exactly one attribute tagged {named}, has {len(found)}", None)
            )

    def tagged(*, except_input: bool) -> None:
        for attribute in attributes:
            if attribute.get("isaTag"):
                continue
            if except_input and "Input" in str(attribute.get("name", "")):
                continue
            broken.append(
                ("has no ISA tag; SEEK needs one on every attribute", attribute)
            )

    is_input = [
        a
        for a in attributes
        if a.get("isaTag") == "input"
        and "input" in str(a.get("name", "")).lower()
        and a.get("dataType") == SAMPLE_LIST
    ]
    if level == "study source":
        tagged(except_input=False)
        exactly_one("source")
    elif level == "study sample":
        tagged(except_input=True)
        exactly_one("sample")
        exactly_one("protocol")
        if not any(a.get("dataType") == SAMPLE_LIST for a in attributes):
            broken.append((f"needs a {SAMPLE_LIST} attribute, the input", None))
    elif level.startswith("assay"):
        tagged(except_input=False)
        exactly_one("protocol")
        exactly_one("data_file", "other_material")
        if len(is_input) != 1:
            broken.append(
                (
                    "needs exactly one input attribute (tagged 'input', 'input' "
                    f"in its title, a {SAMPLE_LIST}), has {len(is_input)}",
                    None,
                )
            )
    return broken


def _field_of(
    entity: EntityDefSpec | None, attribute: dict[str, Any] | None
) -> str | None:
    """The entity field an attribute is written from, when it is one."""
    if entity is None or attribute is None:
        return None
    name = attribute.get("name")
    return name if any(f.name == name for f in entity.fields) else None
