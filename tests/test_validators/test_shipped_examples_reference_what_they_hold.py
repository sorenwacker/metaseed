"""No shipped example references a record it does not hold.

An example may be unfinished -- a required field left for the person to fill
in -- but a reference that resolves to nothing is a wrong value, and an example
teaches by being copied. The ISA 1.0 metabolomics example named its assay
``a_metabolome_lcms_pos`` where the assay's filename is
``a_metabolome_lcms_pos.txt``; ``check`` reported it, and once the Validate
button ran the one validator (#636) so did the web interface.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from metaseed.validators.dataset import DatasetValidator
from tests.builtin_specs import shipped_example_files

DATASET_LEVEL = {"reference_integrity", "uniqueness", "reference_cycle"}


class _NoService:
    """A term source that answers nothing, so no test reaches the network."""

    def get_term_sync(self, term_id: str) -> object | None:
        return None


@pytest.mark.parametrize(
    "path",
    shipped_example_files(),
    ids=lambda p: f"{p.parent.parent.name}-{p.parent.name}-{p.stem}",
)
def test_the_example_references_only_what_it_holds(path: Path) -> None:
    profile, version = path.parent.parent.name, path.parent.name
    result = DatasetValidator(profile, version, _NoService()).validate_file(path)

    wrong = [(e.field, e.message) for e in result.errors if e.rule in DATASET_LEVEL]
    assert not wrong, wrong
