"""Map PRIDE Archive metadata into a ``pride``-profile dataset.

Pure and network-free: it takes an already-fetched PRIDE project record and its
file list (as returned by the PRIDE Archive ``v2`` web service) and builds a
:class:`~metaseed.api.client.MetaseedClient` bound to the ``pride`` profile.

The ``pride`` profile is composed, not flat: a single root ``Dataset`` carries
its ``Species``, ``Instrument``, ``Modification``, ``Contact``, ``Publication``,
``Sample``, and ``DataFile`` records as nested lists. Data files (RAW/mzML/peak
lists) are *referenced* by name and metadata, never downloaded. The Dataset is
created with ``skip_validation`` so a project that omits a field does not abort
the import; call :meth:`MetaseedClient.validate` to report gaps.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from metaseed.mapping import clean as _clean
from metaseed.mapping import clean_all as _clean_all
from metaseed.specs.taxon import taxon_term

if TYPE_CHECKING:
    from metaseed.api.client import MetaseedClient


def _taxon_id(accession: Any) -> str | None:
    """The NCBI Taxonomy term a CV accession names (``NEWT:554`` -> ``NCBITaxon:554``).

    NEWT, the taxonomy PRIDE annotates species with, numbers taxa as NCBI
    Taxonomy does. A bare number is read the same way.
    """
    if not isinstance(accession, (str, int)) or accession == "":
        return None
    return taxon_term(str(accession).rsplit(":", 1)[-1])


def _cv_names(values: Any) -> list[str]:
    """Names of a list of CV params (e.g. ``experimentTypes``)."""
    if not isinstance(values, list):
        return []
    return [str(v["name"]) for v in values if isinstance(v, dict) and v.get("name")]


def _species(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Map PRIDE ``organisms`` CV params into ``Species`` records."""
    rows = []
    for org in project.get("organisms") or []:
        rows.append(
            {
                "name": org.get("name"),
                "ncbi_taxonomy_id": _taxon_id(org.get("accession")),
            }
        )
    return _clean_all(rows)


def _samples(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Synthesize ``Sample`` records from project-level organism metadata.

    The PRIDE project endpoint does not expose individual biological samples,
    so one ``Sample`` is derived per organism, enriched with the project's first
    organism part and disease when present.
    """
    parts = project.get("organismParts") or []
    diseases = project.get("diseases") or []
    tissue = parts[0].get("name") if parts else None
    disease = diseases[0].get("name") if diseases else None

    rows = []
    for org in project.get("organisms") or []:
        name = org.get("name")
        rows.append(
            {
                "name": name,
                "species": name,
                "ncbi_taxonomy_id": _taxon_id(org.get("accession")),
                "tissue": tissue,
                "disease": disease,
            }
        )
    return _clean_all(rows)


def _instruments(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Map PRIDE ``instruments`` CV params into ``Instrument`` records."""
    rows = []
    for inst in project.get("instruments") or []:
        name = inst.get("name")
        rows.append(
            {
                "name": name,
                "cv_accession": inst.get("accession"),
                "cv_name": name,
            }
        )
    return _clean_all(rows)


def _modifications(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Map PRIDE ``identifiedPTMStrings`` CV params into ``Modification``."""
    rows = []
    for mod in project.get("identifiedPTMStrings") or []:
        if mod.get("accession") == _NO_MODIFICATION:
            continue
        rows.append(
            {
                "name": mod.get("name"),
                "cv_accession": mod.get("accession"),
            }
        )
    return _clean_all(rows)


def _person_name(person: dict[str, Any]) -> str | None:
    """Build a display name from a PRIDE contact record."""
    name = person.get("name")
    if name:
        return str(name)
    parts = [person.get("firstName"), person.get("lastName")]
    joined = " ".join(p for p in parts if p)
    return joined or None


def _contacts(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Map PRIDE ``submitters`` and ``labPIs`` into ``Contact`` records."""
    rows = []
    for sub in project.get("submitters") or []:
        rows.append(_contact(sub, "submitter"))
    for pi in project.get("labPIs") or []:
        rows.append(_contact(pi, "lab head"))
    return _clean_all(rows)


def _contact(person: dict[str, Any], role: str) -> dict[str, Any]:
    """Map a single PRIDE person record into a ``Contact`` row."""
    return {
        "name": _person_name(person),
        "email": person.get("email"),
        "affiliation": person.get("affiliation"),
        "orcid": person.get("orcid"),
        "role": role,
    }


def _publications(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Map PRIDE ``references`` into ``Publication`` records."""
    rows = []
    for ref in project.get("references") or []:
        pubmed = ref.get("pubmedID")
        rows.append(
            {
                "doi": ref.get("doi"),
                "pubmed_id": str(pubmed) if pubmed is not None else None,
                "reference": ref.get("referenceLine"),
            }
        )
    return _clean_all(rows)


# The archive names two file categories differently from the submission format
# the profile and the export use: EXPERIMENTAL DESIGN is PRIDE:0000584 (an SDRF
# file), IMAGE DATA is PRIDE:0000467 "MS Image file URI" (imzML).
_SUBMISSION_FILE_TYPES = {
    "EXPERIMENTAL DESIGN": "EXPERIMENTAL_DESIGN",
    "IMAGE DATA": "MS_IMAGE_DATA",
}
# PRIDE:0000398 "No PTMs are included in the dataset": a statement, not a
# modification.
_NO_MODIFICATION = "PRIDE:0000398"
# What PRIDE writes for a protocol the project does not have.
_NOT_AVAILABLE = "not available"


def _unless_not_available(text: Any) -> Any:
    if isinstance(text, str) and text.strip().casefold() == _NOT_AVAILABLE:
        return None
    return text


def _file_type(file: dict[str, Any]) -> str | None:
    """Resolve a PRIDE file category to a ``pride`` ``file_type`` value."""
    category = file.get("fileCategory") or {}
    value = category.get("value")
    if not value:
        return None
    return _SUBMISSION_FILE_TYPES.get(str(value), str(value))


def _file_format(filename: Any) -> str | None:
    """Derive a file format from a filename suffix (``.mzML`` -> ``mzML``)."""
    if not isinstance(filename, str) or "." not in filename:
        return None
    stem = filename.removesuffix(".gz")
    suffix = stem.rsplit(".", 1)[-1]
    return suffix or None


def _files(files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Map PRIDE file records into referenced ``DataFile`` entries."""
    rows = []
    for file in files:
        filename = file.get("fileName")
        rows.append(
            {
                "filename": filename,
                "file_type": _file_type(file),
                "file_format": _file_format(filename),
                "checksum": file.get("checksum"),
                "file_size": file.get("fileSizeBytes"),
            }
        )
    return _clean_all(rows)


def build_dataset(
    project: dict[str, Any],
    files: list[dict[str, Any]],
    *,
    version: str = "1.0",
) -> MetaseedClient:
    """Build a ``pride``-profile dataset from PRIDE project metadata.

    Args:
        project: PRIDE Archive project record (``/projects/{accession}``).
        files: PRIDE Archive file records (``/projects/{accession}/files``).
        version: ``pride`` profile version.

    Returns:
        A MetaseedClient holding the single Dataset with its nested Species,
        Instruments, Modifications, Contacts, Publications, Samples, and
        referenced DataFiles. Empty if ``project`` is empty.
    """
    from metaseed import MetaseedClient

    client = MetaseedClient("pride", version)
    if not project:
        return client

    accession = project.get("accession")
    children: dict[str, list[dict[str, Any]]] = {
        "Species": _species(project),
        "Instrument": _instruments(project),
        "Modification": _modifications(project),
        "Contact": _contacts(project),
        "Publication": _publications(project),
        "Sample": _samples(project),
        "DataFile": _files(files),
    }

    data = _clean(
        {
            "identifier": accession,
            "accession": accession,
            "title": project.get("title"),
            "description": project.get("projectDescription"),
            "sample_processing_protocol": _unless_not_available(
                project.get("sampleProcessingProtocol")
            ),
            "data_processing_protocol": _unless_not_available(
                project.get("dataProcessingProtocol")
            ),
            "submission_type": project.get("submissionType"),
            "experiment_types": _cv_names(project.get("experimentTypes")),
            "doi": project.get("doi"),
            "license": project.get("license"),
            "submission_date": project.get("submissionDate"),
            "announcement_date": project.get("publicationDate"),
            "keywords": list(project.get("keywords") or []),
            # Records are created as child entities below, not inline: the
            # exporter folds children into these fields, so holding both would
            # emit every species and file twice.
        }
    )
    dataset = client.create_entity("Dataset", data, skip_validation=True)

    for entity_type, rows in children.items():
        for row in rows:
            client.create_entity(
                entity_type, row, parent_id=dataset.id, skip_validation=True
            )
    return client
