"""What metaseed-hub and the plugins may import beyond ``metaseed.__all__`` (#792).

The public API is ``metaseed.__all__``. An integrator (metaseed-hub) and a
plugin need more: the specification model, the loader, term sources, the DCAT
builders. :data:`DECLARED` names those modules and names; the change policy of
``docs/specification/api-contract.md`` applies to them as to ``__all__``: a
change is recorded in the changelog and a removal is deprecated first.

:data:`PENDING` lists what a consumer imports today that is not meant to stay,
each with the issue that removes the need. Nothing new is added there; a
consumer that needs a name asks for it to be declared.

Both are read by metaseed's own gates (``tests/test_integration_surface.py``)
and, from the installed package, by metaseed-hub's coupling gate, so the
declaration, the documentation and the consumers cannot drift apart.
"""

from __future__ import annotations

DECLARED: dict[str, tuple[str, ...]] = {
    "metaseed.adapters": ("Action", "Plugin"),
    "metaseed.agent.mcp.caller": ("current_request",),
    "metaseed.agent.mcp.server": ("SPEC_BUILDING_INSTRUCTIONS",),
    "metaseed.agent.mcp.spec_drafts": ("DraftEntry", "SpecDraftStore"),
    "metaseed.agent.mcp.tools.spec_builder": ("register_spec_builder_tools",),
    "metaseed.api.client": ("MetaseedClient",),
    "metaseed.availability": ("service_did_not_answer",),
    "metaseed.cli.plugin_host": (
        "ExitCode",
        "ProfileOption",
        "VersionOption",
        "echo_error",
        "echo_success",
        "emit",
        "load_profile_spec",
        "open_dataset",
    ),
    "metaseed.connection": ("PROBE_TIMEOUT", "ConnectionCheck"),
    "metaseed.dcat": (
        "DcatAgent",
        "DcatCatalog",
        "DcatCatalogPage",
        "DcatContactPoint",
        "DcatDataset",
        "PublicationContext",
        "build_published_dataset",
        "spdx_license_uri",
    ),
    "metaseed.dcat.export": ("build_card",),
    "metaseed.dcat.publication": ("origin_url",),
    "metaseed.dcat.resolver": ("build_dcat_dataset_from_entities",),
    "metaseed.dcat.serialize": ("to_jsonld", "to_turtle"),
    "metaseed.facade": ("ProfileFacade",),
    "metaseed.facade.profiles": ("make_package_callable",),
    "metaseed.forms": ("cell_value", "form_value"),
    "metaseed.http_retry": ("request_json", "request_text"),
    "metaseed.isatab": (
        "file_type_of_column",
        "read_data_files",
        "read_metabolites",
        "read_rows",
        "read_samples",
        "read_table",
        "to_isatab",
        "write_table",
    ),
    "metaseed.logging": ("OneLineFormatter",),
    "metaseed.mapping": ("clean", "clean_all"),
    "metaseed.profiles": ("ProfileFactory",),
    "metaseed.provenance": (
        "EBI_TERMS_OF_USE",
        "INSDC_POLICY",
        "creators_from",
        "imported_now",
        "normalize_license",
    ),
    "metaseed.repositories": ("AsyncDatasetRepository",),
    "metaseed.seek": (
        "build_provisioning_plan",
        "client_from_settings",
        "execute_provisioning_plan",
        "provision_profile",
        "sync_dataset_to_seek",
        "target_project_id",
    ),
    "metaseed.seek.provision": ("resolve_cv_ids",),
    "metaseed.seek.templates": ("installed_templates", "to_isa_template_json"),
    "metaseed.services": ("get_ontology_service",),
    "metaseed.services.ontology": ("OntologyServiceError",),
    "metaseed.services.term_check": (
        "SourceCapabilities",
        "TermSource",
        "TermSourceUnavailableError",
        "check_entity_terms",
        "ontology_of",
    ),
    "metaseed.services.terms": ("get_term_source",),
    "metaseed.session.state": ("AppState", "TreeNode"),
    "metaseed.session.spec_builder": ("SpecBuilderState",),
    "metaseed.settings": ("Settings",),
    "metaseed.specs": (
        "compare_specs",
        "content_hash",
        "declared_bump",
        "required_bump",
        "short_hash",
    ),
    "metaseed.specs.builder": (
        "CONSTRAINT_NAMES",
        "FIELD_MARKER_NAMES",
        "RULE_ATTRIBUTE_NAMES",
        "SpecBuilder",
        "normalize_markers",
        "validate_constraint_names",
        "validate_marker_values",
    ),
    "metaseed.specs.documentation": ("DOCUMENTATION_FORMATS", "documentation_file"),
    "metaseed.specs.field_form": ("FieldForm",),
    "metaseed.specs.heading_note": ("heading_note",),
    "metaseed.specs.linkml": ("profile_from_document", "schema_id", "to_linkml_yaml"),
    "metaseed.specs.loader": ("SpecLoadError", "SpecLoader"),
    "metaseed.specs.merge": ("DiffVisualizer", "SpecComparator", "comparison_report"),
    "metaseed.specs.ordering": ("child_entity_types",),
    "metaseed.specs.naming": ("validate_entity_name", "validate_field_name"),
    "metaseed.specs.persistence": ("list_available_templates",),
    "metaseed.specs.schema": (
        "ISA_TAGS",
        "SEEK_ROLES",
        "Constraints",
        "EntityDefSpec",
        "FieldSpec",
        "FieldType",
        "ProfileSpec",
        "SeekEntityConfig",
        "ValidationRuleSpec",
        "applies_to_entity",
        "identifying_field",
    ),
    "metaseed.specs.spec_yaml": ("load_spec_yaml",),
    "metaseed.specs.taxon": (
        "export_values",
        "is_taxon_field",
        "taxon_number",
        "taxon_term",
    ),
    "metaseed.specs.versioning": (
        "HASH_ALGORITHM",
        "PROFILE_VERSION_PATTERN",
        "SHORT_HASH_DIGITS",
        "bump_satisfies",
        "check_profile_version",
        "other_spelling",
        "parse_profile_version",
        "version_sort_key",
    ),
    "metaseed.ui_assets": (
        "STATIC_DIR",
        "TEMPLATES_DIR",
        "stamp_stylesheet",
        "stylesheet_text",
    ),
    "metaseed.validators.base": ("Kind", "ValidationError"),
    "metaseed.validators.cv": ("validate_cv_terms",),
    "metaseed.validators.term_finding": ("term_finding",),
    "metaseed.web.downloads": ("attachment_headers",),
    "metaseed.web.spec_editor": (
        "DraftStore",
        "create_spec_editor_router",
        "editor_url",
        "page_context",
    ),
    "metaseed.web.standards": ("standard_choices",),
    "metaseed.web.tables": (
        "build_inline_tables",
        "field_notes",
        "inline_table",
        "parent_reference_values",
        "stored_rows",
        "table_columns",
        "table_rows",
        "values_table",
    ),
    "metaseed.wording": ("count_of",),
    "metaseed.workbook.export": ("build_workbook_from_client", "workbook_bytes"),
    "metaseed.workbook.reader": ("workbook_to_payload",),
}

PENDING: dict[str, tuple[tuple[str, ...], str]] = {}


def allows(module: str, name: str | None) -> bool:
    """Whether a consumer may import ``name`` from ``module`` (``None``: the module).

    The rule both metaseed's gate and metaseed-hub's coupling gate apply: a
    name in ``metaseed.__all__``, a declared module imported by name, a
    declared name, or a pending one. A module may hold declared names and a
    pending name that moved out of it.
    """
    if module == "metaseed":
        import metaseed

        # ``from metaseed import adapters`` imports a declared module by name.
        return (
            name is None or name in metaseed.__all__ or f"metaseed.{name}" in DECLARED
        )
    if module not in DECLARED and module not in PENDING:
        return False
    pending = PENDING[module][0] if module in PENDING else ()
    return name is None or name in DECLARED.get(module, ()) or name in pending
