"""Comprehensive tests for the CLI."""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from opnsense_openapi.cli import app
from opnsense_openapi.client_builder import BuildResult, ClientBuildError

runner = CliRunner()


@pytest.fixture
def mock_downloader() -> Iterator[MagicMock]:
    with patch("opnsense_openapi.pipeline.SourceDownloader") as mock:
        yield mock


@pytest.fixture
def mock_parser() -> Iterator[MagicMock]:
    with patch("opnsense_openapi.pipeline.ControllerParser") as mock:
        yield mock


@pytest.fixture
def mock_generator() -> Iterator[MagicMock]:
    with patch("opnsense_openapi.pipeline.OpenApiGenerator") as mock:
        yield mock


@pytest.fixture
def mock_find_spec() -> Iterator[MagicMock]:
    with patch("opnsense_openapi.cli.find_best_matching_spec") as mock:
        yield mock


@pytest.fixture
def mock_client_init() -> Iterator[MagicMock]:
    with patch("opnsense_openapi.client.OPNsenseClient") as mock:
        yield mock


@pytest.fixture
def mock_validator() -> Iterator[MagicMock]:
    with patch("opnsense_openapi.cli.SpecValidator") as mock:
        yield mock


# === Download Command Tests ===


def test_download_success(mock_downloader: MagicMock) -> None:
    """Test successful download."""
    instance = mock_downloader.return_value
    instance.download.return_value = Path("tmp/controllers")

    result = runner.invoke(app, ["download", "25.7.6"])

    assert result.exit_code == 0
    assert "Stored controller files" in result.stdout
    instance.download.assert_called_once_with("25.7.6", force=False)


def test_download_options(mock_downloader: MagicMock) -> None:
    """Test download with options."""
    instance = mock_downloader.return_value
    instance.download.return_value = Path("custom/dir")

    result = runner.invoke(app, ["download", "24.7", "--dest", "custom", "--force"])

    assert result.exit_code == 0
    instance.download.assert_called_once_with("24.7", force=True)
    mock_downloader.assert_called_once_with(cache_dir=Path("custom"))


def test_download_failure(mock_downloader: MagicMock) -> None:
    """Test download failure handling."""
    instance = mock_downloader.return_value
    instance.download.side_effect = RuntimeError("Download failed")

    result = runner.invoke(app, ["download", "25.7.6"])

    assert result.exit_code == 1
    assert "Download failed" in result.stderr


# === Generate Command Tests ===


def test_generate_success(
    mock_downloader: MagicMock, mock_parser: MagicMock, mock_generator: MagicMock
) -> None:
    """Test successful generation."""
    # Setup mocks
    dl_instance = mock_downloader.return_value
    dl_instance.download.return_value = Path("tmp/source/src/opnsense/mvc/app/controllers")

    parser_instance = mock_parser.return_value
    parser_instance.parse_directory.return_value = [MagicMock()]

    gen_instance = mock_generator.return_value
    gen_instance.generate.return_value = Path("output/spec.json")

    result = runner.invoke(app, ["generate", "25.7.6", "--output", "out"])

    assert result.exit_code == 0
    assert f"Generated {Path('output/spec.json')}" in result.stdout

    # Check logic flow
    dl_instance.download.assert_called_once()
    parser_instance.parse_directory.assert_called_once()
    gen_instance.generate.assert_called_once()


def test_generate_missing_models_warning(
    mock_downloader: MagicMock, mock_parser: MagicMock, mock_generator: MagicMock
) -> None:
    """Test warning when models directory is missing."""
    # Setup mocks
    dl_instance = mock_downloader.return_value
    # Return a path that implies models dir won't exist relative to it in the mock fs
    dl_instance.download.return_value = Path("/non/existent/path/controllers")

    result = runner.invoke(app, ["generate", "25.7.6"])

    assert result.exit_code == 0
    assert "Warning: Models directory not found" in result.stdout


def test_generate_failure(mock_downloader: MagicMock) -> None:
    """Test generation failure at download stage."""
    mock_downloader.return_value.download.side_effect = RuntimeError("Git error")

    result = runner.invoke(app, ["generate", "25.7.6"])

    assert result.exit_code == 1
    assert "Git error" in result.stderr


# === Validate Command Tests ===


def test_validate_missing_credentials() -> None:
    """Test validation fails without env vars."""
    with patch.dict("os.environ", clear=True):
        result = runner.invoke(app, ["validate", "--version", "25.7.6"])
        assert result.exit_code == 1
        assert "Live validation requires credentials" in result.stderr


def test_validate_client_init_error(mock_client_init: MagicMock) -> None:
    """Test failure during client initialization."""
    mock_client_init.side_effect = Exception("Connection failed")

    with patch.dict(
        "os.environ", {"OPNSENSE_URL": "x", "OPNSENSE_API_KEY": "x", "OPNSENSE_API_SECRET": "x"}
    ):
        result = runner.invoke(app, ["validate", "--version", "25.7.6"])
        assert result.exit_code == 1
        assert "Failed to initialize client" in result.stderr


def test_validate_no_spec_found(mock_client_init: MagicMock, mock_find_spec: MagicMock) -> None:
    """Test validation fails if spec doesn't exist."""
    mock_find_spec.side_effect = FileNotFoundError

    with patch.dict(
        "os.environ", {"OPNSENSE_URL": "x", "OPNSENSE_API_KEY": "x", "OPNSENSE_API_SECRET": "x"}
    ):
        result = runner.invoke(app, ["validate", "--version", "25.7.6"])
        assert result.exit_code == 1
        assert "No spec found" in result.stderr


def test_validate_success(
    mock_client_init: MagicMock, mock_find_spec: MagicMock, mock_validator: MagicMock
) -> None:
    """Test successful validation run."""
    mock_find_spec.return_value = Path("spec.json")

    # Mock validator yielding one valid result
    validator_instance = mock_validator.return_value
    validator_instance.validate_endpoints.return_value = [
        {"path": "/api/test", "method": "GET", "valid": True, "error": None, "status": 200}
    ]

    with patch.dict(
        "os.environ", {"OPNSENSE_URL": "x", "OPNSENSE_API_KEY": "x", "OPNSENSE_API_SECRET": "x"}
    ):
        result = runner.invoke(app, ["validate", "--version", "25.7.6"])

        assert result.exit_code == 0
        assert "Crawling up to 50 safe GET endpoints" in result.stdout
        assert "1 passed, 0 failed" in result.stdout


def test_validate_failure_count(
    mock_client_init: MagicMock, mock_find_spec: MagicMock, mock_validator: MagicMock
) -> None:
    """Test validation with failures returns non-zero exit code."""
    mock_find_spec.return_value = Path("spec.json")

    validator_instance = mock_validator.return_value
    validator_instance.validate_endpoints.return_value = [
        {"path": "/api/bad", "method": "GET", "valid": False, "error": "Bad schema", "status": 200}
    ]

    with patch.dict(
        "os.environ", {"OPNSENSE_URL": "x", "OPNSENSE_API_KEY": "x", "OPNSENSE_API_SECRET": "x"}
    ):
        result = runner.invoke(app, ["validate", "--version", "25.7.6"])

        assert result.exit_code == 1
        assert "0 passed, 1 failed" in result.stdout


# === Build Client Command Tests ===


def _built(tmp_path: Path) -> BuildResult:
    return BuildResult(
        spec_path=Path("opnsense-25.7.6.json"),
        spec_version="25.7.6",
        generator_version="0.29.1",
        project_dir=tmp_path / "opnsense_openapi_client",
        import_root=tmp_path,
    )


@pytest.fixture
def mock_build() -> Iterator[MagicMock]:
    with patch("opnsense_openapi.client_builder.build_client") as mock:
        yield mock


def test_build_client_requires_output() -> None:
    """The output directory has no default for build-client."""
    result = runner.invoke(app, ["build-client", "--version", "25.7.6"])
    assert result.exit_code == 2


def test_build_client_success(mock_build: MagicMock, tmp_path: Path) -> None:
    """A successful build reports where the client is and how to import it."""
    mock_build.return_value = _built(tmp_path)

    result = runner.invoke(app, ["build-client", "--version", "25.7.6", "-o", str(tmp_path)])

    assert result.exit_code == 0
    assert "import opnsense_openapi_client" in result.stdout
    assert str(tmp_path) in result.stdout
    args, kwargs = mock_build.call_args
    assert args == ("25.7.6", tmp_path)
    assert kwargs == {"meta": "none", "overwrite": False, "allow_untested_generator": False}


def test_build_client_failure_shows_generator_error(mock_build: MagicMock, tmp_path: Path) -> None:
    """A failing generator exits 1 and its error output reaches the user."""
    mock_build.side_effect = ClientBuildError("generator failed\nboom on stderr")

    result = runner.invoke(app, ["build-client", "--version", "25.7.6", "-o", str(tmp_path)])

    assert result.exit_code == 1
    assert "boom on stderr" in result.stderr


def test_build_client_passes_options(mock_build: MagicMock, tmp_path: Path) -> None:
    """--meta, --overwrite and --allow-untested-generator reach the helper."""
    mock_build.return_value = _built(tmp_path)

    result = runner.invoke(
        app,
        [
            "build-client",
            "-v",
            "25.7.6",
            "-o",
            str(tmp_path),
            "--meta",
            "uv",
            "--overwrite",
            "--allow-untested-generator",
        ],
    )

    assert result.exit_code == 0
    assert mock_build.call_args.kwargs == {
        "meta": "uv",
        "overwrite": True,
        "allow_untested_generator": True,
    }


@patch("opnsense_openapi.client.OPNsenseClient")
def test_build_client_auto_detects_version(
    mock_client_cls: MagicMock,
    mock_build: MagicMock,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """build-client without --version uses OPNsenseClient auto-detect of OPNSENSE_URL."""
    # Auto-detection needs a configured address: there is no built-in fallback address.
    monkeypatch.setenv("OPNSENSE_URL", "https://fw.invalid")
    mock_build.return_value = _built(tmp_path)
    mock_client_cls.return_value._detected_version = "24.7.5"

    result = runner.invoke(app, ["build-client", "-o", str(tmp_path)])

    assert result.exit_code == 0
    assert mock_build.call_args.args[0] == "24.7.5"


@patch("opnsense_openapi.client.OPNsenseClient")
def test_build_client_auto_detect_failure_then_no_version(
    mock_client_cls: MagicMock, mock_build: MagicMock, tmp_path: Path
) -> None:
    """If auto-detect raises and no --version is given, command exits with hint."""
    mock_client_cls.side_effect = Exception("network down")

    result = runner.invoke(app, ["build-client", "-o", str(tmp_path)])

    assert result.exit_code == 1
    assert "Please specify --version" in result.stderr
    mock_build.assert_not_called()


# === Validate: spec-found / detected-version branches ===


def test_validate_no_version_and_detect_fails(mock_client_init: MagicMock) -> None:
    """validate() exits with 'Could not determine version' when detect returns None."""
    # Construct a client whose _detected_version is None
    instance = MagicMock()
    instance._detected_version = None
    mock_client_init.return_value = instance

    with patch.dict(
        "os.environ", {"OPNSENSE_URL": "x", "OPNSENSE_API_KEY": "x", "OPNSENSE_API_SECRET": "x"}
    ):
        result = runner.invoke(app, ["validate"])  # No --version

    assert result.exit_code == 1
    assert "Could not determine version" in result.stderr


def test_validate_uses_detected_version(
    mock_client_init: MagicMock, mock_find_spec: MagicMock, mock_validator: MagicMock
) -> None:
    """validate() picks up client._detected_version when --version omitted."""
    instance = MagicMock()
    instance._detected_version = "25.1.0"
    mock_client_init.return_value = instance

    mock_find_spec.return_value = Path("spec.json")
    mock_validator.return_value.validate_endpoints.return_value = []

    with patch.dict(
        "os.environ", {"OPNSENSE_URL": "x", "OPNSENSE_API_KEY": "x", "OPNSENSE_API_SECRET": "x"}
    ):
        result = runner.invoke(app, ["validate"])

    assert result.exit_code == 0
    assert "Detected version: 25.1.0" in result.stdout


def test_validate_skipped_result(
    mock_client_init: MagicMock, mock_find_spec: MagicMock, mock_validator: MagicMock
) -> None:
    """validate() prints SKIPPED for results that are neither valid nor errored."""
    mock_find_spec.return_value = Path("spec.json")
    mock_validator.return_value.validate_endpoints.return_value = [
        {
            "path": "/api/skipped",
            "method": "GET",
            "valid": False,
            "error": None,
            "status": None,
        }
    ]

    with patch.dict(
        "os.environ", {"OPNSENSE_URL": "x", "OPNSENSE_API_KEY": "x", "OPNSENSE_API_SECRET": "x"}
    ):
        result = runner.invoke(app, ["validate", "--version", "25.7.6"])

    assert result.exit_code == 0
    assert "SKIPPED" in result.stdout
    assert "0 passed, 0 failed, 1 skipped" in result.stdout


def test_validate_long_path_is_truncated(
    mock_client_init: MagicMock, mock_find_spec: MagicMock, mock_validator: MagicMock
) -> None:
    """validate() truncates long paths (>50 chars) with '...' when printing."""
    long_path = "/api/" + "x" * 80
    mock_find_spec.return_value = Path("spec.json")
    mock_validator.return_value.validate_endpoints.return_value = [
        {
            "path": long_path,
            "method": "GET",
            "valid": True,
            "error": None,
            "status": 200,
        }
    ]

    with patch.dict(
        "os.environ", {"OPNSENSE_URL": "x", "OPNSENSE_API_KEY": "x", "OPNSENSE_API_SECRET": "x"}
    ):
        result = runner.invoke(app, ["validate", "--version", "25.7.6"])

    assert result.exit_code == 0
    # Truncation marker
    assert "..." in result.stdout
    # Full long path should not appear unbroken
    assert long_path not in result.stdout


# === Setup Command Tests (3-step orchestration) ===


@pytest.fixture
def generator_ok() -> Iterator[None]:
    """Pretend the generator is installed at a tested version."""
    with (
        patch("opnsense_openapi.cli.find_generator", return_value="/usr/bin/gen"),
        patch("opnsense_openapi.cli.read_generator_version", return_value="0.29.1"),
    ):
        yield


@pytest.fixture
def setup_mocks(
    mock_downloader: MagicMock, mock_parser: MagicMock, mock_generator: MagicMock
) -> None:
    mock_downloader.return_value.download.return_value = Path(
        "/tmp/source/src/opnsense/mvc/app/controllers"
    )
    mock_parser.return_value.parse_directory.return_value = [MagicMock()]
    mock_generator.return_value.generate.return_value = Path("/tmp/spec.json")


@pytest.mark.usefixtures("generator_ok", "setup_mocks")
def test_setup_success(
    mock_build: MagicMock,
    mock_downloader: MagicMock,
    mock_parser: MagicMock,
    mock_generator: MagicMock,
    tmp_path: Path,
) -> None:
    """Full setup orchestration: download -> generate -> build-client."""
    mock_build.return_value = _built(tmp_path)

    result = runner.invoke(app, ["setup", "25.7.6", "--output", str(tmp_path)])

    assert result.exit_code == 0
    # All three orchestration banners should fire.
    assert "[1/3]" in result.stdout
    assert "[2/3]" in result.stdout
    assert "[3/3]" in result.stdout
    assert "Setup complete" in result.stdout
    mock_downloader.return_value.download.assert_called_once()
    mock_parser.return_value.parse_directory.assert_called_once()
    mock_generator.assert_called_once_with(tmp_path / "spec")
    mock_generator.return_value.generate.assert_called_once()
    # The client is built from the spec that was just generated, not from the package.
    assert mock_build.call_args.args == (Path("/tmp/spec.json"), tmp_path)


@pytest.mark.usefixtures("generator_ok", "setup_mocks")
def test_setup_default_output_is_under_the_current_directory(mock_build: MagicMock) -> None:
    mock_build.return_value = _built(Path("opnsense-client"))

    result = runner.invoke(app, ["setup", "25.7.6"])

    assert result.exit_code == 0
    assert mock_build.call_args.args[1] == Path("opnsense-client")


def test_setup_missing_generator_stops_before_download(mock_downloader: MagicMock) -> None:
    """setup exits with the install hint, before downloading anything."""
    with patch("shutil.which", return_value=None):
        result = runner.invoke(app, ["setup", "25.7.6"])

    assert result.exit_code == 1
    assert "uv tool install" in result.stderr
    mock_downloader.return_value.download.assert_not_called()


def test_setup_untested_generator_stops_before_download(mock_downloader: MagicMock) -> None:
    with (
        patch("opnsense_openapi.cli.find_generator", return_value="/usr/bin/gen"),
        patch("opnsense_openapi.cli.read_generator_version", return_value="0.1.0"),
    ):
        result = runner.invoke(app, ["setup", "25.7.6"])

    assert result.exit_code == 1
    assert "outside the tested range" in result.stderr
    mock_downloader.return_value.download.assert_not_called()


@pytest.mark.usefixtures("generator_ok")
def test_setup_download_failure(mock_downloader: MagicMock) -> None:
    """setup propagates a RuntimeError from the downloader as exit code 1."""
    mock_downloader.return_value.download.side_effect = RuntimeError("git failure")

    result = runner.invoke(app, ["setup", "25.7.6"])

    assert result.exit_code == 1
    assert "git failure" in result.stderr


@pytest.mark.usefixtures("generator_ok", "setup_mocks")
def test_setup_build_failure_shows_generator_error(mock_build: MagicMock) -> None:
    """setup surfaces a failing generator with its error output."""
    mock_build.side_effect = ClientBuildError("generator failed\nboom on stderr")

    result = runner.invoke(app, ["setup", "25.7.6"])

    assert result.exit_code == 1
    assert "boom on stderr" in result.stderr


@pytest.mark.usefixtures("generator_ok", "setup_mocks")
def test_setup_options_reach_the_helper(mock_build: MagicMock, tmp_path: Path) -> None:
    mock_build.return_value = _built(tmp_path)

    result = runner.invoke(
        app,
        ["setup", "25.7.6", "--overwrite", "--meta", "uv", "--allow-untested-generator"],
    )

    assert result.exit_code == 0
    assert mock_build.call_args.kwargs == {
        "meta": "uv",
        "overwrite": True,
        "allow_untested_generator": True,
    }
