"""A model is cached only under the profile and version it was built for (#678).

`create_model_from_spec` registered every class it built under whatever
profile was set last in the process. The validators build classes straight
from a spec without setting it, so validating an ISA record after a MIAPPE one
replaced MIAPPE's Study with ISA's: the UI, the MCP server and the hub share
one process across profiles.
"""

from __future__ import annotations

from metaseed.models import get_model
from metaseed.models.factory import create_model_from_spec
from metaseed.specs.loader import SpecLoader
from metaseed.validators.api import validate_entity


def _miappe_study() -> type:
    return get_model("Study", "1.2", profile="miappe")


def test_building_a_model_from_a_spec_leaves_the_cache_alone() -> None:
    miappe = _miappe_study()

    create_model_from_spec(SpecLoader(profile="isa").load_entity("study", "1.0"))

    assert _miappe_study() is miappe
    assert "unique_id" in _miappe_study().model_fields


def test_validating_another_profiles_record_leaves_the_cache_alone() -> None:
    miappe = _miappe_study()

    validate_entity(
        {"identifier": "S-1", "title": "Test"}, "Study", profile="isa", version="1.0"
    )

    assert _miappe_study() is miappe
    assert _miappe_study().__model_key__ == ("miappe", "1.2")


def test_a_model_is_cached_under_the_profile_it_was_asked_for() -> None:
    isa = get_model("Study", "1.0", profile="isa")
    _miappe_study()

    assert isa.__model_key__ == ("isa", "1.0")
    assert get_model("Study", "1.0", profile="isa") is isa
