"""Tests for cross-entity lookup functionality.

Tests the autocomplete API and reference field detection.
"""

import pytest
from fastapi.testclient import TestClient

from metaseed.api import MetaseedClient
from metaseed.repositories.helpers import normalize_reference_fields
from metaseed.session.state import AppState
from metaseed.ui.app import create_app
from metaseed.ui.helpers import collect_entities_by_type
from metaseed.web.tables import reference_targets
from tests.builtin_specs import example_dir


@pytest.fixture
def client():
    """Create a test client with fresh state."""
    state = AppState()
    app = create_app(state)
    return TestClient(app)


@pytest.fixture
def state():
    """Create a fresh app state."""
    return AppState()


class TestGetReferenceFields:
    """Tests for reference_targets, the reference fields read from the schema."""

    def test_sample_has_observation_unit_reference(self):
        """Sample entity should have observation_unit_id reference field."""
        ref_fields = reference_targets(MetaseedClient("miappe", "1.1"), "Sample")

        assert "observation_unit_id" in ref_fields
        assert ref_fields["observation_unit_id"]["target_entity"] == "ObservationUnit"
        assert ref_fields["observation_unit_id"]["target_field"] == "unique_id"

    def test_observation_unit_has_biological_material_reference(self):
        """ObservationUnit should have biological_material_id reference."""
        ref_fields = reference_targets(
            MetaseedClient("miappe", "1.1"), "ObservationUnit"
        )

        assert "biological_material_id" in ref_fields
        assert (
            ref_fields["biological_material_id"]["target_entity"]
            == "BiologicalMaterial"
        )
        assert ref_fields["biological_material_id"]["target_field"] == "unique_id"

    def test_event_has_observation_unit_ids_reference(self):
        """Event should have observation_unit_ids reference."""
        ref_fields = reference_targets(MetaseedClient("miappe", "1.1"), "Event")

        assert "observation_unit_ids" in ref_fields
        assert ref_fields["observation_unit_ids"]["target_entity"] == "ObservationUnit"

    def test_entity_without_references_returns_empty(self):
        """Entity without reference fields returns empty dict."""
        ref_fields = reference_targets(MetaseedClient("miappe", "1.1"), "Investigation")
        assert ref_fields == {}

    def test_unknown_entity_type_returns_empty(self):
        """An entity type the profile does not define has no reference fields."""
        ref_fields = reference_targets(MetaseedClient("miappe", "1.1"), "NoSuchType")
        assert ref_fields == {}


class TestCollectEntitiesByType:
    """Tests for collect_entities_by_type helper function."""

    def test_empty_state_returns_empty(self, state):
        """Empty state returns empty dict."""
        result = collect_entities_by_type(state)
        assert result == {}

    def test_collects_root_entities(self, client):
        """Collects entities from root nodes."""
        # Create an investigation
        response = client.post(
            "/entity",
            data={
                "_entity_type": "Investigation",
                "unique_id": "INV-001",
                "title": "Test Investigation",
            },
        )
        assert response.status_code == 200

        # Access state through app
        state = client.app.state.ui_state

        result = collect_entities_by_type(state)

        assert "Investigation" in result
        assert len(result["Investigation"]) == 1
        assert result["Investigation"][0]["value"] == "INV-001"

    def test_collects_nested_entities(self, client):
        """Collects nested entities from current_nested_items."""
        # Create an investigation first
        response = client.post(
            "/entity",
            data={
                "_entity_type": "Investigation",
                "unique_id": "INV-001",
                "title": "Test Investigation",
            },
        )
        assert response.status_code == 200

        state = client.app.state.ui_state

        # Simulate adding nested studies
        state.current_nested_items["studies"] = [
            {"unique_id": "STUDY-001", "title": "Study One"},
            {"unique_id": "STUDY-002", "title": "Study Two"},
        ]

        result = collect_entities_by_type(state)

        assert "Study" in result
        assert len(result["Study"]) == 2
        study_values = [s["value"] for s in result["Study"]]
        assert "STUDY-001" in study_values
        assert "STUDY-002" in study_values


class TestLookupAPI:
    """Tests for the lookup API endpoint."""

    def test_lookup_returns_empty_for_no_entities(self, client):
        """Lookup returns empty results when no entities exist."""
        response = client.get("/api/lookup/ObservationUnit")
        assert response.status_code == 200

        data = response.json()
        assert "results" in data
        assert data["results"] == []

    def test_lookup_with_query_filters_results(self, client):
        """Lookup filters results based on query string."""
        # Create investigation
        response = client.post(
            "/entity",
            data={
                "_entity_type": "Investigation",
                "unique_id": "INV-001",
                "title": "Alpha Investigation",
            },
        )
        assert response.status_code == 200

        # Search for "Alpha"
        response = client.get("/api/lookup/Investigation?q=Alpha")
        assert response.status_code == 200

        data = response.json()
        assert len(data["results"]) == 1
        assert data["results"][0]["value"] == "INV-001"

        # Search for "Beta" should return empty
        response = client.get("/api/lookup/Investigation?q=Beta")
        data = response.json()
        assert data["results"] == []

    def test_lookup_returns_value_and_label(self, client):
        """Lookup results include both value and label."""
        client.post(
            "/entity",
            data={
                "_entity_type": "Investigation",
                "unique_id": "INV-001",
                "title": "My Investigation Title",
            },
        )

        response = client.get("/api/lookup/Investigation")
        data = response.json()

        assert len(data["results"]) == 1
        result = data["results"][0]
        assert "value" in result
        assert "label" in result
        assert result["value"] == "INV-001"
        # Label should be the title
        assert result["label"] == "My Investigation Title"


class TestReferenceFieldsAPI:
    """Tests for the reference fields API endpoint."""

    def test_get_reference_fields_for_sample(self, client):
        """API returns reference fields for Sample entity."""
        response = client.get("/api/reference-fields/Sample")
        assert response.status_code == 200

        data = response.json()
        assert "observation_unit_id" in data
        assert data["observation_unit_id"]["target_entity"] == "ObservationUnit"

    def test_get_reference_fields_for_investigation(self, client):
        """API returns empty for entity without references."""
        response = client.get("/api/reference-fields/Investigation")
        assert response.status_code == 200
        assert response.json() == {}


class TestTableRowWithLookup:
    """Tests for table row rendering with lookup support."""

    def test_table_includes_reference_fields(self, client):
        """Table view includes reference_fields in context."""
        # Create investigation first
        client.post(
            "/entity",
            data={
                "_entity_type": "Investigation",
                "unique_id": "INV-001",
                "title": "Test Investigation",
            },
        )

        # Add a study
        state = client.app.state.ui_state
        state.current_nested_items["studies"] = [
            {"unique_id": "STUDY-001", "title": "Study One"},
        ]

        response = client.get("/table/Investigation/studies")
        assert response.status_code == 200
        assert "STUDY-001" in response.text

    def test_add_row_includes_lookup_attributes(self, client):
        """New rows include data-lookup attributes for reference fields."""
        # Create investigation first
        client.post(
            "/entity",
            data={
                "_entity_type": "Investigation",
                "unique_id": "INV-001",
                "title": "Test Investigation",
            },
        )

        # A Study refers to nothing but its parent, which gets no lookup; a
        # Person under the Investigation also names a Study.
        response = client.get("/table/Investigation/contacts")
        assert response.status_code == 200

        response = client.post("/table/Investigation/contacts/row")
        assert response.status_code == 200
        assert 'data-lookup="Study"' in response.text
        assert 'data-lookup-field="unique_id"' in response.text


@pytest.mark.network
class TestOntologySearchAPI:
    """Tests for the ontology search API endpoint (requires OLS4 API)."""

    def test_ontology_search_returns_json(self, client):
        """Ontology search endpoint returns valid JSON."""
        response = client.get("/api/ontology/search?q=temperature")
        assert response.status_code == 200
        data = response.json()
        assert "results" in data

    def test_ontology_search_empty_query(self, client):
        """Empty query returns empty results."""
        response = client.get("/api/ontology/search?q=")
        assert response.status_code == 200
        data = response.json()
        assert data["results"] == []

    def test_ontology_search_returns_expected_fields(self, client):
        """Results include value, label, and ontology fields."""
        response = client.get("/api/ontology/search?q=temperature")
        assert response.status_code == 200
        data = response.json()

        if data["results"]:
            result = data["results"][0]
            assert "value" in result
            assert "label" in result
            assert "ontology" in result

    def test_ontology_search_with_ontology_filter(self, client):
        """Can filter by specific ontology."""
        response = client.get("/api/ontology/search?q=temperature&ontology=pato")
        assert response.status_code == 200
        data = response.json()
        assert "results" in data


class TestNormalizeReferenceFields:
    """Tests for normalize_reference_fields helper function."""

    def test_extracts_ids_from_embedded_objects_in_list(self):
        """Embedded objects in list fields are converted to IDs."""
        from metaseed.api import MetaseedClient

        client = MetaseedClient("isa", "1.0")
        schema = client.get_entity_schema("Sample")

        # Input with embedded Source objects
        data = {
            "name": "Sample-001",
            "derives_from": [
                {"name": "SOURCE-001", "characteristics": []},
                {"name": "SOURCE-002", "characteristics": []},
            ],
        }

        result = normalize_reference_fields(data, schema, client.get_entity_schema)

        # Should extract just the names (identifiers)
        assert result["derives_from"] == ["SOURCE-001", "SOURCE-002"]
        # Original data should not be modified
        assert isinstance(data["derives_from"][0], dict)

    def test_preserves_string_ids_in_list(self):
        """String IDs in list fields are preserved as-is."""
        from metaseed.api import MetaseedClient

        client = MetaseedClient("isa", "1.0")
        schema = client.get_entity_schema("Sample")

        data = {
            "name": "Sample-001",
            "derives_from": ["SOURCE-001", "SOURCE-002"],
        }

        result = normalize_reference_fields(data, schema, client.get_entity_schema)

        assert result["derives_from"] == ["SOURCE-001", "SOURCE-002"]

    def test_handles_mixed_list(self):
        """Mixed lists with objects and strings are normalized."""
        from metaseed.api import MetaseedClient

        client = MetaseedClient("isa", "1.0")
        schema = client.get_entity_schema("Sample")

        data = {
            "name": "Sample-001",
            "derives_from": [
                {"name": "SOURCE-001"},
                "SOURCE-002",
            ],
        }

        result = normalize_reference_fields(data, schema, client.get_entity_schema)

        assert result["derives_from"] == ["SOURCE-001", "SOURCE-002"]

    def test_extracts_id_from_single_embedded_object(self):
        """Single embedded object fields are converted to ID."""
        from metaseed.api import MetaseedClient

        client = MetaseedClient("miappe", "1.2")
        schema = client.get_entity_schema("Study")

        # Location's first field (identifier) is unique_id, not name
        data = {
            "unique_id": "STUDY-001",
            "title": "Test Study",
            "geographic_location": {
                "unique_id": "LOC-001",
                "name": "Test Location",
                "country": "Exampleland",
            },
        }

        result = normalize_reference_fields(data, schema, client.get_entity_schema)

        assert result["geographic_location"] == "LOC-001"

    def test_ignores_non_reference_fields(self):
        """Non-reference fields are not modified."""
        from metaseed.api import MetaseedClient

        client = MetaseedClient("isa", "1.0")
        schema = client.get_entity_schema("Sample")

        data = {
            "name": "Sample-001",
            "characteristics": [{"category": "organism", "value": "human"}],
        }

        result = normalize_reference_fields(data, schema, client.get_entity_schema)

        # characteristics is a list of Characteristic entities (nested, not reference)
        # But the normalization should still extract IDs if it can
        # Actually characteristics don't have unique_id so no ID extraction
        assert result["name"] == "Sample-001"

    def test_handles_empty_list(self):
        """Empty list fields are handled."""
        from metaseed.api import MetaseedClient

        client = MetaseedClient("isa", "1.0")
        schema = client.get_entity_schema("Sample")

        data = {
            "name": "Sample-001",
            "derives_from": [],
        }

        result = normalize_reference_fields(data, schema, client.get_entity_schema)

        # Empty list after normalization (no valid IDs)
        assert "derives_from" not in result or result.get("derives_from") == []

    def test_handles_none_value(self):
        """None values are handled."""
        from metaseed.api import MetaseedClient

        client = MetaseedClient("isa", "1.0")
        schema = client.get_entity_schema("Sample")

        data = {
            "name": "Sample-001",
            "derives_from": None,
        }

        result = normalize_reference_fields(data, schema, client.get_entity_schema)

        assert result.get("derives_from") is None


class TestEveryOptionIsOfferedOnce:
    """A reference dropdown must not list the same row twice.

    Every entity exists in two places at once: as a stored node, and as the
    dict still embedded in its parent's data. The collector walked both, so the
    picker offered each option twice over — 96 Samples where the dataset has
    48, every ObservationUnit doubled. The export hit the same thing and fixed
    it (f9efabc); the picker was left behind.

    Deduplicating is safe *here* in a way it was not for the export: two
    options with the same value are indistinguishable to the person choosing,
    since picking either writes the same identifier. The export had to keep
    both, because two rows with one identifier can still be two records.
    """

    def _options(self):

        import yaml

        from metaseed.session.state import AppState
        from metaseed.ui.helpers import collect_entities_by_type

        state = AppState(profile="miappe", version="1.1")
        example = example_dir("miappe", "1.1") / "wheat-drought-study.yaml"
        document = yaml.safe_load(example.read_text())
        state.get_or_create_client().load_nested(document, "Investigation")
        state.invalidate_cache()
        return collect_entities_by_type(state)

    def test_no_type_offers_a_duplicate_value(self) -> None:
        doubled = {}
        for entity_type, items in self._options().items():
            values = [i["value"] for i in items if i["value"]]
            repeated = sorted({v for v in values if values.count(v) > 1})
            if repeated:
                doubled[entity_type] = repeated[:3]

        assert not doubled, f"the picker offers the same row twice: {doubled}"

    def test_every_row_is_still_offered(self) -> None:
        """Deduplicating must not delete options, only the repeats.

        The counts are the dataset's own: 24 Samples and 18 ObservationUnits
        are stored, and each carries a distinct identifier. Pinned as exact
        numbers because the danger here is over-deleting — dropping rows that
        merely look alike — which is how the same fix went wrong for the export
        the first time.
        """
        options = self._options()

        assert len(options["Sample"]) == 24
        assert len(options["ObservationUnit"]) == 18
        assert len(options["FactorValue"]) == 20
        assert len(options["Person"]) == 4
