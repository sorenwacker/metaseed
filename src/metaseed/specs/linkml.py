"""Profiles as LinkML schemas, in both directions, without loss (#471, steps 1 and 2).

:func:`to_linkml` writes a profile as a LinkML schema: entities become classes,
fields class-local attributes, with LinkML's own slots wherever one exists, so
LinkML's generators (JSON Schema, SHACL, OWL, ...) read the schema natively.
What LinkML cannot hold is kept as ``metaseed_<key>`` annotations, JSON-encoded.

Which keys need an annotation is not a hand-kept list: each element is written
natively, read back with :func:`from_linkml`'s own reader, and every key that
does not come back equal is annotated. Reading back prefers the annotation. So
the round trip is lossless by construction, and the gate test checks it on every
shipped profile. See docs/architecture/linkml.md.

Pure and dependency-free: the schema is a plain dict for ``yaml.safe_dump``.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, ValidationError

from metaseed.specs.schema import (
    EntityDefSpec,
    FieldSpec,
    ProfileSpec,
    applies_to_entity,
)

#: Annotation tags carry this prefix and the profile model's key.
ANNOTATION_PREFIX = "metaseed_"

#: A field type's LinkML range; ``ontology_term`` holds a CURIE or URI.
RANGES: dict[str, str] = {
    "string": "string",
    "integer": "integer",
    "float": "float",
    "boolean": "boolean",
    "date": "date",
    "datetime": "datetime",
    "uri": "uri",
    "ontology_term": "uriorcurie",
    # Legacy item abbreviations; read back as the canonical names, so the
    # original spelling survives as an annotation.
    "int": "integer",
    "bool": "boolean",
}
_TYPES: dict[str, str] = {
    "string": "string",
    "integer": "integer",
    "float": "float",
    "boolean": "boolean",
    "date": "date",
    "datetime": "datetime",
    "uri": "uri",
    "uriorcurie": "ontology_term",
}

_LINKML = "https://w3id.org/linkml/"


def schema_id(spec: ProfileSpec) -> str:
    """The schema's identifier: a URN, since a profile has no web address of its own."""
    return f"urn:metaseed:profile:{spec.name}:{spec.version}"


#: Says the schema's annotation values are plain YAML; without it they are
#: JSON text, as metaseed 0.76.0 wrote them.
ENCODING_TAG = f"{ANNOTATION_PREFIX}annotations"


def _encoded(value: Any) -> Any:
    """An annotation value: a scalar as it is, a list or mapping under ``value``.

    LinkML reads a mapping in an annotation as the expanded ``{tag, value}``
    form, so anything that is not a scalar goes under ``value``.
    """
    return {"value": value} if isinstance(value, dict | list) else value


def _remainder(
    original: BaseModel, recovered: BaseModel, skip: set[str]
) -> dict[str, Any]:
    """Annotations for every key of ``original`` that ``recovered`` does not reproduce."""
    found: dict[str, Any] = {}
    for key in type(original).model_fields:
        if key in skip or getattr(original, key) == getattr(recovered, key):
            continue
        # Defaults left out, so a rule reads as its author wrote it rather than
        # with every unset key as null; reading back restores them.
        trimmed = original.model_dump(mode="json", include={key}, exclude_defaults=True)
        value = (
            trimmed[key]
            if key in trimmed
            else original.model_dump(mode="json", include={key})[key]
        )
        found[f"{ANNOTATION_PREFIX}{key}"] = _encoded(value)
    return found


def _annotated(element: dict[str, Any], *, plain: bool) -> dict[str, Any]:
    """The decoded ``metaseed_`` annotations of a LinkML element."""
    annotations = element.get("annotations") or {}
    decoded: dict[str, Any] = {}
    for tag, stored in annotations.items():
        if not tag.startswith(ANNOTATION_PREFIX) or tag == ENCODING_TAG:
            continue
        # Under ``value``, or the expanded {tag, value} form.
        value: Any = stored.get("value") if isinstance(stored, dict) else stored
        decoded[tag.removeprefix(ANNOTATION_PREFIX)] = (
            value if plain else json.loads(value)
        )
    return decoded


def _is_reference(value: str | None, prefixes: dict[str, str]) -> bool:
    """Whether LinkML can resolve ``value`` as a URI or a declared CURIE."""
    if not value:
        return False
    if value.startswith(("http://", "https://", "urn:")):
        return " " not in value
    prefix, sep, local = value.partition(":")
    return bool(sep and local and prefix in prefixes and " " not in value)


# --- fields -----------------------------------------------------------------


def _slot(
    field: FieldSpec,
    *,
    owner: str,
    entities: set[str],
    prefixes: dict[str, str],
    identifier_allowed: bool,
    enums: dict[str, Any],
) -> dict[str, Any]:
    """The field as a class-local LinkML attribute, natively where possible."""
    slot: dict[str, Any] = {}
    if field.description:
        slot["description"] = field.description
    if field.label:
        slot["title"] = field.label
    field_type = str(field.type)
    if field_type == "list":
        slot["multivalued"] = True
        if field.items in entities:
            slot.update(range=field.items, inlined=True, inlined_as_list=True)
        else:
            slot["range"] = RANGES.get(field.items or "string", "string")
    elif field_type == "entity" and field.items in entities:
        slot.update(range=field.items, inlined=True)
    else:
        slot["range"] = RANGES.get(field_type, "string")
    values = field.allowed_values()
    if values and slot["range"] == "string":
        name = f"{owner}_{field.name}"
        enums[name] = {"permissible_values": {str(v): {} for v in values}}
        slot["range"] = name
    if field.required:
        slot["required"] = True
    if _is_reference(field.ontology_term, prefixes):
        slot["slot_uri"] = field.ontology_term
    if field.is_identifier and identifier_allowed:
        slot["identifier"] = True
    if field.example is not None and not isinstance(field.example, list):
        slot["examples"] = [{"value": str(field.example)}]
    constraints = field.constraints
    if constraints is not None:
        for ours, theirs in (
            ("pattern", "pattern"),
            ("minimum", "minimum_value"),
            ("maximum", "maximum_value"),
            ("min_items", "minimum_cardinality"),
            ("max_items", "maximum_cardinality"),
        ):
            value = getattr(constraints, ours)
            if value is not None:
                slot[theirs] = value
    return slot


def _field_from_slot(
    name: str,
    slot: dict[str, Any],
    *,
    classes: set[str],
    enums: dict[str, Any],
    plain: bool = True,
) -> FieldSpec:
    """The field a LinkML attribute describes, read natively, then annotated keys."""
    data: dict[str, Any] = {
        "name": name,
        "description": slot.get("description", ""),
        "required": bool(slot.get("required", False)),
    }
    target = slot.get("range", "string")
    # An enum range is a closed list for LinkML's tools, so it is the field's
    # allowed values, not its suggestions (#776).
    allowed = None
    if target in enums:
        allowed = [str(v) for v in (enums[target].get("permissible_values") or {})]
        base = "string"
    else:
        base = _TYPES.get(target, "string")
    if slot.get("multivalued"):
        data["type"] = "list"
        data["items"] = target if target in classes else base
    elif target in classes:
        data.update(type="entity", items=target)
    else:
        data["type"] = base
    if "title" in slot:
        data["label"] = slot["title"]
    if "slot_uri" in slot:
        data["ontology_term"] = slot["slot_uri"]
    if slot.get("identifier"):
        data["is_identifier"] = True
    if slot.get("examples"):
        data["example"] = slot["examples"][0].get("value")
    constraints = {
        ours: slot[theirs]
        for ours, theirs in (
            ("pattern", "pattern"),
            ("minimum", "minimum_value"),
            ("maximum", "maximum_value"),
            ("min_items", "minimum_cardinality"),
            ("max_items", "maximum_cardinality"),
        )
        if theirs in slot
    }
    if allowed is not None:
        constraints["enum"] = allowed
    if constraints:
        data["constraints"] = constraints
    data.update(_annotated(slot, plain=plain))
    return FieldSpec.model_validate(data)


# --- entities ---------------------------------------------------------------


def _class(
    name: str,
    entity: EntityDefSpec,
    *,
    root: bool,
    entities: set[str],
    prefixes: dict[str, str],
    enums: dict[str, Any],
) -> dict[str, Any]:
    cls: dict[str, Any] = {}
    if entity.description:
        cls["description"] = entity.description
    if _is_reference(entity.ontology_term, prefixes):
        cls["class_uri"] = entity.ontology_term
    if root:
        cls["tree_root"] = True
    identifiers = [f for f in entity.fields if f.is_identifier]
    attributes: dict[str, Any] = {}
    for field in entity.fields:
        slot = _slot(
            field,
            owner=name,
            entities=entities,
            prefixes=prefixes,
            identifier_allowed=len(identifiers) == 1 and str(field.type) != "list",
            enums=enums,
        )
        recovered = _field_from_slot(field.name, slot, classes=entities, enums=enums)
        notes = _remainder(field, recovered, skip=set())
        if notes:
            slot["annotations"] = notes
        attributes[field.name] = slot
    cls["attributes"] = attributes
    recovered_entity = _entity_from_class(cls, classes=entities, enums=enums)
    notes = _remainder(entity, recovered_entity, skip={"fields"})
    if notes:
        cls["annotations"] = notes
    return cls


def _entity_from_class(
    cls: dict[str, Any],
    *,
    classes: set[str],
    enums: dict[str, Any],
    plain: bool = True,
) -> EntityDefSpec:
    data: dict[str, Any] = {
        "description": cls.get("description", ""),
        "fields": [
            _field_from_slot(
                name, slot or {}, classes=classes, enums=enums, plain=plain
            )
            for name, slot in (cls.get("attributes") or {}).items()
        ],
    }
    if "class_uri" in cls:
        data["ontology_term"] = cls["class_uri"]
    data.update(_annotated(cls, plain=plain))
    return EntityDefSpec.model_validate(data)


# --- presence rules -----------------------------------------------------------

_TOKEN = re.compile(r"\s*(\(|\)|[A-Za-z_][A-Za-z0-9_]*|\S+)")
_KEYWORDS = {"AND", "OR", "NOT"}

#: A parsed presence condition: ("field", name), ("not", node), ("and"|"or", [nodes]).
Node = tuple[str, Any]


def _parse_condition(condition: str) -> Node | None:
    """The presence condition as a tree, or None when it is not pure presence logic.

    ``OR`` binds loosest, then ``AND``, then ``NOT``, as
    :class:`~metaseed.validators.rules.ConditionalRule` evaluates them. Anything
    else, such as a comparison, makes the whole condition non-native.
    """
    tokens: list[str] = [str(t) for t in _TOKEN.findall(condition) if t]
    position = 0

    def peek() -> str | None:
        return tokens[position] if position < len(tokens) else None

    def take() -> str:
        nonlocal position
        position += 1
        return tokens[position - 1]

    def expression() -> Node | None:
        parts = [term()]
        while peek() == "OR":
            take()
            parts.append(term())
        if any(p is None for p in parts):
            return None
        return parts[0] if len(parts) == 1 else ("or", parts)

    def term() -> Node | None:
        parts = [factor()]
        while peek() == "AND":
            take()
            parts.append(factor())
        if any(p is None for p in parts):
            return None
        return parts[0] if len(parts) == 1 else ("and", parts)

    def factor() -> Node | None:
        word = peek()
        if word == "NOT":
            take()
            inner = factor()
            return None if inner is None else ("not", inner)
        if word == "(":
            take()
            inner = expression()
            if peek() != ")":
                return None
            take()
            return inner
        if (
            word is not None
            and word not in _KEYWORDS
            and re.fullmatch(r"[A-Za-z_]\w*", word)
        ):
            take()
            return ("field", word)
        return None

    tree = expression()
    return tree if tree is not None and position == len(tokens) else None


def condition_fields(condition: str) -> list[str] | None:
    """The fields of a presence condition in order of mention; None if not native."""
    tree = _parse_condition(condition)
    if tree is None:
        return None
    names: list[str] = []

    def walk(node: Node) -> None:
        kind, value = node
        if kind == "field":
            if value not in names:
                names.append(value)
        elif kind == "not":
            walk(value)
        else:
            for part in value:
                walk(part)

    walk(tree)
    return names


def profile_condition_issues(profile: ProfileSpec) -> list[str]:
    """Each presence condition naming a field an entity it applies to lacks.

    A presence condition reads whether its fields hold a value, and a field the
    entity does not define never does: ``(first_name AND last_name) OR name``
    on an entity without ``name`` always demands both names, and a coordinate
    pair on an entity without either coordinate always passes. Checked at
    profile load and by ``spec_validate``, beside the predicate checks. A rule
    for ``all`` entities is not checked: it applies to whichever carry its
    fields. A comparison is not a presence condition and is not checked here.

    Args:
        profile: The profile whose rules to check.

    Returns:
        Human-readable problems naming the rule, the entity and the field;
        empty when there are none.
    """
    issues: list[str] = []
    for rule in profile.validation_rules:
        if not rule.condition or rule.applies_to == "all":
            continue
        fields = condition_fields(rule.condition) or []
        for name, entity in profile.entities.items():
            if not applies_to_entity(rule.applies_to, name):
                continue
            declared = {f.name for f in entity.fields}
            issues.extend(
                f"validation rule '{rule.name}': condition names field '{field}', "
                f"which {name} does not define, so the condition never sees it"
                for field in fields
                if field not in declared
            )
    return issues


def _class_expression(node: Node) -> dict[str, Any]:
    """A presence condition as a LinkML anonymous class expression."""
    kind, value = node
    if kind == "field":
        return {"slot_conditions": {value: {"required": True}}}
    if kind == "not":
        inner_kind, inner = value
        if inner_kind == "field":
            return {"slot_conditions": {inner: {"value_presence": "ABSENT"}}}
        return {"none_of": [_class_expression(value)]}
    return {
        "all_of" if kind == "and" else "any_of": [_class_expression(p) for p in value]
    }


def _add_native_rules(spec: ProfileSpec, classes: dict[str, Any]) -> None:
    """Write each presence-logic condition rule onto the classes it applies to.

    Derived output for LinkML's tools; metaseed reads its rules from the
    annotation. A class lacking one of the rule's fields gets none.
    """
    for rule in spec.validation_rules:
        if not rule.condition:
            continue
        tree = _parse_condition(rule.condition)
        if tree is None:
            continue
        fields = set(condition_fields(rule.condition) or [])
        for name in spec.entities:
            cls = classes.get(name)
            if (
                cls is None
                or not applies_to_entity(rule.applies_to, name)
                or not fields <= set(cls.get("attributes") or {})
            ):
                continue
            cls.setdefault("all_of", []).append(_class_expression(tree))


# --- profiles ---------------------------------------------------------------


def to_linkml(spec: ProfileSpec) -> dict[str, Any]:
    """The profile as a LinkML schema, a dict ready for ``yaml.safe_dump``."""
    prefixes: dict[str, str] = {"linkml": _LINKML, spec.name: f"{schema_id(spec)}:"}
    for key, ontology in (spec.ontologies or {}).items():
        if ontology.uri and key not in prefixes:
            prefixes[key] = ontology.uri
    entities = set(spec.entities)
    enums: dict[str, Any] = {}
    classes = {
        name: _class(
            name,
            entity,
            root=name == spec.root_entity,
            entities=entities,
            prefixes=prefixes,
            enums=enums,
        )
        for name, entity in spec.entities.items()
    }
    _add_native_rules(spec, classes)
    schema: dict[str, Any] = {
        "id": schema_id(spec),
        "name": spec.name,
        "version": spec.version,
    }
    if spec.display_name:
        schema["title"] = spec.display_name
    if spec.description:
        schema["description"] = spec.description
    schema.update(
        prefixes=prefixes,
        default_prefix=spec.name,
        default_range="string",
        imports=["linkml:types"],
        classes=classes,
    )
    if enums:
        schema["enums"] = enums
    # Set before reading back, so the read-back decodes what was just written.
    schema["annotations"] = {ENCODING_TAG: "plain"}
    schema["annotations"].update(
        _remainder(spec, _profile_from_schema(schema), skip={"entities"})
    )
    return schema


def _profile_from_schema(schema: dict[str, Any]) -> ProfileSpec:
    marker = (schema.get("annotations") or {}).get(ENCODING_TAG)
    plain = marker == "plain" or (
        isinstance(marker, dict) and marker.get("value") == "plain"
    )
    classes = schema.get("classes") or {}
    enums = schema.get("enums") or {}
    names = set(classes)
    data: dict[str, Any] = {
        "name": schema["name"],
        "version": str(schema["version"]),
        "description": schema.get("description", ""),
        "entities": {
            name: _entity_from_class(cls or {}, classes=names, enums=enums, plain=plain)
            for name, cls in classes.items()
        },
    }
    if "title" in schema:
        data["display_name"] = schema["title"]
    roots = [name for name, cls in classes.items() if (cls or {}).get("tree_root")]
    if roots:
        data["root_entity"] = roots[0]
    data.update(_annotated(schema, plain=plain))
    return ProfileSpec.model_validate(data)


def from_linkml(schema: dict[str, Any]) -> ProfileSpec:
    """The profile a LinkML schema written by :func:`to_linkml` describes."""
    return _profile_from_schema(schema)


def to_linkml_yaml(spec: ProfileSpec) -> str:
    """The profile as a LinkML schema in YAML text, as a download or ``metaseed profile linkml`` writes it."""
    import yaml

    text: str = yaml.safe_dump(to_linkml(spec), sort_keys=False, allow_unicode=True)
    return text


def profile_from_document(data: dict[str, Any]) -> ProfileSpec:
    """The profile a parsed document describes, in metaseed's format or as a LinkML schema.

    A document with ``classes`` and no ``entities`` is a LinkML schema and is
    read through :func:`from_linkml`; anything else is metaseed's own format.
    One reader for every place a person hands in a profile -- the spec
    builder's import, the hub's API and MCP tool -- so none of them decides
    the format for itself.

    Args:
        data: The parsed YAML or JSON document.

    Returns:
        The profile.

    Raises:
        ValueError: A LinkML schema this module cannot read.
        pydantic.ValidationError: A document that does not describe a valid
            profile in either format.
    """
    if "classes" in data and "entities" not in data:
        try:
            return from_linkml(data)
        except ValidationError:
            raise
        except (KeyError, TypeError, AttributeError, ValueError) as e:
            raise ValueError(f"Not a LinkML schema metaseed can read: {e}") from e
    return ProfileSpec.model_validate(data)
