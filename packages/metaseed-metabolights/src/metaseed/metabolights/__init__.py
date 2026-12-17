"""MetaboLights importer.

Fetches public metadata for a MetaboLights study accession and maps it into a
validated ``metabolights``-profile dataset. Raw spectra files are referenced,
never downloaded.

    >>> from metaseed.metabolights import import_accession
    >>> client = import_accession("MTBLS1")   # needs metaseed[metabolights]
    >>> client.validate()

``build_dataset`` (the pure mapper) is importable without the
``metaseed[metabolights]`` extra; ``import_accession`` needs ``httpx``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from metaseed.dcat.publication import origin_url
from metaseed.facade.profiles import make_package_callable
from metaseed.metabolights.export import to_metabolights
from metaseed.metabolights.mapper import build_dataset
from metaseed.metabolights.validate import validate_cv
from metaseed.provenance import EBI_TERMS_OF_USE, creators_from, imported_now

if TYPE_CHECKING:
    import httpx

    from metaseed.api.client import MetaseedClient
    from metaseed.metabolights.client import MetaboLightsClient

__all__ = ["build_dataset", "import_accession", "to_metabolights", "validate_cv"]


def import_accession(
    accession: str,
    *,
    version: str = "1.1",
    client: MetaboLightsClient | None = None,
    http_client: httpx.Client | None = None,
) -> MetaseedClient:
    """Import a MetaboLights study into a ``metabolights``-profile dataset.

    Args:
        accession: A MetaboLights study accession (e.g. ``"MTBLS1"``).
        version: ``metabolights`` profile version.
        client: Optional pre-configured
            :class:`~metaseed.metabolights.client.MetaboLightsClient`.
        http_client: Optional ``httpx.Client`` every request of the import
            goes through, such as one whose transport checks the address a
            host may contact (#495). Not with ``client``, which brings its own.

    Returns:
        A :class:`~metaseed.api.client.MetaseedClient` holding the imported
        Investigation and its Contacts, Publications, and Studies (with their
        Factors, Protocols, Samples, and Assays). The Samples (with their
        Characteristics and Factor Values), the Assays' DataFiles, and their
        Metabolites are recovered from the study's ISA-Tab files, which are
        available only for public studies; an embargoed study imports the
        ISA-JSON backbone only. Call
        :meth:`~metaseed.api.client.MetaseedClient.validate` to report gaps.

    Raises:
        httpx.HTTPError: When the study's document or its ISA-Tab files cannot
            be fetched, once the retries are exhausted. A study that is not
            public is not an error: its ISA-Tab files are empty.
    """
    # Import the client first so a missing extra surfaces its friendly
    # "install metaseed[metabolights]" error.
    from metaseed.metabolights.client import MetaboLightsClient

    if client is not None and http_client is not None:
        raise ValueError("Pass client or http_client, not both.")
    client = client or MetaboLightsClient(http_client=http_client)
    document = client.study(accession)
    # The ISA-JSON document leaves samples/dataFiles empty; recover them from the
    # study's ISA-Tab files, which only a public study has (#808).
    isatab_files = client.study_files(accession)
    dataset = build_dataset(document, version=version, isatab_files=isatab_files)
    study = document.get("mtblsStudy") or {}
    isa_studies = (document.get("isaInvestigation") or {}).get("studies") or [{}]
    people = isa_studies[0].get("people") or []
    dataset.origin = imported_now(
        "MetaboLights",
        accession,
        record_url=origin_url("metabolights", accession),
        stated_license=study.get("datasetLicenseUrl") or study.get("datasetLicense"),
        repository_terms=EBI_TERMS_OF_USE,
        creators=creators_from(
            [
                (f"{p.get('firstName') or ''} {p.get('lastName') or ''}".strip(), "")
                for p in people
            ]
        ),
    )
    return dataset


# ``metaseed.metabolights`` is also the ``metabolights()`` facade shortcut; importing this
# package rebinds that name, so the package itself calls the shortcut.
make_package_callable(__name__)
