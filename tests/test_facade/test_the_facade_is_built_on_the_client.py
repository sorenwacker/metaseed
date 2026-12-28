"""A facade is built on a client, which holds the records it stores (ADR 008, step 4).

``ProfileFacade`` was a subclass of the engine: a record stored by calling
``m.Investigation(...)`` sat in an ``EntityGraph`` no client could see, and a
refused value raised pydantic's error rather than the client's.
"""

from __future__ import annotations

import pytest

from metaseed import MetaseedClient, ProfileFacade
from metaseed.api import ValidationError

INVESTIGATION = {"unique_id": "test-inv-1", "title": "test-investigation"}


def test_a_called_type_stores_the_record_in_the_facades_client() -> None:
    m = ProfileFacade("miappe", "1.2")

    investigation = m.Investigation(**INVESTIGATION)

    assert investigation.title == "test-investigation"
    assert [node.entity_type for node in m.client.get_tree()] == ["Investigation"]


def test_a_facade_over_a_client_adds_to_its_dataset() -> None:
    client = MetaseedClient("miappe", "1.2")
    client.create_entity("Investigation", INVESTIGATION)

    ProfileFacade(client).Study(
        unique_id="test-study-1",
        investigation_id="test-inv-1",
        title="test-study",
    )

    (investigation,) = client.get_tree()
    assert [child.entity_type for child in investigation.children] == ["Study"]


@pytest.mark.parametrize("make", ["create", "call"])
def test_a_refused_value_raises_the_clients_error(make: str) -> None:
    investigation = ProfileFacade("miappe", "1.2").Investigation
    build = investigation.create if make == "create" else investigation

    with pytest.raises(ValidationError) as caught:
        build(**INVESTIGATION, submission_date="not a date")

    assert [error["field"] for error in caught.value.errors] == ["submission_date"]
