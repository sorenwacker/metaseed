"""PRIDE Archive importer.

Fetches public metadata for a ProteomeXchange (PXD) accession and maps it into a
``pride``-profile dataset. Data files (RAW/mzML/peak lists) are referenced, never
downloaded.

    >>> from metaseed.pride import import_accession
    >>> client = import_accession("PXD000001")   # needs metaseed[pride]
    >>> client.validate()

``build_dataset`` (the pure mapper) is importable without the ``metaseed[pride]``
extra; ``import_accession`` needs ``httpx``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from metaseed.dcat.publication import origin_url
from metaseed.facade.profiles import make_package_callable
from metaseed.pride.export import to_pride_bundle, to_pride_sdrf, to_pride_submission
from metaseed.pride.mapper import build_dataset
from metaseed.pride.validate import validate_cv, validate_submission
from metaseed.provenance import EBI_TERMS_OF_USE, creators_from, imported_now

if TYPE_CHECKING:
    import httpx

    from metaseed.api.client import MetaseedClient
    from metaseed.pride.client import PrideClient

__all__ = [
    "build_dataset",
    "import_accession",
    "to_pride_bundle",
    "to_pride_sdrf",
    "to_pride_submission",
    "validate_cv",
    "validate_submission",
]


def import_accession(
    accession: str,
    *,
    version: str = "1.0",
    client: PrideClient | None = None,
    http_client: httpx.Client | None = None,
) -> MetaseedClient:
    """Import a PRIDE project into a ``pride``-profile dataset.

    Args:
        accession: A ProteomeXchange accession (e.g. ``"PXD000001"``).
        version: ``pride`` profile version.
        client: Optional pre-configured
            :class:`~metaseed.pride.client.PrideClient`.
        http_client: Optional ``httpx.Client`` every request of the import
            goes through, such as one whose transport checks the address a
            host may contact (#495). Not with ``client``, which brings its own.

    Returns:
        A :class:`~metaseed.api.client.MetaseedClient` holding the imported
        Dataset with its nested entities and referenced data files. Call
        :meth:`~metaseed.api.client.MetaseedClient.validate` to report gaps.
    """
    from metaseed.pride.client import PrideClient

    if client is not None and http_client is not None:
        raise ValueError("Pass client or http_client, not both.")
    client = client or PrideClient(http_client=http_client)
    project = client.project(accession)
    files = client.files(accession)
    dataset = build_dataset(project, files, version=version)
    dataset.origin = imported_now(
        "PRIDE",
        accession,
        record_url=origin_url("pride", accession),
        stated_license=project.get("license"),
        repository_terms=EBI_TERMS_OF_USE,
        creators=creators_from(
            [
                (person.get("name") or "", person.get("orcid") or "")
                for person in [
                    *(project.get("submitters") or []),
                    *(project.get("labPIs") or []),
                ]
            ]
        ),
    )
    return dataset


# ``metaseed.pride`` is also the ``pride()`` facade shortcut; importing this
# package rebinds that name, so the package itself calls the shortcut.
make_package_callable(__name__)
