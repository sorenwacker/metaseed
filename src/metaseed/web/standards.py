"""The standards a new dataset can be started from (ADR 010).

**New Dataset** in metaseed's web interface and in metaseed-hub lists the
installed profiles from :func:`standard_choices` and draws each one's versions
with the ``version_choices`` macro (``components/version_choices.html``). The
hub listed them with code of its own and offered **With Example** for whichever
version was chosen when only the latest had an example
(docs/architecture/ui-helpers.md, *Choosing a standard*).
"""

from __future__ import annotations

from typing import Any

from metaseed import examples
from metaseed.profiles import ProfileFactory
from metaseed.specs.loader import SpecLoader, SpecLoadError


def standard_choices() -> list[dict[str, Any]]:
    """Each installed profile a dataset can be started from.

    Returns:
        One entry per profile with any version: ``name``, ``display_name``,
        ``description`` and ``root_entity`` from its latest version;
        ``versions`` newest first in numeric order; ``latest_version``; and
        ``example_versions``, the versions that ship an example dataset.
    """
    standards: list[dict[str, Any]] = []
    for name in ProfileFactory().list_profiles():
        loader = SpecLoader(profile=name)
        versions = loader.list_versions(name)
        if not versions:
            continue
        latest = versions[-1]
        entry: dict[str, Any] = {
            "name": name,
            "display_name": name,
            "description": f"{name} metadata profile.",
            "root_entity": "Investigation",
            "versions": list(reversed(versions)),
            "latest_version": latest,
            "example_versions": [
                v for v in versions if examples.example_exists(name, v)
            ],
        }
        try:
            spec = loader.load_profile(latest, name)
        except SpecLoadError:
            standards.append(entry)
            continue
        entry["display_name"] = spec.display_name or name
        entry["description"] = spec.description or entry["description"]
        entry["root_entity"] = spec.root_entity
        standards.append(entry)
    return standards
