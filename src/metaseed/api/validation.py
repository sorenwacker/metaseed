"""Validation mixin for MetaseedClient.

Provides methods for validating entities.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Self

from metaseed.api.base import InstanceDataMixin
from metaseed.api.errors import EntityNotFoundError
from metaseed.api.schema import ValidationIssue, ValidationResult

if TYPE_CHECKING:
    from metaseed.adapters import AdapterSwitch
    from metaseed.engine import EntityGraph
    from metaseed.services.term_check import TermSource
    from metaseed.validators.base import ValidationError


def profile_check_findings(
    client: Any,
    *,
    enabled: AdapterSwitch | None,
    service: TermSource | None,
) -> list[ValidationError]:
    """What the checks plugins add for the client's profile report.

    A plugin declares them as ``validate`` actions, such as PRIDE's
    ProteomeXchange submission rules and the PRIDE and MetaboLights CV-term
    lookups. ``MetaseedClient.validate()`` and ``metaseed validate <file>`` run
    them through this function and nothing else looks them up, so every host
    reports the same findings (#825). Each runs through
    :func:`metaseed.adapters.run_check`.

    Args:
        client: The ``MetaseedClient`` holding the records to check.
        enabled: The host's adapter switch; ``None`` runs the checks of every
            installed plugin.
        service: Where a CV-term check looks its accessions up; ``None`` uses
            the configured term sources.

    Returns:
        The findings of every check; a term no source could be asked about is
        one of kind ``not_checked``.
    """
    from metaseed.adapters import actions_for_profile, run_check

    return [
        finding
        for action in actions_for_profile(
            client.profile, kind="validate", enabled=enabled
        )
        for finding in run_check(action, client, service=service)
    ]


def document_check_findings(
    records: list[tuple[dict[str, Any], str]],
    profile: str,
    version: str,
    *,
    enabled: AdapterSwitch | None,
    service: TermSource | None,
) -> list[ValidationError]:
    """The plugin checks over records read from files, as one dataset.

    ``metaseed check`` reads a document or a directory with
    ``DatasetValidator``, which has no client for the checks to run on. The
    records it read (``DatasetValidationResult.records``) are loaded into one
    client here and checked by :func:`profile_check_findings` (#830).

    Args:
        records: ``(document, entity_type)`` per file, children nested.
        profile: The profile the records are checked against.
        version: Its version.
        enabled: The host's adapter switch; ``None`` runs every plugin's checks.
        service: Where a CV-term check looks its accessions up; ``None`` uses
            the configured term sources.

    Returns:
        The findings, a term no source could be asked about as ``not_checked``.
    """
    from metaseed.api.client import MetaseedClient

    client = MetaseedClient(profile, version)
    for document, entity_type in records:
        client.load_nested(document, entity_type)
    return profile_check_findings(client, enabled=enabled, service=service)


class ValidationMixin(InstanceDataMixin):
    """Mixin providing validation capabilities for MetaseedClient."""

    _graph: EntityGraph

    def _data_with_children(self: Self, node: Any) -> dict[str, Any]:
        """Return a node's data with its child nodes embedded in nested fields.

        The client stores children as sibling nodes, so a parent's nested list
        field is empty on its own instance even when children exist. List
        cardinality rules (``min_items``/``max_items``) would then always report
        the parent as invalid. Re-attaching each child into the matching nested
        field lets those rules validate against the real subtree, while the
        child's own content is still validated when the traversal reaches it.

        Which field a child goes into is decided in one place,
        :func:`metaseed.engine.children.field_holding`, shared with the MCP
        tool and the web application so all three count the same records.

        Args:
            node: The entity node whose data to reconstruct.

        Returns:
            The node's JSON data dict, with children embedded in nested fields.
        """
        from metaseed.engine.children import data_with_children

        return data_with_children(node, self._graph)

    def _nested_document(self: Self, node: Any) -> dict[str, Any]:
        """A node's data with its whole subtree embedded, each record naming its node.

        The document ``check`` reads from a file, built from the store: children
        sit in the fields that hold them (ADR 006) at every depth, and every
        record carries ``_node_id`` so the dataset-level passes can say which
        node an error belongs to. Built once per root for those passes;
        :meth:`_data_with_children` stays one level deep for the per-entity ones.

        Args:
            node: The root of the subtree.

        Returns:
            The nested JSON document.
        """
        data = self._get_instance_data(node.instance)
        data["_node_id"] = node.id
        from metaseed.engine.children import field_holding

        helper = self._graph.get_helper(node.entity_type)
        for child in node.children:
            target_field = field_holding(child, helper)
            if target_field is None:
                continue
            child_data = self._nested_document(child)
            existing = data.get(target_field)
            if isinstance(existing, list):
                existing.append(child_data)
            else:
                data[target_field] = child_data
        return data

    def _supplied_specs(self: Self, entity_type: str) -> dict[str, Any]:
        """The specs this client was composed with, for the validator to use.

        Empty for a client built by profile name, which leaves the validator
        resolving as before. A client built from a supplied spec has no profile
        on disk to resolve, so passing what it holds is the only way its
        entities can be validated at all rather than reported unknown.
        """
        profile_spec = self._graph.profile_spec
        if profile_spec is None:
            return {}
        helper = self._graph.get_helper(entity_type)
        entity_spec = getattr(helper, "spec", None)
        if entity_spec is None:
            return {}
        return {"entity_spec": entity_spec, "profile_spec": profile_spec}

    def validate(
        self: Self,
        term_source: TermSource | None = None,
        *,
        enabled: AdapterSwitch | None = None,
    ) -> ValidationResult:
        """Validate all entities.

        Runs the checks ``metaseed check`` runs on every entity in the store:
        constraints, the profile's rules, ontology terms, then references,
        declared uniqueness and reference cycles; then the checks the
        profile's plugins add (:func:`profile_check_findings`).

        Args:
            term_source: Where to look up ontology terms. ``None`` uses the
                process's configured sources (``get_term_source()``), which
                for OLS means a network request per term not yet cached; an
                application passes the sources it was composed with.
            enabled: The host's adapter switch, so a disabled plugin's checks
                do not run; ``None`` runs those of every installed plugin.

        Returns:
            ValidationResult with any issues found, and the terms no source
            could be asked about as warnings.
        """
        from metaseed.validators.api import EntityChecks
        from metaseed.validators.base import Kind

        if term_source is None:
            from metaseed.services.terms import get_term_source

            # A library entry point: with nothing composed, the configured sources.
            term_source = get_term_source()

        all_issues: list[ValidationIssue] = []
        warnings: list[ValidationIssue] = []
        # One set-up per entity type for the whole run, not one per node.
        checks = EntityChecks(
            self._graph.profile,
            self._graph.version,
            self._graph.profile_spec,
            term_source=term_source,
        )

        def validate_node(node: Any) -> None:
            data = self._data_with_children(node)
            # No `if data:` guard: an entity whose dump is {} (created empty
            # with skip_validation) still has required fields to report —
            # skipping it made validate() call an entity valid that
            # validate_entity() on the same node calls invalid.
            for finding in checks.findings(
                data,
                node.entity_type,
                self._supplied_specs(node.entity_type).get("entity_spec"),
            ):
                issue = ValidationIssue(
                    field=finding.field,
                    message=finding.message,
                    rule=finding.rule,
                    entity_id=node.id,
                    kind=finding.kind.value,
                )
                if finding.kind is Kind.NOT_CHECKED:
                    warnings.append(issue)
                else:
                    all_issues.append(issue)

            # Always descend; an empty node must not hide its subtree.
            for child in node.children:
                validate_node(child)

        roots = self._graph.get_roots()
        for root in roots:
            validate_node(root)

        # The dataset-level passes -- reference integrity, declared uniqueness,
        # reference cycles -- need every record before judging one, so they are
        # the dataset validator's, run over the same nested documents ``check``
        # reads from a file. Skipped here, a reference to a record that does not
        # exist went unreported through every consumer built on validate().
        if roots:
            from metaseed.utils.text import to_snake_case
            from metaseed.validators import DatasetValidator

            validator = DatasetValidator(
                self._graph.profile,
                self._graph.version,
                profile_spec=self._graph.profile_spec,
            )
            records = [
                (self._nested_document(root), to_snake_case(root.entity_type))
                for root in roots
            ]
            dataset_level = validator.validate_records(records)
            for found, into in (
                (dataset_level.errors, all_issues),
                # References to records outside the dataset, which nothing here
                # can resolve: said, not counted against the data.
                (dataset_level.warnings, warnings),
            ):
                into.extend(
                    ValidationIssue(
                        # Bare name, as every other issue: the record is named
                        # by entity_id, not encoded into the field path.
                        field=err.field.rsplit(".", 1)[-1],
                        message=err.message,
                        rule=err.rule,
                        entity_id=err.entity_id,
                        kind=err.kind.value,
                    )
                    for err in found
                )

        # The checks the profile's plugins add, with the same term sources.
        for finding in profile_check_findings(
            self, enabled=enabled, service=term_source
        ):
            issue = ValidationIssue(
                field=finding.field,
                message=finding.message,
                rule=finding.rule,
                entity_id=finding.entity_id,
                kind=finding.kind.value,
            )
            (warnings if finding.kind is Kind.NOT_CHECKED else all_issues).append(issue)

        if all_issues:
            return ValidationResult.failure(all_issues, warnings)
        return ValidationResult.success(warnings)

    def validate_entity(self: Self, entity_id: str) -> ValidationResult:
        """Validate a specific entity.

        Args:
            entity_id: ID of the entity to validate.

        Returns:
            ValidationResult for the entity.

        Raises:
            EntityNotFoundError: If entity not found.
        """
        from metaseed.validators import validate_entity as validate_fn

        node = self._graph.get_entity(entity_id)
        if node is None:
            raise EntityNotFoundError(entity_id)

        data = self._data_with_children(node)

        errors = validate_fn(
            data,
            entity_type=node.entity_type,
            profile=self._graph.profile,
            version=self._graph.version,
            **self._supplied_specs(node.entity_type),
        )

        issues = [
            ValidationIssue(
                field=err.field,
                message=err.message,
                rule=err.rule,
                entity_id=node.id,
                kind=err.kind.value,
            )
            for err in errors
        ]

        if issues:
            return ValidationResult.failure(issues)
        return ValidationResult.success()
