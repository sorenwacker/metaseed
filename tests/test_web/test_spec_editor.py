"""The Spec Builder editor is a reusable element a host mounts with its own store (#857, ADR 010).

metaseed-hub carried a copy of the editor because metaseed's could not tell one
draft from another, had no point at which a host stores an edit or refuses a
viewer, and named its own URLs. These tests mount the editor the way a host
does: under a prefix with a path parameter, with a store keyed by it.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.templating import Jinja2Templates
from fastapi.testclient import TestClient

from metaseed.session.spec_builder import SpecBuilderState
from metaseed.specs.builder import SpecBuilder
from metaseed.specs.field_form import FieldForm
from metaseed.specs.schema import FieldType, ProfileSpec, SeekEntityConfig
from metaseed.ui_assets import TEMPLATES_DIR
from metaseed.web.spec_editor import DraftStore, create_spec_editor_router

PREFIX = "/spec-builder/{draft_id}"


def _spec() -> ProfileSpec:
    builder = SpecBuilder.empty("test-editor", "1.0")
    builder.add_entity("Study")
    builder.add_entity("Sample")
    builder.set_root_entity("Study")
    builder.add_field("Study", "code", FieldType.STRING, is_identifier=True)
    builder.add_field("Study", "title", FieldType.STRING)
    builder.add_field("Sample", "study_code", FieldType.STRING, reference="Study.code")
    builder.add_rule("first", applies_to="all")
    builder.add_rule("second", applies_to="all")
    return builder.spec


class _Drafts:
    """A host's store: drafts by the ``draft_id`` in the path, some read-only."""

    def __init__(self) -> None:
        self.states = {key: SpecBuilderState(spec=_spec()) for key in ("d1", "d2")}
        self.read_only: set[str] = set()
        self.refuse: str | None = None
        self.commits: list[str] = []

    async def open(self, request: Request, *, for_edit: bool) -> SpecBuilderState:
        key = request.path_params["draft_id"]
        if key not in self.states:
            raise HTTPException(status_code=404, detail="no such draft")
        if for_edit and key in self.read_only:
            raise HTTPException(status_code=403, detail="read only")
        return self.states[key]

    async def commit(self, request: Request, state: SpecBuilderState) -> None:
        if self.refuse:
            raise HTTPException(status_code=409, detail=self.refuse)
        self.commits.append(request.path_params["draft_id"])


def _editor(store: _Drafts, mount: str = "") -> TestClient:
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    editor = FastAPI()
    editor.include_router(create_spec_editor_router(templates, store, prefix=PREFIX))
    if not mount:
        return TestClient(editor)
    host = FastAPI()
    host.mount(mount, editor)
    return TestClient(host)


def _fields(store: _Drafts, key: str, entity: str = "Study") -> list[str]:
    spec = store.states[key].spec
    assert spec is not None
    return [f.name for f in spec.entities[entity].fields]


def test_the_test_store_is_a_draft_store() -> None:
    assert isinstance(_Drafts(), DraftStore)


# --- the store ------------------------------------------------------------------


def test_each_draft_is_edited_through_its_own_key() -> None:
    store = _Drafts()

    _editor(store).post("/spec-builder/d1/entity/Study/field", data={"name": "notes"})

    assert _fields(store, "d1") == ["code", "title", "notes"]
    assert _fields(store, "d2") == ["code", "title"]
    assert store.commits == ["d1"]


def test_a_viewer_is_refused_and_the_draft_is_unchanged() -> None:
    store = _Drafts()
    store.read_only.add("d1")

    response = _editor(store).post(
        "/spec-builder/d1/entity/Study/field", data={"name": "notes"}
    )

    assert response.status_code == 403
    assert _fields(store, "d1") == ["code", "title"]
    assert store.commits == []


def test_a_viewer_still_reads_the_draft() -> None:
    store = _Drafts()
    store.read_only.add("d1")

    response = _editor(store).get("/spec-builder/d1/entity/Study")

    assert response.status_code == 200
    assert "code" in response.text


def test_a_refused_commit_reaches_the_host() -> None:
    store = _Drafts()
    store.refuse = "This draft changed somewhere else"

    response = _editor(store).post(
        "/spec-builder/d1/entity/Study/field", data={"name": "notes"}
    )

    assert response.status_code == 409
    assert "changed somewhere else" in response.text


def test_reading_commits_nothing() -> None:
    store = _Drafts()

    _editor(store).get("/spec-builder/d1/entity/Study")
    _editor(store).get("/spec-builder/d1/validation-rules")

    assert store.commits == []


def test_an_unknown_draft_is_the_host_s_404() -> None:
    assert _editor(_Drafts()).get("/spec-builder/d9/entity/Study").status_code == 404


# --- refusals ---------------------------------------------------------------------


def test_a_field_renamed_onto_a_sibling_changes_nothing() -> None:
    store = _Drafts()

    page = _editor(store).put(
        "/spec-builder/d1/entity/Study/field/1",
        data={"name": "code", "field_type": "string"},
    )

    assert "already exists" in page.text
    assert _fields(store, "d1") == ["code", "title"]
    assert store.commits == []


def test_a_second_identifier_changes_nothing() -> None:
    store = _Drafts()

    page = _editor(store).put(
        "/spec-builder/d1/entity/Study/field/1",
        data={"name": "title", "field_type": "string", "is_identifier": "true"},
    )

    assert "Field not saved" in page.text
    spec = store.states["d1"].spec
    assert spec is not None
    assert [f.name for f in spec.entities["Study"].fields if f.is_identifier] == [
        "code"
    ]


def test_a_rule_renamed_onto_another_rule_changes_nothing() -> None:
    store = _Drafts()

    page = _editor(store).put(
        "/spec-builder/d1/validation-rule/1",
        data={"name": "first", "applies_to": "all"},
    )

    assert "already exists" in page.text
    spec = store.states["d1"].spec
    assert spec is not None
    assert [r.name for r in spec.validation_rules] == ["first", "second"]


def test_an_unknown_root_changes_nothing() -> None:
    store = _Drafts()

    page = _editor(store).post(
        "/spec-builder/d1/profile-metadata",
        data={"name": "test-editor", "version": "1.0", "root_entity": "Studyy"},
    )

    assert "Studyy" in page.text and "not found" in page.text
    spec = store.states["d1"].spec
    assert spec is not None
    assert spec.root_entity == "Study"
    assert store.commits == []


def test_a_version_the_loader_refuses_changes_nothing() -> None:
    store = _Drafts()

    _editor(store).post(
        "/spec-builder/d1/profile-metadata",
        data={"name": "test-editor", "version": "v2.0", "root_entity": "Study"},
    )

    spec = store.states["d1"].spec
    assert spec is not None
    assert spec.version == "1.0"
    assert store.commits == []


@pytest.mark.parametrize(
    "name", ["Test Editor", "test_editor", "test--editor", "-test"]
)
def test_a_profile_name_outside_lowercase_hyphen_form_changes_nothing(
    name: str,
) -> None:
    store = _Drafts()

    page = _editor(store).post(
        "/spec-builder/d1/profile-metadata",
        data={"name": name, "version": "1.0", "root_entity": "Study"},
    )

    assert "lowercase letters, digits and single hyphens" in page.text
    spec = store.states["d1"].spec
    assert spec is not None
    assert spec.name == "test-editor"
    assert store.commits == []


def test_the_name_input_carries_the_rule_the_route_checks() -> None:
    from metaseed.specs.naming import PROFILE_NAME_PATTERN

    page = _editor(_Drafts()).get("/spec-builder/d1/profile-metadata")

    assert f'pattern="{PROFILE_NAME_PATTERN.pattern.strip("^$")}"' in page.text


def test_a_rename_refused_after_the_description_leaves_both_unchanged() -> None:
    """The entity editor applies several edits; a refused one leaves none."""
    store = _Drafts()

    _editor(store).put(
        "/spec-builder/d1/entity/Study",
        data={"name": "Sample", "description": "changed"},
    )

    spec = store.states["d1"].spec
    assert spec is not None
    assert spec.entities["Study"].description == ""
    assert store.commits == []


def test_deleting_an_entity_deletes_what_names_it() -> None:
    store = _Drafts()
    builder = SpecBuilder.from_spec(store.states["d1"].spec)  # type: ignore[arg-type]
    builder.add_field("Study", "samples", FieldType.LIST, items="Sample")

    _editor(store).delete("/spec-builder/d1/entity/Sample")

    assert "samples" not in _fields(store, "d1")
    assert store.commits == ["d1"]


# --- the SEEK settings --------------------------------------------------------------


def test_the_entity_editor_sets_the_seek_template_and_extended_metadata() -> None:
    store = _Drafts()

    _editor(store).put(
        "/spec-builder/d1/entity/Study",
        data={
            "name": "Study",
            "seek_role": "Study",
            "seek_template": "test-template",
            "seek_extended_metadata": "test-emt",
        },
    )

    spec = store.states["d1"].spec
    assert spec is not None
    seek = spec.entities["Study"].seek
    assert seek is not None
    assert (seek.role, seek.template, seek.extended_metadata) == (
        "Study",
        "test-template",
        "test-emt",
    )


def test_an_unknown_seek_role_is_refused_and_changes_nothing() -> None:
    store = _Drafts()

    page = _editor(store).put(
        "/spec-builder/d1/entity/Study",
        data={"description": "changed", "seek_role": "Experiment"},
    )

    assert "role must be one of" in page.text and "Experiment" in page.text
    assert "errors.pydantic.dev" not in page.text
    spec = store.states["d1"].spec
    assert spec is not None
    assert spec.entities["Study"].seek is None
    assert spec.entities["Study"].description == ""
    assert store.commits == []


def test_the_entity_editor_shows_the_seek_template_and_extended_metadata() -> None:
    page = _editor(_Drafts()).get("/spec-builder/d1/entity/Study").text

    assert 'name="seek_template"' in page
    assert 'name="seek_extended_metadata"' in page


def test_update_entity_keeps_the_seek_settings_it_does_not_set() -> None:
    builder = SpecBuilder.from_spec(_spec())
    builder.spec.entities["Study"].seek = SeekEntityConfig(
        role="Study", extended_metadata_groups={"site": "location"}
    )

    builder.update_entity(
        "Study", seek_template="test-template", seek_extended_metadata=None
    )

    seek = builder.spec.entities["Study"].seek
    assert seek is not None
    assert (seek.role, seek.template, seek.extended_metadata_groups) == (
        "Study",
        "test-template",
        {"site": "location"},
    )


# --- the field form's refusals --------------------------------------------------------


@pytest.mark.parametrize(
    ("given", "message"),
    [
        ({"minimum": "abc"}, "Minimum must be a number"),
        ({"max_length": "ten"}, "Maximum length must be a whole number"),
    ],
)
def test_field_form_refuses_a_number_it_cannot_read(given: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        FieldForm(name="title", **given).attributes()


# --- URLs -------------------------------------------------------------------------------


def test_the_partials_post_back_under_the_mount() -> None:
    page = (
        _editor(_Drafts(), mount="/hub").get("/hub/spec-builder/d1/entity/Study").text
    )

    assert 'hx-post="/hub/spec-builder/d1/entity/Study/field"' in page


PARTIALS = Path(TEMPLATES_DIR) / "spec_builder" / "partials"


def test_no_editor_partial_names_its_own_url() -> None:
    offenders = [
        f"{path.name}:{number}"
        for path in sorted(PARTIALS.glob("*.html"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if "/spec-builder" in line
    ]

    assert offenders == [], "use {{ editor_url }}: " + ", ".join(offenders)


def test_a_host_page_gets_the_address_the_partials_post_to() -> None:
    from metaseed.web.spec_editor import editor_url

    app = FastAPI()

    @app.get("/spec-builder/{draft_id}")
    async def page(request: Request) -> dict[str, str]:
        return {"editor_url": editor_url(request, PREFIX)}

    outer = FastAPI()
    outer.mount("/hub", app)

    assert TestClient(outer).get("/hub/spec-builder/d1").json() == {
        "editor_url": "/hub/spec-builder/d1"
    }


SOURCES = Path(__file__).resolve().parents[2] / "src" / "metaseed"


def test_no_template_context_builds_the_editor_address_itself() -> None:
    """A page that works the address out its own way can disagree with the
    partials it renders; every ``editor_url`` comes from ``editor_url()``."""
    offenders = [
        f"{path.relative_to(SOURCES)}:{number}"
        for path in sorted(SOURCES.rglob("*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if '"editor_url":' in line and "editor_url(" not in line
    ]

    assert offenders == [], "use metaseed.web.spec_editor.editor_url: " + ", ".join(
        offenders
    )


@pytest.mark.parametrize("path", ["/export", "/export/linkml", "/export/doc/markdown"])
def test_a_profile_name_cannot_add_a_header_parameter(path: str) -> None:
    drafts = _Drafts()
    drafts.states["d1"].spec.name = "x\"; filename*=UTF-8''evil.html"

    disposition = (
        _editor(drafts).get(f"/spec-builder/d1{path}").headers["content-disposition"]
    )

    assert "filename*" not in disposition
    assert disposition.count('"') == 2, disposition
