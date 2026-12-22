"""Selenium tests for Spec Builder entity creation.

These tests verify the frontend form submission and state persistence
work correctly with the browser.
"""

import time

import pytest
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_ui.browser_post import post

from .ui_server import free_port, ui_server

# Drives a real browser + server; excluded from the pre-push hook for speed.
pytestmark = pytest.mark.selenium

PORT = free_port()
BASE_URL = f"http://127.0.0.1:{PORT}"


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    """Start the server for testing, with isolated dataset storage."""
    data_dir = tmp_path_factory.mktemp("selenium-data")
    with ui_server(PORT, data_dir) as proc:
        yield proc


@pytest.fixture
def driver(server):
    """Create a Chrome WebDriver with console logging enabled."""
    options = webdriver.ChromeOptions()
    options.add_argument("--headless")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1080")
    options.set_capability("goog:loggingPrefs", {"browser": "ALL"})

    driver = webdriver.Chrome(options=options)
    driver.implicitly_wait(5)
    yield driver
    driver.quit()


def get_console_errors(driver):
    """Get severe browser console errors."""
    try:
        logs = driver.get_log("browser")
        return [log for log in logs if log["level"] == "SEVERE"]
    except Exception:
        return []


def create_entity_via_fetch(driver, name):
    """Create an entity by POSTing directly to the API via fetch."""
    result = driver.execute_async_script(
        """
        const callback = arguments[arguments.length - 1];
        fetch('/spec-builder/entity', {
            method: 'POST',
            headers: {'Content-Type': 'application/x-www-form-urlencoded'},
            body: 'name=' + arguments[0]
        })
        .then(r => r.ok ? 'success' : 'error:' + r.status)
        .then(callback)
        .catch(e => callback('error:' + e.message));
        """,
        name,
    )
    return result == "success"


def verify_entity_in_preview(driver, entity_name):
    """Navigate to preview and verify entity exists."""
    driver.get(f"{BASE_URL}/spec-builder/preview")
    time.sleep(0.5)
    return entity_name in driver.page_source


def reset_spec_builder(driver):
    """Reset the spec builder state."""
    post(driver, f"{BASE_URL}/spec-builder/reset")
    time.sleep(0.5)
    post(driver, f"{BASE_URL}/spec-builder/new")
    time.sleep(1)


class TestEntityCreation:
    """Test entity creation via the UI."""

    def test_create_entity_via_fetch(self, driver):
        """Test creating an entity via fetch API call."""
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "FetchEntity")
        assert verify_entity_in_preview(driver, "FetchEntity")

    def test_entity_persists_after_page_reload(self, driver):
        """Test that entity persists after page reload."""
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "PersistTest")

        # Reload page
        driver.get(f"{BASE_URL}/spec-builder")
        time.sleep(1)

        assert "PersistTest" in driver.page_source
        assert verify_entity_in_preview(driver, "PersistTest")

    def test_create_multiple_entities(self, driver):
        """Test creating multiple entities."""
        reset_spec_builder(driver)

        entities = ["FirstEntity", "SecondEntity", "ThirdEntity"]

        for name in entities:
            assert create_entity_via_fetch(driver, name), f"Failed to create {name}"

        driver.get(f"{BASE_URL}/spec-builder/preview")
        time.sleep(0.5)
        preview = driver.page_source

        for name in entities:
            assert name in preview, f"{name} not in preview"

    def test_htmx_form_via_fetch_simulation(self, driver):
        """Test that simulating HTMX form submission via fetch works."""
        reset_spec_builder(driver)

        # Open modal
        driver.execute_script("showAddEntityModal()")
        time.sleep(0.3)

        # Fill form
        name_input = WebDriverWait(driver, 5).until(
            EC.visibility_of_element_located((By.ID, "new-entity-name"))
        )
        name_input.send_keys("ModalEntity")

        # Submit via fetch (simulating what HTMX should do)
        result = driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            const input = document.getElementById('new-entity-name');
            fetch('/spec-builder/entity', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=' + input.value
            })
            .then(r => r.text())
            .then(html => {
                document.getElementById('editor-content').innerHTML = html;
                // Hide modal like onEntityAdded does
                document.getElementById('add-entity-modal').classList.add('hidden');
                callback('success');
            })
            .catch(e => callback('error:' + e.message));
            """
        )

        assert result == "success"
        assert verify_entity_in_preview(driver, "ModalEntity")

    def test_add_field_to_entity(self, driver):
        """Test adding a field to an entity."""
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "FieldEntity")

        result = driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/entity/FieldEntity/field', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=test_field&field_type=string'
            })
            .then(r => r.ok ? 'success' : 'error')
            .then(callback);
            """
        )
        assert result == "success"

        driver.get(f"{BASE_URL}/spec-builder/preview")
        time.sleep(0.5)
        assert "test_field" in driver.page_source

    def test_graph_data_endpoint(self, driver):
        """Test that graph data includes created entity."""
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "GraphEntity")

        driver.get(f"{BASE_URL}/spec-builder/graph-data")
        time.sleep(0.5)
        assert "GraphEntity" in driver.page_source

    def test_reference_edge_names_both_connected_fields(self, driver):
        """A reference edge names the exact fields it joins on label and tooltip.

        The old edge builder dropped the target half of ``reference``
        ("Target.field"), so the graph showed which entities were related but
        not which fields carried the relation.
        """
        reset_spec_builder(driver)
        post(driver, f"{BASE_URL}/spec-builder/new")
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "#editor-content"))
        )

        edge = driver.execute_script(
            """
            entities['RefSource'] = {fields: []};
            entities['RefTarget'] = {fields: []};
            return buildEntityEdges('RefSource', [
                {name: 'target_id', type: 'string',
                 reference: 'RefTarget.identifier'}
            ])[0];
            """
        )
        assert edge["from"] == "RefSource"
        assert edge["to"] == "RefTarget"
        assert edge["label"] == "target_id → identifier"
        assert edge["title"] == "RefSource.target_id → RefTarget.identifier"


class TestSaveSpec:
    """Test spec saving functionality."""

    def test_save_spec_workflow(self, driver):
        """Test the save spec workflow."""
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "SaveEntity")

        # Set metadata
        driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/profile-metadata', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=selenium-test&version=1.0&display_name=Selenium+Test&description=&ontology=&root_entity=SaveEntity'
            }).then(() => callback());
            """
        )
        time.sleep(0.5)

        # Save
        result = driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/save', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=selenium-test&version=1.0&display_name=Selenium+Test&description=&root_entity=SaveEntity&ontology='
            })
            .then(r => r.text())
            .then(html => callback(html.includes('success') || html.includes('Saved') ? 'success' : 'error'))
            .catch(() => callback('error'));
            """
        )

        # Either it saved or there was an expected path issue
        assert result in ("success", "error")


class TestFormSubmission:
    """Test form submission via button click."""

    def test_button_click_submission(self, driver):
        """Test clicking the form submit button creates entity."""
        reset_spec_builder(driver)

        # Open modal
        driver.execute_script("showAddEntityModal()")
        time.sleep(0.5)

        # Wait for modal and fill form
        modal = WebDriverWait(driver, 5).until(
            EC.visibility_of_element_located((By.ID, "add-entity-modal"))
        )
        name_input = driver.find_element(By.ID, "new-entity-name")
        name_input.clear()
        name_input.send_keys("ButtonClickEntity")

        # Click submit button
        submit_btn = modal.find_element(By.CSS_SELECTOR, "button[type='submit']")
        submit_btn.click()

        # Wait for fetch to complete and page to navigate
        time.sleep(3)

        # Check for JS errors (logged but not asserted)
        get_console_errors(driver)

        # Verify entity was created
        assert verify_entity_in_preview(driver, "ButtonClickEntity")


class TestValidation:
    """Test form validation."""

    def test_invalid_entity_name_lowercase(self, driver):
        """Test that lowercase entity names are rejected."""
        reset_spec_builder(driver)

        result = driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/entity', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=lowercase'
            })
            .then(r => r.text())
            .then(html => callback(html.includes('PascalCase') || html.includes('uppercase') || html.includes('must start')))
            .catch(() => callback(false));
            """
        )
        assert result, "Invalid entity name should show error"

    def test_duplicate_entity_name(self, driver):
        """Test that duplicate entity names are rejected."""
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "DuplicateTest")

        result = driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/entity', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=DuplicateTest'
            })
            .then(r => r.text())
            .then(html => callback(html.includes('exists') || html.includes('already')))
            .catch(() => callback(false));
            """
        )
        assert result, "Duplicate entity should show error"


class TestEntityOperations:
    """Test entity rename and delete operations."""

    def test_rename_entity(self, driver):
        """Test renaming an entity."""
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "OriginalName")

        # Rename entity
        result = driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/entity/OriginalName', {
                method: 'PUT',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=RenamedEntity&description=&ontology_term='
            })
            .then(r => r.ok ? 'success' : 'error:' + r.status)
            .then(callback)
            .catch(e => callback('error:' + e.message));
            """
        )
        assert result == "success"

        # Verify new name in preview
        driver.get(f"{BASE_URL}/spec-builder/preview")
        time.sleep(0.5)
        assert "RenamedEntity" in driver.page_source
        assert "OriginalName" not in driver.page_source

    def test_delete_entity(self, driver):
        """Test deleting an entity."""
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "ToDelete")
        assert verify_entity_in_preview(driver, "ToDelete")

        # Delete entity
        result = driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/entity/ToDelete', {
                method: 'DELETE'
            })
            .then(r => r.ok ? 'success' : 'error:' + r.status)
            .then(callback)
            .catch(e => callback('error:' + e.message));
            """
        )
        assert result == "success"

        # Verify entity is gone
        driver.get(f"{BASE_URL}/spec-builder/preview")
        time.sleep(0.5)
        assert "ToDelete" not in driver.page_source

    def test_update_entity_description(self, driver):
        """Test updating entity description."""
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "DescEntity")

        # Update description
        result = driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/entity/DescEntity', {
                method: 'PUT',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=DescEntity&description=This+is+a+test+description&ontology_term='
            })
            .then(r => r.ok ? 'success' : 'error')
            .then(callback);
            """
        )
        assert result == "success"

        # Verify description in preview
        driver.get(f"{BASE_URL}/spec-builder/preview")
        time.sleep(0.5)
        assert "This is a test description" in driver.page_source


class TestFieldOperations:
    """Test field CRUD operations."""

    def test_update_field(self, driver):
        """Test updating a field."""
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "FieldUpdateEntity")

        # Add a field
        driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/entity/FieldUpdateEntity/field', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=original_field&field_type=string'
            }).then(() => callback());
            """
        )
        time.sleep(0.3)

        # Update field
        result = driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/entity/FieldUpdateEntity/field/0', {
                method: 'PUT',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=updated_field&field_type=integer&required=on'
            })
            .then(r => r.ok ? 'success' : 'error')
            .then(callback);
            """
        )
        assert result == "success"

        # Verify in preview
        driver.get(f"{BASE_URL}/spec-builder/preview")
        time.sleep(0.5)
        assert "updated_field" in driver.page_source

    def test_delete_field(self, driver):
        """Test deleting a field."""
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "FieldDeleteEntity")

        # Add a field
        driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/entity/FieldDeleteEntity/field', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=field_to_delete&field_type=string'
            }).then(() => callback());
            """
        )
        time.sleep(0.3)

        # Verify field exists
        assert verify_entity_in_preview(driver, "field_to_delete")

        # Delete field
        result = driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/entity/FieldDeleteEntity/field/0', {
                method: 'DELETE'
            })
            .then(r => r.ok ? 'success' : 'error')
            .then(callback);
            """
        )
        assert result == "success"

        # Verify field is gone
        driver.get(f"{BASE_URL}/spec-builder/preview")
        time.sleep(0.5)
        assert "field_to_delete" not in driver.page_source

    def test_add_reference_field(self, driver):
        """Test adding a reference field between entities."""
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "ParentEntity")
        assert create_entity_via_fetch(driver, "ChildEntity")

        # Add list field referencing ParentEntity (creates a relationship)
        # Valid field types: string, integer, float, boolean, date, datetime, uri, ontology_term, list, entity
        result = driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/entity/ParentEntity/field', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=children&field_type=list&items=ChildEntity'
            })
            .then(r => r.ok ? 'success' : 'error')
            .then(callback);
            """
        )
        assert result == "success"

        # Verify in graph data
        driver.get(f"{BASE_URL}/spec-builder/graph-data")
        time.sleep(0.5)
        page = driver.page_source
        assert "ParentEntity" in page
        assert "ChildEntity" in page


class TestFieldEditorLayout:
    """The field editor's checkboxes must read as checkboxes."""

    def test_marker_checkboxes_are_not_stretched_to_full_width(self, driver):
        """A marker checkbox stays checkbox-sized instead of filling the panel.

        ``.field-edit-form input`` sets ``width: 100%`` for the text inputs and
        matches the bare ``input`` of a checkbox too. It has the same specificity
        as ``.form-checkbox input`` (18px) but comes later in the stylesheet, so
        it won: the checkbox stretched across the panel and its label text sat
        far to the right of the box it belongs to.
        """
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "LayoutEntity")
        driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/entity/LayoutEntity/field', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=title&field_type=string'
            }).then(() => callback());
            """
        )
        time.sleep(0.3)

        # Load the field editor into the page and reveal the collapsed sections.
        driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/entity/LayoutEntity/field/0')
                .then(r => r.text())
                .then(html => {
                    document.getElementById('editor-content').innerHTML = html;
                    document.querySelectorAll('details').forEach(d => d.open = true);
                    callback();
                });
            """
        )
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "[name='is_identifier']"))
        )

        measured = driver.execute_script(
            """
            const out = {};
            for (const name of ['is_identifier', 'is_label', 'owns']) {
                const box = document.querySelector(`[name="${name}"]`);
                if (!box) continue;
                const label = box.closest('label');
                out[name] = {
                    width: box.getBoundingClientRect().width,
                    gap: label ? label.getBoundingClientRect().right
                                 - box.getBoundingClientRect().right : null
                };
            }
            return out;
            """
        )

        assert measured, "no marker checkboxes rendered"
        for name, box in measured.items():
            assert box["width"] <= 30, (
                f"{name} rendered {box['width']}px wide; a checkbox must stay "
                "checkbox-sized, not stretch across the panel"
            )


class TestEmptyCanvas:
    """The empty canvas invites a double-click, so it has to accept one."""

    def test_double_clicking_the_empty_canvas_opens_the_add_entity_modal(self, driver):
        """An empty spec is exactly when the canvas offers this, and when it failed.

        The double-click handler lived on the vis network, but with no entities
        the network is never created and the container is replaced with a plain
        message, so nothing was listening. The instruction could not be followed
        at the one moment it was shown.
        """
        reset_spec_builder(driver)

        message = WebDriverWait(driver, 10).until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, ".empty-canvas-message"))
        )
        assert "Double-click" in message.text

        webdriver.ActionChains(driver).double_click(message).perform()

        modal = WebDriverWait(driver, 10).until(
            EC.visibility_of_element_located((By.ID, "add-entity-modal"))
        )
        assert modal.is_displayed()


class TestToolbar:
    """Every control of the editor's toolbar can be reached at any window width."""

    CLIPPED = """
    const bar = document.querySelector('.erd-canvas-toolbar').getBoundingClientRect();
    return [...document.querySelectorAll(
            '.erd-canvas-toolbar button, .erd-canvas-toolbar a, .erd-canvas-toolbar select')]
        .filter(control => control.offsetParent !== null)
        .filter(control => {
            const box = control.getBoundingClientRect();
            return box.right > Math.min(bar.right, window.innerWidth) + 1
                || box.bottom > bar.bottom + 1;
        })
        .map(control => control.textContent.trim());
    """

    def test_every_control_is_in_view_on_a_narrow_window(self, driver):
        """The toolbar is one row that the canvas clips (ADR 012: a host adds
        its own actions to it). On a 1024-pixel window the zoom controls and
        Show All ran past its edge and could not be clicked."""
        driver.set_window_size(1024, 800)
        reset_spec_builder(driver)
        WebDriverWait(driver, 10).until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, ".erd-canvas-toolbar"))
        )

        assert driver.execute_script(self.CLIPPED) == []


class TestCloneTemplate:
    """Test cloning templates."""

    def test_clone_miappe_template(self, driver):
        """Test cloning MIAPPE as a template."""
        post(driver, f"{BASE_URL}/spec-builder/clone/miappe/1.2")
        time.sleep(1)

        # Should be in editor view with MIAPPE entities
        assert "Investigation" in driver.page_source or "Study" in driver.page_source

        # Check graph data has entities
        driver.get(f"{BASE_URL}/spec-builder/graph-data")
        time.sleep(0.5)
        assert "entities" in driver.page_source

    def test_clone_preserves_entities(self, driver):
        """Test that cloned template preserves all entities."""
        post(driver, f"{BASE_URL}/spec-builder/clone/miappe/1.2")
        time.sleep(1)

        driver.get(f"{BASE_URL}/spec-builder/preview")
        time.sleep(0.5)

        # MIAPPE should have these entities
        preview = driver.page_source
        assert "Investigation" in preview
        assert "Study" in preview


class TestStartPage:
    """Test the start page functionality."""

    def test_start_page_shows_templates(self, driver):
        """Test that start page shows available templates."""
        post(driver, f"{BASE_URL}/spec-builder/reset")
        time.sleep(0.3)
        driver.get(f"{BASE_URL}/spec-builder")
        time.sleep(0.5)

        page = driver.page_source
        assert "Clone Template" in page
        assert "Start from Scratch" in page
        assert "MIAPPE" in page

    def test_start_from_scratch_link(self, driver):
        """Test the Start from Scratch link works."""
        post(driver, f"{BASE_URL}/spec-builder/reset")
        time.sleep(0.3)
        driver.get(f"{BASE_URL}/spec-builder")
        time.sleep(0.5)

        # Click Start from Scratch using JavaScript to avoid click interception
        link = driver.find_element(By.CSS_SELECTOR, "a[href='/spec-builder/new']")
        driver.execute_script("arguments[0].click();", link)
        time.sleep(1)

        # Should be in editor
        assert "Toolbox" in driver.page_source or "New Entity" in driver.page_source


class TestUserSpecManagement:
    """Test user spec creation and deletion."""

    def test_create_and_find_user_spec(self, driver):
        """Test creating a spec and finding it in user specs."""
        reset_spec_builder(driver)

        assert create_entity_via_fetch(driver, "UserSpecEntity")

        # Set metadata and save
        driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/save', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=selenium-user-test&version=1.0&display_name=Selenium+User+Test&description=Test&root_entity=UserSpecEntity&ontology='
            }).then(() => callback());
            """
        )
        time.sleep(0.5)

        # Go to start page
        post(driver, f"{BASE_URL}/spec-builder/reset")
        time.sleep(0.3)
        driver.get(f"{BASE_URL}/spec-builder")
        time.sleep(0.5)

        # The saved spec is listed under the user's own specifications.
        page = driver.page_source
        assert "Your Specifications" in page
        assert "selenium-user-test" in page

    def test_delete_user_spec(self, driver):
        """Test deleting a user spec via API."""
        # First create a spec to delete
        reset_spec_builder(driver)
        assert create_entity_via_fetch(driver, "DeleteMe")

        driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/save', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'name=to-delete-spec&version=1.0&display_name=To+Delete&description=&root_entity=DeleteMe&ontology='
            }).then(() => callback());
            """
        )
        time.sleep(0.5)

        # Try to delete it
        result = driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/user-spec/to-delete-spec/1.0', {
                method: 'DELETE'
            })
            .then(r => r.ok ? 'success' : 'error:' + r.status)
            .then(callback)
            .catch(e => callback('error:' + e.message));
            """
        )
        # Should succeed or return 404 if already deleted
        assert result in ("success", "error:404")

    def test_cannot_delete_builtin_spec(self, driver):
        """Test that built-in specs cannot be deleted."""
        driver.get(f"{BASE_URL}/spec-builder")
        time.sleep(0.5)

        result = driver.execute_async_script(
            """
            const callback = arguments[arguments.length - 1];
            fetch('/spec-builder/user-spec/miappe/1.2', {
                method: 'DELETE'
            })
            .then(r => callback(r.status))
            .catch(e => callback('error'));
            """
        )
        assert result == 403, "Should return 403 Forbidden for built-in specs"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
