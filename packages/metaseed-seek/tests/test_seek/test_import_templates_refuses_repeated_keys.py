"""``metaseed seek import-templates`` refuses a profile that names a key twice (#501).

The command rewrites the profile it reads. Read last-value-wins, a repeated
key would be dropped from the file on ``--write`` without anyone being told.
"""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from metaseed.cli import app
from metaseed.cli.output import ExitCode

PROFILE = """\
version: "1.0"
name: test-repeated-key
root_entity: Study
entities:
  Study:
    seek:
      template: Test Template
      template: Other Template
    fields: []
"""


def test_a_profile_with_a_repeated_key_is_refused_naming_it(tmp_path: Path) -> None:
    profile = tmp_path / "profile.yaml"
    profile.write_text(PROFILE, encoding="utf-8")
    templates = tmp_path / "templates.json"
    templates.write_text(json.dumps({"data": []}), encoding="utf-8")

    result = CliRunner().invoke(
        app, ["seek", "import-templates", str(profile), str(templates), "--write"]
    )

    assert result.exit_code == ExitCode.INPUT_ERROR
    assert "repeated key 'template' (first on line 7)" in " ".join(
        result.output.split()
    )
    assert profile.read_text(encoding="utf-8") == PROFILE
