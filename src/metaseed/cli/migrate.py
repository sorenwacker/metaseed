"""Migration utilities for metaseed datasets.

Provides commands to migrate datasets to new formats.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from metaseed.paths import get_datasets_dir
from metaseed.wording import count_of


def is_node_id(value: str) -> bool:
    """Check if a value looks like an old node ID (8 hex chars)."""
    if not isinstance(value, str):
        return False
    return bool(re.match(r"^[a-f0-9]{8}$", value))


def migrate_dataset(path: Path, dry_run: bool = True) -> dict[str, Any]:
    """Migrate a single dataset to use unique_id for references.

    Args:
        path: Path to dataset JSON file.
        dry_run: If True, don't write changes.

    Returns:
        Migration report with changes made.
    """
    with path.open() as f:
        data = json.load(f)

    entities = data.get("entities", [])

    # Build map of old node IDs to unique IDs
    node_id_to_unique_id: dict[str, str] = {}

    for entity in entities:
        old_node_id = entity.get("_node_id")
        unique_id = entity.get("unique_id")

        if old_node_id and unique_id:
            node_id_to_unique_id[old_node_id] = unique_id

    changes = []

    # Migrate _parent_id to _parent_unique_id. Every mutation lands in
    # `changes`: an untracked deletion either kept the file from ever being
    # saved (deletions were the only difference, so --apply never converged)
    # or was written silently alongside a tracked change.
    for entity in entities:
        old_parent_id = entity.get("_parent_id")

        if old_parent_id and old_parent_id in node_id_to_unique_id:
            parent_unique_id = node_id_to_unique_id[old_parent_id]

            if "_parent_unique_id" not in entity:
                entity["_parent_unique_id"] = parent_unique_id
                changes.append(
                    {
                        "entity": entity.get("unique_id") or entity.get("_type"),
                        "field": "_parent_id",
                        "old": old_parent_id,
                        "new": f"_parent_unique_id: {parent_unique_id}",
                    }
                )

            del entity["_parent_id"]
            changes.append(
                {
                    "entity": entity.get("unique_id") or entity.get("_type"),
                    "field": "_parent_id",
                    "old": old_parent_id,
                    "new": "(removed)",
                }
            )

    # _node_id is dropped only once nothing needs it: a dangling _parent_id
    # (parent had no unique_id, so it could not resolve) still points at a
    # _node_id, and deleting that key would make the migration unrepeatable.
    still_needed = {
        entity.get("_parent_id") for entity in entities if entity.get("_parent_id")
    }
    for entity in entities:
        node_id = entity.get("_node_id")
        if node_id and node_id not in still_needed:
            del entity["_node_id"]
            changes.append(
                {
                    "entity": entity.get("unique_id") or entity.get("_type"),
                    "field": "_node_id",
                    "old": node_id,
                    "new": "(removed)",
                }
            )

    # Migrate entity reference fields (like material_source)
    # These are fields with values that look like node IDs
    for entity in entities:
        entity_type = entity.get("_type", "Unknown")

        for field_name, value in list(entity.items()):
            if field_name.startswith("_"):
                continue

            if is_node_id(value) and value in node_id_to_unique_id:
                new_value = node_id_to_unique_id[value]
                entity[field_name] = new_value
                changes.append(
                    {
                        "entity": entity.get("unique_id") or entity_type,
                        "field": field_name,
                        "old": value,
                        "new": new_value,
                    }
                )

    report = {
        "file": str(path),
        "dataset": data.get("name", path.stem),
        "entity_count": len(entities),
        "changes": changes,
        "migrated": len(changes) > 0,
    }

    if not dry_run and changes:
        with path.open("w") as f:
            json.dump(data, f, indent=2, default=str)
        report["saved"] = True
    else:
        report["saved"] = False

    return report


def migrate_all_datasets(dry_run: bool = True) -> list[dict[str, Any]]:
    """Migrate all datasets in the datasets directory.

    Args:
        dry_run: If True, don't write changes.

    Returns:
        List of migration reports.
    """
    datasets_dir = get_datasets_dir()
    reports = []

    for path in sorted(datasets_dir.glob("*.json")):
        try:
            report = migrate_dataset(path, dry_run=dry_run)
            reports.append(report)
        except (OSError, json.JSONDecodeError) as e:
            reports.append(
                {
                    "file": str(path),
                    "error": str(e),
                }
            )

    return reports


def print_migration_report(reports: list[dict[str, Any]]) -> None:
    """Print migration reports in a readable format."""
    total_changes = 0
    migrated_count = 0

    for report in reports:
        if "error" in report:
            print(f"\n[ERROR] {report['file']}: {report['error']}")
            continue

        changes = report.get("changes", [])
        if changes:
            migrated_count += 1
            total_changes += len(changes)

            print(
                f"\n{report['dataset']} ({count_of(report['entity_count'], 'entity', 'entities')})"
            )
            print("-" * 40)

            for change in changes:
                print(f"  {change['entity']}.{change['field']}")
                print(f"    {change['old']} -> {change['new']}")

            if report.get("saved"):
                print("  [SAVED]")
            else:
                print("  [DRY RUN - not saved]")

    print(f"\n{'=' * 40}")
    print(
        f"Total: {count_of(len(reports), 'dataset')}, {migrated_count} need migration, {count_of(total_changes, 'change')}"
    )


if __name__ == "__main__":
    import sys

    dry_run = "--apply" not in sys.argv

    if dry_run:
        print("DRY RUN - use --apply to save changes\n")
    else:
        print("APPLYING CHANGES\n")

    reports = migrate_all_datasets(dry_run=dry_run)
    print_migration_report(reports)
