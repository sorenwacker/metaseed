"""Filesystem persistence for user-created specifications.

User specs are stored under the platform data directory, separate from the
built-in specs shipped in ``src/metaseed/specs/<profile>/<version>/``. This
module is independent of the UI and MCP layers so either interface can save,
list, or delete a draft.

See `docs/architecture/spec-builder.md`.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from metaseed.specs.builder import SpecBuilder
from metaseed.specs.schema import ProfileSpec


def _specs_subpath(*parts: str) -> Path:
    """Resolve a path under the custom-specs dir, rejecting escapes.

    ``name`` and ``version`` components flow from user/model input into
    filesystem paths (and, on delete, into ``shutil.rmtree``). A component like
    ``../../.config/autostart`` or an absolute path would otherwise escape the
    specs directory. Resolve the full path and require it to stay within the
    (resolved) base; also reject empty components.

    Raises:
        ValueError: If any component is empty or the result escapes the base.
    """
    base = get_custom_specs_dir()
    for part in parts:
        if not part or not str(part).strip():
            raise ValueError("path component cannot be empty")
    candidate = base.joinpath(*parts).resolve()
    if not candidate.is_relative_to(base.resolve()):
        raise ValueError(f"path component escapes the specs directory: {parts!r}")
    return candidate


def get_custom_specs_dir() -> Path:
    """Return the directory for user-created specs (created if needed).

    Locations:
    - Linux/macOS: ``~/.local/share/metaseed/specs/``
    - Windows: ``%LOCALAPPDATA%/metaseed/specs/``
    """
    from metaseed.paths import get_user_specs_dir

    return get_user_specs_dir()


def _normalize_profile_name(name: str) -> str:
    """Normalize a profile name to its on-disk directory form.

    Lowercases, strips, and replaces every non ``alnum``/``-``/``_`` character
    with ``-`` -- the identical transform ``save_spec`` applies, so a name saved
    under one form is found by the same name on delete rather than silently
    missing.

    Raises:
        ValueError: If the name is empty after stripping.
    """
    normalized = name.lower().strip()
    if not normalized:
        raise ValueError("Profile name cannot be empty")
    return "".join(c if c.isalnum() or c in "-_" else "-" for c in normalized)


class BreakingChangeToUsedVersionError(ValueError):
    """A breaking edit to a profile version that a saved dataset uses.

    Saved in place, the edit would make those datasets stop matching the
    profile they name (docs/api/schema-specs.md, *Where the rules are
    enforced*). The profile is saved as the next MAJOR version instead.
    """


class StoredVersionUnreadableError(ValueError):
    """The stored version a save would replace does not load (#758).

    There is nothing to compare the edit with, so the save is refused, as a
    ``ValueError`` like every other refusal; the stored version is repaired
    through the Spec Builder's Repair, or the draft saved as another version.
    """


def _refuse_breaking_change_to_used_version(
    spec: ProfileSpec, name: str, version_dir: Path
) -> None:
    """Raise when ``spec`` breaks the stored version and a dataset uses it."""
    from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
    from metaseed.specs.compare import compare_specs
    from metaseed.specs.loader import (
        SpecLoadError,
        _parse_profile_file,
        profile_file_in,
    )

    try:
        stored_path = profile_file_in(version_dir)
        if stored_path is None:
            return
        stored = _parse_profile_file(stored_path, f"{name}:{spec.version}")
    except SpecLoadError as exc:
        raise StoredVersionUnreadableError(
            f"{name} {spec.version} is stored, and the stored file does not "
            f"load: {exc}. Repair it in the Spec Builder (Repair), or save "
            "this as another version."
        ) from exc
    if stored is None:
        return
    breaking = compare_specs(stored, spec).breaking
    if not breaking:
        return
    users = sorted(
        info.name
        for info in FilesystemDatasetRepository().list()
        if _normalize_profile_name(info.profile) == name
        and info.version == spec.version
    )
    if not users:
        return
    major = int(spec.version.split(".")[0]) + 1
    raise BreakingChangeToUsedVersionError(
        f"{name} {spec.version} is used by {', '.join(users)}, and this edit "
        f"would stop them matching it: {'; '.join(c.message for c in breaking)}. "
        f"Save it as version {major}.0 instead."
    )


def _refuse_what_would_not_load(spec: ProfileSpec) -> None:
    """Raise when the loader would refuse the profile about to be written (#593).

    A draft is changed in place, and Pydantic checks a model when it is built,
    not when an attribute is assigned, so the text about to be written is read
    back as a profile; the loader's rule checks run on the result.

    Raises:
        ValueError: Naming each problem.
    """
    from pydantic import ValidationError

    from metaseed.specs.loader import profile_rule_problems
    from metaseed.specs.problems import validation_problems
    from metaseed.specs.spec_yaml import load_spec_yaml

    written_data = load_spec_yaml(SpecBuilder.from_spec(spec).to_yaml())
    try:
        written = ProfileSpec.model_validate(written_data)
    except ValidationError as exc:
        problems = validation_problems(exc, written_data)
    else:
        problems = profile_rule_problems(written)
    if problems:
        raise ValueError(
            "Not saved: the profile would not load again: " + "; ".join(problems)
        )


def save_spec(spec: ProfileSpec, name: str | None = None) -> Path:
    """Save a spec to ``specs/<name>/<version>/profile.yaml``.

    Args:
        spec: The ProfileSpec to save.
        name: Profile name override. Uses ``spec.name`` if not provided.

    Returns:
        Path to the saved ``profile.yaml`` file.

    Raises:
        ValueError: If the name is empty, the version is not ``MAJOR.MINOR[.PATCH]``
            or another spelling of a version the profile already holds,
            the name conflicts with a built-in spec, or the profile would not
            load again.
        BreakingChangeToUsedVersionError: If the edit breaks a stored version
            that a saved dataset uses.
        StoredVersionUnreadableError: If the stored version it would replace
            does not load.
    """
    from metaseed.specs.loader import SpecLoader, has_profile_file
    from metaseed.specs.versioning import other_spelling, require_profile_version

    # Checked before touching the filesystem: the version is also the directory
    # name, and a spec written with a malformed version could not be loaded back.
    require_profile_version(spec.version)

    safe_name = _normalize_profile_name(name or spec.name)

    loader = SpecLoader()
    builtin_profiles = [
        p.lower() for p in loader.list_profiles() if not loader.is_user_defined(p)
    ]
    if safe_name in builtin_profiles:
        raise ValueError(
            f"Cannot save with name '{safe_name}' - conflicts with built-in spec. "
            f"Please choose a different name."
        )

    version_dir = _specs_subpath(safe_name, spec.version)
    # 1.2 and 1.2.0 are one version; a second directory under the other
    # spelling would hold two specs that a lookup cannot tell apart.
    alias = other_spelling(spec.version)
    if alias is not None and has_profile_file(_specs_subpath(safe_name, alias)):
        raise ValueError(
            f"'{safe_name}' {spec.version} is the same version as the saved "
            f"{alias}. Save it as {alias}, or as a new version."
        )
    _refuse_what_would_not_load(spec)
    _refuse_breaking_change_to_used_version(spec, safe_name, version_dir)
    version_dir.mkdir(parents=True, exist_ok=True)

    # The format the profile is stored in is kept: a YAML file written beside
    # a LinkML one would leave the directory with two (docs/architecture/linkml.md).
    from metaseed.specs.loader import LINKML_PROFILE, YAML_PROFILE

    linkml_path = version_dir / LINKML_PROFILE
    if linkml_path.exists():
        import yaml

        from metaseed.specs.linkml import to_linkml

        text = yaml.safe_dump(to_linkml(spec), sort_keys=False, allow_unicode=True)
        linkml_path.write_text(text, encoding="utf-8")
        return linkml_path
    profile_path = version_dir / YAML_PROFILE
    profile_path.write_text(SpecBuilder.from_spec(spec).to_yaml(), encoding="utf-8")
    return profile_path


def _list_specs(
    include_user_defined: bool, default_display_name_fn: Callable[[str], str]
) -> list[dict[str, Any]]:
    """Shared logic for listing built-in or user specs."""
    from metaseed.specs.loader import SpecLoader, SpecLoadError

    loader = SpecLoader()
    result: list[dict[str, Any]] = []
    for profile_name in loader.list_profiles():
        if loader.is_user_defined(profile_name) != include_user_defined:
            continue

        versions = loader.list_versions(profile_name)
        if not versions:
            continue

        try:
            spec = loader.load_profile(version=versions[-1], profile=profile_name)
            result.append(
                {
                    "name": profile_name,
                    "display_name": spec.display_name
                    or spec.name
                    or default_display_name_fn(profile_name),
                    "description": spec.description or "",
                    "versions": versions,
                }
            )
        except SpecLoadError:
            result.append(
                {
                    "name": profile_name,
                    "display_name": default_display_name_fn(profile_name),
                    "description": "",
                    "versions": versions,
                }
            )

    return result


def list_available_templates() -> list[dict[str, Any]]:
    """List built-in profiles usable as templates."""
    return _list_specs(
        include_user_defined=False,
        default_display_name_fn=lambda name: name.upper(),
    )


def list_user_specs() -> list[dict[str, Any]]:
    """List user-created specifications."""
    return _list_specs(
        include_user_defined=True,
        default_display_name_fn=lambda name: name,
    )


def delete_user_spec(name: str, version: str | None = None) -> bool:
    """Delete a user-created spec (all versions if ``version`` is None).

    Args:
        name: The profile name to delete.
        version: Specific version to delete, or None for all versions.

    Returns:
        True if something was deleted, False if nothing matched.

    Raises:
        ValueError: If the spec is built-in.
    """
    from metaseed.specs.loader import SpecLoader

    # Match save_spec's on-disk naming so a delete by the original name is not a
    # silent no-op against a differently-cased/sanitized directory.
    name = _normalize_profile_name(name)

    loader = SpecLoader()
    if not loader.is_user_defined(name):
        raise ValueError(f"Cannot delete built-in specification: {name}")

    # Containment-check before any rmtree: name/version must not escape the base.
    profile_dir = _specs_subpath(name)
    if not profile_dir.exists():
        return False

    if version:
        version_dir = _specs_subpath(name, version)
        if not version_dir.exists():
            return False
        shutil.rmtree(version_dir)
        if not list(profile_dir.iterdir()):
            profile_dir.rmdir()
        return True

    shutil.rmtree(profile_dir)
    return True
