"""On a real SEEK, template columns of one name share one vocabulary (#521, gap 5).

Marked ``network`` and skipped by the default run; set ``SEEK_URL`` and
``SEEK_API_KEY`` (an administrator's token) as for ``test_live.py``. It uploads,
through the endpoint SEEK's *Add default Templates* form posts to, a template
file with two ``test_vocab_clash`` columns of different terms, the file
metaseed's download now refuses, and checks that SEEK installed one vocabulary
with the first column's terms, which is what the refusal and *Check SEEK* say.
SEEK does not let anyone delete an installed Template, so the Templates and the
vocabulary stay; a rerun finds them installed and checks the same.
"""

from __future__ import annotations

import copy
from typing import Any

import pytest
from tests.live_seek import install_profile_templates

from metaseed import MetaseedClient
from metaseed.seek.template_rules import (
    instance_vocabulary_mismatches,
    vocabulary_clashes,
)

from .test_live import _seek_client
from .test_template_bound import _SPEC

pytestmark = pytest.mark.network

_COLUMN = "test_vocab_clash"
_FIRST = ["test material kind a", "test material kind b"]
_SECOND = ["test file kind x", "test file kind y", "test file kind z"]


def _clashing_profile() -> Any:
    """A template-bound profile whose Material and File carry ``_COLUMN``."""
    spec = copy.deepcopy(_SPEC)
    spec["name"] = "test-vocab-clash"
    spec["version"] = "1.0.0"
    for entity in spec["entities"].values():
        seek = entity.get("seek") or {}
        if seek.get("template"):
            # Titles of their own: SEEK keeps every Template, and these must
            # not take the place of a real model's.
            seek["template"] = f"test-vocab-clash {seek['template']} (1.0.0)"
    for name, tag, terms in (
        ("Material", "other_material_characteristic", _FIRST),
        ("File", "data_file_comment", _SECOND),
    ):
        spec["entities"][name]["fields"].append(
            {
                "name": _COLUMN,
                "type": "string",
                "isa_tag": tag,
                "constraints": {"enum": terms},
            }
        )
    return MetaseedClient.from_spec(spec).profile_spec


def test_seek_gives_columns_of_one_name_the_first_columns_vocabulary() -> None:
    seek = _seek_client()
    profile = _clashing_profile()
    (clash,) = vocabulary_clashes(profile)
    assert clash.column == _COLUMN

    install_profile_templates(seek, profile)

    ids = seek.controlled_vocab_ids_by_title().get(_COLUMN) or []
    assert len(ids) == 1, f"SEEK made {len(ids)} vocabularies titled {_COLUMN}"
    assert sorted(seek.controlled_vocab_terms(ids[0])) == sorted(_FIRST)
    # The JSON:API leaves a Template's attributes out; its page links each
    # column's vocabulary. The File's column links the Material's vocabulary.
    (file_template,) = seek.template_ids_per_title()[
        "test-vocab-clash CropXR phenotyping data file (1.0.0)"
    ]
    page = seek._send(
        "GET", f"/templates/{file_template}", headers={"Accept": "text/html"}
    ).text
    assert f"sample_controlled_vocabs/{ids[0]}" in page
    (mismatch,) = instance_vocabulary_mismatches(profile, seek)
    assert mismatch.entities == ("File",)
    assert mismatch.vocabulary_id == ids[0]
    assert sorted(mismatch.profile_terms) == sorted(_SECOND)
