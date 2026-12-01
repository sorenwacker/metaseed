"""The engine: the entities of one dataset and how they link (ADR 008).

Reached through ``MetaseedClient``; see ``docs/architecture/decisions/008-engine-behind-the-client.md``.
"""

from metaseed.engine.entity_graph import EntityGraph

__all__ = ["EntityGraph"]
