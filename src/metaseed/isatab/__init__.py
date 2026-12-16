"""Render an ISA-shaped metaseed dataset as ISA-Tab documents.

ISA-Tab is the tab-delimited serialization of the ISA (Investigation / Study /
Assay) model. A dataset becomes a labeled-section investigation file
(``i_Investigation.txt``) plus one study file (``s_<study>.txt``) and one assay
file (``a_<assay>.txt``) per study and assay.

This writer is pure and dependency-free (stdlib tab-delimited text). It emits
the metadata structure and *references* raw data files by name; it never reads
or writes spectra. It reads the ISA entity types Investigation, Study, Person,
Publication, Factor, Protocol, and Assay using the field codenames of the
``metabolights`` profile; other ISA-shaped profiles (e.g. ``isa``) work only
where their field codenames match.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from metaseed.isatab.dialect import read_table, write_table
from metaseed.isatab.reader import (
    DATA_FILE_TYPES,
    file_type_of_column,
    read_data_files,
    read_metabolites,
    read_rows,
    read_samples,
)

if TYPE_CHECKING:
    from metaseed.api.client import MetaseedClient

__all__ = [
    "DATA_FILE_TYPES",
    "assay_filename",
    "file_type_of_column",
    "read_data_files",
    "read_metabolites",
    "read_rows",
    "read_samples",
    "read_table",
    "study_filename",
    "to_isatab",
    "write_table",
]


def _flatten(value: Any) -> str:
    """Render a scalar or list field as one cell; the dialect quotes it."""
    if isinstance(value, list):
        return "; ".join(str(v) for v in value if v not in (None, ""))
    return str(value)


def _row(label: str, values: list[Any]) -> list[str]:
    """Build one ``Label<TAB>value...`` row, dropping trailing empty cells.

    Args:
        label: The row label (the ISA-Tab field name).
        values: One cell per entity; empty values become blank cells so that
            columns stay aligned across rows of the same section.

    Returns:
        The row's cells, written by :func:`write_table`.
    """
    cells = [label] + ["" if v in (None, "") else _flatten(v) for v in values]
    while len(cells) > 1 and cells[-1] == "":
        cells.pop()
    return cells


def _slug(value: str) -> str:
    """Reduce a label to a filename-safe token."""
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in value)


def study_filename(study: dict[str, Any]) -> str:
    """Return the ISA-Tab study-file name for a Study entity."""
    name = study.get("identifier") or study.get("title") or "study"
    return f"s_{_slug(str(name))}.txt"


def assay_filename(assay: dict[str, Any]) -> str:
    """Return the ISA-Tab assay-file name for an Assay entity."""
    name = assay.get("filename")
    if name:
        return name if str(name).startswith("a_") else f"a_{name}"
    ident = assay.get("identifier") or "assay"
    return f"a_{_slug(str(ident))}.txt"


def _term_source(accession: Any) -> str:
    """The ontology an accession comes from, or ``""`` when it names none.

    ISA-Tab pairs every accession with the ``Term Source REF`` naming the
    ontology it belongs to, and a reader resolves the accession through that
    source. No ISA-shaped profile stores the source as its own field, but an
    accession states it: ``PATO:0000461`` and the OBO PURL
    ``http://purl.obolibrary.org/obo/OBI_0500020`` both name their ontology in
    the identifier. Reading it back is what lets the export declare the sources
    it actually uses rather than shipping an empty section.
    """
    if accession in (None, ""):
        return ""
    tail = str(accession).rstrip("/").rsplit("/", 1)[-1]
    for separator in (":", "_"):
        prefix, found, rest = tail.partition(separator)
        if found and rest and prefix.isalpha():
            return prefix.upper()
    return ""


def _ontology_source_section(sources: list[str]) -> list[list[str]]:
    """Emit ONTOLOGY SOURCE REFERENCE, declaring the sources the export uses.

    A ``Term Source REF`` elsewhere in the archive SHOULD match a name declared
    here, so the section lists every ontology the exported accessions name. The
    file, version and description are left blank: the profile records the
    accession, not the ontology's release.
    """
    return [
        ["ONTOLOGY SOURCE REFERENCE"],
        _row("Term Source Name", list(sources)),
        _row("Term Source File", ["" for _ in sources]),
        _row("Term Source Version", ["" for _ in sources]),
        _row("Term Source Description", ["" for _ in sources]),
    ]


def _annotated(label: str, values: list[Any], accessions: list[Any]) -> list[list[str]]:
    """A term row followed by its ``Term Accession Number``/``Term Source REF``.

    ISA-Tab represents an ontology annotation as three rows, and the
    investigation file orders them term, accession, source (a table file orders
    its columns the other way round -- source, then accession). The two
    qualifying rows are written even when nothing fills them: the specification
    requires the labels, and a reader that finds a term without them cannot tell
    an un-annotated value from a missing one.
    """
    return [
        _row(label, values),
        _row(
            f"{label} Term Accession Number", [_term_source_free(a) for a in accessions]
        ),
        _row(f"{label} Term Source REF", [_term_source(a) for a in accessions]),
    ]


def _term_source_free(accession: Any) -> str:
    """The accession itself, as written."""
    return "" if accession in (None, "") else str(accession)


def _publication_section(
    header: str, prefix: str, pubs: list[dict[str, Any]]
) -> list[list[str]]:
    """Emit a publications section, one column per Publication entity."""
    return [
        [header],
        _row(f"{prefix} PubMed ID", [p.get("pubmed_id") for p in pubs]),
        _row(f"{prefix} Publication DOI", [p.get("doi") for p in pubs]),
        _row(f"{prefix} Publication Author List", [p.get("authors") for p in pubs]),
        _row(f"{prefix} Publication Title", [p.get("title") for p in pubs]),
        *_annotated(
            f"{prefix} Publication Status",
            [p.get("status") for p in pubs],
            [p.get("status_term_accession") for p in pubs],
        ),
    ]


def _contacts_section(
    header: str, prefix: str, people: list[dict[str, Any]]
) -> list[list[str]]:
    """Emit a contacts section, one column per Person entity."""
    return [
        [header],
        _row(f"{prefix} Person Last Name", [p.get("last_name") for p in people]),
        _row(f"{prefix} Person First Name", [p.get("first_name") for p in people]),
        _row(f"{prefix} Person Mid Initials", [p.get("mid_initials") for p in people]),
        _row(f"{prefix} Person Email", [p.get("email") for p in people]),
        _row(f"{prefix} Person Phone", [p.get("phone") for p in people]),
        _row(f"{prefix} Person Fax", [p.get("fax") for p in people]),
        _row(f"{prefix} Person Address", [p.get("address") for p in people]),
        _row(f"{prefix} Person Affiliation", [p.get("affiliation") for p in people]),
        *_annotated(
            f"{prefix} Person Roles",
            [p.get("roles") for p in people],
            [p.get("roles_term_accession") for p in people],
        ),
    ]


def _investigation_section(investigation: dict[str, Any]) -> list[list[str]]:
    """Emit the INVESTIGATION section for the root Investigation entity."""
    return [
        ["INVESTIGATION"],
        _row("Investigation Identifier", [investigation.get("identifier")]),
        _row("Investigation Title", [investigation.get("title")]),
        _row("Investigation Description", [investigation.get("description")]),
        _row("Investigation Submission Date", [investigation.get("submission_date")]),
        _row(
            "Investigation Public Release Date",
            [investigation.get("public_release_date")],
        ),
    ]


def _study_sections(
    study: dict[str, Any],
    factors: list[dict[str, Any]],
    assays: list[dict[str, Any]],
    protocols: list[dict[str, Any]],
    publications: list[dict[str, Any]],
    people: list[dict[str, Any]],
    parameters_by_protocol: dict[str, list[dict[str, Any]]],
) -> list[list[str]]:
    """Emit the per-study labeled sections of the investigation file."""
    descriptors = study.get("study_design_descriptors") or []
    lines = [
        ["STUDY"],
        _row("Study Identifier", [study.get("identifier")]),
        _row("Study Title", [study.get("title")]),
        _row("Study Description", [study.get("description")]),
        _row("Study Submission Date", [study.get("submission_date")]),
        _row("Study Public Release Date", [study.get("public_release_date")]),
        # Consumers locate the study table through this field; without it the
        # emitted s_*.txt files are orphans and the archive is incomplete.
        _row("Study File Name", [study_filename(study)]),
        ["STUDY DESIGN DESCRIPTORS"],
        *_annotated("Study Design Type", descriptors, ["" for _ in descriptors]),
    ]
    lines += _publication_section("STUDY PUBLICATIONS", "Study", publications)
    lines += [
        ["STUDY FACTORS"],
        _row("Study Factor Name", [f.get("name") for f in factors]),
        *_annotated(
            "Study Factor Type",
            [f.get("factor_type") for f in factors],
            [f.get("factor_type_term_accession") for f in factors],
        ),
        ["STUDY ASSAYS"],
        _row("Study Assay File Name", [assay_filename(a) for a in assays]),
        *_annotated(
            "Study Assay Measurement Type",
            [a.get("measurement_type") for a in assays],
            [a.get("measurement_type_term_accession") for a in assays],
        ),
        *_annotated(
            "Study Assay Technology Type",
            [a.get("technology_type") for a in assays],
            [a.get("technology_type_term_accession") for a in assays],
        ),
        _row(
            "Study Assay Technology Platform",
            [a.get("technology_platform") for a in assays],
        ),
        ["STUDY PROTOCOLS"],
        _row("Study Protocol Name", [p.get("name") for p in protocols]),
        *_annotated(
            "Study Protocol Type",
            [p.get("protocol_type") for p in protocols],
            [p.get("protocol_type_term_accession") for p in protocols],
        ),
        _row("Study Protocol Description", [p.get("description") for p in protocols]),
        _row("Study Protocol URI", [p.get("uri") for p in protocols]),
        _row("Study Protocol Version", [p.get("version") for p in protocols]),
        # A protocol's parameters are its own entities; ISA-Tab packs each
        # protocol's into one semicolon-separated cell. Dropping them lost the
        # only record of what the protocol was run with.
        *_annotated(
            "Study Protocol Parameters Name",
            [
                _joined(parameters_by_protocol.get(str(p.get("_node_id")), []), "name")
                for p in protocols
            ],
            ["" for _ in protocols],
        ),
        _row("Study Protocol Components Name", ["" for _ in protocols]),
        *_annotated(
            "Study Protocol Components Type",
            ["" for _ in protocols],
            ["" for _ in protocols],
        ),
    ]
    lines += _contacts_section("STUDY CONTACTS", "Study", people)
    return lines


def _joined(items: list[dict[str, Any]], field: str) -> str:
    """The ``field`` of each item, semicolon-separated as ISA-Tab packs them."""
    return ";".join(str(item.get(field, "")) for item in items)


def _sources_referenced(documents: dict[str, str]) -> list[str]:
    """Every source a ``Term Source REF`` in the archive names, first-seen order.

    Read from what was written rather than re-derived from the entities, so a
    reference the writers emit cannot go undeclared: a separate scan of a few
    entity types missed sources written for qualifiers embedded in a sample.
    """
    seen: list[str] = []

    def note(cell: str) -> None:
        if cell and cell not in seen:
            seen.append(cell)

    for name, text in documents.items():
        rows = read_table(text)
        if name.startswith("i_"):
            for label, *cells in rows:
                if label.endswith("Term Source REF"):
                    for cell in cells:
                        note(cell)
        elif rows:
            header = rows[0]
            columns = [i for i, h in enumerate(header) if h == "Term Source REF"]
            for cells in rows[1:]:
                for i in columns:
                    if i < len(cells):
                        note(cells[i])
    return seen


#: The protocol type ISA-Tab requires the study table's ``Protocol REF`` to name.
_SAMPLE_COLLECTION = "sample collection"


def sample_collection_protocol(protocols: list[dict[str, Any]]) -> str:
    """The name of the study's sample-collection protocol, or ``""``.

    ISA-Tab links a Source to a Sample through a process named in a
    ``Protocol REF`` column, and that protocol MUST be of type ``sample
    collection``. Matching on the declared type rather than position keeps the
    reference honest when a study declares several protocols.
    """
    for protocol in protocols:
        for field in ("protocol_type", "name"):
            if _SAMPLE_COLLECTION in str(protocol.get(field, "")).lower():
                return str(protocol.get("name") or "")
    return ""


#: What each qualifier kind is named by, and which field carries its name.
#: ``Characteristic`` declares ``category``; ``FactorValue`` declares
#: ``factor_name`` in every ISA-shaped profile that ships. Reading ``category``
#: for both produced anonymous ``Factor Value[]`` columns.
_QUALIFIER_KINDS: tuple[tuple[str, str, str], ...] = (
    ("Characteristics", "characteristics", "category"),
    ("Factor Value", "factor_values", "factor_name"),
)


def _sample_qualifiers(
    sample: dict[str, Any],
    children: list[dict[str, Any]] | None = None,
) -> list[tuple[str, str, str, str]]:
    """The sample's ISA-Tab qualified columns as ``(kind, category, value, accession)``.

    Promotes the dedicated ``organism`` / ``organism_part`` fields (which the
    MetaboLights importer recovers from ``Characteristics[Organism]`` /
    ``Characteristics[Organism part]``) back to those standard columns, then
    appends generic ``characteristics`` and ``factor_values`` entries. This is
    the inverse of :func:`metaseed.isatab.reader.read_samples`, so authored
    sample content -- including the required organism -- survives export.

    Args:
        sample: The serialized Sample.
        children: The sample's ``Characteristic`` / ``FactorValue`` child
            entities. A qualifier can be authored either way -- embedded in the
            sample, or as a child node, which is what the MetaboLights importer
            creates -- and an export that read only the embedded lists dropped
            every imported qualifier on the way back out.
    """
    quals: list[tuple[str, str, str, str]] = []
    organism = sample.get("organism")
    if organism:
        term = sample.get("organism_term")
        accession = term.get("term_accession", "") if isinstance(term, dict) else ""
        quals.append(("Characteristics", "Organism", str(organism), str(accession)))
    organism_part = sample.get("organism_part")
    if organism_part:
        quals.append(("Characteristics", "Organism part", str(organism_part), ""))
    by_kind: dict[str, list[dict[str, Any]]] = {"Characteristic": [], "FactorValue": []}
    for child in children or []:
        entity_type = str(child.get("_type", ""))
        if entity_type in by_kind:
            by_kind[entity_type].append(child)

    for kind, key, name_field in _QUALIFIER_KINDS:
        embedded = [i for i in (sample.get(key) or []) if isinstance(i, dict)]
        nested = by_kind[
            "Characteristic" if key == "characteristics" else "FactorValue"
        ]
        quals.extend(
            (
                kind,
                str(item.get(name_field) or item.get("category", "")),
                str(item.get("value", "")),
                str(item.get("term_accession", "")),
            )
            for item in [*embedded, *nested]
        )
    return quals


def _study_file(
    samples: list[dict[str, Any]],
    children_by_sample: dict[str, list[dict[str, Any]]] | None = None,
    protocol_ref: str = "",
) -> str:
    """Build a study (``s_*.txt``) file: header row plus one row per Sample.

    Beyond Source/Sample Name, each sample's characteristics and factor values
    become ``Characteristics[...]`` / ``Factor Value[...]`` columns (with a
    trailing ``Term Source REF`` + ``Term Accession Number`` pair when any sample
    supplies an accession). Columns are the union across samples in first-seen
    order so rows stay aligned.
    """
    columns: list[tuple[str, str]] = []  # (kind, category), first-seen order
    has_accession: dict[tuple[str, str], bool] = {}
    per_sample: list[dict[tuple[str, str], tuple[str, str]]] = []
    for sample in samples:
        mapping: dict[tuple[str, str], tuple[str, str]] = {}
        children = (children_by_sample or {}).get(str(sample.get("_node_id")), [])
        for kind, category, value, accession in _sample_qualifiers(sample, children):
            col = (kind, category)
            if col not in has_accession:
                columns.append(col)
                has_accession[col] = False
            if accession:
                has_accession[col] = True
            mapping[col] = (value, accession)
        per_sample.append(mapping)

    # ISA-Tab links the Source to the Sample through a process, named in a
    # Protocol REF column between them; without it the two materials are not
    # connected and the table states no provenance.
    header = ["Source Name", "Protocol REF", "Sample Name"]
    for kind, category in columns:
        header.append(f"{kind}[{category}]")
        if has_accession[(kind, category)]:
            header += ["Term Source REF", "Term Accession Number"]

    rows = [header]
    for sample, mapping in zip(samples, per_sample, strict=True):
        name = sample.get("name") or ""
        cells = [str(name), protocol_ref, str(name)]
        for col in columns:
            value, accession = mapping.get(col, ("", ""))
            cells.append(value)
            if has_accession[col]:
                # The source the accession names, not a blank: the column was
                # always written empty, so a reader had an accession it could
                # not resolve to an ontology.
                cells += [_term_source(accession), accession]
        rows.append(cells)
    return write_table(rows)


def _assay_file(assay: dict[str, Any], data_files: list[dict[str, Any]]) -> str:
    """Build an assay (``a_*.txt``) file: one row per sample, a column per file type.

    A data file goes in a row of its ``sample`` and under the column of its
    ``file_type``, so the material-to-data link and the type round-trip with
    :func:`metaseed.isatab.reader.read_data_files`. A sample with two files of
    one type takes a second row. A file without a sample is written in a row
    with an empty Sample Name: no sample is chosen for it (#766). A file
    without a type is written as a raw data file. The header carries a
    ``Metabolite Assignment File`` column when the assay declares a MAF.

    Args:
        assay: An Assay entity dict.
        data_files: The assay's DataFile entity dicts.

    Returns:
        Tab-delimited text: header plus the data-file rows.
    """
    maf = assay.get("metabolite_assignment_file")
    assay_name = str(assay.get("filename") or assay.get("identifier") or "")

    def type_of(data_file: dict[str, Any]) -> str:
        return str(data_file.get("file_type") or "Raw Data File")

    present = {type_of(f) for f in data_files} or {"Raw Data File"}
    columns = [ft for _word, ft in DATA_FILE_TYPES if ft in present]
    columns += sorted(present - set(columns))

    rows: list[tuple[str, dict[str, str]]] = []
    for data_file in data_files:
        sample = str(data_file.get("sample") or "")
        file_type = type_of(data_file)
        row = next(
            (r for s, r in rows if s == sample and file_type not in r),
            None,
        )
        if row is None:
            row = {}
            rows.append((sample, row))
        row[file_type] = str(data_file.get("filename") or "")

    header = ["Sample Name", "Assay Name", *columns]
    if maf:
        header.append("Metabolite Assignment File")
    table: list[list[str]] = [header]
    for sample, files in rows:
        cells = [sample, assay_name, *(files.get(c, "") for c in columns)]
        if maf:
            cells.append(str(maf))
        table.append(cells)
    return write_table(table)


def _direct_parent_map(client: MetaseedClient) -> dict[str, str]:
    """Map each node id to its direct parent node id, from the dataset tree."""
    parent: dict[str, str] = {}

    def descend(node: Any) -> None:
        for child in node.children:
            parent[child.id] = node.id
            descend(child)

    for root in client.get_tree():
        descend(root)
    return parent


def to_isatab(client: MetaseedClient) -> dict[str, str]:
    """Render an ISA-shaped dataset as ISA-Tab documents.

    Args:
        client: A MetaseedClient bound to an ISA-shaped profile (e.g. ``isa``
            or ``metabolights``).

    Returns:
        Mapping of document name to tab-delimited text: always an
        ``i_Investigation.txt``, plus one ``s_<study>.txt`` per Study and one
        ``a_<assay>.txt`` per Assay.
    """
    entities = client.serialize()["entities"]
    by_type: dict[str, list[dict[str, Any]]] = {}
    for entity in entities:
        by_type.setdefault(entity["_type"], []).append(entity)

    investigations = by_type.get("Investigation", [])
    studies = by_type.get("Study", [])
    people = by_type.get("Person", [])
    publications = by_type.get("Publication", [])
    factors = by_type.get("Factor", [])
    protocols = by_type.get("Protocol", [])
    assays = by_type.get("Assay", [])
    samples = by_type.get("Sample", [])
    data_files = by_type.get("DataFile", [])

    # Each entity's owning study (None = directly under the Investigation), so a
    # multi-study investigation routes factors/protocols/assays/samples and
    # study- vs investigation-level people/publications to the right place
    # instead of duplicating every child into every study.
    owner = _parent_study_map(client)

    def of(items: list[dict[str, Any]], study_id: str | None) -> list[dict[str, Any]]:
        return [e for e in items if owner.get(str(e.get("_node_id"))) == study_id]

    # A ProtocolParameter belongs to the Protocol it hangs from, so its values
    # reach that protocol's column rather than every protocol's.
    parents = _direct_parent_map(client)
    parameters_by_protocol: dict[str, list[dict[str, Any]]] = {}
    for parameter in by_type.get("ProtocolParameter", []):
        protocol_id = parents.get(str(parameter.get("_node_id")))
        if protocol_id:
            parameters_by_protocol.setdefault(protocol_id, []).append(parameter)

    investigation = investigations[0] if investigations else {}
    lines = _investigation_section(investigation)
    lines += _publication_section(
        "INVESTIGATION PUBLICATIONS", "Investigation", of(publications, None)
    )
    lines += _contacts_section(
        "INVESTIGATION CONTACTS", "Investigation", of(people, None)
    )

    for study in studies:
        sid = study.get("_node_id")
        lines += _study_sections(
            study,
            of(factors, sid),
            of(assays, sid),
            of(protocols, sid),
            of(publications, sid),
            of(people, sid),
            parameters_by_protocol,
        )

    documents: dict[str, str] = {"i_Investigation.txt": write_table(lines)}
    direct_parent = _direct_parent_map(client)

    # A qualifier authored as a child node belongs to the sample it hangs from;
    # the importer creates them this way, so the export has to look for both.
    children_by_sample: dict[str, list[dict[str, Any]]] = {}
    for entity_type in ("Characteristic", "FactorValue"):
        for child in by_type.get(entity_type, []):
            parent_id = direct_parent.get(str(child.get("_node_id")))
            if parent_id:
                children_by_sample.setdefault(parent_id, []).append(child)

    for study in studies:
        documents[study_filename(study)] = _study_file(
            of(samples, study.get("_node_id")),
            children_by_sample,
            sample_collection_protocol(of(protocols, study.get("_node_id"))),
        )
    for assay in assays:
        assay_id = str(assay.get("_node_id"))
        assay_data_files = [
            df
            for df in data_files
            if direct_parent.get(str(df.get("_node_id"))) == assay_id
        ]
        documents[assay_filename(assay)] = _assay_file(assay, assay_data_files)

    # Declared last, from the references just written, and placed first as the
    # specification orders the investigation file.
    section = _ontology_source_section(_sources_referenced(documents))
    documents["i_Investigation.txt"] = (
        write_table(section) + documents["i_Investigation.txt"]
    )
    return documents


def _parent_study_map(client: MetaseedClient) -> dict[str, str | None]:
    """Map each entity's node id to the node id of the Study that owns it.

    Entities directly under the Investigation (e.g. investigation-level people
    or publications) map to ``None``. Built from the dataset tree, since the flat
    serialization does not carry parent links.
    """
    owner: dict[str, str | None] = {}

    def descend(node: Any, study_id: str | None) -> None:
        for child in node.children:
            owner[child.id] = study_id
            next_study = child.id if child.entity_type == "Study" else study_id
            descend(child, next_study)

    for root in client.get_tree():
        descend(root, None)
    return owner
