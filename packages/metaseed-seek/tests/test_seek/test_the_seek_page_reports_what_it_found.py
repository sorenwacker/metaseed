"""The SEEK page's checks say what they found, in words a researcher reads (261230).

Found walking through a push to a fresh SEEK: step 1 answered "Created 0,
reused 0" for a profile that needs nothing created; the Extended Metadata
heading counted three records of no fields as "(3)"; and **Check SEEK**
beside the ISA Templates download never said whether the Templates were
installed, the one thing that stops a push. See docs/guides/seek-export.md.
"""

from __future__ import annotations

from pathlib import Path

from metaseed.seek.provision import ProvisionResult

from .test_model_export import _Seek
from .test_template_vocabularies import _web

_PROFILE = {"profile": "seek-ready-template", "version": "5.0"}


class _SeekWithTemplates(_Seek):
    """A SEEK holding the given ISA Templates and no vocabularies."""

    def __init__(self, templates: dict[str, list[str]]) -> None:
        super().__init__()
        self.templates = templates

    def template_ids_per_title(self) -> dict[str, list[str]]:
        return self.templates

    def template_attribute_ids(self, template_id: str) -> dict[str, str]:
        """Installed from the current download: every column the profile writes."""
        from metaseed.seek.templates import to_isa_template_json
        from metaseed.specs.loader import SpecLoader

        profile = SpecLoader().load_profile("5.0", "seek-ready-template")
        return {
            column["name"]: template_id
            for template in to_isa_template_json(profile)["data"]
            for column in template["data"]
        }

    def default_project_id(self) -> str:
        return "1"


def test_a_profile_that_needs_nothing_set_up_says_so(
    tmp_path: Path, monkeypatch
) -> None:
    web = _web(tmp_path, _SeekWithTemplates({}), monkeypatch)
    monkeypatch.setattr(
        "metaseed.seek.provision.provision_profile", lambda *_a, **_k: ProvisionResult()
    )

    html = web.post("/seek/provision", data={"project_id": "1", **_PROFILE}).text
    block = html.split('data-testid="seek-provision-result"')[1].split("</div>")[0]

    assert "Nothing to set up" in block
    assert "SEEK-ready template (ISA) 5.0" in block
    assert "Created 0" not in block


def test_the_extended_metadata_heading_counts_fields(tmp_path: Path) -> None:
    web = _web(tmp_path)

    none = web.get("/seek/preview", params=_PROFILE).text
    some = web.get("/seek/preview", params={"profile": "miappe", "version": "1.2"}).text

    def heading(html: str) -> str:
        return html.split('data-testid="seek-preview-extended-metadata"')[1].split(
            "</summary>", maxsplit=1
        )[0]

    assert "(none)" in heading(none)
    assert " fields)" in heading(some)


def test_the_check_names_each_template_installed_or_not(
    tmp_path: Path, monkeypatch
) -> None:
    seek = _SeekWithTemplates({"seek-ready-template study source (5.0)": ["31"]})

    html = (
        _web(tmp_path, seek, monkeypatch)
        .get("/seek/isa-templates/check", params=_PROFILE)
        .text
    )
    block = html.split('data-testid="seek-template-install-states"')[1].split("</ul>")[
        0
    ]

    assert (
        '<li data-installed="yes">seek-ready-template study source (5.0): installed, id 31</li>'
        in block
    )
    assert (
        '<li data-installed="no">seek-ready-template study sample (5.0): not installed</li>'
        in block
    )
    assert "1 of 4" in block
