"""Tests for the check CLI command."""

from pathlib import Path

from typer.testing import CliRunner

from metaseed.cli import app

runner = CliRunner()


class TestCheckCommand:
    """Tests for check command."""

    def test_check_valid_file(self, tmp_path: Path) -> None:
        """Check valid file returns success."""
        content = """
unique_id: INV001
title: Test Investigation
description: A test
contacts:
  - investigation_id: INV001
    name: Test Person
studies:
  - unique_id: STU001
    investigation_id: INV001
    title: Test Study
"""
        file_path = tmp_path / "investigation.yaml"
        file_path.write_text(content)

        result = runner.invoke(app, ["check", str(file_path)])
        assert result.exit_code == 0
        assert "passed" in result.stdout.lower()

    def test_check_invalid_file(self, tmp_path: Path) -> None:
        """Check invalid file returns error."""
        content = """
unique_id: INV001
# missing title
"""
        file_path = tmp_path / "investigation.yaml"
        file_path.write_text(content)

        result = runner.invoke(app, ["check", str(file_path)])
        assert result.exit_code == 1
        assert "title" in result.stdout.lower()

    def test_check_nonexistent_file(self) -> None:
        """Check nonexistent file returns input error."""
        result = runner.invoke(app, ["check", "/nonexistent/file.yaml"])
        assert result.exit_code == 2
        # Error message is in stderr
        assert result.stderr is not None
        assert "path not found" in result.stderr.lower()

    def test_check_directory(self, tmp_path: Path) -> None:
        """Check directory with valid files."""
        content = """
unique_id: INV001
title: Test Investigation
description: A test
contacts:
  - name: Test Person
studies:
  - unique_id: STU001
    investigation_id: INV001
    title: Test Study
"""
        (tmp_path / "investigation.yaml").write_text(content)

        result = runner.invoke(app, ["check", str(tmp_path)])
        assert result.exit_code == 0

    def test_check_empty_directory(self, tmp_path: Path) -> None:
        """Check empty directory shows warning but succeeds."""
        result = runner.invoke(app, ["check", str(tmp_path)])
        assert result.exit_code == 0  # Warnings don't cause failure
        assert "no yaml" in result.stdout.lower()

    def test_check_with_profile(self, tmp_path: Path) -> None:
        """Check with explicit profile option."""
        content = """
unique_id: INV001
title: Test Investigation
description: A test
contacts:
  - name: Test Person
studies:
  - unique_id: STU001
    investigation_id: INV001
    title: Test Study
"""
        file_path = tmp_path / "investigation.yaml"
        file_path.write_text(content)

        result = runner.invoke(
            app, ["check", str(file_path), "--profile", "miappe", "--version", "1.1"]
        )
        assert result.exit_code == 0

    def test_check_invalid_profile(self, tmp_path: Path) -> None:
        """Check with invalid profile returns config error."""
        content = "unique_id: INV001"
        file_path = tmp_path / "test.yaml"
        file_path.write_text(content)

        result = runner.invoke(
            app, ["check", str(file_path), "--profile", "nonexistent_profile"]
        )
        assert result.exit_code == 3
        # Error message is in stderr
        assert result.stderr is not None
        assert "unknown profile" in result.stderr.lower()

    def test_check_verbose(self, tmp_path: Path) -> None:
        """Check with verbose option shows details."""
        content = """
unique_id: INV001
title: Test Investigation
description: A test
contacts:
  - name: Test Person
studies:
  - unique_id: STU001
    investigation_id: INV001
    title: Test Study
"""
        file_path = tmp_path / "investigation.yaml"
        file_path.write_text(content)

        result = runner.invoke(app, ["check", str(file_path), "--verbose"])
        assert result.exit_code == 0
        # Verbose should show files checked and/or entity counts
        assert (
            "files" in result.stdout.lower() or "investigation" in result.stdout.lower()
        )

    def test_check_quiet_valid(self, tmp_path: Path) -> None:
        """Check with quiet option suppresses success output."""
        content = """
unique_id: INV001
title: Test Investigation
description: A test
contacts:
  - name: Test Person
studies:
  - unique_id: STU001
    investigation_id: INV001
    title: Test Study
"""
        file_path = tmp_path / "investigation.yaml"
        file_path.write_text(content)

        result = runner.invoke(app, ["check", str(file_path), "--quiet"])
        assert result.exit_code == 0
        assert result.stdout.strip() == ""

    def test_check_quiet_invalid(self, tmp_path: Path) -> None:
        """Check with quiet option still shows errors."""
        content = """
unique_id: INV001
# missing title
"""
        file_path = tmp_path / "investigation.yaml"
        file_path.write_text(content)

        result = runner.invoke(app, ["check", str(file_path), "--quiet"])
        assert result.exit_code == 1
        # Errors should still be shown even with quiet
        assert len(result.stdout.strip()) > 0

    def test_check_invalid_yaml(self, tmp_path: Path) -> None:
        """Check file with invalid YAML syntax."""
        content = """
unique_id: INV001
  bad_indent: invalid
"""
        file_path = tmp_path / "invalid.yaml"
        file_path.write_text(content)

        result = runner.invoke(app, ["check", str(file_path)])
        assert result.exit_code == 1


class TestProfilesCommand:
    """Tests for profiles command."""

    def test_profiles_list(self) -> None:
        """List profiles shows available profiles."""
        result = runner.invoke(app, ["profiles"])
        assert result.exit_code == 0
        assert "miappe" in result.stdout.lower()

    def test_profiles_verbose(self) -> None:
        """Profiles with verbose shows versions."""
        result = runner.invoke(app, ["profiles", "--verbose"])
        assert result.exit_code == 0
        assert "version" in result.stdout.lower()

    def test_profiles_default_marker(self) -> None:
        """Profiles shows default marker."""
        result = runner.invoke(app, ["profiles"])
        assert result.exit_code == 0
        assert "default" in result.stdout.lower()

    def test_profiles_verbose_short_flag_is_uppercase_v(self) -> None:
        """-V enables verbose; -v is reserved for --version and is rejected."""
        result = runner.invoke(app, ["profiles", "-V"])
        assert result.exit_code == 0
        assert "version" in result.stdout.lower()

        rejected = runner.invoke(app, ["profiles", "-v"])
        assert rejected.exit_code != 0


class TestExitCodes:
    """Tests for CLI exit codes."""

    def test_exit_code_success(self, tmp_path: Path) -> None:
        """Exit code 0 for success."""
        content = """
unique_id: INV001
title: Test Investigation
description: A test
contacts:
  - name: Test Person
studies:
  - unique_id: STU001
    investigation_id: INV001
    title: Test Study
"""
        file_path = tmp_path / "investigation.yaml"
        file_path.write_text(content)

        result = runner.invoke(app, ["check", str(file_path)])
        assert result.exit_code == 0

    def test_exit_code_validation_error(self, tmp_path: Path) -> None:
        """Exit code 1 for validation errors."""
        content = "unique_id: INV001"  # missing title
        file_path = tmp_path / "investigation.yaml"
        file_path.write_text(content)

        result = runner.invoke(app, ["check", str(file_path)])
        assert result.exit_code == 1

    def test_exit_code_input_error(self) -> None:
        """Exit code 2 for input errors (file not found)."""
        result = runner.invoke(app, ["check", "/nonexistent/path"])
        assert result.exit_code == 2

    def test_exit_code_config_error(self, tmp_path: Path) -> None:
        """Exit code 3 for config errors (unknown profile)."""
        content = "unique_id: INV001"
        file_path = tmp_path / "test.yaml"
        file_path.write_text(content)

        result = runner.invoke(
            app, ["check", str(file_path), "--profile", "nonexistent"]
        )
        assert result.exit_code == 3


def _stored(tmp_path: Path, client: object, name: str = "stored") -> Path:
    """Write ``client``'s dataset the way the dataset manager stores it."""
    import json

    flat = client.serialize()  # type: ignore[attr-defined]
    path = tmp_path / f"{name}.json"
    path.write_text(
        json.dumps(
            {
                "name": name,
                "profile": flat["profile"],
                "version": flat["version"],
                "entities": flat["entities"],
                "modified": "2026-12-10T00:00:00+00:00",
                "created": "2026-12-10T00:00:00+00:00",
            }
        )
    )
    return path


class TestCheckStoredDataset:
    """A dataset file metaseed saved was validated as one record of the default
    profile: its ``name``, ``entities`` and ``created`` were reported as fields
    no one wrote, and its entities were never checked (#548)."""

    def test_a_valid_stored_dataset_passes(self, tmp_path: Path) -> None:
        import yaml

        from metaseed import MetaseedClient

        client = MetaseedClient("miappe")
        client.load_nested(
            yaml.safe_load(
                """
unique_id: INV001
title: Test Investigation
description: A test
contacts:
  - investigation_id: INV001
    name: Test Person
studies:
  - unique_id: STU001
    investigation_id: INV001
    title: Test Study
"""
            )
        )
        assert client.validate().valid

        result = runner.invoke(app, ["check", str(_stored(tmp_path, client))])

        assert result.exit_code == 0, result.stdout
        assert "passed" in result.stdout.lower()

    def test_the_entities_are_checked_under_the_file_s_own_profile(
        self, tmp_path: Path
    ) -> None:
        from metaseed import MetaseedClient

        client = MetaseedClient("isa")
        inv = client.create_entity(
            "Investigation", {"identifier": "I1", "title": "inv"}, skip_validation=True
        )
        client.create_entity(
            "Study",
            {"identifier": "S1", "title": "study"},
            parent_id=inv.id,
            skip_validation=True,
        )

        result = runner.invoke(app, ["check", str(_stored(tmp_path, client))])

        assert result.exit_code == 1
        assert "sources" in result.stdout
        assert "is not a field" not in result.stdout
        assert "isa" in result.stdout


class TestCheckStoredDatasetWithoutItsProfile:
    """A profile that cannot be loaded ended in a traceback (#835, review R087)."""

    def _file(self, tmp_path: Path, profile: str) -> Path:
        import json

        path = tmp_path / "test-missing-profile.json"
        path.write_text(
            json.dumps(
                {
                    "name": "test-missing-profile",
                    "profile": profile,
                    "version": "1.0",
                    "entities": [],
                }
            )
        )
        return path

    def test_a_profile_named_on_the_command_line(self, tmp_path: Path) -> None:
        result = runner.invoke(
            app,
            ["check", str(self._file(tmp_path, "miappe")), "--profile", "test-bogus"],
        )

        assert result.exit_code == 3, result.output
        assert "test-bogus" in result.output
        assert result.exception is None or isinstance(result.exception, SystemExit)

    def test_a_profile_the_file_records(self, tmp_path: Path) -> None:
        result = runner.invoke(app, ["check", str(self._file(tmp_path, "test-gone"))])

        assert result.exit_code == 3, result.output
        assert "test-gone" in result.output
