"""Every shipped example passes its own profile (#829).

The example tests checked that an example loads and passes the models, not the
profile's rules: both MetaboLights examples held two study design descriptors
where their profile requires three, so *Load example* opened an invalid
dataset. The plugin checks are switched off; they ask outside services, and an
example's terms are checked by ``tests/test_example_accessions.py``, so the
term sources here are none: a term is reported as not checked, never an issue.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from metaseed import MetaseedClient
from metaseed.examples import read_example
from metaseed.services.terms import TermRouter
from tests.builtin_specs import shipped_example_files


def _no_plugin(_name: str) -> bool:
    return False


@pytest.mark.parametrize(
    "path",
    shipped_example_files(),
    ids=lambda p: f"{p.parent.parent.name}/{p.parent.name}",
)
def test_the_example_passes_its_profile(path: Path) -> None:
    profile, version = path.parent.parent.name, path.parent.name
    example = read_example(profile, version)
    client = MetaseedClient(profile, version)
    client.load_nested(example.document, example.root_entity)

    result = client.validate(TermRouter(sources=[]), enabled=_no_plugin)

    assert [(i.field, i.message) for i in result.issues] == []
