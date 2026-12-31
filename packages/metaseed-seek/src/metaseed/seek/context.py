"""What a sync accumulates, and what one node placement needs.

Separated from the walk so the per-level placement code and the walk itself can
share these without importing each other.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dc_field
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from metaseed.seek.ports import IsaWriter
    from metaseed.specs.schema import ProfileSpec


@dataclass
class SyncResult:
    """Outcome of pushing a dataset to SEEK (node id -> created SEEK id)."""

    investigations: dict[str, str] = dc_field(default_factory=dict)
    studies: dict[str, str] = dc_field(default_factory=dict)
    assays: dict[str, str] = dc_field(default_factory=dict)
    samples: dict[str, str] = dc_field(default_factory=dict)
    data_files: dict[str, str] = dc_field(default_factory=dict)
    sops: dict[str, str] = dc_field(default_factory=dict)
    skipped: list[tuple[str, str]] = dc_field(default_factory=list)
    errors: list[tuple[str, str]] = dc_field(default_factory=list)
    # Attribute-level omissions on a record that WAS pushed: a field the
    # Extended Metadata Type has no attribute for, or an attribute that holds
    # a SEEK record reference no value can fill. Distinct from ``skipped``,
    # which names whole entities that did not reach SEEK.
    notes: list[tuple[str, str]] = dc_field(default_factory=list)
    # Samples the ISA tree cannot reach. An assay material naming no existing
    # Assay has no Sample Type to go in and is not created; a Sample stored in a
    # Study-owned type whose chain never reaches an Assay link IS created, but
    # nothing walking down from the Investigation finds it.
    unlinked: list[tuple[str, str]] = dc_field(default_factory=list)
    # Study id -> the assay stream created for it. Every Assay hangs off one:
    # an assay outside a stream does not render in SEEK's ISA study view.
    assay_streams: dict[str, str] = dc_field(default_factory=dict)
    # The Study-owned Sample Type ids this push created (Source and Sample
    # Collection, per new Study). SEEK does not delete them with their Study —
    # they stay behind as orphans — so a caller cleaning up needs their ids.
    sample_types: list[str] = dc_field(default_factory=list)
    # What a previous push had already created -> its SEEK id. Pushing twice
    # used to make a second copy of everything; these were found and reused
    # instead. Keyed by node id, or where a node is not one SEEK record by
    # ``study:<title>``, ``assay:<title>``, ``<node id>:data files`` (a
    # Study's files) or ``<node id>:<column>`` (a Registered Data file value).
    reused: dict[str, str] = dc_field(default_factory=dict)
    # (kind, SEEK id) of every record this push created, in order: the kind is
    # the client method's name without ``create_`` (``investigation``,
    # ``isa_study``, ``isa_assay``, ``sample``, ``sample_type``,
    # ``data_file``, ``sop``). Filled by :class:`CreationLedger`.
    created: list[tuple[str, str]] = dc_field(default_factory=list)
    # A check before the first write refused the push: ``errors`` names why,
    # and nothing of the dataset reached SEEK.
    refused: bool = False

    @property
    def created_count(self) -> int:
        """How many SEEK records this push created, assay streams included."""
        return len(self.created)

    @property
    def not_created(self) -> list[tuple[str, str]]:
        """The :attr:`unlinked` records the push did not create, with why.

        An assay material naming no Assay has no Sample Type to go in, and a
        Sample or material whose input this push did not place cannot be
        created under the installed Templates; both are missing from SEEK.
        """
        return [(n, why) for n, why in self.unlinked if n not in self.samples]

    @property
    def unreachable(self) -> list[tuple[str, str]]:
        """The :attr:`unlinked` Samples the push created that no Assay links in."""
        return [(n, why) for n, why in self.unlinked if n in self.samples]

    @property
    def created_for_seek(self) -> dict[str, int]:
        """The records this push created that hold no record of the dataset.

        Counted from :attr:`created`, as :attr:`created_count` is: the result
        listed the dataset's records by kind and left these out, so 11 created
        read as 9 listed (docs/guides/seek-export.md, *Sync the dataset to
        SEEK*).

        Returns:
            The number of assay streams and of Sample Types created, by name.
        """
        streams = set(self.assay_streams.values())
        return {
            "assay stream": sum(
                1 for kind, i in self.created if kind == "isa_assay" and i in streams
            ),
            "Sample Type": sum(1 for kind, _ in self.created if kind == "sample_type"),
        }


class CreationLedger:
    """A SEEK writer that records every record it creates in a :class:`SyncResult`.

    Counted where records are created, the client boundary, so no create site
    of the walk can be left out of ``created_count``; deriving it from the
    reuse ledger miscounted every reuse no per-kind dict holds (#820).
    """

    def __init__(self, client: IsaWriter, result: SyncResult) -> None:
        """Wrap ``client``, recording its creates into ``result.created``."""
        self._client = client
        self._result = result

    def __getattr__(self, name: str) -> Any:
        """The wrapped client's attribute; a ``create_*`` method records its result."""
        attribute = getattr(self._client, name)
        if not name.startswith("create_"):
            return attribute

        def create(*args: Any, **kwargs: Any) -> Any:
            seek_id = attribute(*args, **kwargs)
            self._result.created.append((name.removeprefix("create_"), str(seek_id)))
            return seek_id

        return create

    @classmethod
    def around(cls, client: IsaWriter, result: SyncResult) -> IsaWriter:
        """``client`` wrapped, typed as the port it forwards every call to."""
        # Forwarded through __getattr__, which mypy cannot check against the
        # protocol; every attribute is the wrapped writer's own.
        return cast("IsaWriter", cls(client, result))


@dataclass
class SyncContext:
    """The shared state a node placement needs, so the walk stays a thin recursion."""

    client: IsaWriter
    project_id: str
    profile: ProfileSpec
    # The Sample-role entities down the material chain, in order: the Source
    # level, the Sample Collection level, then the assay level. Each Sample Type
    # is built from its own entity -- they carry different fields, and using one
    # for all three makes every type demand the others' required attributes.
    chain_entities: list[str]
    isa_tag_ids: Mapping[str, str]
    cv_ids: Mapping[str, str]
    roles: dict[str, str]
    values_by_node: dict[str, Any]
    text_list_fields_by_entity: dict[str, frozenset[str]]
    file_fields_by_entity: dict[str, tuple[str | None, str | None]]
    files_by_study: dict[str, list[tuple[str, str]]]
    # SEEK study id -> the Source Sample Type it owns, the head of the chain.
    study_source_type: dict[str, str]
    # SEEK study id -> the Sample Collection Sample Type it owns. Each Assay
    # under that Study chains its own type to this one.
    study_collection_type: dict[str, str]
    # SEEK study id -> its assay stream, once an Assay has needed it.
    study_stream: dict[str, str]
    # SEEK study ids whose stream already carries a template-bound chain. A
    # stream is a line, so the next chain in that Study gets its own.
    study_stream_taken: set[str]
    # Reused Sample Types whose input link on SEEK is not the one the chain
    # needs (an Assay spliced in by an earlier push): their materials are not
    # pushed, since SEEK would refuse every Input.
    mislinked_types: set[str]
    # SEEK assay id -> the Sample Type that Assay owns, where its Samples go.
    assay_sample_type: dict[str, str]
    # ISA Template title -> id on the target instance. A Sample Type without a
    # Template cannot be exported as ISA-JSON, so a missing one is an error
    # rather than something to push past.
    template_ids: Mapping[str, Sequence[str]]
    # The SEEK sharing level applied to everything created, or None for SEEK's
    # own default (private to the contributor).
    sharing: str | None
    # entity type -> the fields whose profile ``reference`` names an
    # Assay-role entity. Only these fields may link a material to an Assay;
    # any other value matching an assay identifier is a coincidence.
    assay_reference_fields: dict[str, list[str]]
    # Assay identifier (as written in the dataset) -> its SEEK id, so an
    # AssayMaterial can name the Assay that measured it by reference.
    assay_id_by_identifier: dict[str, str]
    # SEEK assay id -> the protocol name its Samples record. The ISA-JSON
    # exporter refuses a Sample with no protocol ("has no protocol"), so every
    # Sample carries the name of the Assay that produced it.
    assay_protocol: dict[str, str]
    # A Sample Type that exists only to satisfy validation while creating a
    # Study; see ``_placeholder_sample_type_id``.
    placeholder_type_id: str
    result: SyncResult
    # Called after every node is placed with (placed, total), so a caller can
    # show progress on a push that takes minutes. None when nobody listens.
    on_progress: Callable[[int, int], None] | None = None
    total_nodes: int = 0
    placed_nodes: int = 0
    # Node ids of Samples pushed with an Assay association. The post-walk
    # reachability check treats a material chain as reachable once any node in
    # it carries one, because SEEK derives Study and Investigation from it.
    assay_linked_nodes: set[str] = dc_field(default_factory=set)
    # SEEK Sample Type id -> the attribute a Sample's title is read from. The
    # input link into a type is keyed ``Input (<predecessor's title attribute>)``,
    # SEEK's own naming, so a successor needs to know this about its predecessor.
    title_attribute_by_type: dict[str, str] = dc_field(default_factory=dict)
    # SEEK Sample Type id -> the type it takes its inputs from.
    linked_type_of: dict[str, str] = dc_field(default_factory=dict)
    # (Sample Type id, title) -> the SEEK sample placed there, so a profile
    # that names its predecessor through an ``Input`` field can resolve it.
    sample_by_type_and_title: dict[tuple[str, str], str] = dc_field(
        default_factory=dict
    )
    # (Sample Type id, title) -> the values this push sent for it, so a second
    # row of that title is merged only when its values agree (#536).
    sample_values_by_type_and_title: dict[tuple[str, str], dict[str, Any]] = dc_field(
        default_factory=dict
    )
    # Extended Metadata Type title -> id on the target, read once when any
    # entity declares one, and each consulted type's attributes (title -> the
    # nested type id it links to, or None), fetched on first use.
    extended_metadata_type_ids: dict[str, str] = dc_field(default_factory=dict)
    extended_metadata_attribute_cache: dict[str, dict[str, tuple[str | None, str]]] = (
        dc_field(default_factory=dict)
    )
    # File URL -> the remote DataFile registered for it, so one file named by
    # several records is registered once.
    data_file_by_url: dict[str, str] = dc_field(default_factory=dict)
    # ISA Template id -> attribute title -> id, fetched once per template.
    template_attribute_cache: dict[str, dict[str, str]] = dc_field(default_factory=dict)
    # SEEK sample id -> node ids of the samples placed with it as their input.
    # The reachability report follows these as well as the tree, because a
    # referenced chain links siblings the tree does not.
    successor_nodes: dict[str, list[str]] = dc_field(default_factory=dict)
    # SEEK assay id -> {entity name: (SEEK assay id, Sample Type id)} for a
    # profile Assay that became several chained SEEK Assays, one per
    # assay-level entity under it. Keyed by the first assay's id, which is what
    # the walk threads down.
    assay_entity_types: dict[str, dict[str, tuple[str, str]]] = dc_field(
        default_factory=dict
    )
    # SEEK ids of the assay streams made from Assay records whose
    # ``assay_class`` is STREAM. The Assays nested under such a record go in
    # it; a material nested directly under it has no Sample Type to go in.
    profile_streams: set[str] = dc_field(default_factory=set)
    # SEEK study id -> its title, which names the Study's own stream. The
    # stream is made only when an Assay goes in it (``study_stream``): SEEK
    # cannot export a Study holding an empty stream as ISA-JSON.
    study_titles: dict[str, str] = dc_field(default_factory=dict)
