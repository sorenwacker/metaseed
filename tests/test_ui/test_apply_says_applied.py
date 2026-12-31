"""**Apply** in the Spec Builder says *Applied*, not *Saved* (261231).

Apply changes the specification held in the editor; only **Save** stores it.
The Profile tab and the entity panel answered *Saved* while the header's star
said the specification had unsaved changes (found walking the SEEK tutorial).
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.ui.app import create_app


def _confirmations(html: str) -> list[str]:
    return re.findall(
        r'class="(?:form-success|notification notification-success)">([^<]*)<', html
    )


def _builder() -> TestClient:
    client = TestClient(create_app())
    client.post("/spec-builder/new")
    client.post("/spec-builder/entity", data={"name": "Survey"})
    return client


def test_the_profile_tab_s_apply_says_applied() -> None:
    answer = _builder().post(
        "/spec-builder/profile-metadata",
        data={"name": "soil-survey", "version": "1.0", "root_entity": "Survey"},
    )

    assert answer.status_code == 200
    assert _confirmations(answer.text) == ["Applied"]


def test_the_entity_panel_s_apply_says_applied() -> None:
    answer = _builder().put(
        "/spec-builder/entity/Survey",
        data={"name": "Survey", "description": "a survey"},
    )

    assert answer.status_code == 200
    assert _confirmations(answer.text) == ["Applied"]
