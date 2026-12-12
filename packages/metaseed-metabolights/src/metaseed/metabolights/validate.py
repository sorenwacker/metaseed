"""CV-term compliance for a ``metabolights`` dataset.

Collects the controlled-vocabulary accessions a ``metabolights`` dataset carries
(the sample ``organism_term`` and each ChEBI identifier in a metabolite's
``database_identifier``) and resolves them against OLS4, reporting any that do
not exist. HMDB and LIPID MAPS identifiers are not in OLS4 and are not looked up.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from metaseed.validators.cv import validate_cv_terms

if TYPE_CHECKING:
    from metaseed.api.client import MetaseedClient
    from metaseed.services.term_check import TermSource
    from metaseed.validators.base import ValidationError

#: What separates several identifiers in one MAF cell.
_IDENTIFIER_SEPARATOR = re.compile(r"\s*[;|]\s*")


def _chebi_identifiers(value: Any) -> list[str]:
    """The ChEBI identifiers in a ``database_identifier`` value, in order.

    A value may hold several identifiers, and HMDB and LIPID MAPS ones beside
    ChEBI's (#561). Only ChEBI is in OLS4, so only those can be looked up.
    """
    if not value:
        return []
    return [
        part
        for part in _IDENTIFIER_SEPARATOR.split(str(value).strip())
        if part.startswith("CHEBI:")
    ]


def _cv_terms(
    entities: list[dict[str, Any]],
    children_by_assay: dict[str, list[Any]] | None = None,
) -> list[tuple[str, str | None]]:
    """Collect ``(field_path, accession)`` pairs from metabolights entities.

    Metabolites may be embedded on the Assay (authored datasets) or attached as
    child nodes (imported from a MAF, #146). ``children_by_assay`` maps an Assay
    node id to its child Metabolite dicts; falling back to it means the CV check
    covers imported studies too, matching the exporter.
    """
    terms: list[tuple[str, str | None]] = []
    sample_i = 0
    assay_i = 0
    children_by_assay = children_by_assay or {}
    for entity in entities:
        etype = entity.get("_type")
        if etype == "Sample":
            terms.append(
                (f"Sample[{sample_i}].organism_term", entity.get("organism_term"))
            )
            sample_i += 1
        elif etype == "Assay":
            metabolites = entity.get("metabolites") or children_by_assay.get(
                str(entity.get("_node_id")), []
            )
            for j, metabolite in enumerate(metabolites):
                terms += [
                    (f"Assay[{assay_i}].metabolites[{j}].database_identifier", chebi)
                    for chebi in _chebi_identifiers(
                        metabolite.get("database_identifier")
                    )
                ]
            assay_i += 1
    return terms


def validate_cv(
    client: MetaseedClient,
    *,
    service: TermSource | None = None,
) -> list[ValidationError]:
    """Report ``metabolights`` CV-term accessions that do not resolve against OLS4.

    Args:
        client: A MetaseedClient bound to the ``metabolights`` profile.
        service: Optional ontology service (injected in tests).

    Returns:
        One ``ValidationError`` per unresolved accession; empty when there are no
        CV terms or all resolve.
    """
    from metaseed.metabolights.export import _metabolite_children_by_assay

    entities = client.serialize()["entities"]
    children = _metabolite_children_by_assay(client)
    return validate_cv_terms(_cv_terms(entities, children), service=service)
