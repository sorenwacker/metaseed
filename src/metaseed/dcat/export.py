"""The DCAT card as an adapter export.

A host offering this hands the user the catalogue record for their dataset:
what it is, who published it, under what licence, and what it was derived from —
the description a portal or a FAIR-assessment tool ingests, as opposed to the
domain content the profile describes.

Emits the **dataset**, not a ``dcat:Catalog`` wrapping it. A catalogue serializes
to a JSON-LD ``@graph``, which is the wrong shape for a consumer that asked about
one dataset, and it is the shape that cannot be embedded in a page as-is.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from metaseed.api.client import MetaseedClient
    from metaseed.dcat.model import DcatDataset
    from metaseed.repositories.dataset_repository import CatalogMetadata


def build_card(
    client: MetaseedClient,
    *,
    catalog_metadata: CatalogMetadata | None = None,
    identifier: str | None = None,
) -> DcatDataset | None:
    """Resolve the client's dataset into a DCAT card, or None when it is empty.

    Args:
        client: A client holding the dataset to describe.
        catalog_metadata: Explicit dataset-level metadata, which wins over
            anything derived from the profile's ``dcat`` annotations.
        identifier: Identity for the card when the profile derives none. A
            caller that knows it originated the dataset passes the accession
            here; see ``docs/architecture/dcat.md``.

    Returns:
        The card, or ``None`` when the client holds no entities — there is
        nothing to describe, and an empty card would look like a real one.
    """
    from metaseed.dcat.resolver import build_dcat_dataset_from_entities

    entities = client.serialize()["entities"]
    if not entities:
        return None

    spec = client.profile_spec
    root_def = spec.entities.get(spec.root_entity)

    return build_dcat_dataset_from_entities(
        root_fields=root_def.fields if root_def else [],
        root_entity_type=spec.root_entity,
        entities=entities,
        catalog_metadata=catalog_metadata,
        identifier=identifier,
    )


def mandatory_properties_not_supplied(
    client: MetaseedClient, *, catalog_metadata: CatalogMetadata | None = None
) -> list[str]:
    """The DCAT-AP mandatory Dataset properties the dataset does not supply (#577).

    Resolved without a fallback identifier: a card built with one uses it as
    the title when nothing else gives one, which would hide the gap.

    Args:
        client: A client holding the dataset to describe.
        catalog_metadata: The dataset's explicit catalogue metadata.

    Returns:
        Prefixed property names, e.g. ``["dct:title", "dct:description"]``;
        empty when the dataset or its catalogue metadata supplies them all.
    """
    from metaseed.dcat.model import DcatDataset, missing_mandatory

    card = build_card(client, catalog_metadata=catalog_metadata)
    return missing_mandatory(card or DcatDataset())


def to_dcat(
    client: MetaseedClient,
    *,
    catalog_metadata: Any = None,
    identifier: str | None = None,
) -> dict[str, str]:
    """Render the client's dataset as a DCAT record in both serializations.

    The record is the DCAT card, or for a DCAT-native profile the dataset's
    own catalogue graph (:func:`metaseed.dcat.profile_graph.profile_graph`).

    Args:
        client: A client holding the dataset to describe.
        catalog_metadata: Explicit dataset-level metadata for the card.
        identifier: Identity for the card when the profile derives none.

    Returns:
        ``{"dcat.jsonld": ..., "dcat.ttl": ...}``, or an empty mapping when the
        dataset holds no entities, which hosts report as nothing to export.

    Raises:
        ModuleNotFoundError: If the ``metaseed[dcat]`` extra is not installed.
    """
    from metaseed.dcat.profile_graph import is_dcat_native, profile_graph

    # A DCAT-native profile's dataset is the catalogue record itself (#575).
    if is_dcat_native(client.profile_spec):
        if not client.serialize()["entities"]:
            return {}
        graph = profile_graph(client)
        return {
            "dcat.jsonld": graph.serialize(format="json-ld"),
            "dcat.ttl": graph.serialize(format="turtle"),
        }

    # The host passes its explicit catalog metadata and dataset name so the
    # downloaded card cannot differ from the /dcat page card built from the
    # same values.
    card = build_card(client, catalog_metadata=catalog_metadata, identifier=identifier)
    if card is None:
        return {}

    from metaseed.dcat.serialize import to_jsonld, to_turtle

    return {"dcat.jsonld": to_jsonld(card), "dcat.ttl": to_turtle(card)}


def to_dcat_turtle(
    client: MetaseedClient,
    *,
    catalog_metadata: Any = None,
    identifier: str | None = None,
) -> dict[str, str]:
    """The DCAT card as one Turtle file, ``{"dcat.ttl": ...}``.

    One file per export action, so a host downloads it as that file rather
    than in a zip with the other serialization (#480). Arguments and the empty
    result as for :func:`to_dcat`.
    """
    files = to_dcat(client, catalog_metadata=catalog_metadata, identifier=identifier)
    return {"dcat.ttl": files["dcat.ttl"]} if files else {}


def to_dcat_jsonld(
    client: MetaseedClient,
    *,
    catalog_metadata: Any = None,
    identifier: str | None = None,
) -> dict[str, str]:
    """The DCAT card as one JSON-LD file, ``{"dcat.jsonld": ...}``.

    See :func:`to_dcat_turtle`.
    """
    files = to_dcat(client, catalog_metadata=catalog_metadata, identifier=identifier)
    return {"dcat.jsonld": files["dcat.jsonld"]} if files else {}
