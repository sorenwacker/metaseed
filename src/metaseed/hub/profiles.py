"""Profiles between the user's specs directory and a hub's published specs.

A profile lives locally as ``<specs dir>/<name>/<version>/profile.yaml`` or
``profile.linkml.yaml``. Pushing sends it; the hub publishes it or refuses
under its version-bump gate. Pulling writes a published one as
``profile.yaml``, never over a local one of either format. The files are found,
read and checked by the profile loader's own functions, so what is listed is
what loads, and a name cannot lead out of the specs directory (#746).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from metaseed.specs.loader import (
    YAML_PROFILE,
    SpecLoadError,
    has_profile_file,
    parse_profile_text,
    profile_dir,
    profile_file_in,
)
from metaseed.specs.schema import ProfileSpec


class HubSpecApi(Protocol):
    """What the profile exchange needs from a hub client."""

    def list_specs(self) -> list[dict[str, Any]]: ...

    def get_spec(self, name: str, version: str) -> str: ...

    def push_spec(
        self, yaml_text: str, *, publish: bool = False, audience: str | None = None
    ) -> tuple[dict[str, Any], bool]: ...

    def unpublish_spec(self, spec_id: str) -> dict[str, Any]: ...

    def delete_spec_draft(self, name: str, version: str) -> bool: ...


@dataclass(frozen=True)
class ProfileRef:
    """A profile name and version, as both sides identify one."""

    name: str
    version: str


def _version_dir(specs_dir: Path, ref: ProfileRef) -> Path:
    """The directory of ``ref``; a name leading out of ``specs_dir`` is refused."""
    found = profile_dir(specs_dir, ref.name, ref.version)
    if found is None:
        raise ValueError(
            f"{ref.name!r} {ref.version!r} is not a profile name and version "
            "inside the specs directory"
        )
    return found


def local_profiles(specs_dir: Path) -> list[ProfileRef]:
    """Every profile under the user specs directory, in either format."""
    if not specs_dir.is_dir():
        return []
    return sorted(
        (
            ProfileRef(version_dir.parent.name, version_dir.name)
            for version_dir in specs_dir.glob("*/*")
            if has_profile_file(version_dir)
        ),
        key=lambda r: (r.name, r.version),
    )


class UnreadableProfileError(ValueError):
    """A local profile file exists but cannot be read as a profile (#596)."""


def _local_file(specs_dir: Path, ref: ProfileRef) -> Path | None:
    """The local profile file of ``ref``, in whichever format, or None."""
    try:
        return profile_file_in(_version_dir(specs_dir, ref))
    except SpecLoadError as exc:
        raise UnreadableProfileError(str(exc)) from exc


def _local_spec(specs_dir: Path, ref: ProfileRef) -> ProfileSpec | None:
    """The local profile of ``ref``, read as loading it would, or None."""
    path = _local_file(specs_dir, ref)
    if path is None:
        return None
    try:
        spec = parse_profile_text(
            path.read_text(encoding="utf-8"), path, f"{ref.name}:{ref.version}"
        )
    except SpecLoadError as exc:
        raise UnreadableProfileError(str(exc)) from exc
    if spec is None:
        raise UnreadableProfileError(f"{path} is empty")
    return spec


def local_hash(specs_dir: Path, ref: ProfileRef) -> str | None:
    """The content hash of the local profile, or None when there is none.

    Raises:
        UnreadableProfileError: When the file is not valid YAML, repeats a
            key, or holds content the profile format refuses; the message is
            the reader's.
        ValueError: When the name or version leads out of ``specs_dir``.
    """
    spec = _local_spec(specs_dir, ref)
    if spec is None:
        return None
    from metaseed.specs import content_hash

    return content_hash(spec)


@dataclass(frozen=True)
class ProfilePushOutcome:
    kind: str
    """``draft`` (the caller's private draft, created or updated),
    ``published`` (new for every hub user), or ``identical`` (the hub
    already held exactly this publication)."""
    content_hash: str
    visibility: str
    """``draft`` or ``published``: what the hub holds after the push."""
    audience: str | None = None
    """For a publication, the collaboration URN it reached, or ``None`` for
    every hub user. Always ``None`` for a draft."""

    def message(self, name: str, version: str, hub_url: str) -> str:
        """The push's result as the command line and the web page report it."""
        where = (
            f"for {short_audience(self.audience)}"
            if self.audience
            else "for every hub user"
        )
        said = {
            "draft": f"Pushed {name} {version} to {hub_url} as your private draft",
            "published": f"Published {name} {version} on {hub_url} {where}",
            "identical": f"{name} {version} is already published on {hub_url}, "
            "unchanged",
        }[self.kind]
        return f"{said} (content hash {self.content_hash[:12]})."


SRAM_GROUP_PREFIX = "urn:mace:surf.nl:sram:group:"
"""The prefix every collaboration and group URN the hub reports starts with."""


def short_audience(urn: str | None) -> str:
    """A collaboration URN as a person names it, without the fixed prefix."""
    if not urn:
        return "everyone"
    return urn.removeprefix(SRAM_GROUP_PREFIX)


def is_callers(entry: dict[str, Any]) -> bool:
    """Whether a hub listing entry belongs to the caller's own account.

    An entry the hub does not mark ``mine`` is not the caller's: treating it as
    theirs would offer to unpublish or replace someone else's (#834).
    """
    return bool(entry.get("mine", False))


def caller_entries(
    listed: list[dict[str, Any]],
) -> dict[tuple[str, str], dict[str, Any]]:
    """What the caller's account holds per name and version.

    Their publication, else their draft. The one selection behind the profile
    panel, ``metaseed hub profiles`` and unpublishing (#834).
    """
    held: dict[tuple[str, str], dict[str, Any]] = {}
    for entry in listed:
        if not is_callers(entry):
            continue
        key = (entry["name"], entry["version"])
        if key not in held or entry.get("visibility") == "published":
            held[key] = entry
    return held


def push_profile(
    hub: HubSpecApi,
    specs_dir: Path,
    ref: ProfileRef,
    *,
    publish: bool = False,
    audience: str | None = None,
) -> ProfilePushOutcome:
    """Push the local profile to the hub.

    By default it lands as the caller's private draft: publishing shares a
    specification with other people, which is not a decision a push makes on
    its own. ``publish`` asks for that explicitly, and ``audience`` narrows it
    from every hub user to one collaboration.

    Args:
        hub: The hub client.
        specs_dir: The user specs directory to read the profile from.
        ref: Which profile, by name and version.
        publish: Release it rather than keeping a private draft.
        audience: With ``publish``, the collaboration or group URN to release
            it to; ``None`` reaches every user of the hub.

    Raises:
        ValueError: If ``audience`` is given without ``publish``. A draft is
            private and is shared per person or per collaboration instead, so
            the hub would refuse it; saying so here costs no round trip.
        FileNotFoundError: If no such user-local profile exists.
        metaseed.hub.client.HubApiError: When the hub refuses (409 under its
            version-bump gate, 422 for a document it cannot read, 403 for a
            collaboration the token is not in).
    """
    if audience is not None and not publish:
        raise ValueError(
            "An audience only applies when you publish. A draft is private; "
            "share it with the collaboration instead."
        )
    spec = _local_spec(specs_dir, ref)
    path = _local_file(specs_dir, ref)
    if spec is None or path is None:
        raise FileNotFoundError(
            f"No user-local profile {ref.name} {ref.version} in {specs_dir}"
        )
    # The hub reads metaseed's format: a LinkML profile goes as the same
    # profile written in it, as saving one would write it.
    if path.name == YAML_PROFILE:
        text = path.read_text(encoding="utf-8")
    else:
        from metaseed.specs.builder import SpecBuilder

        text = SpecBuilder.from_spec(spec).to_yaml()
    row, created = hub.push_spec(text, publish=publish, audience=audience)
    visibility = str(row.get("visibility") or ("published" if publish else "draft"))
    kind = "identical" if (visibility == "published" and not created) else visibility
    return ProfilePushOutcome(
        kind, str(row.get("content_hash") or ""), visibility, row.get("audience")
    )


def unpublish_profile(hub: HubSpecApi, ref: ProfileRef) -> bool:
    """Withdraw the caller's published ``ref`` to a private draft.

    Returns:
        False when the caller's account holds no published specification of
        that name and version; True once withdrawn.
    """
    mine = caller_entries(hub.list_specs()).get((ref.name, ref.version))
    if mine is None or mine.get("visibility") != "published":
        return False
    hub.unpublish_spec(str(mine["id"]))
    return True


def delete_draft(hub: HubSpecApi, ref: ProfileRef) -> bool:
    """Delete the caller's draft ``ref`` on the hub.

    Returns:
        False when the caller holds no draft of that name and version; True
        once deleted.
    """
    return hub.delete_spec_draft(ref.name, ref.version)


@dataclass(frozen=True)
class ProfilePullTarget:
    """Where a pulled profile lands, or why it does not."""

    kind: str
    """``new``, ``identical``, ``differs`` (present locally with other content),
    or ``unusable`` (a name or version no local profile can have: one leading
    out of the specs directory)."""
    ref: ProfileRef


def profile_pull_target(
    specs_dir: Path, ref: ProfileRef, remote_hash: str | None
) -> ProfilePullTarget:
    """Decide whether the hub's ``ref`` can be written locally."""
    try:
        mine = local_hash(specs_dir, ref)
    except UnreadableProfileError:
        # A file is there, and a pull would replace it unread.
        return ProfilePullTarget("differs", ref)
    except ValueError:
        # Listed, so one such name on the hub does not cost the whole list.
        return ProfilePullTarget("unusable", ref)
    if mine is None:
        return ProfilePullTarget("new", ref)
    if remote_hash is not None and mine == remote_hash:
        return ProfilePullTarget("identical", ref)
    return ProfilePullTarget("differs", ref)


def pull_profile(
    hub: HubSpecApi, specs_dir: Path, ref: ProfileRef
) -> ProfilePullTarget:
    """Write the hub's published ``ref`` into the specs directory.

    A local profile at that name and version, in either format, is never
    replaced: the outcome says whether it is identical or differs, and nothing
    is written.

    Raises:
        ValueError: When the name or version leads out of ``specs_dir``, or
            the hub's answer is not a profile; nothing is written.
    """
    version_dir = _version_dir(specs_dir, ref)
    remote_hash = next(
        (
            s.get("content_hash")
            for s in hub.list_specs()
            if s["name"] == ref.name and s["version"] == ref.version
        ),
        None,
    )
    target = profile_pull_target(specs_dir, ref, remote_hash)
    if target.kind != "new":
        return target
    text = hub.get_spec(ref.name, ref.version)
    path = version_dir / YAML_PROFILE
    try:
        spec = parse_profile_text(text, path, f"{ref.name}:{ref.version}")
    except SpecLoadError as exc:
        raise ValueError(
            f"The hub's {ref.name} {ref.version} is not a profile: {exc}"
        ) from exc
    if spec is None:
        raise ValueError(f"The hub's {ref.name} {ref.version} is not a profile: empty")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return target
