"""#98: richer per-field metadata surfaced through every consumer surface.

``example``/``options``/``unit``/``label``/``tier`` must appear via
``helper.field_info``, ``forms.get_field_data``, ``client.get_entity_fields``
(FieldInfo) and ``FieldSpec.describe`` (which the MCP tools report) when a field declares them, and be
absent otherwise. ``allowed_values`` is ``constraints.enum``; ``options`` are
suggestions and never stand in for it (#776).
"""

from __future__ import annotations

from metaseed.api.client import MetaseedClient
from metaseed.facade import ProfileFacade
from metaseed.forms import get_field_data
from metaseed.specs.schema import Constraints, FieldSpec, FieldType

_SPEC = {
    "name": "demo",
    "version": "1.0",
    "root_entity": "Thing",
    "entities": {
        "Thing": {
            "fields": [
                {
                    "name": "height",
                    "type": "float",
                    "unit": "cm",
                    "label": "Plant height",
                    "example": 42.0,
                    "tier": "recommended",
                    "description": "d",
                },
                {
                    "name": "status",
                    "type": "string",
                    "constraints": {"enum": ["a", "b"]},
                    "description": "d",
                },
                {"name": "plain", "type": "string", "description": "d"},
            ]
        }
    },
}

_META_KEYS = ("example", "options", "unit", "label", "tier")


def _helper():
    return ProfileFacade(MetaseedClient.from_spec(_SPEC)).Thing


def test_field_info_carries_declared_metadata():
    info = _helper().field_info("height")
    assert info["example"] == 42.0
    assert info["unit"] == "cm"
    assert info["label"] == "Plant height"
    assert info["tier"] == "recommended"


def test_field_info_reports_the_enum_as_allowed_values():
    info = _helper().field_info("status")
    assert info["allowed_values"] == ["a", "b"]
    assert "options" not in info


def test_field_info_omits_absent_metadata():
    info = _helper().field_info("plain")
    assert not any(k in info for k in _META_KEYS)


def test_get_field_data_carries_metadata():
    fields = {
        f["name"]: f
        for f in get_field_data(
            MetaseedClient.from_spec(_SPEC).get_entity_schema("Thing")
        )
    }
    assert fields["height"]["unit"] == "cm"
    assert fields["height"]["example"] == 42.0
    assert fields["status"]["allowed_values"] == ["a", "b"]
    assert not any(k in fields["plain"] for k in _META_KEYS)


def test_client_field_info_carries_metadata():
    client = MetaseedClient.from_spec(_SPEC)
    fields = {f.name: f for f in client.get_entity_fields("Thing")}
    assert fields["height"].unit == "cm"
    assert fields["height"].label == "Plant height"
    assert fields["height"].example == 42.0
    assert fields["height"].tier == "recommended"
    assert fields["status"].allowed_values == ["a", "b"]
    assert fields["status"].options is None
    # Absent metadata is None, not fabricated.
    assert fields["plain"].unit is None
    assert fields["plain"].options is None
    assert fields["plain"].example is None


def test_the_field_description_carries_metadata():
    height = (
        FieldSpec(
            name="height",
            type=FieldType.FLOAT,
            unit="cm",
            label="Plant height",
            example=42.0,
            tier="recommended",
        )
    ).describe()
    assert height["unit"] == "cm"
    assert height["example"] == 42.0
    assert height["tier"] == "recommended"

    enum_field = (
        FieldSpec(
            name="status",
            type=FieldType.STRING,
            constraints=Constraints(enum=["a", "b"]),
        )
    ).describe()
    assert enum_field["allowed_values"] == ["a", "b"]
    assert "options" not in enum_field

    plain = FieldSpec(name="plain", type=FieldType.STRING).describe()
    assert not any(k in plain for k in _META_KEYS)


def test_fields_by_tier_groups_fields():
    tiers = _helper().fields_by_tier
    assert tiers["recommended"] == ["height"]
    assert set(tiers["optional"]) == {"status", "plain"}
    assert tiers["required"] == []
