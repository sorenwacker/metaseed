"""The engine under a client, for the tests that check the engine itself.

No host reaches past ``MetaseedClient`` (ADR 008); a test of what the engine
stores, links or walks has to. It does so here, so the one private read is in
one place.
"""

from __future__ import annotations

from metaseed.api import MetaseedClient
from metaseed.engine import EntityGraph


def engine_of(client: MetaseedClient) -> EntityGraph:
    """The ``EntityGraph`` that holds ``client``'s dataset."""
    return client._graph
