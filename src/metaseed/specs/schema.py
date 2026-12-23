"""Pydantic models for profile specification schema.

This module defines the structure of YAML specification files that describe
profile entities and their fields.
"""

from collections.abc import Sequence
from enum import StrEnum
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from metaseed.specs.patterns import enforceable_pattern
from metaseed.specs.predicates import Predicate
from metaseed.specs.versioning import (
    content_hash as _content_hash,
)
from metaseed.specs.versioning import (
    require_profile_version,
)
from metaseed.specs.versioning import (
    short_hash as _short_hash,
)


class FieldType(StrEnum):
    """Supported field types in profile specifications.

    These types map to Python/Pydantic types in the model factory.
    """

    STRING = "string"
    INTEGER = "integer"
    FLOAT = "float"
    BOOLEAN = "boolean"
    DATE = "date"
    DATETIME = "datetime"
    URI = "uri"
    ONTOLOGY_TERM = "ontology_term"
    LIST = "list"
    ENTITY = "entity"  # Reference to another entity (single object)


PRIMITIVE_TYPES: frozenset[str] = frozenset(
    member.value
    for member in FieldType
    if member not in {FieldType.LIST, FieldType.ENTITY}
) | frozenset({"int", "bool"})
"""Scalar (non-container) type names accepted for a list field's ``items``.

The canonical values are derived from :class:`FieldType` so they stay in sync,
plus the legacy abbreviations ``int`` and ``bool`` that specs and the model
factory have long accepted. Used to classify the ``items`` type of a list
field: an ``items`` value not in this set names another entity and therefore
makes the field nested.
"""


class Constraints(BaseModel):
    """Field constraints for validation.

    Attributes:
        pattern: Regex pattern for string validation.
        min_length: Minimum string length.
        max_length: Maximum string length.
        minimum: Minimum numeric value.
        maximum: Maximum numeric value.
        min_items: Minimum items for list fields.
        max_items: Maximum items for list fields.
        enum: List of allowed values for enumerated fields.
    """

    model_config = ConfigDict(extra="forbid")

    pattern: str | None = None
    min_length: int | None = None
    max_length: int | None = None
    minimum: int | float | None = None
    maximum: int | float | None = None
    min_items: int | None = None
    max_items: int | None = None
    enum: list[str] | None = None

    @field_validator("pattern")
    @classmethod
    def _none_text_is_no_pattern(cls, value: str | None) -> str | None:
        """Read the text ``None`` as no pattern (#541); refuse one never enforced (#713).

        The Spec Builder rendered an unset pattern as ``None`` in its input when
        a field had another constraint, and saving the field stored it; as a
        regular expression it refused every value.
        """
        if value is None or value == "None":
            return None
        return enforceable_pattern(value)


SEEK_ROLES: tuple[str, ...] = (
    "Investigation",
    "Study",
    "ObservationUnit",
    "Sample",
    "Assay",
    "DataFile",
    "SOP",
)
"""The object types a metaseed entity may declare as its SEEK ``role``.

Defined with the ``seek`` key it validates, so the core schema needs no SEEK
plugin to read a profile (ADR 007, step 3). It is not the SEEK plugin's set of
JERM classes: ``DataFile`` and ``SOP`` are declarable roles placed by their
location, while the material classes are inferred rather than declared.
"""


ISA_TAGS: tuple[str, ...] = (
    "source",
    "source_characteristic",
    "sample",
    "sample_characteristic",
    "protocol",
    "parameter_value",
    "other_material",
    "other_material_characteristic",
    "data_file",
    "data_file_comment",
    "input",
)
"""The ISA tags a field may carry into a SEEK Sample Type attribute.

Mirrors the tag titles SEEK seeds (looked up by title, since the numeric ids are
per-instance). An ISA-JSON compliant Sample Type requires a tag on *every*
attribute, so a profile without these cannot describe which of its fields is the
protocol, which the data file, and which are characteristics.

``input`` marks the field that names the record a Sample Type's samples were
made from. A template-bound profile declares it on a field with a
``reference``; the SEEK sync reads that reference to chain the entity's Sample
Type to the one it names (``placement._input_reference``).
"""


class SeekEntityConfig(BaseModel):
    """SEEK-specific routing for an entity (used by the ``metaseed[seek]`` export).

    ``role`` is the ISA/JERM object this entity maps to in SEEK — one of
    :data:`SEEK_ROLES` — overriding the exporter's default entity-name mapping.
    It sets the emitted ``rdf:type`` only; it does not reposition the node in the
    ISA hierarchy (SEEK reads the tree positionally — see ``metaseed.seek.fairds``).

    ``template`` is the title of the ISA Template installed on the target SEEK
    that this entity's Sample Types are built from. An entity naming one is
    *template-bound*: its own fields are the template's columns, carrying their
    ``isa_tag``s, and its ISA level follows from its title tag — see
    ``docs/architecture/seek-isa-compliance.md``.
    """

    model_config = ConfigDict(extra="forbid")

    role: str | None = None
    template: str | None = None
    # The title of the Extended Metadata Type installed on the target SEEK that
    # this entity's scalar fields are pushed into (Investigation, Study and
    # Assay levels). ``extended_metadata_groups`` maps a field-name prefix onto
    # a nested (linked) attribute of that type: ``{"site": "location"}`` sends
    # ``site_latitude`` as ``location.latitude``, the way a profile flattens a
    # one-per-record fragment into prefixed fields.
    extended_metadata: str | None = None
    extended_metadata_groups: dict[str, str] | None = None
    # A template-bound assay-level entity's template metadata: SEEK's
    # ``isa_measurement_type`` and ``isa_technology_type`` (spec_version 0.9).
    measurement_type: str | None = None
    technology_type: str | None = None

    @field_validator("role")
    @classmethod
    def _role_must_be_known(cls, value: str | None) -> str | None:
        """Reject a role that is not one of :data:`SEEK_ROLES`.

        Validating against ``SEEK_ROLES`` (rather than a duplicated literal) keeps
        it the single source of truth: editing the tuple changes what this field
        accepts.
        """
        roles = SEEK_ROLES
        if value is not None and value not in roles:
            raise ValueError(f"role must be one of {roles}, got {value!r}")
        return value


class FieldSpec(BaseModel):
    """Specification for a single field in an entity.

    Attributes:
        name: Field identifier (snake_case).
        codename: BrAPI-compatible camelCase identifier (optional).
        type: Data type of the field.
        required: Whether a valid entity must carry this field. It is not
            enforced when the entity is built: metadata arrives a piece at a
            time, and refusing the whole entity would discard the values that
            are known. ``RequiredFieldsRule`` reports the missing ones at
            validation time, and the published JSON Schema still declares them
            so a consumer can decide for itself what to enforce.
        description: Human-readable description.
        ontology_term: Reference to ontology term (e.g., MIAPPE:DM-1).
        ontologies: The ontologies a value may come from, by id (e.g.
            ``["to", "co_321"]``). **Absent or empty means any ontology**: the
            value is still checked to be a real term, but not against a
            particular vocabulary. Two shipped profiles rely on this —
            ``isa`` and ``seek`` declare ``OntologyAnnotation.term_accession``
            with no list — and a consumer keying a picker off this key gets
            "unrestricted", never "no lookup at all" (#246).
        constraints: Validation constraints.
        items: For list type, the entity type of list items.
        unique_within: Uniqueness scope ("parent" or "global").
        reference: Entity.field reference for integrity validation. A
            single-valued reference to the type a record is nested under is
            its parent link, which the engine sets from the parent (#879). A
            ``parent_ref`` stored by an older profile is read as this (#877).
        dcat: DCAT/DCAT-AP property this field maps to on the dataset card
            (e.g. "dct:title", "dct:issued", "dct:license", "dcat:contactPoint").
            Only meaningful on the profile's root entity. See metaseed.dcat.
        owns: For a relationship (entity/list-of-entity) field, marks it as the
            **owning-parent** relationship (this entity contains the target) rather
            than a plain lookup/reference. Absent (None) = plain reference. Lets a
            consumer identify the containment relationship without heuristics (#137).
        reference_scope: Whether this field's ``reference`` must resolve inside
            the dataset (``"dataset"``, the default and what an absent key
            means) or may name a record held elsewhere (``"external"``). Many
            identifiers are minted outside the file that cites them — a GBIF
            taxon, a museum catalogue record, an ENA accession — and declaring
            those as plain references reported correct data as broken, so they
            were left undeclared and checked by nothing instead.
        is_identifier: Marks this field as the entity's declared identifier
            (overrides the positional first-non-reference-field convention) (#143).
        is_label: Marks this field as the entity's declared display label
            (overrides the positional first-field convention) (#143).
        example: An illustrative value for this field (drives example rows in
            generated templates/forms) (#98).
        options: Suggested values, which forms, tables and the workbook offer
            and which nothing enforces (#98, #776). The allowed values are
            ``constraints.enum``.
        unit: The expected unit, where the standard defines one (#98).
        label: A human-readable field label distinct from the machine ``name`` (#98).
        tier: Advisory completeness tier ("required" / "recommended" / "optional").
            Advisory only — ``required`` remains the validation source of truth (#98).
        within: An ontology term whose descendants are the values this field
            takes, e.g. ``JERM:00025`` for a technology-type column. Distinct
            from ``ontology_term``, which says what the column *means* rather
            than what may go in it: scoping by whole ontology cannot tell a
            technology type from a file format when both come from the same
            ontology (#229). Narrows the picker; it does not yet constrain
            validation.
        isa_tag: The ISA tag this field carries into a SEEK Sample Type attribute —
            one of :data:`ISA_TAGS`. Required on every attribute of an ISA-JSON
            compliant Sample Type; see ``docs/architecture/seek-isa-compliance.md``.
        seek_attribute_type: The SEEK attribute type title the column has, when
            the field type cannot express it (``ENA custom date``, ``Text``,
            ``Registered Data file``).
        seek_controlled_vocab: Title of the Controlled Vocabulary on the target
            SEEK the column binds, instead of one provisioned from ``enum``.
        seek_cv_free_text: Whether that vocabulary accepts values outside its terms.
        seek_isa_only: Whether the field reaches SEEK only inside the ISA-JSON
            export: SEEK's record for the entity has no attribute for it, so the
            SEEK export leaves it out of the record and its Extended Metadata.
            See ``docs/guides/seek-ready-profiles.md``.
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    codename: str | None = None
    type: FieldType
    required: bool = False
    description: str = ""
    ontology_term: str | None = None
    ontologies: list[str] | None = None
    within: str | None = None
    constraints: Constraints | None = None
    items: str | None = None
    unique_within: str | None = None
    reference: str | None = None
    reference_scope: Literal["dataset", "external"] | None = None
    dcat: str | None = None
    owns: bool | None = None
    is_identifier: bool | None = None
    is_label: bool | None = None
    example: str | int | float | bool | list[Any] | None = None
    options: list[str] | None = None
    unit: str | None = None
    label: str | None = None
    tier: Literal["required", "recommended", "optional"] | None = None
    isa_tag: str | None = None
    # Exact SEEK Sample Type column, for an entity bound to an installed ISA
    # Template: the SEEK attribute type title when the field type cannot name
    # it (``ENA custom date``, ``Registered Data file``, ``Text``), the title of
    # the instance's own Controlled Vocabulary the column binds (the one SEEK
    # created when the template was populated), and whether that vocabulary
    # accepts free text. See ``docs/architecture/seek-isa-compliance.md``.
    seek_attribute_type: str | None = None
    seek_controlled_vocab: str | None = None
    seek_cv_free_text: bool | None = None
    seek_isa_only: bool | None = None

    @model_validator(mode="before")
    @classmethod
    def _read_parent_ref_as_reference(cls, data: Any) -> Any:
        """Read a stored ``parent_ref`` as ``reference`` (#877).

        ``parent_ref`` was a second name for ``reference`` that nothing read; a
        profile or draft saved with it loads and is written without it. A
        ``reference`` set beside it stands.
        """
        if not isinstance(data, dict) or "parent_ref" not in data:
            return data
        data = dict(data)
        parent_ref = data.pop("parent_ref")
        if parent_ref and not data.get("reference"):
            data["reference"] = parent_ref
        return data

    @field_validator("isa_tag")
    @classmethod
    def _isa_tag_must_be_known(cls, value: str | None) -> str | None:
        """Reject a tag that is not one of :data:`ISA_TAGS`.

        SEEK resolves tags by title, so an unknown one is only rejected once the
        Sample Type reaches the server — and then as an ISA-JSON validation
        failure that names the missing tag rather than the typo that caused it.
        """
        if value is not None and value not in ISA_TAGS:
            raise ValueError(f"isa_tag must be one of {ISA_TAGS}, got {value!r}")
        return value

    @model_validator(mode="after")
    def _pattern_needs_text(self: Self) -> Self:
        """Refuse a pattern on a list whose items are not strings.

        On a list of strings the pattern applies to each item. On any other
        list no item can be matched against it, and the model factory once
        passed it to the list itself, failing the first entity created rather
        than the profile (#337).
        """
        constraints = self.constraints
        if (
            self.type == FieldType.LIST
            and constraints is not None
            and constraints.pattern
            and self.items != "string"
        ):
            raise ValueError(
                f"{self.name}: a pattern applies to each item of a list of "
                f"strings, but this list holds {self.items or 'no item type'}"
            )
        return self

    def allowed_values(self: Self) -> list[str] | None:
        """The values this field may take, or ``None`` when it lists none.

        ``constraints.enum`` (the Spec Builder's *Allowed Values*), the only
        list validation enforces. ``options`` are suggestions and are not
        allowed values (#776). Every form, table and export reads the allowed
        values here, so none disagrees (#535).
        """
        if self.constraints and self.constraints.enum:
            return list(self.constraints.enum)
        return None

    def describe(self: Self) -> dict[str, Any]:
        """This field as every surface that describes a field reports it.

        ``name``, ``type``, ``required`` and ``description`` always; each
        other key only when the profile declares it. ``allowed_values`` is
        :meth:`allowed_values`; ``options`` are the declared suggestions,
        which nothing enforces (#776). The engine's ``field_info``, the client's
        ``FieldInfo``, the MCP tools and resource and the Spec Builder's
        diagram all report this, or a subset of it, so none can drop a key
        the others report (#750).
        """
        info: dict[str, Any] = {
            "name": self.name,
            "type": self.type.value,
            "required": self.required,
            "description": self.description,
        }
        declared: dict[str, Any] = {
            "codename": self.codename,
            "items": self.items,
            "reference": self.reference,
            "ontology_term": self.ontology_term,
            "ontologies": self.ontologies,
            "within": self.within,
            "constraints": (
                self.constraints.model_dump(exclude_none=True)
                if self.constraints
                else None
            ),
            "allowed_values": self.allowed_values(),
            "example": self.example,
            "options": self.options,
            "unit": self.unit,
            "label": self.label,
            "tier": self.tier,
        }
        info.update({k: v for k, v in declared.items() if v not in (None, "", [], {})})
        return info

    def is_nested(self: Self) -> bool:
        """Check if this field represents a nested entity.

        A field is nested if it's a single entity reference or a list
        of entity references (not primitive types).

        Returns:
            True if this field contains nested entities, False otherwise.
        """
        if self.type == FieldType.ENTITY:
            return True
        if self.type == FieldType.LIST and self.items:
            return self.items not in PRIMITIVE_TYPES
        return False


def comparable_entity_name(name: str) -> str:
    """An entity name in the one form every caller's spelling reduces to.

    A profile writes ``SampleAttribute``; the dataset validator reaches a
    nested child as ``sample_attribute`` and its own root as ``sampletype``.
    Comparing on case alone matched the root and missed every nested entity,
    silently disabling 54 shipped rules — and the load-time predicate checks
    repeated the same split one layer up by comparing exact-case. One
    normaliser, imported by both, is what keeps the two answers the same.
    """
    return name.lower().replace("_", "").replace("-", "")


def applies_to_entity(applies_to: list[str] | str, entity: str) -> bool:
    """Whether a rule's ``applies_to`` covers ``entity``, however spelled.

    ``"all"`` covers everything; any other bare string names exactly one
    entity — it is not a synonym for all, which is how a load-time check once
    read it.
    """
    if applies_to == "all":
        return True
    wanted = comparable_entity_name(entity)
    names = [applies_to] if isinstance(applies_to, str) else applies_to
    return any(comparable_entity_name(name) == wanted for name in names)


def rename_in_applies_to(
    applies_to: list[str] | str, entity: str, new_name: str | None
) -> list[str] | str:
    """``applies_to`` with ``entity`` renamed, or left out when ``new_name`` is None.

    Names are matched as :func:`applies_to_entity` matches them, so a rule that
    spells the entity another way follows a rename or a delete too. ``"all"``
    is returned unchanged.

    Args:
        applies_to: A rule's ``applies_to``.
        entity: The entity renamed or deleted.
        new_name: Its new name; ``None`` when it was deleted.

    Returns:
        The new ``applies_to``; an empty list when the rule named only
        ``entity`` and ``entity`` was deleted.
    """
    if applies_to == "all":
        return applies_to
    wanted = comparable_entity_name(entity)
    names = [applies_to] if isinstance(applies_to, str) else applies_to
    renamed = [
        name if comparable_entity_name(name) != wanted else new_name for name in names
    ]
    kept = [name for name in renamed if name is not None]
    if isinstance(applies_to, str) and kept:
        return kept[0]
    return kept


def identifying_field(fields: Sequence[FieldSpec]) -> FieldSpec | None:
    """The field an entity is keyed by, declared or inferred.

    A field marked ``is_identifier`` wins. Absent one, the convention is the
    first field that is not a reference — a reference points at another entity
    rather than identifying this one. The result is what index keys and node IDs
    are built from.

    One definition, used by everything that has to agree on it: the facade's
    :attr:`~metaseed.engine.helper.EntityHelper.identifier_field`, the advisory
    that reports a weak one, and the comparator that decides whether a new
    version re-keys existing data. Three copies of an inference rule is three
    chances to disagree about what a dataset is keyed by.

    Args:
        fields: The entity's field specs, in declaration order.

    Returns:
        The field, or ``None`` when the entity has nothing but references.
    """
    for field in fields:
        if field.is_identifier:
            return field
    for field in fields:
        if not field.reference:
            return field
    return None


def _check_single_marked_field(fields: list[FieldSpec], entity_label: str) -> None:
    """Reject an entity that marks more than one identifier or label field.

    ``is_identifier`` and ``is_label`` each designate a single field; two of
    either on one entity is an authoring error, caught at load time rather than
    silently resolving to whichever the code happens to see first.

    Args:
        fields: The entity's field specs.
        entity_label: A name for the entity, used in the error message.

    Raises:
        ValueError: If two fields set the same singular marker.
    """
    for marker in ("is_identifier", "is_label"):
        marked = [f.name for f in fields if getattr(f, marker)]
        if len(marked) > 1:
            raise ValueError(
                f"{entity_label}: at most one field may set {marker}; found {marked}"
            )


class EntitySpec(BaseModel):
    """Specification for a profile entity.

    Attributes:
        name: Entity name (PascalCase).
        version: Profile version (e.g., "1.1").
        ontology_term: Reference to PPEO ontology term.
        description: Human-readable description.
        fields: List of field specifications.
        example: Example values for this entity (for documentation and testing).
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    version: str
    ontology_term: str | None = None
    description: str = ""
    fields: list[FieldSpec] = []
    example: dict[str, str | int | float | bool | list[Any]] | None = None

    @model_validator(mode="after")
    def _check_single_markers(self: Self) -> Self:
        _check_single_marked_field(self.fields, self.name)
        return self

    def get_required_fields(self: Self) -> list[FieldSpec]:
        """Return the fields a valid entity must carry.

        These are reported by validation when absent rather than enforced when
        the entity is built; see ``FieldSpec.required``.

        Returns:
            List of FieldSpec objects where required is True.
        """
        return [f for f in self.fields if f.required]

    def get_optional_fields(self: Self) -> list[FieldSpec]:
        """Return list of optional fields.

        Returns:
            List of FieldSpec objects where required is False.
        """
        return [f for f in self.fields if not f.required]


class EntityDefSpec(BaseModel):
    """Entity definition within a unified profile spec.

    Similar to EntitySpec but without name/version (inherited from profile).
    """

    model_config = ConfigDict(extra="forbid")

    ontology_term: str | None = None
    description: str = ""
    fields: list[FieldSpec] = []
    example: dict[str, str | int | float | bool | list[Any]] | None = None
    seek: SeekEntityConfig | None = None

    @model_validator(mode="after")
    def _check_single_markers(self: Self) -> Self:
        _check_single_marked_field(self.fields, "entity")
        return self


class ValidationRuleSpec(BaseModel):
    """Validation rule definition in profile spec.

    Attributes:
        name: Rule identifier.
        description: What the rule checks.
        type: Explicit rule type. If not specified, inferred from fields.
            Supported types: conditional, date_range, coordinate_pair,
            cardinality, uniqueness, reference.
        message: Custom error message. If not specified, default message used.
        applies_to: List of entity names or "all".
        field: Field the rule applies to (optional).
        condition: Rule condition expression.
        pattern: Regex pattern for pattern rules.
        minimum: Minimum value for numeric range rules.
        maximum: Maximum value for numeric range rules.
        enum: Allowed values for vocabulary rules.
        reference: Entity.field reference for integrity rules.
        unique_within: Scope for uniqueness rules (e.g., "parent", "global").
        min_items: Minimum items for list cardinality rules.
        max_items: Maximum items for list cardinality rules.
        lat_field: Latitude field name for coordinate_pair rules.
        lon_field: Longitude field name for coordinate_pair rules.
        start_field: Start field name for date_range rules.
        end_field: End field name for date_range rules.
        where: Predicate selecting which items a cardinality rule counts, or
            which records a uniqueness rule compares. A rule about *some* of a
            collection had no expression before it, so "exactly one attribute is
            the display column" lived in a checker outside metaseed (#211). See
            :mod:`metaseed.specs.predicates`.
        when: Predicate deciding whether ``require`` applies to a record. The
            legacy ``condition`` tests only whether fields are *present*, so
            "required when another field holds a particular value" could not be
            written (#211). The two are alternatives, not layers: a rule setting
            both is rejected rather than resolved by precedence.
        require: Fields a record must carry when ``when`` holds.
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str = ""
    type: str | None = None
    message: str | None = None
    applies_to: list[str] | str = "all"
    field: str | None = None
    condition: str | None = None
    pattern: str | None = None
    minimum: float | None = None
    maximum: float | None = None
    enum: list[str] | None = None
    reference: str | None = None
    unique_within: str | None = None
    min_items: int | None = None
    max_items: int | None = None
    lat_field: str | None = None
    lon_field: str | None = None
    start_field: str | None = None
    end_field: str | None = None
    where: Predicate | None = None
    when: Predicate | None = None
    require: list[str] | None = None

    @field_validator("pattern")
    @classmethod
    def _pattern_is_enforceable(cls, value: str | None) -> str | None:
        """Refuse a pattern the validation engine cannot compile (#713)."""
        return None if value is None else enforceable_pattern(value)


class OntologyDefinition(BaseModel):
    """Definition of an ontology used in the profile.

    Attributes:
        name: Human-readable name (e.g., "Plant Ontology").
        uri: Namespace URI (e.g., "http://purl.obolibrary.org/obo/po.owl").
        ols_id: OLS4 identifier for lookups (e.g., "po").
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    uri: str | None = None
    ols_id: str | None = None


class SeekProfileConfig(BaseModel):
    """SEEK settings of a whole profile (spec_version 0.9).

    ``template_group`` names the group SEEK lists the profile's ISA Templates
    under; each template's group is that name followed by the profile version
    (``CropXR-1.3.0``). Unset, the group is the profile name.
    """

    model_config = ConfigDict(extra="forbid")

    template_group: str | None = None


class ProfileSpec(BaseModel):
    """Unified profile specification containing all entities.

    A profile spec defines a complete metadata standard (e.g., MIAPPE v1.1)
    in a single YAML file.

    Attributes:
        spec_version: Version of the **specification format** -- the YAML
            vocabulary metaseed understands (e.g., "0.1", "0.2"). Changes when
            metaseed adds a construct, never because a profile was edited.
        version: Version of the **profile** itself -- this metadata standard
            (e.g., "1.1", "1.2.1"). Must be ``MAJOR.MINOR[.PATCH]``: MAJOR means a
            dataset valid under the previous version may fail, MINOR means it
            stays valid, PATCH means only editorial text changed.
            Unrelated to ``spec_version``; see metaseed.specs.versioning.
        name: Profile name (e.g., "MIAPPE").
        display_name: Human-friendly name for UI (e.g., "MIAPPE").
        description: Description of the profile.
        ontology: Base ontology used (e.g., "PPEO").
        ontologies: Dictionary of ontology prefix to definition (spec_version 0.2+).
        root_entity: Primary entity type for this profile (e.g., "Investigation").
        validation_rules: Cross-entity validation rules.
        entities: Dictionary of entity name to definition.
    """

    model_config = ConfigDict(extra="forbid")

    spec_version: str = "0.1"
    version: str
    name: str
    display_name: str | None = None
    description: str = ""
    ontology: str | None = None
    ontologies: dict[str, OntologyDefinition] | None = None
    root_entity: str = "Investigation"
    validation_rules: list[ValidationRuleSpec] = []
    entities: dict[str, EntityDefSpec] = {}
    seek: SeekProfileConfig | None = None

    @field_validator("version")
    @classmethod
    def _version_must_be_major_minor(cls, value: str) -> str:
        """Reject a profile version that is not ``MAJOR.MINOR[.PATCH]``.

        Enforced here rather than at the call sites so every entry point --
        ``SpecLoader``, YAML import, direct construction -- agrees, and so a
        version that could not be compared or ordered never enters the system.
        """
        return require_profile_version(value)

    @property
    def content_hash(self: Self) -> str:
        """Canonical hash of this spec's exact content (``sha256:<64 hex>``).

        Identifies the document, where ``version`` only relates it to its
        predecessor: two specs may both declare version "1.1" and differ. See
        :func:`metaseed.specs.versioning.canonical_json` for the rule.
        """
        return _content_hash(self)

    @property
    def short_hash(self: Self) -> str:
        """Abbreviated :attr:`content_hash` for display (``sha256:<12 hex>``)."""
        return _short_hash(self)

    def _to_pascal_case(self: Self, name: str) -> str:
        """Convert snake_case to PascalCase.

        Args:
            name: Name in snake_case (e.g., "biological_material").

        Returns:
            Name in PascalCase (e.g., "BiologicalMaterial").
        """
        return "".join(word.capitalize() for word in name.split("_"))

    def get_entity(self: Self, entity_name: str) -> EntitySpec:
        """Get an EntitySpec for a specific entity.

        Args:
            entity_name: Name of the entity (snake_case or PascalCase).

        Returns:
            EntitySpec with name and version populated.

        Raises:
            KeyError: If entity not found.
        """
        # Try exact match first
        if entity_name in self.entities:
            entity_def = self.entities[entity_name]
            return EntitySpec(
                name=entity_name,
                version=self.version,
                ontology_term=entity_def.ontology_term,
                description=entity_def.description,
                fields=entity_def.fields,
                example=entity_def.example,
            )

        # Try PascalCase conversion (for snake_case input)
        pascal_name = self._to_pascal_case(entity_name)
        if pascal_name in self.entities:
            entity_def = self.entities[pascal_name]
            return EntitySpec(
                name=pascal_name,
                version=self.version,
                ontology_term=entity_def.ontology_term,
                description=entity_def.description,
                fields=entity_def.fields,
                example=entity_def.example,
            )

        # Any other spelling, compared as every reader of an entity name
        # compares it (#748): case, underscores and hyphens aside.
        entity_normalized = comparable_entity_name(entity_name)
        for name, entity_def in self.entities.items():
            if comparable_entity_name(name) == entity_normalized:
                return EntitySpec(
                    name=name,
                    version=self.version,
                    ontology_term=entity_def.ontology_term,
                    description=entity_def.description,
                    fields=entity_def.fields,
                    example=entity_def.example,
                )

        raise KeyError(
            f"Entity '{entity_name}' not found in profile {self.name} v{self.version}"
        )

    def list_entities(self: Self) -> list[str]:
        """List all entity names in the profile.

        Returns:
            List of entity names.
        """
        return list(self.entities.keys())
