"""Interactive facade for creating profile entities.

This module provides a user-friendly API with tab completion and help
for creating MIAPPE, ISA, and other profile entities.

A facade is built on a ``MetaseedClient``, ``facade.client``, which holds the
records it stores (ADR 008). Each entity type is an ``EntityType``.

Example:
    >>> from metaseed.facade import ProfileFacade
    >>> miappe = ProfileFacade("miappe", "1.1")
    >>> miappe.entities  # List all entities
    >>> miappe.Investigation.help()  # Show help for Investigation
    >>> inv = miappe.Investigation(unique_id="INV-001", title="My Investigation")
    >>> miappe.client.get_tree()  # inv is stored in the facade's client

Convenience functions:
    >>> from metaseed.facade import miappe, isa, ena
    >>> m = miappe()
    >>> i = isa()
    >>> e = ena()
"""

from metaseed.facade.core import ProfileFacade
from metaseed.facade.entity_type import EntityType, validate_ontology_term
from metaseed.facade.profiles import (
    darwin_core,
    dissco,
    ena,
    health_ri_core,
    isa,
    metabolights,
    miappe,
    pride,
    rembi,
)

__all__ = [
    "EntityType",
    "ProfileFacade",
    "darwin_core",
    "dissco",
    "ena",
    "health_ri_core",
    "isa",
    "metabolights",
    "miappe",
    "pride",
    "rembi",
    "validate_ontology_term",
]
