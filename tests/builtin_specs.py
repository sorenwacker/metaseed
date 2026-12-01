"""A SpecLoader that sees only the specs packaged in this repository.

Suites that validate the shipped specs must enumerate and load them from the
package, never through user-directory shadowing: a stale authoring copy under
the developer's data dir once hid a broken packaged example locally while CI,
with no user dir, failed on it. Skipping "user-defined" profiles is the wrong
predicate — a profile can be both, and then the packaged copy escapes the
suite exactly on the machine where it was authored.
"""

from pathlib import Path
from unittest import mock

from metaseed.specs.loader import SpecLoader
from metaseed.specs.schema import ProfileSpec

_NO_USER_SPECS = Path("/nonexistent-user-specs")


def builtin_only_loader(profile: str = "miappe") -> SpecLoader:
    """Build a SpecLoader whose user specs directory cannot resolve."""
    with mock.patch(
        "metaseed.specs.loader.get_user_specs_dir", return_value=_NO_USER_SPECS
    ):
        return SpecLoader(profile=profile)


ROOT = Path(__file__).resolve().parents[1]


def _data_dirs(name: str) -> list[Path]:
    """The ``specs`` or ``examples`` directories the distributions publish.

    The core's and ``metaseed_profiles``' sit at the package root; an adapter
    distribution's inside its ``metaseed.<name>`` package (ADR 007).
    """
    found = [ROOT / "src" / "metaseed" / name]
    found += sorted(
        d for d in ROOT.glob(f"packages/*/src/**/{name}") if d.parent.name != name
    )
    return [d for d in found if d.is_dir()]


#: Where those distributions keep their profiles and their examples.
SPECS_DIRS: list[Path] = _data_dirs("specs")
EXAMPLES_DIRS: list[Path] = _data_dirs("examples")


def shipped_profile_dir(profile: str, version: str) -> Path:
    """The directory of a published profile version, in whichever distribution."""
    for specs in SPECS_DIRS:
        if (specs / profile / version).is_dir():
            return specs / profile / version
    raise FileNotFoundError(f"No published profile {profile} {version}")


def example_dir(profile: str, version: str) -> Path:
    """The examples of a published profile version, in whichever distribution."""
    for examples in EXAMPLES_DIRS:
        if (examples / profile / version).is_dir():
            return examples / profile / version
    raise FileNotFoundError(f"No published example for {profile} {version}")


def shipped_example_files() -> list[Path]:
    """Every published example dataset, across the distributions."""
    return sorted(path for d in EXAMPLES_DIRS for path in d.glob("*/*/*.yaml"))


def shipped_profile_files() -> list[Path]:
    """The profile file of every shipped profile version, in whichever format.

    The shipped profiles are LinkML (``profile.linkml.yaml``); a plugin or a
    person's own profile may be either. Tests enumerate through this rather than
    a glob, so a format change cannot leave a gate parametrized with nothing.
    """
    from metaseed.specs.loader import LINKML_PROFILE, YAML_PROFILE

    return sorted(
        path
        for name in (LINKML_PROFILE, YAML_PROFILE)
        for specs in SPECS_DIRS
        for path in specs.glob(f"*/*/{name}")
    )


def shipped_profiles() -> list[tuple[str, str]]:
    """(profile, version) of every shipped profile."""
    return [(p.parent.parent.name, p.parent.name) for p in shipped_profile_files()]


def read_profile_file(path: Path) -> ProfileSpec:
    """The profile a file holds, parsed as written, without the loader's merging."""
    import yaml

    from metaseed.specs.linkml import from_linkml
    from metaseed.specs.loader import LINKML_PROFILE

    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if path.name == LINKML_PROFILE:
        return from_linkml(data)
    return ProfileSpec.model_validate(data)
