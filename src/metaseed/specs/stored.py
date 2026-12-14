"""A user's stored specification that the current rules refuse (#540).

A rule added to the specification format applies to every specification saved
before it, and one that breaks the rule no longer loads. These functions find
such a specification among the user's own and store a corrected text, checked
as a load would check it, so a repair is never written in a state that cannot
be opened. Shipped profiles are not repaired here: they are gated by the
library's own tests.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from metaseed.paths import get_user_specs_dir
from metaseed.specs.loader import SpecLoader, SpecLoadError, parse_profile_text
from metaseed.specs.schema import ProfileSpec


@dataclass(frozen=True)
class RefusedSpecification:
    """One of the user's stored specifications that does not load, and why.

    Attributes:
        profile: The specification's name.
        version: Its version.
        path: The stored file.
        text: The file's text.
        problem: Why the current rules refuse it.
    """

    profile: str
    version: str
    path: Path
    text: str
    problem: str


def _user_profile_file(profile: str, version: str) -> Path | None:
    """The file the loader reads for ``profile`` ``version``, if it is the user's."""
    try:
        path = SpecLoader(profile).find_profile_file(version, profile)
    except SpecLoadError:
        return None
    if path is None:
        return None
    if not path.resolve().is_relative_to(get_user_specs_dir().resolve()):
        return None
    return path


def refused_user_specification(
    profile: str, version: str
) -> RefusedSpecification | None:
    """The user's stored ``profile`` ``version``, if the current rules refuse it.

    Args:
        profile: The specification's name.
        version: Its version.

    Returns:
        The refused specification, or None when it loads or is not one of the
        user's own.
    """
    path = _user_profile_file(profile, version)
    if path is None:
        return None
    text = path.read_text(encoding="utf-8")
    try:
        parse_profile_text(text, path, f"{profile}:{version}")
    except SpecLoadError as error:
        return RefusedSpecification(profile, version, path, text, str(error))
    return None


def repair_user_specification(profile: str, version: str, text: str) -> ProfileSpec:
    """Store ``text`` as the user's ``profile`` ``version`` once it passes the rules.

    Args:
        profile: The specification's name.
        version: Its version.
        text: The corrected text, in the stored file's format.

    Returns:
        The specification the text describes.

    Raises:
        FileNotFoundError: If ``profile`` ``version`` is not one of the user's
            stored specifications.
        SpecLoadError: If the text still fails; nothing is written.
    """
    path = _user_profile_file(profile, version)
    if path is None:
        raise FileNotFoundError(f"No specification of yours named {profile} {version}")
    spec = parse_profile_text(text, path, f"{profile}:{version}")
    if spec is None:
        raise SpecLoadError(f"The text for {profile} {version} is empty")
    # Written beside the file and moved over it, so a failed write leaves the
    # stored specification as it was.
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".repair-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
        # mkstemp makes the file private; the repaired one keeps the stored mode.
        Path(temporary).chmod(path.stat().st_mode & 0o777)
        Path(temporary).replace(path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return spec
