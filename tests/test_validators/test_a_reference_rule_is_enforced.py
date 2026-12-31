"""A Reference Integrity rule checks that its field names a record (261231).

The Builder offers *Reference Integrity* as a rule type, and a profile may
declare ``type: reference`` in ``validation_rules``. Such a rule was parsed and
never run: a repeat sample naming a sample that does not exist passed
validation. It is now checked like a field's own ``reference``, and reported
with the rule's name and message.
"""

from __future__ import annotations

from metaseed import MetaseedClient

MESSAGE = "A repeat must name a sample of this dataset."

SPEC = {
    "version": "1.0",
    "name": "repeat-probe",
    "root_entity": "Survey",
    "entities": {
        "Survey": {
            "fields": [
                {"name": "title", "type": "string", "required": True},
                {"name": "samples", "type": "list", "items": "Sample"},
            ]
        },
        "Sample": {
            "fields": [
                {"name": "sample_id", "type": "string", "is_identifier": True},
                {"name": "repeat_of", "type": "string"},
            ]
        },
    },
    "validation_rules": [
        {
            "name": "repeat_names_a_sample",
            "type": "reference",
            "applies_to": "Sample",
            "field": "repeat_of",
            "reference": "Sample.sample_id",
            "message": MESSAGE,
        }
    ],
}


def _survey_with_a_repeat_of(target: str) -> tuple[MetaseedClient, str]:
    client = MetaseedClient.from_spec(SPEC)
    survey = client.create_entity("Survey", {"title": "North field"})
    client.create_entity("Sample", {"sample_id": "S1"}, parent_id=survey.id)
    repeat = client.create_entity(
        "Sample", {"sample_id": "S3", "repeat_of": target}, parent_id=survey.id
    )
    return client, repeat.id


def _reported(client: MetaseedClient) -> list[tuple[str | None, str, str, str]]:
    return [
        (i.entity_id, i.field, i.rule, i.message)
        for i in client.validate().issues
        if i.field.endswith("repeat_of")
    ]


def test_a_repeat_naming_no_sample_is_reported_with_the_rules_message() -> None:
    client, repeat_id = _survey_with_a_repeat_of("S9")

    assert _reported(client) == [
        (repeat_id, "repeat_of", "repeat_names_a_sample", MESSAGE)
    ]


def test_a_repeat_naming_a_sample_passes() -> None:
    client, _ = _survey_with_a_repeat_of("S1")

    assert _reported(client) == []
