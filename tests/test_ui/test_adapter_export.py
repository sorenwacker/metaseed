"""UI tests for adapter file exports (ENA / PRIDE / MetaboLights / ISA-Tab)."""

from __future__ import annotations

import io
import zipfile

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app
from metaseed.ui.routes.import_export import export_options_for_profile

_DCAT = {"dcat-turtle", "dcat-jsonld"}


def _every_adapter(_key: str) -> bool:
    """An enable switch with every installed adapter on."""
    return True


def test_export_options_are_profile_specific():
    """Each profile is offered its own repository format, plus the DCAT
    catalogue record, which describes a dataset under any profile, once per
    serialization (#480)."""
    assert {o["key"] for o in export_options_for_profile("ena", _every_adapter)} == {
        "ena",
        *_DCAT,
    }
    assert {o["key"] for o in export_options_for_profile("pride", _every_adapter)} == {
        "pride",
        *_DCAT,
    }
    assert {
        o["key"] for o in export_options_for_profile("metabolights", _every_adapter)
    } == {
        "metabolights",
        *_DCAT,
    }
    # A profile with no repository adapter is offered no repository format —
    # only the universal record, never another profile's exporter.
    assert {
        o["key"] for o in export_options_for_profile("darwin-core", _every_adapter)
    } == _DCAT


def test_adapter_export_returns_zip_of_files():
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post("/load-example/ena/1.0")

    response = client.get("/export/adapter/ena")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(response.content)).namelist()
    assert "study.xml" in names and "sample.xml" in names


def test_adapter_export_unknown_format_is_404():
    client = TestClient(create_app(AppState()))
    assert client.get("/export/adapter/nope").status_code == 404


def test_export_button_renders_for_matching_profile():
    # The open dataset's bar offers the ENA export download and not an
    # unrelated one.
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    response = client.post("/load-example/ena/1.0")
    assert response.status_code == 200
    assert 'data-testid="btn-export-ena"' in response.text
    assert 'data-testid="btn-export-metabolights"' not in response.text


def test_export_route_rejects_a_format_not_offered_for_the_profile() -> None:
    """The route must gate on the same predicate that renders the buttons.

    Ungated, a hand-typed format ran an exporter against a profile it was never
    meant for and returned a 200 zip of header-only files.
    """
    from metaseed.session.state import AppState
    from metaseed.ui.app import create_app

    state = AppState()
    state.profile = "darwin-core"
    state.version = "1.0"
    state.dataset_name = "test-darwin-core"  # open, or the route answers 409
    client = TestClient(create_app(state))

    response = client.get("/export/adapter/metabolights")

    assert response.status_code == 404, (
        "a metabolights export must not be offered for a darwin-core dataset"
    )


def test_dataset_page_offers_the_profiles_adapter_exports() -> None:
    """Adapter exports must be reachable from the dataset page, not only the
    entity form.

    Previously ``export_options`` was passed from a single route (the response
    after saving an entity), so the buttons appeared once and vanished as soon
    as the user navigated -- effectively undiscoverable.
    """
    from metaseed.session.state import AppState

    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)

    response = client.post("/load-example/pride/1.0")

    assert response.status_code == 200
    assert 'data-testid="btn-export-pride"' in response.text
    # One control for the submission, not one per document in it.
    assert 'data-testid="btn-export-pride-sdrf"' not in response.text


def test_dataset_page_offers_no_exports_for_a_profile_without_any() -> None:
    """A profile with no declared export actions shows no adapter buttons."""
    from metaseed.session.state import AppState

    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)

    response = client.post("/load-example/darwin-core/1.0")

    assert response.status_code == 200
    assert "btn-export-metabolights" not in response.text


def test_dcat_export_carries_the_users_catalog_metadata():
    """The downloaded card equals the page card.

    The adapter export called build_card with neither catalog_metadata nor
    identifier, so the explicit title/publisher a user entered was silently
    absent from the exported file and every dataset exported its PROFILE name
    as its identifier — while the /dcat page showed the right values.
    """
    from metaseed.repositories.dataset_repository import CatalogMetadata

    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post("/load-example/miappe/1.1")

    state.catalog_metadata = CatalogMetadata(title="The Explicit Title")

    response = client.get("/export/adapter/dcat-jsonld")
    assert response.status_code == 200

    assert "The Explicit Title" in response.text


def test_the_dcat_record_downloads_as_one_file_per_format():
    """A zip holding the record twice made the person unpack it to get the one
    file they wanted (#480)."""
    import json

    import pytest

    rdflib = pytest.importorskip("rdflib")
    client = TestClient(create_app(AppState()), follow_redirects=True)
    client.post("/load-example/miappe/1.1")

    turtle = client.get("/export/adapter/dcat-turtle")
    jsonld = client.get("/export/adapter/dcat-jsonld")

    assert turtle.status_code == jsonld.status_code == 200
    assert turtle.headers["content-type"].startswith("text/turtle")
    assert jsonld.headers["content-type"].startswith("application/ld+json")
    assert turtle.headers["content-disposition"].endswith('-dcat.ttl"')
    assert jsonld.headers["content-disposition"].endswith('-dcat.jsonld"')
    assert len(rdflib.Graph().parse(data=turtle.text, format="turtle")) > 0
    assert json.loads(jsonld.text)["@type"] == "dcat:Dataset"


def test_the_toolbar_offers_the_dcat_record_in_each_format():
    client = TestClient(create_app(AppState()), follow_redirects=True)

    page = client.post("/load-example/miappe/1.1").text

    assert 'data-testid="btn-export-dcat-turtle"' in page
    assert 'data-testid="btn-export-dcat-jsonld"' in page
    assert "DCAT record (Turtle)" in page and "DCAT record (JSON-LD)" in page
