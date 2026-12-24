"""Tests for logging configuration."""

import io
import json
import logging
import sys
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest

from opnsense_openapi.logging import (
    SimpleConsoleFormatter,
    StructuredFileFormatter,
    get_logger,
    setup_logging,
)


def _owned(logger: logging.Logger) -> list[logging.Handler]:
    """Return the handlers on ``logger`` that setup_logging added."""
    return [h for h in logger.handlers if getattr(h, "_opnsense_openapi_owned", False)]


@pytest.fixture(autouse=True)
def _restore_root_logger() -> Iterator[None]:
    """Put the root logger back as found after each test."""
    root = logging.getLogger()
    level = root.level
    before = list(root.handlers)
    yield
    for handler in list(root.handlers):
        if handler not in before:
            root.removeHandler(handler)
            handler.close()
    root.setLevel(level)


class TestSimpleConsoleFormatter:
    """Tests for SimpleConsoleFormatter."""

    def test_format_basic_message(self) -> None:
        """Test basic message formatting."""
        formatter = SimpleConsoleFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Test message",
            args=(),
            exc_info=None,
        )
        output = formatter.format(record)
        assert output == "INFO: Test message"

    def test_format_with_args(self) -> None:
        """Test message formatting with arguments."""
        formatter = SimpleConsoleFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.WARNING,
            pathname="test.py",
            lineno=10,
            msg="User %s logged in",
            args=("alice",),
            exc_info=None,
        )
        output = formatter.format(record)
        assert output == "WARNING: User alice logged in"

    def test_format_different_levels(self) -> None:
        """Test formatting with different log levels."""
        formatter = SimpleConsoleFormatter()
        levels = [
            (logging.DEBUG, "DEBUG"),
            (logging.INFO, "INFO"),
            (logging.WARNING, "WARNING"),
            (logging.ERROR, "ERROR"),
            (logging.CRITICAL, "CRITICAL"),
        ]

        for level, level_name in levels:
            record = logging.LogRecord(
                name="test",
                level=level,
                pathname="test.py",
                lineno=10,
                msg="Test",
                args=(),
                exc_info=None,
            )
            output = formatter.format(record)
            assert output == f"{level_name}: Test"


class TestStructuredFileFormatter:
    """Tests for StructuredFileFormatter."""

    def test_format_basic_message(self) -> None:
        """Test basic JSON formatting."""
        formatter = StructuredFileFormatter()
        record = logging.LogRecord(
            name="test.module",
            level=logging.INFO,
            pathname="test.py",
            lineno=42,
            msg="Test message",
            args=(),
            exc_info=None,
        )
        record.module = "test"
        record.funcName = "test_function"

        output = formatter.format(record)
        data = json.loads(output)

        assert data["level"] == "INFO"
        assert data["logger"] == "test.module"
        assert data["message"] == "Test message"
        assert data["module"] == "test"
        assert data["function"] == "test_function"
        assert data["line"] == 42

    def test_format_with_timestamp(self) -> None:
        """Test that timestamp is in ISO8601 format."""
        formatter = StructuredFileFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Test",
            args=(),
            exc_info=None,
        )
        record.module = "test"
        record.funcName = "test_func"

        output = formatter.format(record)
        data = json.loads(output)

        # Verify ISO8601 format by parsing it
        timestamp = datetime.fromisoformat(data["timestamp"])
        assert isinstance(timestamp, datetime)
        # Should include timezone info
        assert data["timestamp"].endswith("+00:00") or data["timestamp"].endswith("Z")

    def test_format_with_exception(self) -> None:
        """Test formatting with exception information."""
        formatter = StructuredFileFormatter()

        try:
            raise ValueError("Test error")
        except ValueError:
            import sys

            exc_info = sys.exc_info()

        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname="test.py",
            lineno=10,
            msg="Error occurred",
            args=(),
            exc_info=exc_info,
        )
        record.module = "test"
        record.funcName = "test_func"

        output = formatter.format(record)
        data = json.loads(output)

        assert data["level"] == "ERROR"
        assert data["message"] == "Error occurred"
        assert "exception" in data
        assert "ValueError: Test error" in data["exception"]
        assert "Traceback" in data["exception"]


class TestSetupLogging:
    """Tests for setup_logging function."""

    def test_default_setup(self, caplog: pytest.LogCaptureFixture) -> None:
        """Test default logging setup (console only, INFO level)."""
        logger = setup_logging()

        assert logger == logging.getLogger()
        assert logger.level == logging.INFO
        assert len(_owned(logger)) == 1
        assert isinstance(_owned(logger)[0], logging.StreamHandler)

    def test_custom_level(self) -> None:
        """Test setting custom log level."""
        logger = setup_logging(level="DEBUG")
        assert logger.level == logging.DEBUG

        logger = setup_logging(level="WARNING")
        assert logger.level == logging.WARNING

    def test_debug_environment_variable(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test DEBUG environment variable sets debug level."""
        monkeypatch.setenv("DEBUG", "1")
        logger = setup_logging()
        assert logger.level == logging.DEBUG

    def test_console_disabled(self) -> None:
        """Test disabling console logging."""
        logger = setup_logging(console=False)
        assert len(_owned(logger)) == 0

    def test_file_logging(self, tmp_path: Path) -> None:
        """Test file logging setup."""
        log_file = tmp_path / "test.log"
        logger = setup_logging(log_file=log_file)

        # Should have both console and file handlers
        assert len(_owned(logger)) == 2
        file_handlers = [h for h in _owned(logger) if isinstance(h, logging.FileHandler)]
        assert len(file_handlers) == 1

        # Test that file is created
        assert log_file.exists()

    def test_file_logging_creates_directories(self, tmp_path: Path) -> None:
        """Test that file logging creates parent directories."""
        log_file = tmp_path / "logs" / "app" / "test.log"
        setup_logging(log_file=log_file)

        assert log_file.parent.exists()
        assert log_file.exists()

    def test_file_only_logging(self, tmp_path: Path) -> None:
        """Test file-only logging (no console)."""
        log_file = tmp_path / "test.log"
        logger = setup_logging(console=False, log_file=log_file)

        assert len(_owned(logger)) == 1
        assert isinstance(_owned(logger)[0], logging.FileHandler)

    def test_logging_output_console(self, capfd: pytest.CaptureFixture[str]) -> None:
        """Test console logging output format."""
        setup_logging(level="INFO")
        logger = logging.getLogger("test")

        logger.info("Test message")

        captured = capfd.readouterr()
        assert "INFO: Test message" in captured.out

    def test_logging_output_file(self, tmp_path: Path) -> None:
        """Test file logging output format."""
        log_file = tmp_path / "test.log"
        setup_logging(level="INFO", log_file=log_file, console=False)
        logger = logging.getLogger("test.module")

        logger.info("Test file message")

        # Read and parse the log file
        content = log_file.read_text(encoding="utf-8").strip()
        data = json.loads(content)

        assert data["level"] == "INFO"
        assert data["message"] == "Test file message"
        assert data["logger"] == "test.module"
        assert "timestamp" in data
        # Verify ISO8601 format
        datetime.fromisoformat(data["timestamp"])

    def test_multiple_log_entries(self, tmp_path: Path) -> None:
        """Test multiple log entries are written correctly."""
        log_file = tmp_path / "test.log"
        setup_logging(level="DEBUG", log_file=log_file, console=False)
        logger = logging.getLogger("test")

        logger.debug("Debug message")
        logger.info("Info message")
        logger.warning("Warning message")
        logger.error("Error message")

        # Read all log entries
        lines = log_file.read_text(encoding="utf-8").strip().split("\n")
        assert len(lines) == 4

        # Parse each line and verify
        levels = ["DEBUG", "INFO", "WARNING", "ERROR"]
        for i, line in enumerate(lines):
            data = json.loads(line)
            assert data["level"] == levels[i]

    def test_own_handlers_replaced_on_setup(self) -> None:
        """Test that handlers added by an earlier call are replaced, not stacked."""
        logger1 = setup_logging()
        handler_count_1 = len(_owned(logger1))

        logger2 = setup_logging(level="DEBUG")

        assert logger1 is logger2
        assert handler_count_1 == len(_owned(logger2)) == 1

    def test_setup_twice_does_not_duplicate_output(self, capfd: pytest.CaptureFixture[str]) -> None:
        """Test that a message is printed once after two setup calls."""
        setup_logging()
        setup_logging()

        logging.getLogger("test").info("only once")

        assert capfd.readouterr().out.count("only once") == 1

    def test_host_handlers_left_alone(self) -> None:
        """Test that handlers the package did not add survive setup_logging."""
        host_handler = logging.NullHandler()
        root = logging.getLogger()
        root.addHandler(host_handler)

        setup_logging()
        setup_logging(level="DEBUG")

        assert host_handler in root.handlers

    def test_closed_stream_not_reused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test that the console handler follows sys.stdout, not a stale stream."""
        first = io.StringIO()
        monkeypatch.setattr(sys, "stdout", first)
        setup_logging()
        first.close()

        second = io.StringIO()
        monkeypatch.setattr(sys, "stdout", second)
        logging.getLogger("test").info("after close")

        assert "INFO: after close" in second.getvalue()

    @pytest.mark.parametrize("value", ["0", "false", "no", "off", ""])
    def test_debug_environment_variable_false_values(
        self, monkeypatch: pytest.MonkeyPatch, value: str
    ) -> None:
        """Test that a false-valued DEBUG variable leaves the level at INFO."""
        monkeypatch.setenv("DEBUG", value)
        assert setup_logging().level == logging.INFO

    @pytest.mark.parametrize("value", ["1", "true", "TRUE", "yes", "on"])
    def test_debug_environment_variable_true_values(
        self, monkeypatch: pytest.MonkeyPatch, value: str
    ) -> None:
        """Test that a true-valued DEBUG variable sets the level to DEBUG."""
        monkeypatch.setenv("DEBUG", value)
        assert setup_logging().level == logging.DEBUG


class TestGetLogger:
    """Tests for get_logger function."""

    def test_get_logger_returns_logger(self) -> None:
        """Test that get_logger returns a Logger instance."""
        logger = get_logger("test.module")
        assert isinstance(logger, logging.Logger)
        assert logger.name == "test.module"

    def test_get_logger_same_instance(self) -> None:
        """Test that get_logger returns the same instance for the same name."""
        logger1 = get_logger("test.module")
        logger2 = get_logger("test.module")
        assert logger1 is logger2

    def test_get_logger_different_instances(self) -> None:
        """Test that different names return different loggers."""
        logger1 = get_logger("module1")
        logger2 = get_logger("module2")
        assert logger1 is not logger2
        assert logger1.name != logger2.name


class TestStructuredFileFormatterExtra:
    """Tests for the optional ``extra_fields`` record attribute (#244)."""

    @staticmethod
    def _record() -> logging.LogRecord:
        return logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="m",
            args=(),
            exc_info=None,
        )

    def test_extra_fields_emitted_under_extra_key(self) -> None:
        record = self._record()
        record.extra_fields = {"request_id": "abc", "n": 3}
        data = json.loads(StructuredFileFormatter().format(record))
        assert data["extra"] == {"request_id": "abc", "n": 3}

    def test_no_extra_key_without_extra_fields(self) -> None:
        data = json.loads(StructuredFileFormatter().format(self._record()))
        assert "extra" not in data
