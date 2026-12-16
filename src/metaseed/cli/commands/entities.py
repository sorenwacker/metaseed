"""`metaseed entity` — the entities inside one saved dataset.

Every command loads the named dataset, changes it through
:class:`~metaseed.api.client.MetaseedClient` — the object the web interface and
the MCP tools also work through — and writes it back.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

import typer

from metaseed.cli.output import ExitCode, echo_error, echo_success
from metaseed.cli.workspace import (
    emit,
    entity_spec,
    load_profile_spec,
    open_dataset,
    parse_assignments,
    save_dataset,
)
from metaseed.repositories.dataset_repository import DatasetData

app = typer.Typer(
    name="entity", no_args_is_help=True, help="Entities inside a dataset."
)

SET_HELP = "Field as name=value; repeatable. A JSON value is read as JSON."


def _walk(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every entity of a tree serialization, flat, each keeping its id.

    The flat serialization carries no ids -- it is what a dataset file holds --
    so a command that has to name an entity reads the tree instead.
    """
    found: list[dict[str, Any]] = []
    for node in nodes:
        found.append(
            {
                "id": node["id"],
                "type": node["entity_type"],
                "label": node["label"],
                "data": node["data"],
            }
        )
        found.extend(_walk(node.get("children") or []))
    return found


def _profile_entity(data: DatasetData, entity_type: str) -> str:
    """The dataset profile's name for an entity type, or exit naming its types."""
    return entity_spec(load_profile_spec(data.profile, data.version), entity_type).name


@app.command("list")
def list_entities(
    dataset: Annotated[str, typer.Argument(help="Dataset name")],
    entity_type: Annotated[
        str | None, typer.Option("--type", "-t", help="List only entities of this type")
    ] = None,
) -> None:
    """List a dataset's entities, optionally of one type."""
    client, data = open_dataset(dataset)
    entities = _walk(client.serialize(format="tree")["tree"])
    if entity_type:
        entity_type = _profile_entity(data, entity_type)
        entities = [e for e in entities if e["type"] == entity_type]
    emit(entities)


@app.command("show")
def show_entity(
    dataset: Annotated[str, typer.Argument(help="Dataset name")],
    entity_id: Annotated[str, typer.Argument(help="Entity id")],
) -> None:
    """Print one entity's stored values."""
    client, _data = open_dataset(dataset)
    try:
        entity = client.get_entity(entity_id)
    except Exception as exc:
        echo_error(f"No entity '{entity_id}' in '{dataset}': {exc}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    shown: dict[str, Any] = {
        "id": entity.id,
        "type": entity.entity_type,
        "data": entity.data,
    }
    if entity.undeclared:
        shown["undeclared"] = entity.undeclared
    emit(shown)


@app.command("tree")
def entity_tree(dataset: Annotated[str, typer.Argument(help="Dataset name")]) -> None:
    """Print the dataset's entities as a nested tree."""
    client, _data = open_dataset(dataset)
    emit(client.serialize(format="tree"))


@app.command("create")
def create_entity(
    dataset: Annotated[str, typer.Argument(help="Dataset name")],
    entity_type: Annotated[str, typer.Argument(help="Entity type")],
    set_: Annotated[
        list[str] | None, typer.Option("--set", "-s", help=SET_HELP)
    ] = None,
    parent: Annotated[
        str | None, typer.Option("--parent", help="Parent entity id")
    ] = None,
) -> None:
    """Add one entity, optionally under a parent."""
    fields = parse_assignments(set_)
    client, data = open_dataset(dataset)
    entity_type = _profile_entity(data, entity_type)
    try:
        entity = client.create_entity(entity_type, fields, parent_id=parent)
    except Exception as exc:
        echo_error(str(exc))
        raise typer.Exit(ExitCode.VALIDATION_ERROR) from exc
    save_dataset(dataset, client, data)
    echo_success(f"Created {entity_type} {entity.id} in '{dataset}'.")


@app.command("update")
def update_entity(
    dataset: Annotated[str, typer.Argument(help="Dataset name")],
    entity_id: Annotated[str, typer.Argument(help="Entity id")],
    set_: Annotated[
        list[str] | None, typer.Option("--set", "-s", help=SET_HELP)
    ] = None,
) -> None:
    """Change named fields of one entity; unnamed fields keep their values."""
    fields = parse_assignments(set_)
    client, data = open_dataset(dataset)
    try:
        # Merge, as the tool and the form do: a command that named one field
        # must not blank the others.
        current = dict(client.get_entity(entity_id).data)
        current.update(fields)
        client.update_entity(entity_id, current)
    except Exception as exc:
        echo_error(str(exc))
        raise typer.Exit(ExitCode.VALIDATION_ERROR) from exc
    save_dataset(dataset, client, data)
    echo_success(f"Updated {entity_id} in '{dataset}'.")


@app.command("delete")
def delete_entity(
    dataset: Annotated[str, typer.Argument(help="Dataset name")],
    entity_id: Annotated[str, typer.Argument(help="Entity id")],
) -> None:
    """Remove one entity."""
    client, data = open_dataset(dataset)
    try:
        client.delete_entity(entity_id)
    except Exception as exc:
        echo_error(f"No entity '{entity_id}' in '{dataset}': {exc}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    save_dataset(dataset, client, data)
    echo_success(f"Deleted {entity_id} from '{dataset}'.")


@app.command("remove-undeclared")
def remove_undeclared(
    dataset: Annotated[str, typer.Argument(help="Dataset name")],
    entity_id: Annotated[str, typer.Argument(help="Entity id")],
    field: Annotated[str, typer.Argument(help="A field the profile does not define")],
) -> None:
    """Remove a stored value under a field the entity's profile does not define."""
    client, data = open_dataset(dataset)
    try:
        undeclared = client.get_entity(entity_id).undeclared
    except Exception as exc:
        echo_error(f"No entity '{entity_id}' in '{dataset}': {exc}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    if field not in undeclared:
        echo_error(
            f"{entity_id} has no value under '{field}' outside its profile; "
            f"it has: {sorted(undeclared) or 'none'}"
        )
        raise typer.Exit(ExitCode.INPUT_ERROR)
    client.remove_undeclared(entity_id, field)
    save_dataset(dataset, client, data)
    echo_success(f"Removed {field} from {entity_id} in '{dataset}'.")


@app.command("bulk-update")
def bulk_update(
    dataset: Annotated[str, typer.Argument(help="Dataset name")],
    entity_type: Annotated[
        str, typer.Option("--type", "-t", help="Entity type to change")
    ],
    set_: Annotated[
        list[str] | None, typer.Option("--set", "-s", help=SET_HELP)
    ] = None,
) -> None:
    """Set the same fields on every entity of one type."""
    fields = parse_assignments(set_)
    client, data = open_dataset(dataset)
    entity_type = _profile_entity(data, entity_type)
    changed = []
    for entity in _walk(client.serialize(format="tree")["tree"]):
        if entity["type"] != entity_type:
            continue
        try:
            client.update_entity(entity["id"], {**entity["data"], **fields})
        except Exception as exc:
            echo_error(f"{entity['id']}: {exc}")
            raise typer.Exit(ExitCode.VALIDATION_ERROR) from exc
        changed.append(entity["id"])
    save_dataset(dataset, client, data)
    echo_success(f"Updated {len(changed)} {entity_type} entities in '{dataset}'.")


@app.command("batch-create")
def batch_create(
    dataset: Annotated[str, typer.Argument(help="Dataset name")],
    source: Annotated[Path, typer.Argument(help="JSON or YAML list of entities")],
) -> None:
    """Add several entities from a file, root-first.

    Each item names its ``_type`` and its fields; ``_parent`` names an earlier
    item's index or an existing entity id, so a parent and its children can
    land together. An index that names no earlier item is an input error, and
    nothing is saved.
    """
    import yaml

    if not source.exists():
        echo_error(f"No such file: {source}")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    try:
        payload: Any = yaml.safe_load(source.read_text())
    except yaml.YAMLError as exc:
        echo_error(f"{source} is not readable as JSON or YAML: {exc}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    items = payload.get("entities") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        echo_error(f"{source} holds no list of entities.")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    client, data = open_dataset(dataset)
    created: list[str] = []
    for position, item in enumerate(items):
        if not isinstance(item, dict) or "_type" not in item:
            echo_error(f"Item {position} names no _type.")
            raise typer.Exit(ExitCode.INPUT_ERROR)
        fields = {k: v for k, v in item.items() if not k.startswith("_")}
        parent_id = _parent_id(item.get("_parent"), position, created)
        try:
            entity = client.create_entity(
                str(item["_type"]), fields, parent_id=parent_id
            )
        except Exception as exc:
            echo_error(f"Item {position} ({item['_type']}): {exc}")
            raise typer.Exit(ExitCode.VALIDATION_ERROR) from exc
        created.append(entity.id)
    save_dataset(dataset, client, data)
    typer.echo(json.dumps({"created": created}, indent=2))


def _parent_id(raw_parent: Any, position: int, created: list[str]) -> str | None:
    """The id ``_parent`` names: an earlier item's index, or an existing id.

    An index must name an item before this one; anything else (this item, a
    later or missing one, a negative or boolean value) exits with an input
    error instead of raising or counting from the end.
    """
    if raw_parent is None:
        return None
    if isinstance(raw_parent, str) and not raw_parent.isdigit():
        return raw_parent
    if isinstance(raw_parent, bool) or not isinstance(raw_parent, int | str):
        index = -1
    else:
        index = int(raw_parent)
    if not 0 <= index < len(created):
        echo_error(
            f"Item {position}: _parent {raw_parent!r} is not the index of an "
            f"earlier item (0 to {position - 1})."
        )
        raise typer.Exit(ExitCode.INPUT_ERROR)
    return created[index]
