"""Tests for logging configuration.

These tests verify the documented logging behavior.
"""

import io
import logging

from metaseed.logging import configure_logging


class TestConfigureLogging:
    """Tests for configure_logging function."""

    def teardown_method(self) -> None:
        """Reset logging after each test."""
        root_logger = logging.getLogger("metaseed")
        root_logger.handlers.clear()
        root_logger.setLevel(logging.WARNING)

    def test_default_level_is_warning(self) -> None:
        """Default log level is WARNING."""
        configure_logging()
        logger = logging.getLogger("metaseed")
        assert logger.level == logging.WARNING

    def test_debug_level(self) -> None:
        """Can set DEBUG level."""
        configure_logging(level="DEBUG")
        logger = logging.getLogger("metaseed")
        assert logger.level == logging.DEBUG

    def test_info_level(self) -> None:
        """Can set INFO level."""
        configure_logging(level="INFO")
        logger = logging.getLogger("metaseed")
        assert logger.level == logging.INFO

    def test_custom_stream(self) -> None:
        """Can set custom output stream."""
        stream = io.StringIO()
        configure_logging(level="INFO", stream=stream)
        logger = logging.getLogger("metaseed.test")
        logger.info("test message")
        output = stream.getvalue()
        assert "test message" in output

    def test_cli_mode_format(self) -> None:
        """CLI mode uses compact format."""
        stream = io.StringIO()
        configure_logging(level="INFO", stream=stream, cli_mode=True)
        logger = logging.getLogger("metaseed.test")
        logger.info("test message")
        output = stream.getvalue()
        assert output.startswith("INFO:")
        assert "test message" in output

    def test_standard_format(self) -> None:
        """Standard mode includes timestamp and module."""
        stream = io.StringIO()
        configure_logging(level="INFO", stream=stream, cli_mode=False)
        logger = logging.getLogger("metaseed.test")
        logger.info("test message")
        output = stream.getvalue()
        assert "metaseed.test" in output
        assert "test message" in output

    def test_integer_level(self) -> None:
        """Can use integer log level."""
        configure_logging(level=logging.DEBUG)
        logger = logging.getLogger("metaseed")
        assert logger.level == logging.DEBUG


class TestTheStandardPattern:
    """The module documents `logging.getLogger(__name__)` as THE pattern.

    It also used to export a `get_logger` wrapper that only called that, which
    contradicted its own guidance; the wrapper is gone and this pins the rule
    so it does not come back.
    """

    def test_no_module_wraps_the_standard_getter(self) -> None:
        from pathlib import Path

        source = Path(__file__).resolve().parent.parent / "src" / "metaseed"
        offenders = [
            str(path.relative_to(source))
            for path in sorted(source.rglob("*.py"))
            if "def get_logger" in path.read_text()
        ]

        assert not offenders, f"a logging wrapper reappeared in: {offenders}"


class TestModuleLoggers:
    """Tests that modules use proper logging."""

    def test_comparator_has_logger(self) -> None:
        """Comparator module has logger."""
        from metaseed.specs.merge import comparator

        assert hasattr(comparator, "logger")

    def test_merger_has_logger(self) -> None:
        """Merger module has logger."""
        from metaseed.specs.merge import merger

        assert hasattr(merger, "logger")

    def test_loader_has_logger(self) -> None:
        """Loader module has logger."""
        from metaseed.specs import loader

        assert hasattr(loader, "logger")


def test_a_value_with_a_line_break_cannot_forge_a_second_record(capsys):
    """A request value logged verbatim used to start a new line -- a fake
    entry with whatever level and text the sender chose."""
    import io
    import logging

    from metaseed.logging import OneLineFormatter, configure_logging

    stream = io.StringIO()
    configure_logging(level=logging.INFO, stream=stream, cli_mode=True)
    logging.getLogger("metaseed.test").info(
        "loaded %s", "test-name\nERROR: forged entry\rmore"
    )
    lines = [line for line in stream.getvalue().splitlines() if line]
    assert len(lines) == 1, lines
    assert "forged entry" in lines[0] and "\n" not in lines[0]
    handler = logging.getLogger("metaseed").handlers[0]
    assert isinstance(handler.formatter, OneLineFormatter)


_CHILD_BEFORE_ROOT = """\
name: test-order
version: "1.0"
root_entity: Survey
entities:
  Sample:
    fields:
      - name: sample_id
        type: string
        example: S1
  Survey:
    fields:
      - name: title
        type: string
        example: Spring survey
      - name: samples
        type: list
        items: Sample
"""


def test_a_profile_label_stays_on_one_line_under_a_hosts_logging(caplog, tmp_path):
    """A host keeps its own log formatter, so a profile label built from a
    request (a hub reference, a profile name) is put on one line where the
    label enters the logs, not only by ``OneLineFormatter``."""
    import logging

    from metaseed.specs.loader import parse_profile_text

    with caplog.at_level(logging.WARNING, logger="metaseed"):
        parse_profile_text(
            _CHILD_BEFORE_ROOT,
            tmp_path / "profile.yaml",
            "test-name\nERROR: forged entry:1.0",
        )

    [record] = [r for r in caplog.records if "containment order" in r.getMessage()]
    assert "forged entry" in record.getMessage()
    assert "\n" not in record.getMessage()
