"""Related publications as the IRIs DCAT-AP requires of ``dct:relation`` (#576).

See docs/architecture/dcat.md, *Related publications*.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from metaseed.specs.schema import FieldSpec

_DOI = re.compile(
    r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)?(?P<doi>10\.\d{4,9}/\S+)$",
    re.IGNORECASE,
)
_PMID = re.compile(r"^pmid:\s*(?P<pmid>\d+)$", re.IGNORECASE)
_NUMBER = re.compile(r"^\d+$")


def _doi_iri(doi: str) -> str:
    return f"https://doi.org/{doi}"


def _pubmed_iri(pmid: str) -> str:
    return f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"


def publication_iri(value: str, *, numbers_are_pubmed: bool = False) -> str | None:
    """The IRI a publication reference names, or ``None`` when it names none.

    Args:
        value: A URL, a DOI (``doi:`` prefix, bare, or a ``doi.org`` URL), or a
            PubMed ID (``pmid:`` prefix, or a bare number).
        numbers_are_pubmed: Whether a bare number is a PubMed ID; only the field
            the value came from can say so.

    Returns:
        ``https://doi.org/<doi>`` for a DOI, the PubMed page for a PubMed ID,
        the URL itself for another URL, else ``None``.
    """
    text = value.strip()
    doi = _DOI.match(text)
    if doi:
        return _doi_iri(doi.group("doi"))
    pmid = _PMID.match(text)
    if pmid:
        return _pubmed_iri(pmid.group("pmid"))
    if numbers_are_pubmed and _NUMBER.match(text):
        return _pubmed_iri(text)
    if re.match(r"^https?://\S+$", text):
        return text
    return None


def _names_pubmed(text: str | None) -> bool:
    return "pubmed" in (text or "").lower()


def _from_record(record: dict[str, Any]) -> str | None:
    """A nested publication record's DOI, else its PubMed ID, as an IRI."""
    for key, value in record.items():
        if "doi" in key.lower() and isinstance(value, str) and value.strip():
            iri = publication_iri(value)
            if iri:
                return iri
    for key, value in record.items():
        if _names_pubmed(key) and value not in (None, ""):
            iri = publication_iri(str(value), numbers_are_pubmed=True)
            if iri:
                return iri
    return None


def related_iris(field: FieldSpec, value: Any) -> list[str]:
    """The IRIs of the publications a ``dct:relation`` field holds, in order.

    A bare number counts as a PubMed ID only in a field whose name or ontology
    term names PubMed. A value naming no IRI is left out.
    """
    numbers_are_pubmed = _names_pubmed(field.name) or _names_pubmed(field.ontology_term)
    items: Iterable[Any] = value if isinstance(value, list) else [value]
    iris: list[str] = []
    for item in items:
        if isinstance(item, dict):
            iri = _from_record(item)
        elif item in (None, ""):
            iri = None
        else:
            iri = publication_iri(str(item), numbers_are_pubmed=numbers_are_pubmed)
        if iri and iri not in iris:
            iris.append(iri)
    return iris
