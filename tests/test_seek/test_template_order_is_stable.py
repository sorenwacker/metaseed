"""The ISA Templates download is the same file in every process (#521, gap 6).

Template-bound entities of one level were taken from a set, so their order
followed Python's string hashing and changed with ``PYTHONHASHSEED``: a drift
check against a fresh export reported false differences. See
docs/guides/seek-export.md, *Install the ISA Templates*.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

_SPEC: dict[str, Any] = {
    "name": "test-order",
    "version": "1.0",
    "root_entity": "Investigation",
    "entities": {
        "Investigation": {
            "fields": [
                {"name": "title", "type": "string"},
                {"name": "studies", "type": "list", "items": "Study"},
            ],
            "seek": {"role": "Investigation"},
        },
        "Study": {
            "fields": [
                {"name": "title", "type": "string"},
                {"name": "sources", "type": "list", "items": "Source"},
                {"name": "assays", "type": "list", "items": "Assay"},
            ],
            "seek": {"role": "Study"},
        },
        "Source": {
            "fields": [{"name": "Source Name", "type": "string", "isa_tag": "source"}],
            "seek": {"role": "Sample", "template": "T source"},
        },
        "Assay": {
            "fields": [
                {"name": "title", "type": "string"},
                {"name": "zeta", "type": "list", "items": "Zeta"},
                {"name": "alpha", "type": "list", "items": "Alpha"},
                {"name": "mu", "type": "list", "items": "Mu"},
            ],
            "seek": {"role": "Assay"},
        },
        # Three materials of one level, declared out of alphabetical order.
        **{
            name: {
                "fields": [
                    {"name": "Input", "type": "string", "isa_tag": "input"},
                    {
                        "name": f"{name} id",
                        "type": "string",
                        "isa_tag": "other_material",
                    },
                ],
                "seek": {"role": "Sample", "template": f"T {name}"},
            }
            for name in ("Zeta", "Alpha", "Mu")
        },
    },
}

_EXPORT = """
import json, sys
from metaseed import MetaseedClient
from metaseed.seek.templates import to_isa_template_json
spec = json.load(open(sys.argv[1]))
profile = MetaseedClient.from_spec(spec).facade.profile_spec
sys.stdout.write(json.dumps(to_isa_template_json(profile)))
"""


def _export(spec_file: Path, seed: str) -> str:
    env = {**os.environ, "PYTHONHASHSEED": seed}
    return subprocess.run(
        [sys.executable, "-c", _EXPORT, str(spec_file)],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    ).stdout


def test_the_download_is_byte_identical_across_processes(tmp_path: Path) -> None:
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(_SPEC))

    outputs = {_export(spec_file, seed) for seed in ("1", "2", "3", "4", "5")}

    assert len(outputs) == 1, "the template file differs between processes"


def test_templates_of_one_level_follow_the_profile_s_declaration_order(
    tmp_path: Path,
) -> None:
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(_SPEC))

    names = [t["metadata"]["name"] for t in json.loads(_export(spec_file, "1"))["data"]]

    assert names[:4] == ["T source", "T Zeta", "T Alpha", "T Mu"], names
