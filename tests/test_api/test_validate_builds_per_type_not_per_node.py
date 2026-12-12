"""``validate()`` sets each entity type up once, not once per node.

``MetaseedClient.validate()`` called ``validate_entity`` per node, and each call
found the profile file again, loaded the entity's spec and built its Pydantic
model and rule engine: 1201 ISA nodes took 15.3 seconds, most of it that setup
(#638, 2026-12-12). It is the path of the web interface's Validate button.
"""

from __future__ import annotations

from typing import Any

import pytest

from metaseed import MetaseedClient
from metaseed.models import factory
from metaseed.specs.loader import SpecLoader
from metaseed.validators.engine import ValidationEngine


def _client(studies: int) -> MetaseedClient:
    client = MetaseedClient("isa", "1.0")
    inv = client.create_entity(
        "Investigation",
        {"identifier": "INV-1", "title": "test-investigation"},
        skip_validation=True,
    )
    for n in range(studies):
        study = client.create_entity(
            "Study",
            {"identifier": f"STU-{n}", "title": f"test-study-{n}"},
            parent_id=inv.id,
            skip_validation=True,
        )
        client.create_entity(
            "Source",
            {"name": f"test-source-{n}"},
            parent_id=study.id,
            skip_validation=True,
        )
    return client


def _setup_work(monkeypatch: pytest.MonkeyPatch, client: MetaseedClient) -> dict:
    counts = {"lookups": 0, "models": 0, "engines": 0}

    def counting(name: str, original: Any) -> Any:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            counts[name] += 1
            return original(*args, **kwargs)

        return wrapper

    monkeypatch.setattr(
        SpecLoader,
        "_find_profile_file",
        counting("lookups", SpecLoader._find_profile_file),
    )
    monkeypatch.setattr(
        factory,
        "create_model_from_spec",
        counting("models", factory.create_model_from_spec),
    )
    monkeypatch.setattr(
        ValidationEngine, "__init__", counting("engines", ValidationEngine.__init__)
    )
    client.validate()
    monkeypatch.undo()
    return counts


def test_the_setup_does_not_grow_with_the_nodes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    one = _setup_work(monkeypatch, _client(1))
    twenty = _setup_work(monkeypatch, _client(20))

    assert all(one.values()), f"nothing was counted: {one}"
    assert twenty == one, f"1 study: {one}, 20 studies: {twenty}"
