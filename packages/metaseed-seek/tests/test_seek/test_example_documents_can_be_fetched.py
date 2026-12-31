"""Every document a shipped SEEK example registers is a file SEEK can fetch.

SEEK fetches an SOP's or data file's location when it registers it and answers
*bad upload* when the location does not resolve. The seek-ready-template
examples named ``https://protocols.example.org/...``, a host that does not
exist, so pushing an example always ended with an error. Their documents now
sit in this repository, which is public, and are linked by their raw GitHub
URL on ``main``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import metaseed.seek
from metaseed import MetaseedClient
from metaseed.examples import example_files, read_example
from metaseed.seek.roles import jerm_class_in_profile
from metaseed.seek.values import file_fields

_REPOSITORY = Path(__file__).resolve().parents[4]
_RAW_MAIN = "https://raw.githubusercontent.com/sorenwacker/metaseed/main/"
# Where the plugin is installed, which is where example_files() finds its
# examples: in a release's pairing the version from PyPI, not packages/ of the
# checkout (docs/development/contributing.md).
_SEEK_EXAMPLES = (Path(metaseed.seek.__file__).parent / "examples").resolve()


def _seek_examples() -> list[str]:
    return sorted(
        key
        for key, path in example_files().items()
        if path.resolve().is_relative_to(_SEEK_EXAMPLES)
    )


def _registered_locations(key: str) -> list[str]:
    """The location of each SOP and data file the example's push registers."""
    profile, version = key.split("/")
    example = read_example(profile, version)
    client = MetaseedClient(profile, version)
    client.load_nested(example.document, example.root_entity)
    spec = client.profile_spec
    roles = {
        name: entity.seek.role if entity.seek else None
        for name, entity in spec.entities.items()
    }
    locations = []
    for entity in client.serialize()["entities"]:
        entity_type = entity["_type"]
        if jerm_class_in_profile(spec, entity_type, roles) not in ("SOP", "DataFile"):
            continue
        _, url_field = file_fields(spec.entities[entity_type])
        if url_field and entity.get(url_field):
            locations.append(str(entity[url_field]))
    return locations


_LOCATIONS = [
    (key, loc) for key in _seek_examples() for loc in _registered_locations(key)
]


def test_the_examples_with_an_sop_are_checked() -> None:
    assert {key for key, _ in _LOCATIONS} >= {
        "seek-ready-template/4.0",
        "seek-ready-template/5.0",
    }


@pytest.mark.parametrize(("key", "location"), _LOCATIONS)
def test_each_registered_location_is_a_file_in_this_repository(
    key: str, location: str
) -> None:
    assert location.startswith(_RAW_MAIN), (
        f"{key}: SEEK cannot fetch {location}; link a file in this repository"
    )
    assert (_REPOSITORY / location.removeprefix(_RAW_MAIN)).is_file(), location
