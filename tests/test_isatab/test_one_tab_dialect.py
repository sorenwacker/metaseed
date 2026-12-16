"""Every ISA-Tab file is written and read in one dialect that quotes as ISA-Tab does.

Review finding 23: the writer joined cells with a tab and rows with a line
break without quoting, so a multi-line Study Description started a new row and
a tab added a cell; the reader split lines before cells, so even a correctly
quoted value with a line break could not be read back.

The oracle is Python's ``csv`` with ISA-Tab's delimiter and quote character,
what any ISA-Tab reader does.
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from metaseed import MetaseedClient
from metaseed.isatab import read_rows, to_isatab
from metaseed.metabolights.export import to_metabolights

AWKWARD = 'line one\nline two\twith a tab and a "quote"'


def _table(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text), delimiter="\t", quotechar='"'))


def _client(description: str = AWKWARD) -> MetaseedClient:
    client = MetaseedClient("metabolights", "1.0")
    inv = client.create_entity(
        "Investigation", {"identifier": "MTBLS1", "title": "t"}, skip_validation=True
    )
    study = client.create_entity(
        "Study",
        {"identifier": "s1", "title": "st", "description": description},
        parent_id=inv.id,
        skip_validation=True,
    )
    client.create_entity(
        "Protocol",
        {"name": "Extraction", "description": description},
        parent_id=study.id,
        skip_validation=True,
    )
    client.create_entity(
        "Assay",
        {
            "identifier": "a1",
            "filename": "a_1.txt",
            "samples": ["S1"],
            "metabolite_assignment_file": "m_a1_v2_maf.tsv",
            "metabolites": [{"metabolite_identification": description}],
        },
        parent_id=study.id,
        skip_validation=True,
    )
    return client


def test_a_multi_line_description_is_one_cell_of_the_investigation_file() -> None:
    rows = _table(to_isatab(_client())["i_Investigation.txt"])
    by_label = {row[0]: row[1:] for row in rows if row}

    assert by_label["Study Description"] == [AWKWARD]
    assert by_label["Study Protocol Description"] == [AWKWARD]
    assert "line two" not in by_label, "a line break started a new row"


def test_a_metabolite_name_with_a_tab_is_one_cell_of_the_maf() -> None:
    docs = to_metabolights(_client())
    rows = _table(docs[next(name for name in docs if name.startswith("m_"))])

    assert len(rows) == 2
    assert len(rows[1]) == len(rows[0])
    assert AWKWARD in rows[1]


def test_a_quoted_cell_with_a_line_break_and_a_tab_reads_back() -> None:
    text = 'Sample Name\tCharacteristics[note]\nS1\t"a\tb\nc ""d"""\n'

    assert read_rows(text) == [
        {"Sample Name": "S1", "Characteristics[note]": 'a\tb\nc "d"'}
    ]


def test_no_isatab_module_splits_or_joins_tabs_itself() -> None:
    """Only the dialect touches the delimiter.

    PRIDE's ``submission.px`` is not ISA-Tab and defines no quoting.
    """
    root = Path(__file__).parents[2]
    modules = [
        *(root / "src/metaseed/isatab").glob("*.py"),
        *(root / "packages/metaseed-metabolights/src/metaseed/metabolights").glob(
            "*.py"
        ),
    ]
    by_hand = re.compile(r"""split\((TAB|"\\t"|'\\t')\)|(TAB|"\\t"|'\\t')\.join\(""")
    offenders = sorted(
        str(path.relative_to(root))
        for path in modules
        if path.name != "dialect.py" and by_hand.search(path.read_text())
    )

    assert offenders == []
