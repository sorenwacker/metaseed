"""Check SEEK names the columns an installed Template lacks (261231).

Found walking the SEEK tutorial: a field added to a profile after its Templates
were installed left the installed Template without that column, since SEEK keeps
an installed Template when the file is uploaded again, and Check SEEK still
reported every Template installed, as passed. See docs/guides/seek-export.md,
*Install the ISA Templates*.
"""

from __future__ import annotations

from pathlib import Path

from metaseed.seek.templates import installed_templates, to_isa_template_json
from metaseed.specs.loader import SpecLoader

from .test_model_export import _Seek
from .test_template_vocabularies import _web


def _profile():
    return SpecLoader().load_profile("5.0", "seek-ready-template")


def _columns() -> dict[str, list[str]]:
    """Each Template of the download, by title, with its column names."""
    return {
        template["metadata"]["name"]: [column["name"] for column in template["data"]]
        for template in to_isa_template_json(_profile())["data"]
    }


class _InstalledBeforeProvider(_Seek):
    """Every Template installed, the source one from before ``provider`` was added."""

    def __init__(self) -> None:
        super().__init__()
        self.titles = list(_columns())

    def template_ids_per_title(self) -> dict[str, list[str]]:
        return {title: [str(index)] for index, title in enumerate(self.titles)}

    def template_attribute_ids(self, template_id: str) -> dict[str, str]:
        columns = _columns()[self.titles[int(template_id)]]
        if "source" in self.titles[int(template_id)]:
            columns = [column for column in columns if column != "provider"]
        return {column: f"{template_id}-{n}" for n, column in enumerate(columns)}


def test_an_installed_template_names_the_columns_it_lacks() -> None:
    seek = _InstalledBeforeProvider()

    found = installed_templates(
        _profile(), seek.template_ids_per_title(), seek.template_attribute_ids
    )

    lacking = {t.title: t.missing_columns for t in found if t.missing_columns}
    assert lacking == {"seek-ready-template study source (5.0)": ("provider",)}
    assert all(t.template_id is not None for t in found)


def test_the_check_names_the_column_and_does_not_pass(
    tmp_path: Path, monkeypatch
) -> None:
    response = _web(tmp_path, _InstalledBeforeProvider(), monkeypatch).get(
        "/seek/isa-templates/check",
        params={"profile": "seek-ready-template", "version": "5.0"},
    )

    assert response.status_code == 200
    assert "status-block-success" not in response.text
    assert "lacks the column provider" in response.text
    assert "raise the version" in response.text
