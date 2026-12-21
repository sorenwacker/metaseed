"""MCP tools for authoring profile specifications.

These tools expose the shared :class:`~metaseed.specs.builder.SpecBuilder` over
MCP. They edit drafts kept in a store the host supplies
(:class:`~metaseed.agent.mcp.spec_drafts.SpecDraftStore`, ADR 011), addressed by
name: metaseed's MCP server keeps them in the session, metaseed-hub in the
caller's account. Entities, fields and rules are addressed by name too.

See `docs/api/spec-builder-mcp.md`.
"""

from __future__ import annotations

import copy
import json
from typing import TYPE_CHECKING, Any

from metaseed.specs.builder import (
    RULE_ATTRIBUTE_NAMES,
    SpecBuilder,
    normalize_markers,
    validate_constraint_names,
    validate_marker_values,
)
from metaseed.specs.schema import Constraints

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractAsyncContextManager

    from mcp.server.fastmcp import FastMCP

    from metaseed.agent.mcp.spec_drafts import SpecDraftStore
    from metaseed.specs.schema import ProfileSpec

    OpenStore = Callable[[], AbstractAsyncContextManager[SpecDraftStore]]


def _export(spec: ProfileSpec, format: str, output_path: str | None) -> str:
    """Render ``spec`` as documentation and return the tool's result.

    Raises:
        ValueError: For an unknown format or an output path that exists.
    """
    import base64
    from pathlib import Path

    from metaseed.specs.documentation import documentation_file, write_documentation

    if output_path is not None:
        target = Path(output_path).expanduser()
        size = write_documentation(spec, format, target)
        return json.dumps(
            {"path": str(target), "format": format, "bytes": size}, indent=2
        )
    file = documentation_file(spec, format)
    if file.is_text:
        return file.content.decode()
    return json.dumps(
        {
            "filename": file.filename,
            "media_type": file.media_type,
            "encoding": "base64",
            "content": base64.b64encode(file.content).decode("ascii"),
        }
    )


def _comparison_payload(
    profile: str, released: ProfileSpec, draft: ProfileSpec
) -> dict[str, Any]:
    """Render a draft-versus-release comparison as the tool's JSON result.

    Raises:
        ValueError: If either version is not ``MAJOR.MINOR[.PATCH]``.
    """
    from metaseed.specs.compare import compare_specs
    from metaseed.specs.versioning import bump_satisfies, declared_bump

    comparison = compare_specs(released, draft)
    declared = declared_bump(released.version, draft.version)
    return {
        "old": {
            "profile": profile,
            "version": released.version,
            "content_hash": released.short_hash,
        },
        "new": {"version": draft.version, "content_hash": draft.short_hash},
        "required_bump": comparison.required_bump,
        "declared_bump": declared,
        "bump_satisfied": bump_satisfies(declared, comparison.required_bump),
        "breaking": [change.to_dict() for change in comparison.breaking],
        "compatible": [change.to_dict() for change in comparison.compatible],
    }


def _rule_attributes(arguments: dict[str, Any]) -> dict[str, Any]:
    """The rule attributes among a tool's arguments.

    Read off the tool's own locals against :data:`RULE_ATTRIBUTE_NAMES` rather
    than listed a third time: a key added to the rule format then reaches both
    tools by adding one parameter, and the gate test fails until it does.
    """
    return {name: arguments[name] for name in RULE_ATTRIBUTE_NAMES if name in arguments}


def _clean(attrs: dict[str, Any]) -> dict[str, Any]:
    """Drop keys whose value is None so 'unset' arguments leave fields unchanged."""
    return {key: value for key, value in attrs.items() if value is not None}


def _constraints(
    pattern: str | None,
    min_length: int | None,
    max_length: int | None,
    minimum: float | None,
    maximum: float | None,
    min_items: int | None,
    max_items: int | None,
    enum: list[str] | None,
) -> Constraints | None:
    """Build a Constraints object, or None if no constraint is supplied."""
    values = _clean(
        {
            "pattern": pattern,
            "min_length": min_length,
            "max_length": max_length,
            "minimum": minimum,
            "maximum": maximum,
            "min_items": min_items,
            "max_items": max_items,
            "enum": enum,
        }
    )
    return Constraints(**values) if values else None


def _markers(
    *,
    codename: str | None,
    ontologies: list[str] | None,
    within: str | None,
    unique_within: str | None,
    reference_scope: str | None,
    dcat: str | None,
    owns: bool | None,
    is_identifier: bool | None,
    is_label: bool | None,
    example: str | None,
    options: list[str] | None,
    unit: str | None,
    label: str | None,
    tier: str | None,
    isa_tag: str | None,
    seek_attribute_type: str | None,
    seek_controlled_vocab: str | None,
    seek_cv_free_text: bool | None,
    seek_isa_only: bool | None,
) -> dict[str, Any]:
    """Collect the field markers both field tools accept.

    The parameter list is the tools' marker signature written once. It is checked
    against :data:`~metaseed.specs.builder.FIELD_MARKER_NAMES` by a test, so a
    marker added to ``FieldSpec`` cannot quietly stay unreachable here.

    Returns:
        The markers to assign: omitted ones dropped, explicitly emptied ones
        mapped to None. See
        :func:`~metaseed.specs.builder.normalize_markers`.
    """
    return normalize_markers(
        {
            "codename": codename,
            "ontologies": ontologies,
            "within": within,
            "unique_within": unique_within,
            "reference_scope": reference_scope,
            "dcat": dcat,
            "owns": owns,
            "is_identifier": is_identifier,
            "is_label": is_label,
            "example": example,
            "options": options,
            "unit": unit,
            "label": label,
            "tier": tier,
            "isa_tag": isa_tag,
            "seek_attribute_type": seek_attribute_type,
            "seek_controlled_vocab": seek_controlled_vocab,
            "seek_cv_free_text": seek_cv_free_text,
            "seek_isa_only": seek_isa_only,
        }
    )


def _check_export_source(draft: str, profile: str, version: str) -> None:
    """Refuse an export that names neither or both sources, or no version.

    Raises:
        ValueError: Saying what to name instead.
    """
    if bool(draft) == bool(profile):
        raise ValueError("Name either a draft, or a profile and its version.")
    if profile and not version:
        raise ValueError(f"Give the version of {profile} to export.")


def _error(exc: ValueError) -> str:
    return json.dumps({"error": str(exc)})


def _reply(address: str, builder: SpecBuilder) -> str:
    """A new draft's or an edit's result: the address, the summary and the issues."""
    return json.dumps(
        {"draft": address, **builder.summary(), "issues": builder.validate()},
        indent=2,
    )


_EXPORT_DESCRIPTION = """\
Export a specification as documentation: ``markdown``, ``xlsx`` or ``csv``.

The same documentation the web spec builder and profile explorer download. \
Name either a draft, or a profile and its version. Markdown and CSV come back \
as text, a workbook as JSON with the base64 content."""

_EXPORT_TO_FILE = """

With ``output_path`` the file is written there instead, on the machine this \
server runs on, never over an existing file."""


_FIELD_ATTRIBUTE_ARGS = """\
    field_type: One of string, integer, float, boolean, date, datetime, uri,
        ontology_term, list, entity.
    required: Whether a valid dataset must supply it.
    description: What the field records.
    items: For list and entity fields, the child entity type the field nests:
        the link that makes the child reachable.
    ontology_term: An ontology term identifying the field.
    reference: A cross-reference target, as "Entity.field".
    parent_ref: The parent-reference field this one answers.
    pattern: A regular expression a string value must match.
    min_length: The shortest a string value may be.
    max_length: The longest a string value may be.
    minimum: The smallest a numeric value may be.
    maximum: The largest a numeric value may be.
    min_items: The fewest entries a list may hold.
    max_items: The most entries a list may hold.
    enum: The values allowed; the one way to restrict a field to a list.
"""

_MARKER_ARGS = """\
    codename: A short machine name the field is also known by.
    ontologies: The ontologies a term for this field may come from.
    within: An ontology term whose descendants are the values the field
        takes, e.g. "CO_715:0000006".
    unique_within: The entity type the field's value is unique within.
    reference_scope: Whether the field's reference must resolve in the
        dataset (the default) or may name a record held elsewhere
        ("external"), such as a GBIF taxon.
    dcat: The DCAT property the field maps onto.
    owns: Whether the referenced entity is contained by this one.
    is_identifier: Whether the field identifies the entity, overriding the
        positional convention.
    is_label: Whether the field labels the entity in listings.
    example: An example value, shown to whoever fills the field in.
    options: Suggested values, which forms offer and nothing enforces (#776).
    unit: The unit the value is measured in.
    label: The human-readable name shown for the field.
    tier: How strongly the field is expected: required, recommended or
        optional.
    isa_tag: The ISA tag the field carries into a SEEK Sample Type attribute.
    seek_attribute_type: The SEEK attribute type the field maps to, for an
        entity bound to an installed ISA Template.
    seek_controlled_vocab: The SEEK controlled vocabulary the attribute draws
        its values from.
    seek_cv_free_text: Whether that controlled vocabulary also accepts free
        text.
    seek_isa_only: Whether the field reaches SEEK only inside the ISA-JSON
        export, because SEEK's record has no attribute for it.
"""

_ADD_FIELD_DESCRIPTION = (
    """\
Add a field to an entity of a draft.

A list or entity field whose items names an entity nests it, and creates the
parent's identifier and the child's back-reference. A marker left unset is
left out of the specification.

Args:
    draft: The draft's address.
    entity: The entity to add the field to.
    field: The field's name.
"""
    + _FIELD_ATTRIBUTE_ARGS
    + _MARKER_ARGS
)

_UPDATE_FIELD_DESCRIPTION = (
    """\
Update a field in place. Unset arguments keep their current value.

Constraints merge: a supplied constraint overwrites that one value and leaves
the field's other constraints intact. Because an omitted argument means
"unchanged", removal needs clear. Naming a constraint in both clear and an
argument is an error; clearing the last constraint drops the block. A marker
is assigned whole and needs no clear: pass false, "" or [] to unset one. A
list marker is replaced, not merged.

Args:
    draft: The draft's address.
    entity: The entity the field belongs to.
    field_name: The field to change.
"""
    + _FIELD_ATTRIBUTE_ARGS
    + _MARKER_ARGS
    + """\
    clear: Constraint names to unset: pattern, min_length, max_length,
        minimum, maximum, min_items, max_items, enum.
"""
)


def register_spec_builder_tools(  # noqa: C901 - a registrar: its count is the sum of the handlers it defines
    mcp: FastMCP, open_store: OpenStore, *, local_files: bool = False
) -> None:
    """Register the spec-builder tools with an MCP server.

    Args:
        mcp: FastMCP server instance.
        open_store: Returns, for the call being served, an async context
            manager yielding that caller's draft store.
        local_files: Whether the tools may write files on the machine the
            server runs on: ``spec_export`` then takes ``output_path`` and
            ``spec_save`` is registered. Only a single-user local server sets it.
    """

    async def edit(draft: str, change: Callable[[SpecBuilder], object]) -> str:
        """Apply one change to a copy of ``draft`` and commit it if it succeeds."""
        try:
            async with open_store() as store:
                builder = await store.open(draft)
                change(builder)
                address = await store.commit(draft, builder)
        except ValueError as exc:
            return _error(exc)
        return _reply(address, builder)

    async def start(
        store: SpecDraftStore,
        builder: SpecBuilder,
        name: str = "",
        template_source: tuple[str, str] | None = None,
    ) -> str:
        """Store ``builder``'s specification as a new draft, under ``name`` if given.

        A draft's name is its specification's name, so a name given here
        renames the specification.
        """
        if name and name != builder.spec.name:
            builder.set_metadata(name=name)
        address = await store.create(
            builder.spec.name, builder.spec, template_source=template_source
        )
        return _reply(address, builder)

    async def read(draft: str) -> SpecBuilder:
        """A builder over ``draft``, for a tool that changes nothing."""
        async with open_store() as store:
            return await store.open(draft)

    # ------------------------------------------------------------------
    # Drafts
    # ------------------------------------------------------------------
    @mcp.tool()
    async def spec_create(
        name: str,
        version: str,
        display_name: str | None = None,
        description: str = "",
        ontology: str | None = None,
    ) -> str:
        """Start a new empty profile draft named ``name``."""
        try:
            builder = SpecBuilder.empty(
                name,
                version,
                display_name=display_name,
                description=description,
                ontology=ontology,
            )
            async with open_store() as store:
                return await start(store, builder)
        except ValueError as exc:
            return _error(exc)

    @mcp.tool()
    async def spec_clone(profile: str, version: str, name: str = "") -> str:
        """Start a draft from a profile, named ``name`` or the profile's own name.

        Any profile ``list_profiles`` offers: a built-in or saved one, and on a
        hub also a published specification.
        """
        try:
            async with open_store() as store:
                source = await store.profile(profile, version)
                # A copy: a loader hands every caller the same parsed profile.
                builder = SpecBuilder.from_spec(copy.deepcopy(source))
                return await start(store, builder, name, (profile, version))
        except ValueError as exc:
            return _error(exc)

    @mcp.tool()
    async def spec_import_yaml(yaml_text: str, name: str = "") -> str:
        """Start a draft from a YAML document, metaseed's format or a LinkML schema.

        Named ``name``, or the document's own name.
        """
        try:
            builder = SpecBuilder.from_yaml(yaml_text)
            async with open_store() as store:
                return await start(store, builder, name)
        except ValueError as exc:
            return _error(exc)

    @mcp.tool()
    async def list_spec_drafts() -> str:
        """List the drafts in progress, each with the address the tools take."""
        async with open_store() as store:
            entries = await store.drafts()
        return json.dumps(
            [
                {"draft": entry.address, "name": entry.name, "version": entry.version}
                for entry in entries
            ]
        )

    @mcp.tool()
    async def spec_delete_draft(draft: str) -> str:
        """Discard a draft. Nothing restores it."""
        try:
            async with open_store() as store:
                await store.delete(draft)
        except ValueError as exc:
            return _error(exc)
        return json.dumps({"deleted": draft})

    @mcp.tool()
    async def spec_status(draft: str) -> str:
        """Summarize a draft (name, version, root, entities, rules)."""
        try:
            builder = await read(draft)
        except ValueError as exc:
            return _error(exc)
        return json.dumps({"draft": draft, **builder.summary()}, indent=2)

    @mcp.tool()
    async def spec_preview_yaml(draft: str) -> str:
        """Return a draft serialized to YAML."""
        try:
            builder = await read(draft)
        except ValueError as exc:
            return _error(exc)
        return builder.to_yaml()

    async def export(
        format: str, draft: str, profile: str, version: str, output_path: str | None
    ) -> str:
        try:
            _check_export_source(draft, profile, version)
            if draft:
                spec = (await read(draft)).spec
            else:
                async with open_store() as store:
                    spec = await store.profile(profile, version)
            return _export(spec, format, output_path)
        except ValueError as exc:
            return _error(exc)

    if local_files:

        @mcp.tool(name="spec_export", description=_EXPORT_DESCRIPTION + _EXPORT_TO_FILE)
        async def spec_export_to_file(
            format: str,
            draft: str = "",
            profile: str = "",
            version: str = "",
            output_path: str | None = None,
        ) -> str:
            return await export(format, draft, profile, version, output_path)

        @mcp.tool()
        async def spec_save(draft: str, name: str | None = None) -> str:
            """Persist a draft to the user specs directory."""
            from metaseed.specs.persistence import save_spec

            try:
                path = save_spec((await read(draft)).spec, name)
            except ValueError as exc:
                return _error(exc)
            return json.dumps({"status": "saved", "path": str(path)}, indent=2)

    else:

        @mcp.tool(name="spec_export", description=_EXPORT_DESCRIPTION)
        async def spec_export(
            format: str, draft: str = "", profile: str = "", version: str = ""
        ) -> str:
            return await export(format, draft, profile, version, None)

    @mcp.tool()
    async def spec_validate(draft: str) -> str:
        """Validate a draft via a full model build; returns issues and warnings.

        `issues` are defects that make the spec invalid; `warnings` are advisory
        (e.g. an entity whose identifier is inferred onto an optional free-text
        field) and never affect `valid`.
        """
        try:
            builder = await read(draft)
        except ValueError as exc:
            return _error(exc)
        issues = builder.validate()
        return json.dumps(
            {
                "draft": draft,
                "valid": not issues,
                "issues": issues,
                "warnings": builder.warnings(),
            },
            indent=2,
        )

    @mcp.tool()
    async def spec_compare(draft: str, profile: str, version: str) -> str:
        """Compare a draft against a released version; report the required bump."""
        try:
            async with open_store() as store:
                builder = await store.open(draft)
                released = await store.profile(profile, version)
            payload = _comparison_payload(profile, released, builder.spec)
        except ValueError as exc:
            return _error(exc)
        return json.dumps(payload, indent=2)

    # ------------------------------------------------------------------
    # Profile metadata
    # ------------------------------------------------------------------
    @mcp.tool()
    async def spec_set_metadata(
        draft: str,
        name: str | None = None,
        version: str | None = None,
        display_name: str | None = None,
        description: str | None = None,
        ontology: str | None = None,
    ) -> str:
        """Update profile-level fields. Unset arguments are left unchanged.

        A new name moves the draft to that name; the reply's `draft` is its
        address afterwards.
        """
        values = _clean(
            {
                "name": name,
                "version": version,
                "display_name": display_name,
                "description": description,
                "ontology": ontology,
            }
        )
        return await edit(draft, lambda builder: builder.set_metadata(**values))

    @mcp.tool()
    async def spec_set_root_entity(draft: str, entity: str) -> str:
        """Set the root entity (must already exist)."""
        return await edit(draft, lambda builder: builder.set_root_entity(entity))

    # ------------------------------------------------------------------
    # Entities
    # ------------------------------------------------------------------
    @mcp.tool()
    async def spec_add_entity(
        draft: str, entity: str, description: str = "", ontology_term: str | None = None
    ) -> str:
        """Add an entity to a draft."""
        return await edit(
            draft,
            lambda builder: builder.add_entity(
                entity, description=description, ontology_term=ontology_term
            ),
        )

    @mcp.tool()
    async def spec_update_entity(
        draft: str,
        entity: str,
        description: str | None = None,
        ontology_term: str | None = None,
    ) -> str:
        """Update an entity's description and/or ontology term."""
        return await edit(
            draft,
            lambda builder: builder.update_entity(
                entity, description=description, ontology_term=ontology_term
            ),
        )

    @mcp.tool()
    async def spec_rename_entity(draft: str, old_name: str, new_name: str) -> str:
        """Rename an entity, cascading every reference to it."""
        return await edit(
            draft, lambda builder: builder.rename_entity(old_name, new_name)
        )

    @mcp.tool()
    async def spec_delete_entity(draft: str, entity: str) -> str:
        """Delete an entity from a draft."""
        return await edit(draft, lambda builder: builder.delete_entity(entity))

    # ------------------------------------------------------------------
    # Fields
    # ------------------------------------------------------------------
    @mcp.tool(description=_ADD_FIELD_DESCRIPTION)
    async def spec_add_field(
        draft: str,
        entity: str,
        field: str,
        field_type: str,
        required: bool = False,
        description: str = "",
        items: str | None = None,
        ontology_term: str | None = None,
        reference: str | None = None,
        parent_ref: str | None = None,
        pattern: str | None = None,
        min_length: int | None = None,
        max_length: int | None = None,
        minimum: float | None = None,
        maximum: float | None = None,
        min_items: int | None = None,
        max_items: int | None = None,
        enum: list[str] | None = None,
        codename: str | None = None,
        ontologies: list[str] | None = None,
        unique_within: str | None = None,
        reference_scope: str | None = None,
        dcat: str | None = None,
        owns: bool | None = None,
        is_identifier: bool | None = None,
        is_label: bool | None = None,
        within: str | None = None,
        example: str | None = None,
        options: list[str] | None = None,
        unit: str | None = None,
        label: str | None = None,
        tier: str | None = None,
        isa_tag: str | None = None,
        seek_attribute_type: str | None = None,
        seek_controlled_vocab: str | None = None,
        seek_cv_free_text: bool | None = None,
        seek_isa_only: bool | None = None,
    ) -> str:
        """Add a field; ``_ADD_FIELD_DESCRIPTION`` documents the arguments."""
        markers = _markers(
            codename=codename,
            ontologies=ontologies,
            unique_within=unique_within,
            reference_scope=reference_scope,
            dcat=dcat,
            owns=owns,
            is_identifier=is_identifier,
            is_label=is_label,
            within=within,
            example=example,
            options=options,
            unit=unit,
            label=label,
            tier=tier,
            isa_tag=isa_tag,
            seek_attribute_type=seek_attribute_type,
            seek_controlled_vocab=seek_controlled_vocab,
            seek_cv_free_text=seek_cv_free_text,
            seek_isa_only=seek_isa_only,
        )
        marker_error = validate_marker_values(markers)
        if marker_error:
            return json.dumps({"error": marker_error})
        try:
            constraints = _constraints(
                pattern,
                min_length,
                max_length,
                minimum,
                maximum,
                min_items,
                max_items,
                enum,
            )
        except ValueError as exc:
            return _error(exc)
        attributes = _clean(
            {
                "items": items,
                "ontology_term": ontology_term,
                "reference": reference,
                "parent_ref": parent_ref,
                "constraints": constraints,
            }
        )
        return await edit(
            draft,
            lambda builder: builder.add_field(
                entity,
                field,
                field_type,
                required=required,
                description=description,
                **attributes,
                # On a new field an emptied marker and an omitted one are the
                # same request, so the Nones are dropped rather than assigned.
                **_clean(markers),
            ),
        )

    @mcp.tool(description=_UPDATE_FIELD_DESCRIPTION)
    async def spec_update_field(
        draft: str,
        entity: str,
        field_name: str,
        field_type: str | None = None,
        required: bool | None = None,
        description: str | None = None,
        items: str | None = None,
        ontology_term: str | None = None,
        reference: str | None = None,
        parent_ref: str | None = None,
        pattern: str | None = None,
        min_length: int | None = None,
        max_length: int | None = None,
        minimum: float | None = None,
        maximum: float | None = None,
        min_items: int | None = None,
        max_items: int | None = None,
        enum: list[str] | None = None,
        codename: str | None = None,
        ontologies: list[str] | None = None,
        unique_within: str | None = None,
        reference_scope: str | None = None,
        dcat: str | None = None,
        owns: bool | None = None,
        is_identifier: bool | None = None,
        is_label: bool | None = None,
        within: str | None = None,
        example: str | None = None,
        options: list[str] | None = None,
        unit: str | None = None,
        label: str | None = None,
        tier: str | None = None,
        isa_tag: str | None = None,
        seek_attribute_type: str | None = None,
        seek_controlled_vocab: str | None = None,
        seek_cv_free_text: bool | None = None,
        seek_isa_only: bool | None = None,
        clear: list[str] | None = None,
    ) -> str:
        """Update a field; ``_UPDATE_FIELD_DESCRIPTION`` documents the arguments."""
        constraint_values = _clean(
            {
                "pattern": pattern,
                "min_length": min_length,
                "max_length": max_length,
                "minimum": minimum,
                "maximum": maximum,
                "min_items": min_items,
                "max_items": max_items,
                "enum": enum,
            }
        )
        markers = _markers(
            codename=codename,
            ontologies=ontologies,
            unique_within=unique_within,
            reference_scope=reference_scope,
            dcat=dcat,
            owns=owns,
            is_identifier=is_identifier,
            is_label=is_label,
            within=within,
            example=example,
            options=options,
            unit=unit,
            label=label,
            tier=tier,
            isa_tag=isa_tag,
            seek_attribute_type=seek_attribute_type,
            seek_controlled_vocab=seek_controlled_vocab,
            seek_cv_free_text=seek_cv_free_text,
            seek_isa_only=seek_isa_only,
        )
        # Checked first so the error names the bad argument.
        name_error = validate_constraint_names(clear or ()) or validate_marker_values(
            markers
        )
        if name_error:
            return json.dumps({"error": name_error})
        attributes = _clean(
            {
                "type": field_type,
                "required": required,
                "description": description,
                "items": items,
                "ontology_term": ontology_term,
                "reference": reference,
                "parent_ref": parent_ref,
            }
        )

        def change(builder: SpecBuilder) -> None:
            # Both steps run on the store's copy, which is committed only when
            # both succeed, so a constraint error leaves nothing half-applied.
            # The markers are not _clean'd: a normalized None is an explicit "unset".
            builder.update_field(entity, field_name, **attributes, **markers)
            if constraint_values or clear:
                builder.update_field_constraints(
                    entity, field_name, clear=clear or (), **constraint_values
                )

        return await edit(draft, change)

    @mcp.tool()
    async def spec_delete_field(draft: str, entity: str, field_name: str) -> str:
        """Delete a field by name."""
        return await edit(
            draft, lambda builder: builder.delete_field(entity, field_name)
        )

    @mcp.tool()
    async def spec_move_field(
        draft: str, entity: str, field_name: str, direction: str
    ) -> str:
        """Reorder a field one position 'up' or 'down'."""
        return await edit(
            draft, lambda builder: builder.move_field(entity, field_name, direction)
        )

    # ------------------------------------------------------------------
    # Validation rules
    # ------------------------------------------------------------------
    @mcp.tool()
    async def spec_add_rule(
        draft: str,
        name: str,
        type: str | None = None,
        description: str | None = None,
        message: str | None = None,
        applies_to: str | list[str] | None = None,
        field: str | None = None,
        condition: str | None = None,
        pattern: str | None = None,
        minimum: float | None = None,
        maximum: float | None = None,
        enum: list[str] | None = None,
        reference: str | None = None,
        unique_within: str | None = None,
        min_items: int | None = None,
        max_items: int | None = None,
        lat_field: str | None = None,
        lon_field: str | None = None,
        start_field: str | None = None,
        end_field: str | None = None,
        where: dict[str, Any] | None = None,
        when: dict[str, Any] | None = None,
        require: list[str] | None = None,
    ) -> str:
        """Add a validation rule to a draft.

        Every attribute of the rule format is settable here. `where` is a
        predicate selecting which items a cardinality rule counts, written as a
        mapping: `{"field": "is_display_column", "op": "==", "value": true}`, or
        a group `{"all": [...]}` / `{"any": [...]}` / `{"not": {...}}`.
        Operators: ==, !=, in, not_in, >, >=, <, <=, is_set, is_not_set.

        `when` is the same shape and makes a requirement depend on a value:
        with `require=["cv_terms"]` it demands those fields of any record the
        predicate selects. It replaces `condition`, which only tests whether a
        field is present; a rule setting both is rejected at load.
        """
        attributes = _clean(_rule_attributes(locals()))
        return await edit(draft, lambda builder: builder.add_rule(name, **attributes))

    @mcp.tool()
    async def spec_update_rule(
        draft: str,
        rule_name: str,
        type: str | None = None,
        description: str | None = None,
        message: str | None = None,
        applies_to: str | list[str] | None = None,
        field: str | None = None,
        condition: str | None = None,
        pattern: str | None = None,
        minimum: float | None = None,
        maximum: float | None = None,
        enum: list[str] | None = None,
        reference: str | None = None,
        unique_within: str | None = None,
        min_items: int | None = None,
        max_items: int | None = None,
        lat_field: str | None = None,
        lon_field: str | None = None,
        start_field: str | None = None,
        end_field: str | None = None,
        where: dict[str, Any] | None = None,
        when: dict[str, Any] | None = None,
        require: list[str] | None = None,
    ) -> str:
        """Update a validation rule in place. Only supplied attributes change.

        See `spec_add_rule` for the shape of `where`.
        """
        attributes = _clean(_rule_attributes(locals()))
        return await edit(
            draft, lambda builder: builder.update_rule(rule_name, **attributes)
        )

    @mcp.tool()
    async def spec_delete_rule(draft: str, rule_name: str) -> str:
        """Delete a validation rule by name."""
        return await edit(draft, lambda builder: builder.delete_rule(rule_name))
