"""A saved dataset with its children nested inside an entity syncs as all of them (#500).

The SEEK sync once pushed such an Investigation alone, without an error. The
dataset shape is the core test's, ``tests/test_nested_entities_in_a_saved_dataset.py``.
"""

from __future__ import annotations

from tests.test_nested_entities_in_a_saved_dataset import PROFILE, VERSION, _nested

from metaseed import MetaseedClient
from metaseed.seek.sync import sync_dataset_to_seek

from .test_sync import _FakeSeek


def test_the_seek_sync_pushes_the_nested_studies_and_assays() -> None:
    client = MetaseedClient(PROFILE, VERSION)
    client.load({"entities": [_nested()]})
    seek = _FakeSeek()

    sync_dataset_to_seek(seek, client, project_id="1")

    pushed = {(kind, call["title"]) for kind, call in seek.calls if "title" in call}
    assert ("investigation", "Nested investigation") in pushed
    assert {"Study one", "Study two"} <= {title for _, title in pushed}
    assert {"Assay one", "Assay two"} <= {title for _, title in pushed}
