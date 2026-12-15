"""Network-free tests for the ISA-Tab reader (issue #146).

Parses recorded MetaboLights MTBLS1 ``s_``/``a_``/``m_`` fixtures (header + a few
rows) — no live call — to lock in Sample / DataFile / Metabolite extraction and
the Characteristics/Factor-Value attachment. This is the permanent CI gate the
network-only importer never had.
"""

from __future__ import annotations

from pathlib import Path

from metaseed.isatab import (
    read_data_files,
    read_metabolites,
    read_rows,
    read_samples,
)

_FIXTURES = Path(__file__).parent / "fixtures"


def _read(name: str) -> str:
    matches = sorted(_FIXTURES.glob(name))
    assert matches, f"fixture matching {name!r} not found"
    return matches[0].read_text(encoding="utf-8")


def test_read_rows_keys_by_header_and_dedupes_repeats():
    rows = read_rows(_read("s_*.txt"))
    assert rows, "expected data rows"
    header_keys = rows[0].keys()
    assert "Sample Name" in header_keys
    # Repeated 'Term Source REF' columns are disambiguated, not collapsed.
    assert any(k.startswith("Term Source REF.") for k in header_keys)


def test_read_samples_extracts_names_and_characteristics():
    samples = read_samples(_read("s_*.txt"))
    assert len(samples) == 5  # fixture holds 5 data rows
    first = samples[0]
    assert first["name"]  # Sample Name populated
    # Organism characteristic is attached as a child with its value.
    organisms = [
        c for c in first.get("characteristics", []) if c["category"] == "Organism"
    ]
    assert organisms and organisms[0]["value"] == "Homo sapiens"
    assert organisms[0].get("term_accession", "").endswith("NCBITaxon_9606")


def test_read_metabolites_extracts_maf_rows():
    metabolites = read_metabolites(_read("m_*.tsv"))
    # Every fixture MAF row identifies a metabolite (by id or name).
    assert len(metabolites) >= 1
    assert all(
        m.get("database_identifier") or m.get("metabolite_identification")
        for m in metabolites
    )


def test_read_metabolites_keeps_the_database_columns():
    """The MAF names the database and its release; an import kept neither (#561)."""
    maf = (
        "database_identifier\tmetabolite_identification\tdatabase\tdatabase_version\n"
        "HMDB0000122\tglucose\tHMDB\t5.0\n"
    )

    (metabolite,) = read_metabolites(maf)

    assert (metabolite["database"], metabolite["database_version"]) == ("HMDB", "5.0")


def test_read_data_files_extracts_named_files():
    files = read_data_files(_read("a_*.txt"))
    # The assay file references at least one spectral data file, linked to a sample.
    assert files, "expected data files in the assay fixture"
    assert all(f["name"] for f in files)
    assert any("Data File" in f["kind"] for f in files)


def test_a_quoted_cell_is_read_without_its_quotes():
    # ISA-Tab allows a value in double quotes; MetaboLights MAFs quote InChI
    # strings (MTBLS8183), which then failed the profile's '^InChI=' pattern.
    text = '"Sample Name"\tinchi\n"S1"\t"InChI=1S/CH5N/c1-2/h2H2,1H3"\n'
    rows = read_rows(text)
    assert rows == [{"Sample Name": "S1", "inchi": "InChI=1S/CH5N/c1-2/h2H2,1H3"}]


def test_a_doubled_quote_inside_a_quoted_cell_is_one_quote():
    rows = read_rows('Comment\n"a ""quoted"" word"\n')
    assert rows == [{"Comment": 'a "quoted" word'}]


def _quoted(text: str) -> str:
    """The same table with every header and cell in double quotes, as ISA-API writes it."""
    return "\n".join(
        "\t".join(f'"{cell}"' for cell in line.split("\t"))
        for line in text.splitlines()
        if line.strip()
    )


def test_a_quoted_study_file_gives_the_same_samples():
    # #684: only read_rows removed the quotes, so a quoted study file gave none.
    text = _read("s_*.txt")
    samples = read_samples(text)
    assert samples
    assert read_samples(_quoted(text)) == samples


def test_a_quoted_assay_file_gives_the_same_data_files():
    text = _read("a_*.txt")
    files = read_data_files(text)
    assert files
    assert read_data_files(_quoted(text)) == files
