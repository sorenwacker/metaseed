"""A data file keeps the sample it was measured from and its type (finding 24).

The assay file links each data file to a ``Sample Name`` row and names its type
by the column. The importer dropped the sample (the profile had no field for
it), and the writer paired the n-th file with the n-th sample of the assay and
wrote every file under ``Raw Data File``: an import and export swapped files
between samples and turned derived files into raw ones.
"""

from __future__ import annotations

import json
from pathlib import Path

from metaseed import MetaseedClient
from metaseed.isatab import read_data_files, to_isatab
from metaseed.metabolights.mapper import build_dataset

_HERE = Path(__file__).parent
ASSAY = "a_MTBLS1_NMR_metabolite_profiling_NMR_spectroscopy.txt"
ASSAY_FILE = (
    "Sample Name\tAssay Name\tFree Induction Decay Data File\t"
    "Derived Spectral Data File\n"
    "S1\tA1\tf1.fid\tf1.d\n"
    "S2\tA2\tf2.fid\tf2.d\n"
)
EXPECTED = {
    "f1.fid": ("S1", "Free Induction Decay Data File"),
    "f1.d": ("S1", "Derived Data File"),
    "f2.fid": ("S2", "Free Induction Decay Data File"),
    "f2.d": ("S2", "Derived Data File"),
}


def _imported() -> MetaseedClient:
    document = json.loads((_HERE / "fixtures" / "study.json").read_text())
    # As MetaboLights serves it: the ISA-JSON names no data files, the assay
    # file does.
    for study in document["isaInvestigation"]["studies"]:
        for assay in study.get("assays", []):
            assay["dataFiles"] = []
    return build_dataset(document, isatab_files={ASSAY: ASSAY_FILE})


def _data_files(client: MetaseedClient) -> dict[str, tuple[str | None, str]]:
    return {
        e["filename"]: (e.get("sample"), e["file_type"])
        for e in client.serialize()["entities"]
        if e["_type"] == "DataFile"
    }


def _written(client: MetaseedClient) -> dict[str, tuple[str | None, str]]:
    from metaseed.isatab.reader import file_type_of_column

    text = next(t for n, t in to_isatab(client).items() if n.startswith("a_"))
    return {
        f["name"]: (f.get("sample"), file_type_of_column(f["kind"]))
        for f in read_data_files(text)
    }


def test_an_import_is_a_version_1_1_dataset() -> None:
    assert _imported().version == "1.1"


def test_an_import_keeps_each_files_sample_and_type() -> None:
    assert _data_files(_imported()) == EXPECTED


def test_an_export_writes_each_file_in_its_samples_row_under_its_type() -> None:
    assert _written(_imported()) == EXPECTED


def test_a_file_without_a_sample_is_given_none() -> None:
    client = MetaseedClient("metabolights", "1.0")
    inv = client.create_entity(
        "Investigation", {"identifier": "MTBLS1", "title": "t"}, skip_validation=True
    )
    study = client.create_entity(
        "Study",
        {"identifier": "s1", "title": "st"},
        parent_id=inv.id,
        skip_validation=True,
    )
    assay = client.create_entity(
        "Assay",
        {"identifier": "a1", "filename": "a_1.txt", "samples": ["S1", "S2"]},
        parent_id=study.id,
        skip_validation=True,
    )
    for name in ("f1.raw", "f2.raw"):
        client.create_entity(
            "DataFile",
            {"filename": name, "file_type": "Raw Data File"},
            parent_id=assay.id,
            skip_validation=True,
        )

    assert {name: sample for name, (sample, _type) in _written(client).items()} == {
        "f1.raw": None,
        "f2.raw": None,
    }
