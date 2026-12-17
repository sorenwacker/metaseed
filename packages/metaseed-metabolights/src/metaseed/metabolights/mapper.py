"""Map a MetaboLights study document into a ``metabolights``-profile dataset.

Pure and network-free: it takes an already-fetched MetaboLights study document
(as returned by :meth:`metaseed.metabolights.client.MetaboLightsClient.study`)
and builds a :class:`~metaseed.api.client.MetaseedClient` bound to the
``metabolights`` profile.

The document follows the ISA model the MetaboLights web service exposes: an
``isaInvestigation`` carrying people, publications, and one or more studies, each
with study-design descriptors, factors, protocols, samples, and assays. Raw
spectra are *referenced*, never downloaded — each assay data file becomes a
``DataFile`` entity named as the study's ``a_*.txt`` file names it.

Entities are linked through ``parent_id`` to mirror the profile hierarchy
(Investigation -> Study -> {Factor, Protocol, Sample, Assay}, and so on) and are
created with ``skip_validation`` so a record that omits a field does not abort
the import; call :meth:`MetaseedClient.validate` to report gaps afterwards.
"""

from __future__ import annotations

import re
from functools import cache
from typing import TYPE_CHECKING, Any

from metaseed.isatab import (
    file_type_of_column,
    read_data_files,
    read_metabolites,
    read_rows,
    read_samples,
    read_table,
)
from metaseed.mapping import clean as _clean

if TYPE_CHECKING:
    from metaseed.api.client import MetaseedClient


def _term(value: Any) -> str | None:
    """Extract the human-readable label from an ISA annotation value.

    ISA ontology annotations are dicts carrying ``annotationValue`` (or ``name``
    for term sources). Plain strings are returned unchanged.

    Args:
        value: An ISA annotation dict or a plain value.

    Returns:
        The annotation label, or ``None`` when empty.
    """
    if isinstance(value, dict):
        label = value.get("annotationValue") or value.get("name")
        return label or None
    if isinstance(value, str):
        return value or None
    return None


# What MetaboLights' MAFs write where a value is not known (MTBLS1, MTBLS13665).
# A placeholder is not a value: the field stays empty rather than failing its
# pattern or type (#558). The compound's name keeps whatever the MAF says.
_PLACEHOLDERS = frozenset({"unknown", "-"})
# MAF columns holding a number, which some studies write with a decimal comma
# (MTBLS581: 0,468433333).
_NUMERIC_MAF_FIELDS = frozenset({"mass_to_charge", "retention_time"})
_DECIMAL_COMMA = re.compile(r"^-?\d+,\d+$")


def _metabolite_values(row: dict[str, str]) -> dict[str, str]:
    values: dict[str, str] = {}
    for key, value in row.items():
        if key != "metabolite_identification" and value.casefold() in _PLACEHOLDERS:
            continue
        decimal_comma = key in _NUMERIC_MAF_FIELDS and _DECIMAL_COMMA.match(value)
        values[key] = value.replace(",", ".") if decimal_comma else value
    return values


@cache
def _allowed_values(version: str, entity: str, field: str) -> tuple[str, ...]:
    from metaseed.specs.loader import SpecLoader

    profile = SpecLoader().load_profile(version, "metabolights")
    for spec in profile.entities[entity].fields:
        if spec.name == field and spec.constraints and spec.constraints.enum:
            return tuple(spec.constraints.enum)
    return ()


@cache
def _declares(version: str, entity: str, field: str) -> bool:
    """Whether the profile version has ``field`` on ``entity``."""
    from metaseed.specs.loader import SpecLoader

    profile = SpecLoader().load_profile(version, "metabolights")
    return any(spec.name == field for spec in profile.entities[entity].fields)


def _spelled(
    client: MetaseedClient, entity: str, field: str, value: str | None
) -> str | None:
    """``value`` in the profile's spelling when it differs only in case.

    MetaboLights writes "Extraction" and "extraction", "published" and
    "Published", across its studies; the profile lists one spelling.
    """
    if value is None:
        return None
    for allowed in _allowed_values(client.version, entity, field):
        if allowed.casefold() == value.casefold():
            return allowed
    return value


def _assay_file_names(files: dict[str, str]) -> list[str]:
    """The ``Study Assay File Name`` values of the study's ``i_*.txt`` file."""
    investigation = _isatab_for_prefix(files, "i_")
    for label, *cells in read_table(investigation or ""):
        if label == "Study Assay File Name":
            return [cell for cell in cells if cell]
    return []


def _isatab_for_prefix(files: dict[str, str], prefix: str) -> str | None:
    """The single ISA-Tab file text whose name starts with ``prefix``, or None."""
    matches = [text for name, text in files.items() if name.startswith(prefix)]
    return matches[0] if len(matches) == 1 else None


def _file_of_assay(
    files: dict[str, str], named: str | None, prefix: str, *, sole_assay: bool
) -> str | None:
    """The text of an assay's ``a_*`` or ``m_*`` file.

    The file the assay names, which is the key the download directory uses.
    When it names none or the study does not hold it, the study's only file
    with ``prefix`` stands in, but only for the study's only assay: with two
    or more, that file may be another assay's, and taking it gave one assay
    the other's metabolites and data files (#809). Selecting by "the only
    m_* file" alone also left a multi-MAF study with no metabolites at all.

    Args:
        files: The study's ISA-Tab files, by name.
        named: The file name the assay gives, if any.
        prefix: ``"a_"`` for the assay file, ``"m_"`` for the MAF.
        sole_assay: Whether the assay is the study's only one.

    Returns:
        The file's text, or None when no file is the assay's.
    """
    if named and named in files:
        return files[named]
    return _isatab_for_prefix(files, prefix) if sole_assay else None


def _isatab_characteristic(
    characteristics: list[dict[str, Any]], category: str
) -> str | None:
    """Value of the ``category`` characteristic among parsed ISA-Tab rows."""
    return next(
        (c.get("value") for c in characteristics if c.get("category") == category),
        None,
    )


def _add_samples_from_isatab(
    client: MetaseedClient, study_file: str, *, parent_id: str
) -> None:
    """Create Samples (+ Characteristic/FactorValue children) from an s_ file."""
    for row in read_samples(study_file):
        characteristics = row.get("characteristics") or []
        sample_entity = client.create_entity(
            "Sample",
            _clean(
                {
                    "name": row.get("name"),
                    "organism": _isatab_characteristic(characteristics, "Organism"),
                    "organism_part": _isatab_characteristic(
                        characteristics, "Organism part"
                    ),
                    # organism_term intentionally left unset (see _add_sample).
                }
            ),
            parent_id=parent_id,
            skip_validation=True,
        )
        for characteristic in characteristics:
            client.create_entity(
                "Characteristic",
                _clean(
                    {
                        "category": characteristic.get("category"),
                        "value": characteristic.get("value"),
                    }
                ),
                parent_id=sample_entity.id,
                skip_validation=True,
            )
        for factor_value in row.get("factor_values") or []:
            client.create_entity(
                "FactorValue",
                _clean(
                    {
                        "factor_name": factor_value.get("category"),
                        "value": factor_value.get("value"),
                    }
                ),
                parent_id=sample_entity.id,
                skip_validation=True,
            )


def _add_data_files_from_isatab(
    client: MetaseedClient, assay_file: str, *, parent_id: str
) -> None:
    """Create DataFiles from an assay (``a_*.txt``) file's data-file columns.

    Each keeps the Sample Name of its row where the profile version has
    ``DataFile.sample`` (1.1 on, #766); 1.0 has no field to hold it.
    """
    keeps_sample = _declares(client.version, "DataFile", "sample")
    for data_file in read_data_files(assay_file):
        client.create_entity(
            "DataFile",
            _clean(
                {
                    "filename": data_file.get("name"),
                    "file_type": file_type_of_column(data_file.get("kind", "")),
                    "sample": data_file.get("sample") if keeps_sample else None,
                }
            ),
            parent_id=parent_id,
            skip_validation=True,
        )


def _add_metabolites_from_isatab(
    client: MetaseedClient, maf_file: str, *, parent_id: str
) -> None:
    """Create Metabolites from a MAF (``m_*.tsv``) file."""
    for metabolite in read_metabolites(maf_file):
        client.create_entity(
            "Metabolite",
            _clean(_metabolite_values(metabolite)),
            parent_id=parent_id,
            skip_validation=True,
        )


def build_dataset(
    study: dict[str, Any],
    *,
    version: str = "1.1",
    isatab_files: dict[str, str] | None = None,
) -> MetaseedClient:
    """Build a ``metabolights``-profile dataset from a MetaboLights document.

    Args:
        study: A MetaboLights study metadata document (the value returned by
            :meth:`MetaboLightsClient.study`).
        version: ``metabolights`` profile version.
        isatab_files: Optional ``{filename: text}`` of the study's ISA-Tab files
            (from :meth:`MetaboLightsClient.study_files`). The ISA-JSON payload
            leaves ``samples``/``dataFiles`` empty, so Samples, DataFiles and
            Metabolites are recovered from these ``s_``/``a_``/``m_`` files.

    Returns:
        A MetaseedClient holding the Investigation and its Contacts,
        Publications, Studies, and each study's Factors, Protocols, Samples, and
        Assays (with referenced DataFiles and Metabolites). Empty if no
        investigation is present.
    """
    from metaseed import MetaseedClient

    client = MetaseedClient("metabolights", version)
    investigation = study.get("isaInvestigation") or {}
    if not investigation:
        return client

    isatab_files = isatab_files or {}

    identifier = investigation.get("identifier")
    inv = client.create_entity(
        "Investigation",
        _clean(
            {
                "identifier": identifier,
                "accession": identifier,
                "title": investigation.get("title"),
                "description": investigation.get("description"),
                "submission_date": investigation.get("submissionDate"),
                "public_release_date": investigation.get("publicReleaseDate"),
            }
        ),
        skip_validation=True,
    )

    for person in investigation.get("people") or []:
        _add_person(client, person, parent_id=inv.id)

    for publication in investigation.get("publications") or []:
        _add_publication(client, publication, parent_id=inv.id)

    for study_record in investigation.get("studies") or []:
        # MetaboLights keeps people and publications on the study, never on
        # the investigation; the profile holds them on the investigation.
        for person in study_record.get("people") or []:
            _add_person(client, person, parent_id=inv.id)
        for publication in study_record.get("publications") or []:
            _add_publication(client, publication, parent_id=inv.id)
        _add_study(
            client,
            study_record,
            parent_id=inv.id,
            isatab_files=isatab_files,
        )

    return client


def _add_person(
    client: MetaseedClient, person: dict[str, Any], *, parent_id: str
) -> None:
    """Create a Person entity from an ISA person record."""
    roles = [r for r in (_term(role) for role in person.get("roles") or []) if r]
    client.create_entity(
        "Person",
        _clean(
            {
                "first_name": person.get("firstName"),
                "last_name": person.get("lastName"),
                "email": person.get("email"),
                "affiliation": person.get("affiliation"),
                "orcid": person.get("orcid"),
                "roles": roles,
            }
        ),
        parent_id=parent_id,
        skip_validation=True,
    )


def _without_doi_scheme(doi: str | None) -> str | None:
    if doi and doi.casefold().startswith("doi:"):
        return doi[4:].strip()
    return doi


def _add_publication(
    client: MetaseedClient, publication: dict[str, Any], *, parent_id: str
) -> None:
    """Create a Publication entity from an ISA publication record."""
    client.create_entity(
        "Publication",
        _clean(
            {
                "title": publication.get("title"),
                "authors": publication.get("authorList"),
                # MTBLS419 writes "doi:10.3390/..."; the DOI is what follows.
                "doi": _without_doi_scheme(publication.get("doi")),
                "pubmed_id": publication.get("pubMedID"),
                "status": _spelled(
                    client, "Publication", "status", _term(publication.get("status"))
                ),
            }
        ),
        parent_id=parent_id,
        skip_validation=True,
    )


def _add_study(
    client: MetaseedClient,
    study: dict[str, Any],
    *,
    parent_id: str,
    isatab_files: dict[str, str] | None = None,
) -> None:
    """Create a Study entity and its factors, protocols, samples, and assays."""
    isatab_files = isatab_files or {}
    descriptors = [
        d
        for d in (_term(item) for item in study.get("studyDesignDescriptors") or [])
        if d
    ]
    study_entity = client.create_entity(
        "Study",
        _clean(
            {
                "identifier": study.get("identifier"),
                "title": study.get("title"),
                "description": study.get("description"),
                "study_design_descriptors": descriptors,
            }
        ),
        parent_id=parent_id,
        skip_validation=True,
    )

    for factor in study.get("factors") or []:
        client.create_entity(
            "Factor",
            _clean(
                {
                    "name": factor.get("factorName"),
                    "factor_type": _term(factor.get("factorType")),
                }
            ),
            parent_id=study_entity.id,
            skip_validation=True,
        )

    for protocol in study.get("protocols") or []:
        _add_protocol(client, protocol, parent_id=study_entity.id)

    json_samples = study.get("samples") or []
    for sample in json_samples:
        _add_sample(client, sample, parent_id=study_entity.id)

    # The ISA-JSON payload leaves ``samples`` empty for every study; fall back to
    # the study's ``s_*.txt`` ISA-Tab file when present (#146).
    if not json_samples:
        study_file = _isatab_for_prefix(isatab_files, "s_")
        if study_file:
            _add_samples_from_isatab(client, study_file, parent_id=study_entity.id)

    assays = study.get("assays") or []
    held = _assay_file_names(isatab_files)
    for k, listed in enumerate(assays):
        assay = listed
        if (
            listed.get("filename") not in isatab_files
            and len(held) == len(assays)
            and held[k] in isatab_files
        ):
            # The web service's ISA-JSON can name an assay file differently from
            # the file the study holds (MTBLS366); the study's own
            # i_Investigation.txt lists the real names in the same order.
            assay = {**listed, "filename": held[k]}
        _add_assay(
            client,
            assay,
            parent_id=study_entity.id,
            isatab_files=isatab_files,
            sole_assay=len(assays) == 1,
        )


def _add_protocol(
    client: MetaseedClient, protocol: dict[str, Any], *, parent_id: str
) -> None:
    """Create a Protocol entity and its parameters."""
    protocol_entity = client.create_entity(
        "Protocol",
        _clean(
            {
                "name": protocol.get("name"),
                "protocol_type": _spelled(
                    client,
                    "Protocol",
                    "protocol_type",
                    _term(protocol.get("protocolType")),
                ),
                "description": protocol.get("description"),
                "uri": protocol.get("uri"),
            }
        ),
        parent_id=parent_id,
        skip_validation=True,
    )

    for parameter in protocol.get("parameters") or []:
        name = _term(parameter.get("parameterName"))
        if not name:
            continue
        client.create_entity(
            "ProtocolParameter",
            _clean({"name": name}),
            parent_id=protocol_entity.id,
            skip_validation=True,
        )


def _characteristic_value(characteristics: list[Any], category: str) -> str | None:
    """Return the value of a named sample characteristic, if present."""
    for characteristic in characteristics:
        if not isinstance(characteristic, dict):
            continue
        name = _term((characteristic.get("category") or {}).get("characteristicType"))
        if name == category:
            return _term(characteristic.get("value"))
    return None


def _add_sample(
    client: MetaseedClient, sample: dict[str, Any], *, parent_id: str
) -> None:
    """Create a Sample entity and its characteristics and factor values.

    The ``organism_term`` field is intentionally left unset: it is typed as an
    ``ontology_term`` whose coercion resolves the value against OLS4, which would
    make this otherwise network-free mapper issue a request per sample.
    """
    characteristics = sample.get("characteristics") or []
    sample_entity = client.create_entity(
        "Sample",
        _clean(
            {
                "name": sample.get("name"),
                "organism": _characteristic_value(characteristics, "Organism"),
                "organism_part": _characteristic_value(
                    characteristics, "Organism part"
                ),
            }
        ),
        parent_id=parent_id,
        skip_validation=True,
    )

    for characteristic in characteristics:
        if not isinstance(characteristic, dict):
            continue
        client.create_entity(
            "Characteristic",
            _clean(
                {
                    "category": _term(
                        (characteristic.get("category") or {}).get("characteristicType")
                    ),
                    "value": _term(characteristic.get("value")),
                }
            ),
            parent_id=sample_entity.id,
            skip_validation=True,
        )

    for factor_value in sample.get("factorValues") or []:
        if not isinstance(factor_value, dict):
            continue
        client.create_entity(
            "FactorValue",
            _clean(
                {
                    "factor_name": (factor_value.get("category") or {}).get(
                        "factorName"
                    ),
                    "value": _term(factor_value.get("value")),
                    "unit": _term(factor_value.get("unit")),
                }
            ),
            parent_id=sample_entity.id,
            skip_validation=True,
        )


def _maf_from_comments(comments: list[Any]) -> str | None:
    """Return the metabolite assignment file name from an assay's comments."""
    for comment in comments:
        if not isinstance(comment, dict):
            continue
        if "Metabolite Assignment File" in (comment.get("name") or ""):
            return comment.get("value") or None
    return None


def _add_assay(
    client: MetaseedClient,
    assay: dict[str, Any],
    *,
    parent_id: str,
    isatab_files: dict[str, str] | None = None,
    sole_assay: bool,
) -> None:
    """Create an Assay entity and its referenced data files and metabolites.

    ``sole_assay`` says whether it is its study's only assay, the one case in
    which the study's only ``a_*`` or ``m_*`` file is its own unnamed.
    """
    isatab_files = isatab_files or {}
    filename = assay.get("filename")
    assay_file = _file_of_assay(isatab_files, filename, "a_", sole_assay=sole_assay)
    sample_names = [
        s.get("name")
        for s in assay.get("samples") or []
        if isinstance(s, dict) and s.get("name")
    ]
    if not sample_names and assay_file:
        # The ISA-JSON leaves an assay's samples empty; its a_*.txt names them.
        sample_names = list(
            dict.fromkeys(
                row["Sample Name"]
                for row in read_rows(assay_file)
                if row.get("Sample Name")
            )
        )
    assay_entity = client.create_entity(
        "Assay",
        _clean(
            {
                # The file name without its extension: the profile's
                # identifier pattern allows no dot.
                "identifier": filename.removesuffix(".txt") if filename else None,
                "filename": filename,
                "technology_type": _spelled(
                    client,
                    "Assay",
                    "technology_type",
                    _term(assay.get("technologyType")),
                ),
                "technology_platform": assay.get("technologyPlatform"),
                "measurement_type": _spelled(
                    client,
                    "Assay",
                    "measurement_type",
                    _term(assay.get("measurementType")),
                ),
                "samples": sample_names,
                "metabolite_assignment_file": _maf_from_comments(
                    assay.get("comments") or []
                ),
            }
        ),
        parent_id=parent_id,
        skip_validation=True,
    )

    json_data_files = assay.get("dataFiles") or []
    for data_file in json_data_files:
        if not isinstance(data_file, dict):
            continue
        name = data_file.get("filename") or data_file.get("name")
        if not name:
            continue
        client.create_entity(
            "DataFile",
            _clean(
                {
                    "filename": name,
                    "file_type": data_file.get("label") or data_file.get("type"),
                }
            ),
            parent_id=assay_entity.id,
            skip_validation=True,
        )

    # The ISA-JSON payload leaves ``dataFiles`` empty; recover DataFiles from the
    # assay's ``a_*.txt`` file and Metabolites from its MAF (``m_*.tsv``) (#146).
    if not json_data_files and assay_file:
        _add_data_files_from_isatab(client, assay_file, parent_id=assay_entity.id)
    maf_file = _file_of_assay(
        isatab_files,
        _maf_from_comments(assay.get("comments") or []),
        "m_",
        sole_assay=sole_assay,
    )
    if maf_file:
        _add_metabolites_from_isatab(client, maf_file, parent_id=assay_entity.id)
