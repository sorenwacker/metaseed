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
    "metaseed.api.client": ("MetaseedClient",),
    "metaseed.availability": ("service_did_not_answer",),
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
    "metaseed.seek.templates": ("to_isa_template_json",),
    "metaseed.services": ("get_ontology_service",),
    "metaseed.services.ontology": ("OntologyServiceError",),
    "metaseed.services.term_check": (
        "TermSource",
        "TermSourceUnavailableError",
        "check_entity_terms",
        "ontology_of",
    ),
    "metaseed.services.terms": ("get_term_source",),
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
    "metaseed.specs.linkml": ("profile_from_document", "schema_id", "to_linkml_yaml"),
    "metaseed.specs.loader": ("SpecLoadError", "SpecLoader"),
    "metaseed.specs.merge": ("DiffVisualizer", "SpecComparator"),
    "metaseed.specs.ordering": ("child_entity_types",),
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
        "check_profile_version",
        "other_spelling",
        "parse_profile_version",
        "version_sort_key",
    ),
    "metaseed.validators.base": ("ValidationError",),
    "metaseed.validators.cv": ("validate_cv_terms",),
}

PENDING: dict[str, tuple[tuple[str, ...], str]] = {
    "metaseed.agent.mcp.caller": (
        ("current_request",),
        "the hub's MCP server reads the caller from metaseed's MCP application (#793)",
    ),
    "metaseed.agent.mcp.server": (
        ("SPEC_BUILDING_INSTRUCTIONS",),
        "the hub's MCP server reuses metaseed's server instructions (#793)",
    ),
    "metaseed.agent.mcp.tools.spec_builder": (
        ("_status",),
        "the hub summarises a draft with a private MCP helper (#793)",
    ),
    "metaseed.cli.options": (
        ("ProfileOption", "VersionOption"),
        "a plugin's CLI commands use the core CLI's helpers (#794)",
    ),
    "metaseed.cli.output": (
        ("ExitCode", "echo_error", "echo_success"),
        "a plugin's CLI commands use the core CLI's helpers (#794)",
    ),
    "metaseed.cli.workspace": (
        ("emit", "load_profile_spec", "open_dataset"),
        "a plugin's CLI commands use the core CLI's helpers (#794)",
    ),
    "metaseed.ui": ((), "the hub's boundary module imports the web package (#795)"),
    "metaseed.ui.datasets": (
        ("get_current_dataset_name",),
        "the SEEK page reads the session's open dataset (#795)",
    ),
    "metaseed.ui.routes.explore": (
        ("documentation_download",),
        "the hub serves a web route function; documentation_file is the core's "
        "(hub #402)",
    ),
    "metaseed.ui.services.export": (
        ("build_workbook_from_facade",),
        "re-export for the hub's old path (hub #402)",
    ),
    "metaseed.ui.services.heading_note": (
        ("heading_note",),
        "re-export for the hub's old path (hub #402)",
    ),
    "metaseed.ui.services.import_excel": (
        ("workbook_to_payload",),
        "re-export for the hub's old path (hub #402)",
    ),
    "metaseed.ui.state": (
        ("AppState", "TreeNode"),
        "the session layer the hub and the SEEK page share (#795)",
    ),
}
