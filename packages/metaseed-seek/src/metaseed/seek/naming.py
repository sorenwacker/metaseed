"""The property IRI a field is published under in SEEK.

SEEK identifies a FAIR Data Station type by its attributes' PIDs and matches an
imported sample to a Sample Type attribute by the same IRI, so the model and data
RDF (:mod:`metaseed.seek.fairds`) and the Sample Type provisioning
(:mod:`metaseed.seek.provision`) all take it from :func:`property_iris`.

The IRI was ``http://schema.org/<field name>``, which schema.org does not define
for most names and which made two unrelated profiles with a field of one name a
single type in SEEK (#609).
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from urllib.parse import quote

from metaseed.specs.linkml import schema_id

if TYPE_CHECKING:
    from metaseed.specs.schema import ProfileSpec


def namespace_iri(profile: ProfileSpec, field_name: str) -> str:
    """The IRI of ``field_name`` in the profile's own namespace.

    The profile's LinkML schema id with the name, percent-encoded, as fragment.
    SEEK labels an attribute by its PID's fragment, so the label is the name.

    Args:
        profile: The profile the field belongs to.
        field_name: The field's name.

    Returns:
        ``urn:metaseed:profile:<profile>:<version>#<field name>``.
    """
    return f"{schema_id(profile)}#{quote(field_name, safe='')}"


def property_iris(profile: ProfileSpec) -> dict[str, str]:
    """Each field name of ``profile`` -> the IRI SEEK knows the field by.

    A field's ``ontology_term`` is its IRI when the term is a full IRI or a CURIE
    whose prefix the profile declares under ``ontologies`` with a ``uri``: the
    term states what the field means. A term two differently named fields share
    is not used, since SEEK would read both fields' values as one attribute.
    Every other field is named in the profile's namespace
    (:func:`namespace_iri`). A name declared by several entities takes its first
    declaration's term.

    Args:
        profile: The profile.

    Returns:
        Field name -> absolute IRI, for every field of every entity.
    """
    prefixes = {
        key: ontology.uri
        for key, ontology in (profile.ontologies or {}).items()
        if ontology.uri
    }
    terms: dict[str, str | None] = {}
    for entity in profile.entities.values():
        for field in entity.fields:
            if field.name not in terms:
                terms[field.name] = _term_iri(field.ontology_term, prefixes)
    names_by_term: dict[str, set[str]] = {}
    for name, iri in terms.items():
        if iri is not None:
            names_by_term.setdefault(iri, set()).add(name)
    return {
        name: iri
        if iri is not None and len(names_by_term[iri]) == 1
        else namespace_iri(profile, name)
        for name, iri in terms.items()
    }


def _term_iri(term: str | None, prefixes: dict[str, str]) -> str | None:
    """The IRI an ontology term names, or None when it names none."""
    if not term or any(c.isspace() for c in term):
        return None
    if term.startswith(("http://", "https://")):
        return term
    prefix, _, local = term.partition(":")
    if local and prefix in prefixes:
        return prefixes[prefix] + local
    return None
