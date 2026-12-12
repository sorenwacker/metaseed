"""Conformance of the PRIDE ``submission.px`` export to the px-submission format.

Structural validation: PRIDE has no external schema (unlike ENA's SRA XSD), so
this asserts the px-submission-tool structure — the required ``MTD`` metadata
lines and a well-formed ``FMH``/``FME`` file-mapping section. Opt-in (network):
exports a real project and checks the result would be structurally accepted.
"""

from __future__ import annotations

import pytest

from metaseed.pride import import_accession, to_pride_submission

# MTD keys the px-submission tool requires for a project.
_REQUIRED_MTD = (
    "project_title",
    "project_description",
    "submitter_name",
    "submitter_email",
    "submission_type",
)


def _px_violations(text: str) -> list[str]:
    lines = [ln for ln in text.splitlines() if ln]
    mtd = {
        parts[1]
        for ln in lines
        if (parts := ln.split("\t"))[0] == "MTD" and len(parts) >= 3
    }
    errors = [f"missing MTD {k}" for k in _REQUIRED_MTD if k not in mtd]
    if "species" not in mtd:
        errors.append("no species line")
    if "instrument" not in mtd:
        errors.append("no instrument line")

    if not any(ln.startswith("FMH\t") for ln in lines):
        errors.append("missing FMH header")
    fme = [ln for ln in lines if ln.startswith("FME\t")]
    if not fme:
        errors.append("no FME file entries")
    for ln in fme:
        cols = ln.split("\t")
        if len(cols) != 4:
            errors.append(f"FME has {len(cols)} columns, expected 4: {ln!r}")
        elif not cols[1].isdigit():
            errors.append(f"FME file_id not numeric: {ln!r}")
    return errors


@pytest.mark.network
def test_pride_export_is_px_conformant():
    px = to_pride_submission(import_accession("PXD000001"))["submission.px"]
    assert _px_violations(px) == []


@pytest.mark.parametrize("version", ["1.0", "2.0"])
def test_the_submission_rules_accept_the_file_types_the_profile_does(version):
    """A file the profile accepts must not fail the PX rules (#646).

    #562 added EXPERIMENTAL_DESIGN (PRIDE:0000584, an SDRF file) to the
    profile and the importer but not to the rules, so every real submission
    carrying its SDRF failed them.
    """
    from metaseed.pride.validate import _VALID_FILE_TYPES
    from metaseed.specs.loader import SpecLoader

    data_file = SpecLoader().load_profile(version, "pride").entities["DataFile"]
    file_type = next(f for f in data_file.fields if f.name == "file_type")

    assert set(file_type.constraints.enum) == set(_VALID_FILE_TYPES)


@pytest.mark.network
@pytest.mark.parametrize("accession", ["PXD000001", "PXD013161"])
def test_a_public_project_exports_a_bundle_the_submission_rules_accept(accession):
    """The download a host offers, checked by the plugin's own PX rules.

    Values PRIDE does not serve for a project (a tissue, a reason for a
    PARTIAL submission) are reported against their MTD field; the document
    the exporter writes must have no fault of its own.
    """
    from metaseed.pride import validate_submission
    from metaseed.pride.export import to_pride_bundle

    client = import_accession(accession)
    bundle = to_pride_bundle(client)
    files = [e for e in client.serialize()["entities"] if e["_type"] == "DataFile"]
    fme = [ln for ln in bundle["submission.px"].splitlines() if ln.startswith("FME\t")]

    assert _px_violations(bundle["submission.px"]) == []
    assert len(fme) == len(files) > 0
    faults = [
        (e.field, e.message)
        for e in validate_submission(client)
        if e.field == "submission.px"
    ]
    assert not faults, faults
