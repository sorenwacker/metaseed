"""Live round-trip test against a running FAIRDOM-SEEK instance.

Marked ``network`` and skipped by the default test run. Point it at a running
SEEK (e.g. the local docker instance) with, for HTTP Basic auth::

    SEEK_URL=http://localhost:3001 SEEK_AUTH=admin:seek-admin-2026 \
        uv run pytest tests/test_seek/test_live.py -m network

It provisions the model (Controlled Vocabularies + Sample Types) from the ISA
profile, pushes a small dataset, and reads a resource back to confirm the round
trip. Requires SEEK's samples + ISA features enabled and at least one project.
"""

from __future__ import annotations

import os
import warnings

import pytest

pytestmark = pytest.mark.network


#: Long enough for a fresh instance's first use of a write. The first ISA Assay
#: on a throwaway SEEK took 32.7 s, against the client's default of 30 s; SEEK
#: created it all the same, and a record the push never heard of kept its Study
#: and Investigation from being deleted, so the next test found them (261231).
_LIVE_TIMEOUT = 120.0


def _seek_client(timeout: float = _LIVE_TIMEOUT):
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


# Every profile a live test pushes. A sync refuses to place records without the
# profile's ISA Templates, which only an administrator can install, so the run
# installs them first through the endpoint SEEK's own admin form posts to, from
# the same file metaseed's *Download ISA Templates* gives: what metaseed writes is
# what SEEK must accept.
_LIVE_PROFILES = (
    ("isa", "1.0"),
    ("seek-ready-template", "3.0"),
    ("seek-ready-template", "4.0"),
    ("seek-ready-template", "5.0"),
)


def _install_templates(seek, name: str, version: str) -> None:
    from metaseed.specs.loader import SpecLoader

    _install_profile_templates(seek, SpecLoader().load_profile(version, name))


def _install_profile_templates(seek, profile) -> None:
    import json
    import time

    from metaseed.seek.templates import to_isa_template_json

    name, version = profile.name, profile.version
    document = to_isa_template_json(profile)
    wanted = {t["metadata"]["name"] for t in document["data"]}
    if wanted <= {row["attributes"]["title"] for row in seek.get("/templates")["data"]}:
        return
    response = seek._send(
        "POST",
        "/templates/populate_template",
        headers={"Accept": "text/html"},
        files={
            "template_json_file": (
                f"{name}-{version}.json",
                json.dumps(document),
                "application/json",
            )
        },
    )
    assert response.status_code < 400, (
        f"SEEK refused the {name} {version} templates: {response.status_code}"
    )
    for _ in range(60):
        if wanted <= {
            row["attributes"]["title"] for row in seek.get("/templates")["data"]
        }:
            return
        time.sleep(2)
    raise AssertionError(
        f"SEEK did not install the {name} {version} templates: {sorted(wanted)}"
    )


@pytest.fixture(scope="module", autouse=True)
def _templates_on_seek():
    """The live profiles' ISA Templates, installed from metaseed's own file."""
    seek = _seek_client()
    for name, version in _LIVE_PROFILES:
        _install_templates(seek, name, version)


class _CreatedInSeek:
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
        for assay in self._ids["assays"] + self._ids["assay_streams"]:
            self._ids["samples"] += self._related(f"/assays/{assay}", "samples")
        for sample_type in list(self._ids["sample_types"]):
            try:
                rows = self._client.get(f"/sample_types/{sample_type}/samples")["data"]
            except Exception:
                rows = []
            self._ids["samples"] += [str(row["id"]) for row in rows]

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


@pytest.fixture
def created_in_seek():
    """Delete whatever the test pushed, so runs do not accumulate in the instance.

    These tests create a fresh Investigation every run against a real SEEK. Left
    behind they pile up, and because several carry the same title they become hard
    to tell apart from records a person made -- so a later tidy-up risks deleting
    the wrong thing. Removing them here keeps that from ever arising.

    Teardown warns rather than fails: a resource that could not be deleted is
    worth knowing about, but must not turn a passing test red or mask a real one.
    """
    record = _CreatedInSeek()
    yield record
    failures = record.remove_all()
    if failures:
        warnings.warn(
            "left behind in SEEK (delete by hand): " + "; ".join(failures),
            stacklevel=1,
        )


def _dataset():
    from metaseed import MetaseedClient

    client = MetaseedClient("isa", "1.0")
    inv = client.create_entity(
        "Investigation",
        {"identifier": "INV-live", "title": "metaseed live-test"},
        skip_validation=True,
    )
    study = client.create_entity(
        "Study",
        {"identifier": "STU-live", "title": "live study"},
        parent_id=inv.id,
        skip_validation=True,
    )
    client.create_entity(
        "Sample", {"name": "live-sample"}, parent_id=study.id, skip_validation=True
    )
    return client


def test_provision_then_sync_round_trips(created_in_seek):
    from metaseed.seek import (
        build_provisioning_plan,
        execute_provisioning_plan,
        sync_dataset_to_seek,
    )
    from metaseed.seek.provision import resolve_cv_ids
    from metaseed.specs.loader import SpecLoader

    seek = _seek_client()
    project_id = seek.default_project_id()
    ms_client = _dataset()

    # Phase 1 — provision the model from the profile.
    profile = SpecLoader().load_profile(ms_client.version, ms_client.profile)
    plan = build_provisioning_plan(profile)
    provisioned = execute_provisioning_plan(seek, plan, project_id=project_id)
    assert provisioned.sample_type_ids  # at least one Sample Type exists

    # Phase 2 — push the dataset.
    result = sync_dataset_to_seek(
        seek,
        ms_client,
        project_id=project_id,
        cv_ids=resolve_cv_ids(seek, profile),
        # export_isa authorizes as :download, so a private Investigation is
        # refused even to its own contributor. Tests share; production does not.
        sharing="download",
    )
    created_in_seek.track(seek, result)
    assert not result.errors, result.errors
    assert result.investigations  # an Investigation was created

    # The Investigation reads back with our title.
    inv_id = next(iter(result.investigations.values()))
    inv = seek.get(f"/investigations/{inv_id}")
    assert inv["data"]["attributes"]["title"] == "metaseed live-test"


def test_teardown_removes_what_the_push_did_not_report(created_in_seek):
    """A record SEEK made after the client stopped waiting is removed too (261231).

    The Study added here stands for a create the push sent and stopped waiting
    for: on SEEK, under the test's Investigation, and in no push result. Left
    there, it kept the Investigation from being deleted, and the next test's
    push reused that Investigation by its title.
    """
    from metaseed.seek.client import SeekApiError

    seek = _seek_client()
    result = _provision_and_sync(seek, _dataset(), created_in_seek)
    investigation = next(iter(result.investigations.values()))
    seek.create_study(
        title="metaseed live-test unreported", investigation_id=investigation
    )
    own = _CreatedInSeek()
    own.track(seek, result)

    assert own.remove_all() == []
    with pytest.raises(SeekApiError) as gone:
        seek.get(f"/investigations/{investigation}")
    assert gone.value.status_code == 404


def _dataset_with_sample_under_assay():
    """The same ISA shape, but the Sample hangs off the Assay as SEEK models it."""
    from metaseed import MetaseedClient

    client = MetaseedClient("isa", "1.0")
    inv = client.create_entity(
        "Investigation",
        {"identifier": "INV-live-assay", "title": "metaseed live-test"},
        skip_validation=True,
    )
    study = client.create_entity(
        "Study",
        {"identifier": "STU-live-assay", "title": "live study"},
        parent_id=inv.id,
        skip_validation=True,
    )
    assay = client.create_entity(
        "Assay",
        {"filename": "a_live_assay.txt"},
        parent_id=study.id,
        skip_validation=True,
    )
    # The isa profile's Sample carries a required ``study_id`` field, which
    # provisioning turns into a required SEEK sample attribute. Nesting the
    # Sample under the Assay leaves it unset, so supply it explicitly.
    client.create_entity(
        "Sample",
        {"name": "live-sample", "study_id": "STU-live-assay"},
        parent_id=assay.id,
        skip_validation=True,
    )
    return client


def _provision_and_sync(seek, ms_client, created_in_seek):
    from metaseed.seek import (
        build_provisioning_plan,
        execute_provisioning_plan,
        sync_dataset_to_seek,
    )
    from metaseed.seek.provision import resolve_cv_ids
    from metaseed.specs.loader import SpecLoader

    project_id = seek.default_project_id()
    profile = SpecLoader().load_profile(ms_client.version, ms_client.profile)
    plan = build_provisioning_plan(profile)
    # Provisioning supplies the Controlled Vocabularies; the Sample Types the
    # sync needs are created per Assay during the walk.
    execute_provisioning_plan(seek, plan, project_id=project_id)
    result = sync_dataset_to_seek(
        seek,
        ms_client,
        project_id=project_id,
        cv_ids=resolve_cv_ids(seek, profile),
        # export_isa authorizes as :download, so a private Investigation is
        # refused even to its own contributor. Tests share; production does not.
        sharing="download",
    )
    created_in_seek.track(seek, result)
    assert not result.errors, result.errors
    return result


def _isa_links(seek, sample_id):
    rels = seek.get(f"/samples/{sample_id}")["data"].get("relationships") or {}
    return {
        name
        for name in ("assays", "studies", "investigations")
        if (rels.get(name) or {}).get("data")
    }


def test_a_sample_under_an_assay_is_linked_into_the_isa_tree(created_in_seek):
    """A Sample with an Assay ancestor must come back attached to it.

    SEEK hangs Samples off Assays and derives their Study and Investigation from
    that link. A sync that creates the Sample without it leaves a record reachable
    only by listing the project's samples, which a re-import cannot find.
    """
    seek = _seek_client()
    result = _provision_and_sync(
        seek, _dataset_with_sample_under_assay(), created_in_seek
    )
    assert result.samples, "the dataset has a Sample; the sync reported none created"
    assert not result.unlinked, (
        "the Sample sits under an Assay, so it should have been linked: "
        f"{result.unlinked}"
    )

    for node_id, sample_id in result.samples.items():
        links = _isa_links(seek, sample_id)
        assert "assays" in links, (
            f"{node_id} -> SEEK sample {sample_id} was created without an Assay "
            f"link (has: {sorted(links)})"
        )


def test_a_sample_with_no_assay_ancestor_is_reported_not_silently_orphaned(
    created_in_seek,
):
    """When a Sample cannot be linked, the result must say so.

    SEEK accepts only an ``assays`` association on a Sample -- it ignores
    ``studies`` -- so a Sample nested directly under a Study cannot be placed in
    the ISA tree at all. That is a limitation to report, not to hide: the record
    exists in SEEK but nothing walking down from the Investigation reaches it, and
    a re-import drops it. The failure this guards against is a ``SyncResult`` that
    counts such a Sample as created and says nothing else.
    """
    seek = _seek_client()
    result = _provision_and_sync(seek, _dataset(), created_in_seek)
    assert result.samples, "the dataset has a Sample; the sync reported none created"

    unreachable = [
        node_id
        for node_id, sample_id in result.samples.items()
        if not _isa_links(seek, sample_id)
    ]
    reported = {node_id for node_id, _ in result.unlinked}
    assert set(unreachable) <= reported, (
        "these Samples were created in SEEK with no ISA link and were not reported "
        f"in SyncResult.unlinked: {sorted(set(unreachable) - reported)}"
    )


def _counts(client) -> dict:
    out: dict[str, int] = {}
    for root in client.get_tree():
        stack = [root]
        while stack:
            node = stack.pop()
            entity = client.get_entity(node.id)
            out[entity.entity_type] = out.get(entity.entity_type, 0) + 1
            stack += client.get_children(node.id)
    return out


def _seek_ready_dataset():
    """A dataset on the profile that exists to upload cleanly and export.

    3.0 carries the ISA material chain SEEK's exporter walks: a Source yields
    Samples, a Sample yields the materials measured from it, and each material
    names the Assay that measured it.
    """
    from metaseed import MetaseedClient

    client = MetaseedClient("seek-ready-template", "3.0")
    inv = client.create_entity(
        "Investigation",
        {"identifier": "INV-rt", "title": "round-trip inv", "description": "d"},
        skip_validation=True,
    )
    study = client.create_entity(
        "Study",
        {"identifier": "STU-rt", "title": "round-trip study", "description": "d"},
        parent_id=inv.id,
        skip_validation=True,
    )
    client.create_entity(
        "Assay",
        {"identifier": "ASY-rt", "title": "round-trip assay"},
        parent_id=study.id,
        skip_validation=True,
    )
    source = client.create_entity(
        "Source",
        {"source_name": "SRC-rt", "organism": "Arabidopsis thaliana"},
        parent_id=study.id,
        skip_validation=True,
    )
    for name, part in (("SMP-rt1", "leaf"), ("SMP-rt2", "root")):
        sample = client.create_entity(
            "Sample",
            {"sample_name": name, "organism_part": part},
            parent_id=source.id,
            skip_validation=True,
        )
        client.create_entity(
            "AssayMaterial",
            {"material_name": f"MAT-{name}", "assay": "ASY-rt"},
            parent_id=sample.id,
            skip_validation=True,
        )
    return client


def test_a_dataset_survives_a_round_trip_through_seek(created_in_seek):
    """Push a dataset to SEEK and read it back with nothing missing.

    This is the end-to-end claim, and it needs four things to hold at once, each
    of which was broken independently: the Sample linked to its Assay, the Sample
    Type associated with that Assay, the profile nesting Samples under Assay, and
    the importer reading the Assay level. Any one of them regressing loses the
    samples silently -- the push still reports success and the import still
    returns an Investigation.
    """
    from metaseed.seek.importer import import_from_seek

    seek = _seek_client()
    source = _seek_ready_dataset()
    result = _provision_and_sync(seek, source, created_in_seek)
    assert not result.unlinked, (
        f"samples uploaded attached to nothing: {result.unlinked}"
    )

    # Every Assay hangs off a stream and owns its own Sample Type; an assay
    # outside a stream does not render in SEEK's ISA study view, and one with no
    # type can hold no Samples.
    assert result.assay_streams, "no assay stream was created for the study"
    for assay_id in result.assays.values():
        linked = seek.get(f"/assays/{assay_id}/sample_types").get("data", [])
        assert linked, (
            f"assay {assay_id} holds no Sample Type, so it can hold no Samples"
        )

    imported = import_from_seek(seek, str(next(iter(result.investigations.values()))))

    before, after = _counts(source), _counts(imported)
    for level in ("Investigation", "Study", "Assay", "Sample"):
        assert after.get(level, 0) == before.get(level, 0), (
            f"{level}: pushed {before.get(level, 0)}, got {after.get(level, 0)} back "
            f"(pushed {before}, back {after})"
        )

    def sample_names(client):
        return sorted(
            client.get_entity(n).data.get("sample_name") or ""
            for n in [
                node.id
                for root in client.get_tree()
                for node in _walk(client, root)
                if client.get_entity(node.id).entity_type == "Sample"
            ]
        )

    assert sample_names(imported) == sample_names(source), (
        "sample field values did not survive the round trip: "
        f"{sample_names(source)} -> {sample_names(imported)}"
    )


def _walk(client, node):
    stack, out = [node], []
    while stack:
        current = stack.pop()
        out.append(current)
        stack += client.get_children(current.id)
    return out


def test_a_pushed_dataset_is_exportable_as_isa_json(created_in_seek):
    """SEEK must accept the pushed structure as ISA-JSON, not merely store it.

    This is the check whose absence let every Investigation we created sit at
    ``is_isa_json_compliant = nil`` while the suite stayed green: a round trip
    passes on a structure SEEK refuses to export. Four things must hold at once,
    each of which failed independently: the Investigation flagged compliant, the
    Study owning its two Sample Types, the material chain linking Source ->
    Sample -> assay material with a protocol on each, and every Sample Type
    carrying the ISA Template the exporter reads its level from.

    The export request must also be *authenticated*: SEEK serves the anonymous
    view to an unauthenticated caller, and ISAExporter drops every assay stream
    whose samples that user cannot see — 200 OK, no assays, no error. This test
    once xfailed exactly so, because ``SeekClient._send`` attached the API token
    only on other code paths.

    Needs the profile's ISA Templates installed on the instance -- download them
    from the SEEK page and upload them as an administrator.
    """
    seek = _seek_client()
    result = _provision_and_sync(seek, _seek_ready_dataset(), created_in_seek)
    # An unlinked material never reaches its Assay's Sample Type, so the Assay
    # holds nothing and the export omits it -- which reads as "no assays" rather
    # than naming the material that failed to place.
    assert not result.unlinked, f"materials not placed: {result.unlinked}"
    assert result.assays, "no Assay was created"
    investigation_id = next(iter(result.investigations.values()))

    response = seek._send(
        "GET",
        f"/investigations/{investigation_id}/export_isa",
        headers={"Accept": "application/json"},
        follow_redirects=False,
    )
    assert response.status_code == 200, (
        "SEEK refused to export the pushed Investigation as ISA-JSON: "
        f"{response.status_code} {response.text[:200]}"
    )
    isa = response.json()
    assert isa.get("studies"), "the exported ISA-JSON carries no studies"
    assert isa["studies"][0].get("assays"), "the exported study carries no assays"


def test_pushing_the_same_dataset_twice_updates_instead_of_duplicating(
    created_in_seek,
):
    """The second push must find what the first created (#260).

    Every re-push used to create a second Investigation, because the
    ``/investigations`` index carries no project relationship and the reuse
    lookup checked the row alone.
    """
    seek = _seek_client()
    first = _provision_and_sync(seek, _seek_ready_dataset(), created_in_seek)
    second = _provision_and_sync(seek, _seek_ready_dataset(), created_in_seek)
    # Node ids differ per dataset instance; the SEEK ids must not.
    assert set(second.investigations.values()) == set(first.investigations.values())
    assert set(second.studies.values()) == set(first.studies.values())
    assert set(second.assays.values()) == set(first.assays.values())
    assert set(second.samples.values()) == set(first.samples.values())
    assert second.created_count == 0, "a re-push created something new"
    # What SEEK returns for a reused record is compared with what the push
    # would send; read back from a real instance, an unchanged dataset must
    # differ in nothing.
    assert sorted(m for _, m in second.notes) == sorted(m for _, m in first.notes)


def _seek_ready_4_dataset_with_an_sop():
    """A seek-ready-template 4.0 dataset whose Assay follows one SOP."""
    from metaseed import MetaseedClient

    client = MetaseedClient("seek-ready-template", "4.0")
    inv = client.create_entity(
        "Investigation", {"title": "sop round-trip inv", "description": "d"}
    )
    study = client.create_entity(
        "Study",
        {"title": "sop round-trip study", "description": "d"},
        parent_id=inv.id,
        skip_validation=True,
    )
    assay = client.create_entity(
        "Assay",
        {
            "title": "sop round-trip assay",
            "assay_class": "EXP",
            "assay_type": "http://jermontology.org/ontology/JERMOntology#Experimental_assay_type",
        },
        parent_id=study.id,
        skip_validation=True,
    )
    client.create_entity(
        "SOP",
        {
            "title": "sop round-trip protocol",
            "description": "Drying and milling",
            # SEEK fetches the link when registering it, so it must resolve.
            "url": "https://example.org/",
        },
        parent_id=assay.id,
        skip_validation=True,
    )
    source = client.create_entity(
        "Source", {"source_name": "SRC-sop"}, parent_id=study.id, skip_validation=True
    )
    sample = client.create_entity(
        "Sample", {"sample_name": "SMP-sop"}, parent_id=source.id, skip_validation=True
    )
    client.create_entity(
        "AssayMaterial",
        {"material_name": "MAT-sop", "assay": "sop round-trip assay"},
        parent_id=sample.id,
        skip_validation=True,
    )
    return client


def test_an_sop_is_registered_in_seek_and_linked_to_its_assay(created_in_seek):
    """#359: a profile with an SOP-role entity uploads its SOPs."""
    seek = _seek_client()
    result = _provision_and_sync(
        seek, _seek_ready_4_dataset_with_an_sop(), created_in_seek
    )

    assert not result.errors, result.errors
    assert len(result.sops) == 1, (result.sops, result.skipped)
    sop = seek.get(f"/sops/{next(iter(result.sops.values()))}")["data"]
    assert sop["attributes"]["title"] == "sop round-trip protocol"
    linked = {a["id"] for a in sop["relationships"]["assays"]["data"]}
    assert linked & {str(a) for a in result.assays.values()}, (
        f"the SOP is linked to {linked}, not to the pushed assay"
    )


def _seek_ready_5_dataset():
    """A seek-ready-template 5.0 dataset: the chain linked by Input, one material
    produced from two samples."""
    from metaseed import MetaseedClient

    client = MetaseedClient("seek-ready-template", "5.0")
    inv = client.create_entity(
        "Investigation", {"title": "5.0 round-trip inv", "description": "d"}
    )
    study = client.create_entity(
        "Study", {"title": "5.0 round-trip study", "description": "d"}, parent_id=inv.id
    )
    for source in ("SRC-5a", "SRC-5b"):
        client.create_entity(
            "Source",
            {"source_name": source, "organism": "Arabidopsis thaliana"},
            parent_id=study.id,
        )
        client.create_entity(
            "Sample",
            {
                "sample_name": f"SMP-{source}",
                "Input": [source],
                "Protocol": "leaf punch",
            },
            parent_id=study.id,
        )
    assay = client.create_entity(
        "Assay",
        {
            "title": "5.0 round-trip assay",
            "description": "d",
            "assay_class": "EXP",
            "assay_type": "http://jermontology.org/ontology/JERMOntology#Experimental_assay_type",
        },
        parent_id=study.id,
    )
    client.create_entity(
        "AssayMaterial",
        {
            "material_name": "MAT-5-combined",
            "Input": ["SMP-SRC-5a", "SMP-SRC-5b"],
            "Protocol": "combined analysis",
        },
        parent_id=assay.id,
    )
    assert client.validate().valid
    return client


def test_a_seek_ready_5_dataset_is_exportable_as_isa_json(created_in_seek):
    """5.0 declares SEEK's columns instead of leaving the sync to add them; the
    pushed structure must still place every material and export.

    Needs the 5.0 ISA Templates installed on the instance.
    """
    seek = _seek_client()
    result = _provision_and_sync(seek, _seek_ready_5_dataset(), created_in_seek)
    assert not result.errors, result.errors
    assert not result.unlinked, f"materials not placed: {result.unlinked}"
    investigation_id = next(iter(result.investigations.values()))
    response = seek._send(
        "GET",
        f"/investigations/{investigation_id}/export_isa",
        headers={"Accept": "application/json"},
        follow_redirects=False,
    )
    assert response.status_code == 200, f"{response.status_code} {response.text[:200]}"
    isa = response.json()
    assays = isa["studies"][0].get("assays")
    assert assays, "the exported study carries no assays"
    sources = {s["name"] for s in isa["studies"][0]["materials"]["sources"]}
    assert {"SRC-5a", "SRC-5b"} <= sources


def test_assays_without_materials_do_not_splice_into_another_assays_line(
    created_in_seek,
):
    """An Assay with nothing under it must not share a stream with another chain.

    SEEK splices an assay whose input type another assay in the stream already
    takes in front of that assay. Hazel's planned ATAC-seq and its two
    material-less phenotyping assays went into the Study's stream after RNA-seq,
    all taking the sample collection as input; SEEK relinked RNA-seq's Input to
    them and refused every RNA-seq material.
    """
    seek = _seek_client()
    client = _seek_ready_5_dataset()
    study = next(n for n in client.get_tree()[0].children if n.entity_type == "Study")
    for name in ("5.0 planned assay", "5.0 second planned assay"):
        client.create_entity(
            "Assay",
            {
                "title": name,
                "description": "d",
                "assay_class": "EXP",
                "assay_type": "http://jermontology.org/ontology/JERMOntology#Experimental_assay_type",
            },
            parent_id=study.id,
        )
    result = _provision_and_sync(seek, client, created_in_seek)
    assert not result.errors, result.errors
    assert not result.unlinked, f"materials not placed: {result.unlinked}"
    assert len(result.samples) == 5, result.samples

    # 5.0's Assay declares a material template only, so these take the
    # generated assay template, whose empty type SEEK exports (#544).
    investigation_id = next(iter(result.investigations.values()))
    response = seek._send(
        "GET",
        f"/investigations/{investigation_id}/export_isa",
        headers={"Accept": "application/json"},
        follow_redirects=False,
    )
    assert response.status_code == 200, f"{response.status_code} {response.text[:200]}"


def _declared_data_file_spec() -> dict:
    """A template-bound profile whose Assay declares a material and a data-file
    template, as every CropXR assay does. Its templates stay on the instance:
    SEEK cannot delete an installed template, so the names are fixed."""
    import copy

    from .test_template_bound import _SPEC

    spec = copy.deepcopy(_SPEC)
    spec["name"] = "metaseed-live-declared"
    spec["version"] = "1.0.0"
    for entity in spec["entities"].values():
        seek_config = entity.get("seek") or {}
        if seek_config.get("template"):
            short = seek_config["template"].removeprefix("CropXR ")
            seek_config["template"] = f"metaseed live {short} (1.0.0)"
    return spec


def test_an_empty_assay_takes_the_data_file_template_its_assay_declares(
    created_in_seek,
):
    """SEEK gives every assay a Sample Type. An Assay with nothing under it takes
    an empty one of the data-file template its Assay entity declares, so the
    profile's templates file holds no generated template and uploads unchanged
    (#544); SEEK must accept the push and still export the Investigation."""
    import uuid

    from metaseed import MetaseedClient
    from metaseed.seek import sync_dataset_to_seek
    from metaseed.seek.templates import (
        needs_generated_assay_template,
        templates_by_entity,
    )

    seek = _seek_client()
    spec = _declared_data_file_spec()
    profile = MetaseedClient.from_spec(spec).profile_spec
    assert not needs_generated_assay_template(profile)
    _install_profile_templates(seek, profile)

    run = uuid.uuid4().hex[:6]
    c = MetaseedClient.from_spec(spec)
    inv = c.create_entity(
        "Investigation",
        {"identifier": f"I-{run}", "title": f"declared templates {run}"},
        skip_validation=True,
    )
    study = c.create_entity(
        "Study", {"study_id": f"S-{run}", "title": f"study {run}"}, parent_id=inv.id
    )
    c.create_entity(
        "Source",
        {"Source Name": f"SRC-{run}"},
        parent_id=study.id,
        skip_validation=True,
    )
    c.create_entity(
        "Unit",
        {"Input": f"SRC-{run}", "subject_id": f"OU-{run}", "type": "plot"},
        parent_id=study.id,
        skip_validation=True,
    )
    measured = c.create_entity(
        "Assay",
        {"identifier": f"A1-{run}", "title": f"measured {run}"},
        parent_id=study.id,
        skip_validation=True,
    )
    c.create_entity(
        "Material",
        {"Input": f"OU-{run}", "experiment_id": f"EXP-{run}", "method": "ruler"},
        parent_id=measured.id,
        skip_validation=True,
    )
    c.create_entity(
        "File",
        {"Input": f"EXP-{run}", "file_name": f"h-{run}.csv", "protocol": "export"},
        parent_id=measured.id,
        skip_validation=True,
    )
    c.create_entity(
        "Assay",
        {"identifier": f"A2-{run}", "title": f"planned {run}"},
        parent_id=study.id,
        skip_validation=True,
    )
    result = sync_dataset_to_seek(
        seek, c, project_id=seek.default_project_id(), sharing="download"
    )
    created_in_seek.track(seek, result)
    assert not result.errors, result.errors
    assert not result.unlinked, result.unlinked

    declared = dict(templates_by_entity(profile))["File"]
    study_id = next(iter(result.studies.values()))
    assay_id = seek.find_assay_id_by_title(f"planned {run}", study_id=study_id)
    (type_id,) = seek.assay_sample_type_ids(assay_id).values()
    columns = [
        "Input" if a["title"].startswith("Input (") else a["title"]
        for a in seek.get(f"/sample_types/{type_id}")["data"]["attributes"][
            "sample_attributes"
        ]
    ]
    assert columns == [a["name"] for a in declared["data"]], columns
    investigation_id = next(iter(result.investigations.values()))
    response = seek._send(
        "GET",
        f"/investigations/{investigation_id}/export_isa",
        headers={"Accept": "application/json"},
        follow_redirects=False,
    )
    assert response.status_code == 200, f"{response.status_code} {response.text[:200]}"


def _input_titles(types: dict[str, str], input_of) -> dict[str, str | None]:
    """{Sample Type title: title of the type it takes its input from}."""
    title_of = {type_id: title for title, type_id in types.items()}
    return {
        title: title_of.get(input_of(type_id), input_of(type_id))
        for title, type_id in types.items()
    }


def test_the_fake_seek_links_assays_as_the_real_one_does(created_in_seek):
    """The unit tests' fake SEEK must link a push's Sample Types as SEEK does.

    The fake stands in for SEEK to keep the unit tests fast. Where it differs
    -- it once neither spliced a stream nor checked an Input -- a bug passes
    the unit tests and fails on SEEK. The same push goes to both here, and the
    input link of every Sample Type must be the same.
    """
    from metaseed.seek import sync_dataset_to_seek

    from .test_sync import _FakeSeek

    def dataset():
        client = _seek_ready_5_dataset()
        study = next(
            n for n in client.get_tree()[0].children if n.entity_type == "Study"
        )
        client.create_entity(
            "Assay",
            {
                "title": "5.0 planned assay",
                "description": "d",
                "assay_class": "EXP",
                "assay_type": "http://jermontology.org/ontology/JERMOntology#Experimental_assay_type",
            },
            parent_id=study.id,
        )
        return client

    seek = _seek_client()
    real = _provision_and_sync(seek, dataset(), created_in_seek)
    fake = _FakeSeek()
    fake_result = sync_dataset_to_seek(fake, dataset(), project_id="1")
    assert not real.errors and not fake_result.errors, (real.errors, fake_result.errors)

    def types_of(client, result) -> dict[str, str]:
        types: dict[str, str] = {}
        for study_id in result.studies.values():
            types.update(client.study_sample_type_ids(study_id))
        for assay_id in result.assays.values():
            types.update(client.assay_sample_type_ids(assay_id))
        for per_entity in getattr(result, "assays", {}).values():
            types.update(client.assay_sample_type_ids(per_entity))
        return types

    real_types = types_of(seek, real)
    real_types.update(
        {
            seek.get(f"/sample_types/{t}")["data"]["attributes"]["title"]: t
            for t in real.sample_types
        }
    )
    fake_types = {
        title: type_id
        for per in (*fake.study_types.values(), *fake.assay_types.values())
        for title, type_id in per.items()
    }
    assert _input_titles(fake_types, fake.sample_type_input_type_id) == _input_titles(
        real_types, seek.sample_type_input_type_id
    )


def test_an_import_brings_back_every_sample_of_the_study(created_in_seek):
    """A collection Sample no Assay uses is still the Study's, and SEEK's own
    ISA-JSON export lists it; the import must too. Walking only from the
    Assays lost hazel's 21 unmeasured plants."""
    import collections

    from metaseed.seek.importer import import_from_seek

    seek = _seek_client()
    client = _seek_ready_5_dataset()
    study = next(n for n in client.get_tree()[0].children if n.entity_type == "Study")
    client.create_entity(
        "Sample",
        {
            "sample_name": "SMP-unmeasured",
            "Input": ["SRC-5a"],
            "Protocol": "leaf punch",
        },
        parent_id=study.id,
    )
    result = _provision_and_sync(seek, client, created_in_seek)
    imported = import_from_seek(seek, str(next(iter(result.investigations.values()))))
    counts: collections.Counter = collections.Counter()
    labels: dict[str, set] = collections.defaultdict(set)

    def walk(nodes):
        for node in nodes:
            counts[node.entity_type] += 1
            labels[node.entity_type].add(node.label)
            walk(node.children)

    walk(imported.get_tree())
    assert labels["Source"] == {"SRC-5a", "SRC-5b"}, labels["Source"]
    assert labels["Sample"] == {"SMP-SRC-5a", "SMP-SRC-5b", "SMP-unmeasured"}
    assert counts["AssayMaterial"] == 1
