"""Every container-rooted shipped profile maps a DCAT title and description (#577).

DCAT-AP requires ``dct:title`` and ``dct:description`` of a Dataset. A
container-rooted profile has both on its root entity, and the resolver reads
them only through the root fields' ``dcat`` annotations: MIAPPE 1.1, REMBI 1.5
and the SEEK plugin's profiles had none, so their records went out without
either. A record-rooted profile has no dataset-level fields; its title and
description come from catalogue metadata. See docs/architecture/dcat.md,
*Two profile shapes*.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.builtin_specs import read_profile_file, shipped_profile_files

#: Profiles whose root is a single record, not a dataset.
RECORD_ROOTED = {"darwin-core", "dissco"}


@pytest.mark.parametrize(
    "path",
    [p for p in shipped_profile_files() if p.parent.parent.name not in RECORD_ROOTED],
    ids=lambda p: f"{p.parent.parent.name}-{p.parent.name}",
)
def test_the_root_maps_a_title_and_a_description(path: Path) -> None:
    profile = read_profile_file(path)
    root = profile.entities[profile.root_entity]

    mapped = {field.dcat for field in root.fields if field.dcat}

    assert {"dct:title", "dct:description"} <= mapped, sorted(mapped)
