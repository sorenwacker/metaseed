"""What an administrator of a live FAIRDOM-SEEK does for the tests that push to one.

The live suite of the SEEK plugin and the SEEK tutorial's walk share it.

A push refuses to place records without its profile's ISA Templates, and only
an administrator can install them: :func:`install_templates_file` posts the file
metaseed's **Download ISA Templates** gives to the endpoint SEEK's own admin
form posts to (*Server admin > Enable/disable features > Add default
Templates*), so what metaseed writes is what SEEK must accept.

:class:`CreatedInSeek` removes what a test pushed, so runs do not pile up and a
later push does not find an earlier one's records by their titles.

Each test decides itself whether a SEEK is configured.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any

import pytest

#: Seconds a request to the live SEEK may take: on a freshly started SEEK the
#: first ISA Assay took 32.7 s, past the client's 30 s (#903).
LIVE_TIMEOUT = 120.0


def seek_client(timeout: float = LIVE_TIMEOUT) -> Any:
    """A client of the SEEK the environment names, or skip the test.

    ``SEEK_URL`` names the instance; ``SEEK_API_KEY`` or
    ``SEEK_AUTH=login:password`` signs in.
    """
    url = os.environ.get("SEEK_URL")
    auth = os.environ.get("SEEK_AUTH")
    token = os.environ.get("SEEK_API_KEY")
    if not url or not (token or (auth and ":" in auth)):
        pytest.skip(
            "set SEEK_URL and either SEEK_API_KEY or SEEK_AUTH=login:password "
            "to run the live tests"
        )
    from metaseed.seek import SeekClient

    if token:
        return SeekClient(url, token=token, timeout=timeout)
    login, password = auth.split(":", 1)
    return SeekClient(url, auth=(login, password), timeout=timeout)


# Children before parents: SEEK rejects deleting a Study that still has Assays.
# Assay streams are assays too — leaving them makes the Study, and then the
# Investigation, refuse deletion (403), and the leftovers poison later runs
# through the sync's reuse-by-title.
# SEEK does not delete a Study's Sample Types with the Study — they stay behind
# as orphans — so the ones the sync created are removed explicitly, last, once
# no Study or Sample holds onto them.
_DELETE_ORDER = (
    ("samples", "samples"),
    ("data_files", "data_files"),
    ("sops", "sops"),
    ("assays", "assays"),
    ("assay_streams", "assays"),
    ("studies", "studies"),
    ("investigations", "investigations"),
    ("sample_types", "sample_types"),
)


class CreatedInSeek:
    """The resources one test wrote, so teardown can remove exactly those."""

    def __init__(self) -> None:
        self._client = None
        self._ids: dict[str, list[str]] = {kind: [] for kind, _ in _DELETE_ORDER}

    def track(self, client, result) -> None:
        """Register a :class:`SyncResult` for removal after the test.

        A test's first push must create its Investigation. One it reused was
        left by an earlier test or run, and the test would check that leftover
        instead of its own push (#889). It is registered first, so teardown
        removes it.
        """
        first_push = self._client is None
        self._client = client
        for kind, _ in _DELETE_ORDER:
            tracked = getattr(result, kind, {})
            ids = tracked if isinstance(tracked, list) else tracked.values()
            self._ids[kind].extend(ids)
        left_behind = {
            seek_id
            for node_id, seek_id in result.investigations.items()
            if result.reused.get(node_id) == seek_id
        }
        if first_push and left_behind:
            raise AssertionError(
                f"investigations {sorted(left_behind)} were on SEEK before this "
                "test pushed: an earlier test or run left them (see its 'left "
                "behind in SEEK' warning)"
            )

    def _related(self, path: str, relation: str) -> list[str]:
        """The ids SEEK lists under ``relation`` of the record at ``path``."""
        try:
            body = self._client.get(path)
        except Exception:
            return []
        relationships = body.get("data", {}).get("relationships", {})
        return [
            str(item["id"])
            for item in relationships.get(relation, {}).get("data") or []
        ]

    def track_investigation(self, client: Any, investigation: str) -> None:
        """Register an Investigation a push created, and everything under it.

        For a test that sees only what a person sees: the Investigation the
        result links to, not the push's :class:`SyncResult`.
        """
        self._client = client
        self._ids["investigations"].append(str(investigation))

    def track_sample_type(self, client: Any, sample_type: str) -> None:
        """Register a Sample Type a push created that no record links to."""
        self._client = client
        self._ids["sample_types"].append(str(sample_type))

    def _add_what_seek_holds_under_them(self) -> None:
        """Add the records SEEK lists under the ones this test created.

        A create SEEK completes after the client stopped waiting is on SEEK and
        in no :class:`SyncResult`; a Study holding such an Assay refuses
        deletion, and so does its Investigation. Whatever hangs under a record
        the test created is the test's own.
        """
        for investigation in list(self._ids["investigations"]):
            self._ids["studies"] += self._related(
                f"/investigations/{investigation}", "studies"
            )
        for study in list(self._ids["studies"]):
            self._ids["assays"] += self._related(f"/studies/{study}", "assays")
            # Its Source and Sample types, which hold the study's samples.
            self._ids["sample_types"] += self._owned_types("study", study)
        for assay in list(self._ids["assays"]):
            self._ids["sample_types"] += self._owned_types("assay", assay)
        for assay in self._ids["assays"] + self._ids["assay_streams"]:
            self._ids["samples"] += self._related(f"/assays/{assay}", "samples")
        for sample_type in list(self._ids["sample_types"]):
            try:
                rows = self._client.get(f"/sample_types/{sample_type}/samples")["data"]
            except Exception:
                rows = []
            self._ids["samples"] += [str(row["id"]) for row in rows]

    def _owned_types(self, level: str, record: str) -> list[str]:
        """The Sample Types SEEK lists as owned by a Study or an Assay."""
        lookup = getattr(self._client, f"{level}_sample_type_ids")
        try:
            return [str(i) for i in lookup(record).values()]
        except Exception:
            return []

    def _set_aside(self, investigation: str) -> None:
        """Retitle an Investigation that could not be deleted.

        A later test's push would reuse it by its title and check the leftover
        instead of its own records; retitled, it is left alone, and the warning
        still names it.
        """
        # The client offers no general update; set_assay_tags sends its PATCH
        # the same way.
        self._client._request(
            "PATCH",
            f"/investigations/{investigation}",
            json={
                "data": {
                    "type": "investigations",
                    "id": investigation,
                    "attributes": {
                        "title": f"left behind by a live test ({investigation})"
                    },
                }
            },
        )

    def remove_all(self) -> list[str]:
        if self._client is None:
            return []
        self._add_what_seek_holds_under_them()
        failures = []
        for kind, endpoint in _DELETE_ORDER:
            # Newest first: SEEK refuses to delete a sample another sample
            # names as its input, or an assay a later assay's type links to.
            for resource_id in sorted(set(self._ids[kind]), key=int, reverse=True):
                try:
                    self._client.delete(f"/{endpoint}/{resource_id}")
                except Exception as exc:
                    # Already gone is the goal, not a failure: deleting a Study
                    # cascades its empty Sample Types, so their own delete then
                    # 404s. They stay tracked for the runs where it does not.
                    if getattr(exc, "status_code", None) == 404:
                        continue
                    failures.append(f"{endpoint}/{resource_id}: {exc}")
                    if kind == "investigations":
                        try:
                            self._set_aside(resource_id)
                        except Exception as rename:
                            failures.append(
                                f"{endpoint}/{resource_id} not retitled: {rename}"
                            )
        return failures


def install_templates_file(seek: Any, document: dict[str, Any], filename: str) -> None:
    """Upload an ISA Templates file as SEEK's admin form does, and wait for its Templates.

    Args:
        seek: A ``SeekClient`` signed in as an administrator.
        document: The file's content, as **Download ISA Templates** writes it.
        filename: The name the file is uploaded under.

    Raises:
        AssertionError: SEEK refused the file, or did not install its Templates
            within two minutes.
    """
    wanted = {t["metadata"]["name"] for t in document["data"]}

    def installed() -> bool:
        return wanted <= {
            row["attributes"]["title"] for row in seek.get("/templates")["data"]
        }

    if installed():
        return
    response = seek._send(
        "POST",
        "/templates/populate_template",
        headers={"Accept": "text/html"},
        files={
            "template_json_file": (filename, json.dumps(document), "application/json")
        },
    )
    assert response.status_code < 400, (
        f"SEEK refused {filename}: {response.status_code}"
    )
    for _ in range(60):
        if installed():
            return
        time.sleep(2)
    raise AssertionError(
        f"SEEK did not install the Templates of {filename}: {sorted(wanted)}"
    )


def install_profile_templates(seek: Any, profile: Any) -> None:
    """Install ``profile``'s ISA Templates, from the file metaseed writes for it."""
    from metaseed.seek.templates import to_isa_template_json

    install_templates_file(
        seek, to_isa_template_json(profile), f"{profile.name}-{profile.version}.json"
    )
