"""Profile version format and content hashing.

A profile spec carries two unrelated version fields, and confusing them is easy:

* ``ProfileSpec.spec_version`` versions the **specification format** -- the YAML
  vocabulary metaseed understands. It changes when metaseed gains a construct.
* ``ProfileSpec.version`` versions the **profile** -- one metadata standard such
  as MIAPPE. It changes when the standard's entities, fields, or constraints
  change. This module governs that field only.

A profile version is ``MAJOR.MINOR`` or ``MAJOR.MINOR.PATCH``, a missing PATCH
being zero. MAJOR means a dataset that validated under the previous version may
fail under this one; MINOR means every dataset valid under the previous version
is still valid; PATCH means only editorial text changed. Which bump a given edit
needs is decided by :mod:`metaseed.specs.compare`, not here.

The content hash answers a different question. A version number says how a spec
relates to its predecessor; it does not identify a spec. Two files can both
declare ``cinema`` ``1.1`` and hold different content, so the hash gives each
exact document a stable name.

See `docs/api/schema-specs.md#profile-versioning`.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from metaseed.specs.schema import ProfileSpec

PROFILE_VERSION_PATTERN: re.Pattern[str] = re.compile(r"^\d+\.\d+(\.\d+)?$")
"""The accepted shape of ``ProfileSpec.version``: ``MAJOR.MINOR[.PATCH]``.

PATCH records an editorial change -- descriptions, display names, labels,
examples -- that leaves validation, exports and identifiers as they were.
``1.2`` and ``1.2.0`` are the same version.
"""

HASH_ALGORITHM = "sha256"
"""Digest used by :func:`content_hash`, named in the returned value."""

SHORT_HASH_DIGITS = 12
"""Hex digits kept by :func:`short_hash`. Display only -- compare on the full hash."""


def version_sort_key(version: str) -> tuple[int, tuple[int, ...] | str]:
    """A sort key that orders versions numerically: ``1.9`` before ``1.10``.

    Both "latest version" answers sorted version strings as text, so releasing
    1.10 after 1.9 made *latest* step backwards to 1.9. A profile version's
    missing PATCH is zero, so ``1.2`` and ``1.2.0`` get the same key; anything
    unparseable — a stray directory name — sorts before every real version
    rather than crashing or winning.

    Args:
        version: The version string, usually a spec directory name.

    Returns:
        A tuple sortable against other keys from this function.
    """
    parts = version.split(".")
    if parts and all(part.isdigit() for part in parts):
        numbers = [int(part) for part in parts]
        numbers += [0] * (3 - len(numbers))
        return (1, tuple(numbers))
    return (0, version)


SUPPORTED_SPEC_VERSION = "0.9"
"""The highest ``spec_version`` this metaseed understands.

Documentation listed the format versions; nothing in the code knew which of them
it could read, so a profile using a newer construct failed with a message naming
the rejected key and not the reason. See ``docs/api/schema-specs.md``.
"""


def check_profile_version(value: str) -> str | None:
    """Report why ``value`` is not a valid profile version.

    Args:
        value: The candidate ``ProfileSpec.version``.

    Returns:
        A message naming the offending value and the rule, or None if valid.
    """
    if PROFILE_VERSION_PATTERN.match(value):
        return None
    return (
        f"profile version {value!r} is not MAJOR.MINOR or MAJOR.MINOR.PATCH: it "
        f"must match {PROFILE_VERSION_PATTERN.pattern} (for example '1.0', '2.1' "
        "or '1.2.1'). MAJOR means datasets valid under the previous version may "
        "fail; MINOR means they stay valid; PATCH means only descriptions, "
        "display names, labels or examples changed. The specification format "
        "version is the separate 'spec_version' field."
    )


def require_profile_version(value: str) -> str:
    """Return ``value`` if it is a valid profile version.

    Args:
        value: The candidate ``ProfileSpec.version``.

    Returns:
        The unchanged value.

    Raises:
        ValueError: If the value is not ``MAJOR.MINOR[.PATCH]``.
    """
    problem = check_profile_version(value)
    if problem is not None:
        raise ValueError(problem)
    return value


def parse_profile_version(value: str) -> tuple[int, int, int]:
    """Split a profile version into its ``(major, minor, patch)`` integers.

    Args:
        value: A profile version.

    Returns:
        The three components as integers, a missing PATCH as ``0``, so versions
        order numerically (``1.10`` is after ``1.9``) and ``1.2`` equals ``1.2.0``.

    Raises:
        ValueError: If the value is not ``MAJOR.MINOR[.PATCH]``.
    """
    parts = [int(part) for part in require_profile_version(value).split(".")]
    major, minor, patch = parts + [0] * (3 - len(parts))
    return major, minor, patch


def other_spelling(value: str) -> str | None:
    """The other way to write ``value``: ``1.2`` for ``1.2.0`` and the reverse.

    Args:
        value: A profile version.

    Returns:
        The alternative spelling, or None when there is none (a non-zero PATCH,
        or a value that is not a profile version).
    """
    if check_profile_version(value):
        return None
    major, minor, patch = parse_profile_version(value)
    if patch:
        return None
    short = f"{major}.{minor}"
    return f"{short}.0" if value == short else short


def declared_bump(old_version: str, new_version: str) -> str:
    """Classify what a pair of version strings *claims* about compatibility.

    This reads the numbers only. Whether the claim is honest is what
    :func:`metaseed.specs.compare.required_bump` decides from the content.

    Args:
        old_version: The version being superseded.
        new_version: The version superseding it.

    Returns:
        ``"major"``, ``"minor"``, ``"patch"``, ``"none"`` (the same version,
        however spelled), or ``"downgrade"`` (the new version sorts before the
        old one).

    Raises:
        ValueError: If either value is not ``MAJOR.MINOR[.PATCH]``.
    """
    old = parse_profile_version(old_version)
    new = parse_profile_version(new_version)
    if new == old:
        return "none"
    if new < old:
        return "downgrade"
    if new[0] > old[0]:
        return "major"
    return "minor" if new[1] > old[1] else "patch"


_BUMP_RANK = {"downgrade": -1, "none": 0, "patch": 1, "minor": 2, "major": 3}


def bump_satisfies(declared: str, required: str) -> bool:
    """Whether the bump two version numbers declare covers the one required.

    The one answer for the MCP ``spec_compare`` tool, the comparison report and
    the hub's version check (#768). A downgrade covers nothing.

    Args:
        declared: What :func:`declared_bump` reads from the version numbers.
        required: What the changes need (:func:`metaseed.specs.compare.required_bump`).

    Returns:
        True when the declared bump is at least the required one.
    """
    if declared == "downgrade":
        return False
    return _BUMP_RANK[declared] >= _BUMP_RANK[required]


def canonical_json(spec: ProfileSpec) -> str:
    """Serialize a spec to its canonical form, the input to :func:`content_hash`.

    The canonicalization rule, and why each part of it is needed for the hash to
    be stable across a YAML round trip:

    * ``mode="json"`` -- enums and other rich types become JSON scalars, so a
      spec built in memory matches the same spec loaded from a file.
    * ``exclude_none=True`` -- in a profile YAML an omitted optional key and an
      explicit ``null`` state the same thing, so they must not hash differently.
      This is also what ``SpecBuilder.to_yaml`` writes, which is what makes the
      round trip exact rather than approximately equal.
    * Defaults kept -- a field written ``required: false`` and one omitting
      ``required`` both load as ``False`` and so already agree; keeping defaults
      means the hash reflects the loaded spec rather than the authoring style.
    * ``sort_keys=True`` -- mapping key order in the source YAML is not content.
      Reordering ``entities``, or the keys within a field, does not change the
      hash. Sequences (notably ``fields``) keep their order, because field order
      drives form and template layout and is therefore content.

    Args:
        spec: The profile spec to canonicalize.

    Returns:
        A deterministic JSON document.
    """
    return json.dumps(
        spec.model_dump(mode="json", exclude_none=True),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def content_hash(spec: ProfileSpec) -> str:
    """Return the canonical content hash of a spec.

    Args:
        spec: The profile spec to hash.

    Returns:
        ``"sha256:<64 hex digits>"``. Equal hashes mean identical content.
    """
    digest = hashlib.sha256(canonical_json(spec).encode("utf-8")).hexdigest()
    return f"{HASH_ALGORITHM}:{digest}"


def short_hash(spec: ProfileSpec) -> str:
    """Return an abbreviated content hash for display.

    Args:
        spec: The profile spec to hash.

    Returns:
        ``"sha256:<first 12 hex digits>"``. For logs and labels; compare on
        :func:`content_hash`.
    """
    return content_hash(spec)[: len(HASH_ALGORITHM) + 1 + SHORT_HASH_DIGITS]
