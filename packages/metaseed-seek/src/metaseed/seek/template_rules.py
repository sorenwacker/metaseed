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
from typing import TYPE_CHECKING, Any, Protocol

from metaseed.seek.model_export import same_terms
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
    except Exception:  # noqa: BLE001 - a draft may break the template build anywhere; validate() reports it beside these warnings, and raising would lose that report
        return []
    clashes = [f"SEEK ISA Template: {clash}" for clash in vocabulary_clashes(profile)]
    return (
        [f"SEEK ISA Template: {problem}" for problem in problems]
        + clashes
        + _unversioned_template_titles(profile)
    )


class VocabularyReader(Protocol):
    """The reads of a SEEK instance the vocabulary check makes."""

    def controlled_vocab_ids_by_title(self) -> dict[str, list[str]]:
        """Vocabulary title -> the ids of the vocabularies of that title."""
        ...

    def controlled_vocab_terms(self, vocabulary_id: str) -> list[str]:
        """A vocabulary's term labels, in order."""
        ...


@dataclass(frozen=True)
class VocabularyClash:
    """Template columns of one name whose terms differ.

    SEEK's *Add default Templates* links a column to the vocabulary titled like
    the column, so these columns would share one vocabulary on an instance.

    Attributes:
        column: The shared column name.
        columns: ``(entity, terms)`` per distinct term list, in template order.
    """

    column: str
    columns: tuple[tuple[str, tuple[str, ...]], ...]

    def __str__(self) -> str:
        """The clash as one line naming every entity and its terms."""
        listed = "; ".join(
            f"{entity}.{self.column} ({', '.join(terms)})"
            for entity, terms in self.columns
        )
        return (
            f"columns named {self.column!r} list different terms: {listed}. SEEK "
            "links a template column to the vocabulary titled like the column, so "
            "they would share one vocabulary; rename one of them"
        )


@dataclass(frozen=True)
class VocabularyMismatch:
    """A column SEEK would link to an instance vocabulary with other terms.

    Attributes:
        column: The column name, which is the vocabulary title SEEK looks up.
        entities: The entities whose templates carry the column.
        vocabulary_id: The instance vocabulary SEEK would take.
        instance_terms: That vocabulary's terms.
        profile_terms: The terms the profile lists for the column.
    """

    column: str
    entities: tuple[str, ...]
    vocabulary_id: str
    instance_terms: tuple[str, ...]
    profile_terms: tuple[str, ...]


def _vocabulary_columns(
    profile: ProfileSpec,
) -> dict[str, list[tuple[str, tuple[str, ...]]]]:
    """Column name -> ``(entity, terms)`` of each template column with a ``CVList``."""
    columns: dict[str, list[tuple[str, tuple[str, ...]]]] = {}
    for entity_name, template in templates_by_entity(profile):
        owner = entity_name or template["metadata"]["name"]
        for attribute in template["data"]:
            terms = attribute.get("CVList")
            if terms:
                columns.setdefault(attribute["name"], []).append((owner, tuple(terms)))
    return columns


def vocabulary_clashes(profile: ProfileSpec) -> list[VocabularyClash]:
    """Template columns of one name that list different terms (#521).

    SEEK's *Add default Templates* (``template_extractor.rb``) links each
    Controlled Vocabulary column to the instance vocabulary titled like the
    column and creates one from the ``CVList`` only when none exists; the file
    has no field naming another vocabulary. Columns of one name therefore share
    one vocabulary, and the terms of all but the first are lost. Terms in
    another order are the same vocabulary: the order only orders SEEK's display.

    Args:
        profile: The profile.

    Returns:
        One clash per column name, in template order; empty when none.
    """
    clashes: list[VocabularyClash] = []
    for column, uses in _vocabulary_columns(profile).items():
        distinct: dict[frozenset[str], tuple[str, tuple[str, ...]]] = {}
        for entity, terms in uses:
            distinct.setdefault(frozenset(terms), (entity, terms))
        if len(distinct) > 1:
            clashes.append(VocabularyClash(column, tuple(distinct.values())))
    return clashes


def instance_vocabulary_mismatches(
    profile: ProfileSpec, client: VocabularyReader
) -> list[VocabularyMismatch]:
    """Columns SEEK would link to an instance vocabulary with other terms (#521).

    SEEK looks the vocabulary up with ``find_by(title:)``, which takes one of
    that title whatever terms it holds. The query sets no order; the one
    compared here is the oldest (lowest id), the row an unchanged table
    returns first.

    Args:
        profile: The profile.
        client: The connected instance.

    Returns:
        One mismatch per column name and term list, in template order; empty
        when every column would get its own terms or a new vocabulary.
    """
    ids_by_title = client.controlled_vocab_ids_by_title()
    mismatches: list[VocabularyMismatch] = []
    for column, uses in _vocabulary_columns(profile).items():
        ids = ids_by_title.get(column)
        if not ids:
            continue
        first = min(ids, key=int)
        held = tuple(client.controlled_vocab_terms(first))
        # Each distinct term list is compared: in a profile with a clash, one
        # column can match while another of the same name would lose its terms.
        by_terms: dict[frozenset[str], list[str]] = {}
        wanted: dict[frozenset[str], tuple[str, ...]] = {}
        for entity, terms in uses:
            key = frozenset(terms)
            by_terms.setdefault(key, [])
            if entity not in by_terms[key]:
                by_terms[key].append(entity)
            wanted.setdefault(key, terms)
        mismatches.extend(
            VocabularyMismatch(
                column=column,
                entities=tuple(entities),
                vocabulary_id=first,
                instance_terms=held,
                profile_terms=wanted[key],
            )
            for key, entities in by_terms.items()
            if not same_terms(held, wanted[key])
        )
    return mismatches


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
