"""``prefer_<profile>`` must name one of the profiles merged (#779).

Review finding 38: the strategy looked the profile up among the merged ones by
``name/version`` and, finding none, took the first profile for every field. So
``-s prefer_miappe`` or a typo merged as ``first_wins``, reported the strategy
as ``prefer_miappe`` and called every conflict "resolved via prefer_miappe".
"""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from metaseed.cli.app import app
from metaseed.specs.merge import merge

PROFILES = [("miappe", "1.1"), ("isa", "1.0")]


@pytest.mark.parametrize("preferred", ["miappe", "miappe/1.2", "isa/1.1", "mixs/6.0"])
def test_a_preferred_profile_not_merged_is_refused(preferred: str) -> None:
    with pytest.raises(ValueError, match=r"miappe/1\.1.*isa/1\.0"):
        merge(profiles=PROFILES, strategy=f"prefer_{preferred}")


def test_a_merged_profile_is_preferred() -> None:
    result = merge(profiles=PROFILES, strategy="prefer_isa/1.0")

    assert result.strategy_used == "prefer_isa/1.0"


def test_the_cli_refuses_it_with_an_input_error(tmp_path) -> None:
    output = tmp_path / "merged.yaml"

    result = CliRunner().invoke(
        app,
        ["merge", "miappe/1.1", "isa/1.0", "-s", "prefer_miappe", "-o", str(output)],
    )

    assert result.exit_code == 2, result.output
    assert "miappe/1.1" in result.output
    assert not output.exists()
