"""The example dataset each profile version ships, for every host.

The web interface's Load Example, ``metaseed example`` and the profile lists
that offer an example all find and read examples here. Each kept its own copy
before: the command line did not look in the user data directory, and the
interface took the first YAML file in filesystem order where the command line
sorted, so the two could show different examples of one profile version.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from metaseed import adapters
from metaseed.paths import user_data_base


class ExampleError(ValueError):
    """An example that cannot be read, or that its profile refuses."""


@dataclass(frozen=True)
class Example:
    """One example, read and checked against its profile.

    Attributes:
        profile: The profile's name.
        version: The profile version.
        document: The example as nested data, rooted at ``root_entity``.
        root_entity: The entity type the document describes.
    """

    profile: str
    version: str
    document: dict[str, Any]
    root_entity: str


def _bases() -> tuple[Path, ...]:
    """Where examples live, in the order a match wins.

    Packaged examples sit beside the package, a plugin's beside the plugin,
    and a profile installed under the user data directory keeps its examples
    there (``examples/<profile>/<version>/``), beside its specification.
    """
    return (*adapters.examples_dirs(), user_data_base() / "examples")


def _first_yaml(version_dir: Path) -> Path | None:
    files = sorted(version_dir.glob("*.yaml")) if version_dir.is_dir() else []
    return files[0] if files else None


def example_file(profile: str, version: str) -> Path | None:
    """The example file of ``profile`` ``version``, or None if it ships none."""
    for base in _bases():
        found = _first_yaml(base / profile / version)
        if found is not None:
            return found
    return None


def example_exists(profile: str, version: str) -> bool:
    """Whether ``profile`` ``version`` has an example to load."""
    return example_file(profile, version) is not None


def example_files() -> dict[str, Path]:
    """Every example, keyed ``<profile>/<version>``, the first found winning."""
    found: dict[str, Path] = {}
    for base in _bases():
        for version_dir in sorted(base.glob("*/*")):
            if version_dir.parent.name.startswith("."):
                continue
            path = _first_yaml(version_dir)
            if path is not None:
                found.setdefault(f"{version_dir.parent.name}/{version_dir.name}", path)
    return found


def read_example(profile: str, version: str) -> Example:
    """Read the example of ``profile`` ``version`` and check it against the profile.

    Args:
        profile: The profile's name.
        version: The profile version.

    Returns:
        The example, ready for ``load_nested(example.document, example.root_entity)``.

    Raises:
        ExampleError: If there is no example, it is not YAML, or the profile
            or its model refuses it.
    """
    from metaseed.models import get_model
    from metaseed.specs.loader import SpecLoader, SpecLoadError

    path = example_file(profile, version)
    if path is None:
        raise ExampleError(f"No example available for {profile} v{version}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ExampleError(f"Error loading example: {e}") from e
    try:
        spec = SpecLoader(profile=profile).load_profile(version, profile)
    except SpecLoadError as e:
        raise ExampleError(f"Error loading profile: {e}") from e
    root_entity = spec.root_entity or "Investigation"
    # Kept pristine: building the model coerces the nested dicts into model
    # instances in place, and a loader only descends into dicts, so loading
    # the validated copy would stop at depth 1 and drop every grandchild.
    document = copy.deepcopy(data)
    try:
        get_model(root_entity, version, profile=profile)(**data)
    except (ValidationError, KeyError, TypeError) as e:
        raise ExampleError(f"Error creating entity from example: {e}") from e
    return Example(profile, version, document, root_entity)
