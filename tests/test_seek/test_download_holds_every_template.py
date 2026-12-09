"""The ISA Templates download holds every Template the sync looks up (#497).

For a template-bound profile the download wrote one Template per bound entity
and stopped, while the sync placed an Assay without bound materials with a
Sample Type from the generated assay Template and asked for it. Following the
sync's message ("download the profile's templates") could not succeed. Checked
on the dev SEEK 261209: ``no ISA Template titled 'cropxr-data-analysis assay -
data file (0.5)'``. See docs/guides/seek-export.md, *Install the ISA Templates*.
"""

from __future__ import annotations

from pathlib import Path

from tests.test_seek.test_sync import _FakeSeek
from tests.test_seek.test_template_bound import _dataset as bound_dataset
from tests.test_seek.test_template_bound import _profile as bound_profile

from metaseed import MetaseedClient
from metaseed.seek.sync import sync_dataset_to_seek
from metaseed.seek.templates import to_isa_template_json
from metaseed.specs.loader import SpecLoader


class _RecordingTemplates(dict):
    """An installed-template map that has every title once and records each asked."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[str] = []

    def get(self, key, default=None):  # type: ignore[override]
        self.asked.append(key)
        return [f"template-for-{key}"]


def _looked_up(client: MetaseedClient) -> set[str]:
    templates = _RecordingTemplates()
    seek = _FakeSeek(installed_templates=templates)
    sync_dataset_to_seek(seek, client, project_id="1")
    return set(templates.asked)


def _downloaded(profile) -> set[str]:
    return {t["metadata"]["name"] for t in to_isa_template_json(profile)["data"]}


def test_an_assay_without_materials_finds_its_template_in_the_download() -> None:
    client = bound_dataset()
    assay = next(
        n for n in client.get_tree()[0].children[0].children if n.entity_type == "Assay"
    )
    for child in client.get_children(assay.id):
        client.delete_entity(child.id)

    looked_up = _looked_up(client)

    assert looked_up, "the sync looked up no Template"
    assert looked_up <= _downloaded(bound_profile()), looked_up - _downloaded(
        bound_profile()
    )


def test_the_bound_profile_s_lookups_are_all_in_the_download() -> None:
    looked_up = _looked_up(bound_dataset())

    assert looked_up <= _downloaded(bound_profile()), looked_up - _downloaded(
        bound_profile()
    )


def test_every_shipped_seek_profile_s_example_finds_its_templates_in_the_download() -> (
    None
):
    import metaseed

    loader = SpecLoader()
    examples = Path(metaseed.__file__).parent / "examples" / "seek-ready-template"
    checked = 0
    for version in loader.list_versions("seek-ready-template"):
        client = MetaseedClient("seek-ready-template", version)
        client.load_yaml(examples / version / "barley-nitrogen-trial.yaml")
        looked_up = _looked_up(client)
        downloaded = _downloaded(loader.load_profile(version, "seek-ready-template"))
        assert looked_up <= downloaded, (version, looked_up - downloaded)
        checked += 1
    assert checked, "no shipped SEEK profile example was checked"
