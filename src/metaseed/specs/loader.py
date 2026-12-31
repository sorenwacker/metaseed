"""Spec loader for profile YAML specifications.

This module provides functionality to load and parse YAML specification files
that define entities and their fields for various profiles (MIAPPE, ISA, etc.).

Directory structure:
    specs/
        <profile-name>/
            <version>/
                profile.yaml

User-defined specs are stored in:
    - Linux/macOS: ~/.local/share/metaseed/specs/
    - Windows: %LOCALAPPDATA%/metaseed/specs/
"""

from __future__ import annotations

import functools
import logging
import os
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Self

import yaml
from pydantic import ValidationError

from metaseed.logging import one_line
from metaseed.paths import (
    get_user_specs_dir,
)
from metaseed.specs.linkml import profile_condition_issues
from metaseed.specs.ordering import entity_order, is_in_containment_order
from metaseed.specs.predicates import profile_predicate_issues
from metaseed.specs.problems import validation_problems
from metaseed.specs.schema import (
    Constraints,
    EntitySpec,
    FieldType,
    ProfileSpec,
    applies_to_entity,
)
from metaseed.specs.spec_yaml import load_spec_yaml
from metaseed.specs.versioning import SUPPORTED_SPEC_VERSION, version_sort_key

if TYPE_CHECKING:
    from metaseed.specs.schema import EntityDefSpec, FieldSpec, ValidationRuleSpec

# Field types a regex ``pattern`` or ``enum`` constraint can be applied to
# (Pydantic rejects e.g. a pattern on a ``datetime`` field). ``minimum``/``maximum``
# apply only to numeric fields.
PATTERN_MERGED_TYPES = frozenset({FieldType.STRING})
"""Field types a rule-level ``pattern`` or ``enum`` is copied onto, so the
Pydantic model checks it; the validation engine leaves these to the model."""
_NUMERIC_TYPES = frozenset({FieldType.INTEGER, FieldType.FLOAT})

logger = logging.getLogger(__name__)

# Parsed profiles shared by every SpecLoader, keyed by (path, mtime_ns, size) so
# an edited file is parsed again. Validation builds a loader per nested entity;
# a per-instance cache re-parsed the profile for every record (#311).
_PROFILE_CACHE: dict[tuple[str, int, int], ProfileSpec] = {}


class SpecLoadError(Exception):
    """A profile cannot be loaded: it is not there, or cannot be read.

    :class:`ProfileMissingError` is the first; any other is the second (not valid
    YAML or LinkML, refused by the schema or the rule checks, stored in both
    formats), and its message is the reason (#758).
    """


class ProfileMissingError(SpecLoadError):
    """The profile, or that version of it, is not there."""


def not_found_message(message: str, profile: str) -> str:
    """``message``, followed by the extra that installs ``profile`` if one does.

    The one place a missing profile's message gains its install hint: the
    loader, ``ProfileNotFoundError`` and the command line all end it the same
    way (#664).
    """
    from metaseed.adapters import install_hint

    hint = install_hint(profile)
    return f"{message}. {hint}" if hint else message


def _rule_target_fields(
    profile: ProfileSpec, rule: ValidationRuleSpec
) -> list[FieldSpec]:
    """Return the FieldSpecs a rule applies to (by ``applies_to`` + ``field``)."""
    if not rule.field:
        return []
    # The engine's own test of ``applies_to``: a rule it runs and one whose
    # constraint lands on the field cannot then differ (#748).
    targets: list[EntityDefSpec] = [
        entity_def
        for name, entity_def in profile.entities.items()
        if applies_to_entity(rule.applies_to, name)
    ]
    fields: list[FieldSpec] = []
    for entity_def in targets:
        fields.extend(f for f in entity_def.fields if f.name == rule.field)
    return fields


def _merge_rule_constraints_into_fields(profile: ProfileSpec) -> None:
    """Mirror rule-level pattern/enum/range constraints onto their fields.

    A constraint (``pattern``/``enum``/``minimum``/``maximum``) declared only on a
    ``validation_rule`` — the common case, since rule and field are separate YAML
    objects — is otherwise never enforced: ``engine._infer_rule_type`` delegates
    such constraints to Pydantic, but Pydantic (via ``models.factory``) only reads
    constraints from the field's own ``constraints`` block. Copying them onto the
    matching field here makes that delegation correct, so the generated model
    enforces them on every validation path. Field-level constraints win on
    conflict (a constraint the field already declares is left untouched).
    """
    for rule in profile.validation_rules:
        if (
            rule.pattern is None
            and rule.enum is None
            and rule.minimum is None
            and rule.maximum is None
        ):
            continue
        for field in _rule_target_fields(profile, rule):
            is_string = field.type in PATTERN_MERGED_TYPES
            is_numeric = field.type in _NUMERIC_TYPES
            if not (is_string or is_numeric):
                # A constraint on e.g. a datetime/uri field can't be applied as a
                # Pydantic pattern/range; the field type already validates it.
                continue
            invented = field.constraints is None
            if field.constraints is None:
                field.constraints = Constraints()
            constraints = field.constraints
            if is_string and rule.pattern is not None and constraints.pattern is None:
                constraints.pattern = rule.pattern
            if is_string and rule.enum is not None and constraints.enum is None:
                constraints.enum = rule.enum
            if is_numeric and rule.minimum is not None and constraints.minimum is None:
                constraints.minimum = rule.minimum
            if is_numeric and rule.maximum is not None and constraints.maximum is None:
                constraints.maximum = rule.maximum
            if invented and constraints == Constraints():
                # Every assignment above was skipped -- a numeric rule aimed at a
                # string field, say. Leaving the empty object behind would make
                # the loaded spec serialize `constraints: {}` where the source
                # had nothing, so identical content would hash two ways.
                field.constraints = None


def with_rule_constraints(profile: ProfileSpec) -> ProfileSpec:
    """The profile with each rule's pattern, enum and range on the field it names.

    What the loader does to every profile it reads, for a profile that was
    passed in memory (``MetaseedClient.from_spec``, ``ProfileFacade(name,
    spec=...)``). The copying is applied to a copy, so the caller's object, a
    Spec Builder draft say, does not gain constraints its author did not
    declare; a profile none of whose rules declares one is returned as it is.
    Without this, such a rule was enforced nowhere on metaseed-hub, which
    builds every dataset on a stored profile this way (#876).

    Args:
        profile: The profile as given.

    Returns:
        A profile whose fields carry their rules' constraints.
    """
    if not any(
        rule.pattern is not None
        or rule.enum is not None
        or rule.minimum is not None
        or rule.maximum is not None
        for rule in profile.validation_rules
    ):
        return profile
    copied = profile.model_copy(deep=True)
    _merge_rule_constraints_into_fields(copied)
    return copied


#: A profile in metaseed's own format.
YAML_PROFILE = "profile.yaml"
#: A profile stored as a LinkML schema (docs/architecture/linkml.md).
LINKML_PROFILE = "profile.linkml.yaml"


@functools.cache
def _resolved(base: Path) -> Path:
    """A specs directory, resolved once per process.

    Resolving is a ``realpath``: an ``lstat`` of every component of a path
    about ten directories deep. Done for every directory on every lookup, it
    was nearly all the cost of a profile cache hit (#642).
    """
    return base.resolve()


def _plain_name(part: str) -> bool:
    """Whether ``part`` names one entry of a directory and nothing else."""
    separators = [sep for sep in (os.sep, os.altsep) if sep]
    return part not in ("", ".", "..") and not any(s in part for s in separators)


def _inside(base: Path, *parts: str) -> Path | None:
    """``base`` joined with ``parts``, or None when that leaves ``base``.

    Profile names and versions come from users (the MCP tools, the API, the
    command line); ``../`` in one, or a symlink below the specs directory, must
    not reach a file outside it. Plain names with no symlink below the root
    cannot leave it, so only they skip the full resolution.
    """
    root = _resolved(base)
    candidate = root.joinpath(*parts)
    below = [root.joinpath(*parts[: n + 1]) for n in range(len(parts))]
    if all(_plain_name(part) for part in parts) and not any(
        step.is_symlink() for step in below
    ):
        return candidate
    candidate = candidate.resolve()
    if candidate == root or not candidate.is_relative_to(root):
        return None
    return candidate


def profile_dir(base: Path, name: str, version: str) -> Path | None:
    """The version directory of profile ``name`` ``version`` under ``base``.

    ``None`` when the name or version would lead out of ``base`` (``..``, a
    separator, a symlink): every caller that reads or writes a user's profile
    by name goes through here, or through the loader that does.

    Args:
        base: A specs directory.
        name: The profile name.
        version: The profile version.

    Returns:
        The directory, which need not exist, or None.
    """
    return _inside(base, name, version)


def has_profile_file(version_dir: Path) -> bool:
    """Whether ``version_dir`` holds a profile in either format."""
    return version_dir.is_dir() and any(
        (version_dir / name).exists() for name in (LINKML_PROFILE, YAML_PROFILE)
    )


def profile_file_in(version_dir: Path) -> Path | None:
    """The profile file of a version directory, in whichever format it is stored.

    Raises:
        SpecLoadError: When the directory holds both formats; either could be
            the stale one, so neither is chosen silently.
    """
    linkml, plain = version_dir / LINKML_PROFILE, version_dir / YAML_PROFILE
    if linkml.exists() and plain.exists():
        raise SpecLoadError(
            f"{version_dir} holds both {LINKML_PROFILE} and {YAML_PROFILE}; "
            "keep the one that is current and remove the other."
        )
    if linkml.exists():
        return linkml
    return plain if plain.exists() else None


def _profile_from_linkml(data: dict[str, Any], profile_path: Path) -> ProfileSpec:
    """The ProfileSpec a LinkML profile file describes."""
    from metaseed.specs.linkml import from_linkml

    try:
        return from_linkml(data)
    except ValidationError as e:
        raise SpecLoadError(
            f"Invalid profile {profile_path}: {e.errors()[0]['msg']}"
        ) from e
    except (AttributeError, KeyError, ValueError, TypeError) as e:
        # A wrong-shaped schema (``classes`` a list) fails inside the reader as
        # an AttributeError; it is as much a malformed file as the rest (#758).
        raise SpecLoadError(f"Invalid LinkML profile {profile_path}: {e}") from e


def _parse_profile_file(profile_path: Path, label: str) -> ProfileSpec | None:
    """Parse and check one ``profile.yaml``, bypassing the shared cache.

    Args:
        profile_path: The file to parse.
        label: How log messages name the profile, e.g. ``miappe:1.2``.

    Returns:
        The ProfileSpec, or None if the file is empty.

    Raises:
        SpecLoadError: If the file is malformed (invalid YAML or fails schema
            validation).
    """
    logger.debug("Loading profile from %s", profile_path)
    return parse_profile_text(
        profile_path.read_text(encoding="utf-8"), profile_path, label
    )


def parse_profile_text(
    content: str, profile_path: Path, label: str
) -> ProfileSpec | None:
    """Check ``content`` as the text of ``profile_path``, as loading it would.

    The same checks a load applies, on text not yet written: a repair is
    stored only when the loader will accept it.

    Args:
        content: The profile text.
        profile_path: The file it is, or will be, the text of; its name says
            the format (LinkML or plain YAML) and messages name it.
        label: How log messages name the profile, e.g. ``miappe:1.2``.

    Returns:
        The ProfileSpec, or None if the text is empty.

    Raises:
        SpecLoadError: If the text is malformed (invalid YAML or fails schema
            validation).
    """
    # Callers name the profile from a request or a hub reference, and a host
    # may log with its own formatter: the label goes into the logs on one line.
    label = one_line(label)
    try:
        data = load_spec_yaml(content)
    except yaml.YAMLError as e:
        raise SpecLoadError(f"Failed to parse profile {profile_path}: {e}") from e

    if data is None:
        logger.warning("Empty profile file: %s", profile_path)
        return None

    if not isinstance(data, dict):
        # A YAML file whose top level is a list or a scalar. Reported as a
        # spec problem, which every caller handles, rather than as the
        # TypeError the next line would raise from inside the loader.
        raise SpecLoadError(
            f"Profile file must contain a mapping, got "
            f"{type(data).__name__}: {profile_path}"
        )

    if profile_path.name == LINKML_PROFILE:
        loaded_profile = _profile_from_linkml(data, profile_path)
    else:
        loaded_profile = _validated_yaml_profile(data, profile_path)

    _check_loaded_profile(loaded_profile, profile_path, label)
    return loaded_profile


def _validated_yaml_profile(data: dict[str, Any], profile_path: Path) -> ProfileSpec:
    """The ProfileSpec a ``profile.yaml`` mapping describes."""
    # Set default spec_version for backward compatibility with old specs
    if "spec_version" not in data:
        data["spec_version"] = "0.1"

    try:
        return ProfileSpec.model_validate(data)
    except ValidationError as e:
        problems = validation_problems(e, data)
        hint = next(filter(None, (_version_hint(data, err) for err in e.errors())), "")
        raise SpecLoadError(
            f"Invalid profile {profile_path}: {'; '.join(problems)}{hint}"
        ) from e


def profile_rule_problems(profile: ProfileSpec) -> list[str]:
    """The validation-rule problems that keep ``profile`` from loading.

    A predicate or presence condition naming a field its entity lacks. The
    loader refuses a profile with any; ``save_spec`` refuses to write one
    (#593), so what is saved is what loads.

    Args:
        profile: The profile to check.

    Returns:
        One message per problem; empty when the profile's rules load.
    """
    return profile_predicate_issues(profile) + profile_condition_issues(profile)


def _check_loaded_profile(
    loaded_profile: ProfileSpec, profile_path: Path, label: str
) -> None:
    """The checks every loaded profile goes through, whatever its format."""
    _merge_rule_constraints_into_fields(loaded_profile)

    rule_problems = profile_rule_problems(loaded_profile)
    if rule_problems:
        # Loudly, once, at load: a predicate or condition naming a field that
        # does not exist is a rule decided before any record is seen, and
        # finding that out from the record it failed to catch is the defect
        # class it guards against.
        raise SpecLoadError(
            f"Invalid profile {profile_path}: " + "; ".join(rule_problems)
        )

    if not is_in_containment_order(loaded_profile):
        # The hierarchy is carried by the nesting fields, so the profile
        # still loads; but a reader that trusts declaration order (the Excel
        # export's sheet order, the graph legend) gets the root last. Saving
        # the spec rewrites the entities root-first.
        logger.warning(
            "Profile %s declares its entities out of containment order; "
            "save the spec to rewrite them root-first (expected: %s)",
            label,
            " > ".join(entity_order(loaded_profile)),
        )


class SpecLoader:
    """Loader for profile YAML specifications.

    Supports multiple profiles organized in directories:
        specs/<profile>/<version>/profile.yaml

    Searches in order:
        1. User specs directory (~/.local/share/metaseed/specs/)
        2. Built-in specs directory (package specs/)

    Example:
        specs/miappe/1.1/profile.yaml
        specs/darwin-core/1.0/profile.yaml
    """

    def __init__(self: Self, profile: str = "miappe") -> None:
        """Initialize the spec loader.

        Args:
            profile: Profile name (e.g., "miappe", "isa"). Defaults to "miappe".
        """
        self._user_specs_dir = get_user_specs_dir()
        self._default_profile = profile.lower()

    @property
    def _specs_dirs(self: Self) -> list[Path]:
        """Where profiles are looked for, first match winning: the user's
        directory, then the directories the plugins carry (metaseed's own
        built-in specs first, then each installed plugin's)."""
        from metaseed import adapters

        return [self._user_specs_dir, *adapters.specs_dirs()]

    def find_profile_file(
        self: Self, version: str, profile: str | None = None
    ) -> Path | None:
        """Resolve the path to a profile's file for a version, in either format.

        ``profile.linkml.yaml`` for the shipped profiles, ``profile.yaml`` or
        ``profile.linkml.yaml`` for a user's or plugin's; parse it through the
        loader, not as YAML of a known shape.

        Public path-resolution API for callers that need the spec directory
        (e.g. to read sibling files such as ``notes.md``). Searches user specs
        first, then built-in specs.

        Args:
            version: Version string (e.g., "1.1").
            profile: Profile name (e.g., "miappe", "isa"). Uses default if None.

        Returns:
            Path to profile file or None if not found.
        """
        return self._find_profile_file(version, profile)

    def _find_profile_file(
        self: Self, version: str, profile: str | None = None
    ) -> Path | None:
        """Find profile file for a version.

        Searches user specs first, then built-in specs.

        Args:
            version: Version string (e.g., "1.1").
            profile: Profile name (e.g., "miappe", "isa"). Uses default if None.

        Returns:
            Path to profile file or None if not found.
        """
        from metaseed.specs.versioning import other_spelling

        profile = (profile or self._default_profile).lower()
        # 1.2 and 1.2.0 are one version, stored under whichever spelling the
        # author used.
        spellings = [version]
        if (alias := other_spelling(version)) is not None:
            spellings.append(alias)

        # Search user specs first, then built-in
        for specs_dir in self._specs_dirs:
            for spelling in spellings:
                version_dir = _inside(specs_dir, profile, spelling)
                profile_path = profile_file_in(version_dir) if version_dir else None
                if profile_path is not None:
                    return profile_path

        return None

    def _profile_label(self: Self, version: str, profile: str | None = None) -> str:
        """Name a profile+version for log messages, e.g. ``miappe:1.2``.

        Both parts come from a request, and a host may log with its own
        formatter, so the label is put on one line here.
        """
        profile = (profile or self._default_profile).lower()
        return one_line(f"{profile}:{version}")

    def _load_profile(
        self: Self, version: str, profile: str | None = None
    ) -> ProfileSpec | None:
        """Load unified profile spec for a version.

        Args:
            version: Version string.
            profile: Profile name. Uses default if None.

        Returns:
            ProfileSpec or None if no profile file exists for this version.

        Raises:
            SpecLoadError: If the profile file exists but is malformed
                (invalid YAML or fails schema validation).
        """
        label = self._profile_label(version, profile)
        profile_path = self._find_profile_file(version, profile)
        if profile_path is None:
            return None

        stat = profile_path.stat()
        # Already under a resolved specs directory: resolving it again for the
        # key cost a realpath per hit, and two spellings of one file only parse
        # it twice.
        file_key = (str(profile_path), stat.st_mtime_ns, stat.st_size)
        if file_key in _PROFILE_CACHE:
            return _PROFILE_CACHE[file_key]

        loaded_profile = _parse_profile_file(profile_path, label)
        if loaded_profile is None:
            return None

        _PROFILE_CACHE[file_key] = loaded_profile
        logger.debug(
            "Loaded profile %s with %d entities",
            label,
            len(loaded_profile.entities),
        )
        return loaded_profile

    def load(self: Self, path: Path) -> EntitySpec:
        """Load an entity spec from a YAML file.

        Args:
            path: Path to the YAML specification file.

        Returns:
            Parsed EntitySpec object.

        Raises:
            SpecLoadError: If the file cannot be read or parsed.
        """
        if not path.exists():
            raise SpecLoadError(f"Specification file not found: {path}")

        try:
            content = path.read_text(encoding="utf-8")
            return self.load_from_string(content)
        except yaml.YAMLError as e:
            raise SpecLoadError(f"Failed to parse YAML: {e}") from e

    def load_from_string(self: Self, yaml_str: str) -> EntitySpec:
        """Load an entity spec from a YAML string.

        Args:
            yaml_str: YAML content as a string.

        Returns:
            Parsed EntitySpec object.

        Raises:
            SpecLoadError: If the YAML is invalid or doesn't match schema.
        """
        try:
            data = load_spec_yaml(yaml_str)
            if data is None:
                raise SpecLoadError("Empty YAML content")
            return EntitySpec.model_validate(data)
        except yaml.YAMLError as e:
            raise SpecLoadError(f"Failed to parse YAML: {e}") from e
        except ValidationError as e:
            problems = "; ".join(validation_problems(e, data))
            raise SpecLoadError(f"Invalid specification: {problems}") from e

    #: Profile names that have been renamed, mapped to what they are called now.
    #: A dataset records the profile it was built against, so dropping the old
    #: name would stop it opening -- it would resolve nothing and the dataset
    #: would refuse to load. Keeping the mapping costs a lookup and means a
    #: rename is a rename rather than a data migration everyone has to perform.
    RENAMED_PROFILES: ClassVar[dict[str, str]] = {"jerm": "seek"}

    def _resolve_renamed(self: Self, profile: str | None) -> str | None:
        """Return the current name of ``profile``, following a rename."""
        if profile is None:
            return None
        return self.RENAMED_PROFILES.get(profile.lower(), profile)

    def _load_profile_following_renames(
        self: Self, version: str, profile: str | None
    ) -> ProfileSpec | None:
        """Load, retrying under the profile's current name after a rename.

        The old name arrives on every path — an explicit argument OR the
        constructor default a dataset was recorded against — so the fallback
        must sit under all of them, not only inside ``load_profile``.
        """
        loaded = self._load_profile(version, profile)
        if loaded is None:
            effective = profile or self._default_profile
            renamed = self._resolve_renamed(effective)
            if renamed is not None and renamed != effective:
                loaded = self._load_profile(version, renamed)
        return loaded

    def load_profile(
        self: Self,
        version: str = "1.2",
        profile: str | None = None,
    ) -> ProfileSpec:
        """Load a unified profile spec.

        Args:
            version: Profile version (e.g., "1.1").
            profile: Profile name (e.g., "miappe", "isa"). Uses default if None.
        Returns:
            ProfileSpec object.

        Raises:
            SpecLoadError: If profile not found.
        """
        profile_name = profile or self._default_profile
        loaded = self._load_profile_following_renames(version, profile)
        if loaded is None:
            raise ProfileMissingError(
                not_found_message(
                    f"Profile not found: {profile_name} version {version}", profile_name
                )
            )
        return loaded

    def load_entity(
        self: Self,
        entity: str,
        version: str = "1.2",
        profile: str | None = None,
    ) -> EntitySpec:
        """Load an entity spec by name and version.

        Args:
            entity: Entity name (e.g., "investigation" or "Investigation").
            version: Version string (e.g., "1.1").
            profile: Profile name (e.g., "miappe", "isa"). Uses default if None.

        Returns:
            Parsed EntitySpec object.

        Raises:
            SpecLoadError: If the entity or version is not found.
        """
        profile_name = profile or self._default_profile

        loaded_profile = self._load_profile_following_renames(version, profile)
        if loaded_profile is not None:
            try:
                return loaded_profile.get_entity(entity)
            except KeyError:
                raise SpecLoadError(
                    f"Entity not found: {entity} ({profile_name} v{version})"
                ) from None

        raise ProfileMissingError(
            not_found_message(
                f"Profile not found: {profile_name} v{version}", profile_name
            )
        )

    def list_entities(
        self: Self,
        version: str = "1.2",
        profile: str | None = None,
    ) -> list[str]:
        """List available entities for a version.

        Returns entities in the order defined in the profile YAML, which is
        typically hierarchical (Investigation -> Study -> nested entities).

        Args:
            version: Version string (e.g., "1.1").
            profile: Profile name (e.g., "miappe", "isa"). Uses default if None.

        Returns:
            List of entity names in definition order.

        Raises:
            SpecLoadError: If the version is not found.
        """
        profile_name = profile or self._default_profile

        loaded_profile = self._load_profile_following_renames(version, profile)
        if loaded_profile is not None:
            return loaded_profile.list_entities()

        raise ProfileMissingError(f"Version not found: {profile_name} v{version}")

    def list_versions(self: Self, profile: str | None = None) -> list[str]:
        """List available versions for a profile.

        Searches both user and built-in specs directories.

        Args:
            profile: Profile name (e.g., "miappe", "isa"). Uses default if None.

        Returns:
            List of version strings (e.g., ["1.1"]).
        """
        profile_name = (profile or self._default_profile).lower()
        versions: set[str] = set()

        # The renamed directory answers for the old name here too: a dataset
        # recorded against the old name lists versions before loading.
        candidates = [profile_name]
        renamed = self._resolve_renamed(profile_name)
        if renamed and renamed.lower() != profile_name:
            candidates.append(renamed.lower())

        for candidate in candidates:
            if versions:
                break
            for specs_dir in self._specs_dirs:
                profile_dir = _inside(specs_dir, candidate)
                if profile_dir is not None and profile_dir.is_dir():
                    for version_dir in profile_dir.iterdir():
                        if has_profile_file(version_dir):
                            versions.add(version_dir.name)

        # Numeric order, not text: "1.10" outranks "1.9". versions[-1] is what
        # every caller means by latest.
        return sorted(versions, key=version_sort_key)

    def list_profiles(self: Self) -> list[str]:
        """List available profiles.

        Searches both user and built-in specs directories.

        Returns:
            List of profile names (e.g., ["miappe", "isa", "darwin-core"]).
        """
        profiles = set()

        # Search both user and built-in specs
        for specs_dir in self._specs_dirs:
            if not specs_dir.exists():
                continue
            for item in specs_dir.iterdir():
                if item.is_dir() and not item.name.startswith("_"):
                    # Check if any subdirectory holds a profile
                    for version_dir in item.iterdir():
                        if has_profile_file(version_dir):
                            # Lowercased, because that is the name every other
                            # method resolves by: a user directory "JERM" beside
                            # a built-in "jerm" is one profile whose versions are
                            # merged, not two profiles that happen to look alike.
                            profiles.add(item.name.lower())
                            break

        return sorted(profiles)

    def is_user_defined(self: Self, profile: str, version: str | None = None) -> bool:
        """Check if a profile (or specific version) is user-defined.

        Args:
            profile: Profile name.
            version: Optional version to check. If None, checks if any version is user-defined.

        Returns:
            True if the profile/version exists in user specs directory.
        """
        profile = profile.lower()
        profile_dir = _inside(self._user_specs_dir, profile)

        if profile_dir is None or not profile_dir.exists():
            return False

        if version:
            version_dir = _inside(profile_dir, version)
            return version_dir is not None and has_profile_file(version_dir)

        # Check if any version exists in user specs
        for version_dir in profile_dir.iterdir():
            if has_profile_file(version_dir):
                return True

        return False


def _version_hint(data: dict[str, Any], error: Mapping[str, Any]) -> str:
    """A second sentence naming a format-version mismatch, when that is the cause.

    "Extra inputs are not permitted" names the key it rejected but not why, and
    the why is usually that the profile was written for a newer metaseed. Only
    added for that error kind: on a genuine typo the version is not the reason.
    """
    if error.get("type") != "extra_forbidden":
        return ""
    declared = str(data.get("spec_version", "0.1"))
    if version_sort_key(declared) <= version_sort_key(SUPPORTED_SPEC_VERSION):
        return ""
    return (
        f" (the profile declares spec_version {declared}; "
        f"this metaseed supports up to {SUPPORTED_SPEC_VERSION})"
    )
