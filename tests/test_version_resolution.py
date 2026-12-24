"""Version resolution: pre-release tags, ``pN`` hotfixes and unbundled series."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from opnsense_openapi import (
    endpoint_exists,
    find_best_matching_spec,
    is_version_covered,
    newest_spec_version,
)
from opnsense_openapi.cli import app
from opnsense_openapi.endpoints import resolve_validation_spec
from opnsense_openapi.specs import (
    InvalidVersionError,
    _normalize_version,
    _version_key,
)
from opnsense_openapi.utils import normalize_release_version, validate_version

runner = CliRunner()


@pytest.fixture
def specs_dir(tmp_path: Path) -> Iterator[Path]:
    """A specs directory holding 25.7.4, 25.7.6, 26.7.5 and 26.7.11."""
    for v in ("25.7.4", "25.7.6", "26.7.5", "26.7.11"):
        (tmp_path / f"opnsense-{v}.json").write_text('{"paths": {"/api/a/b/c": {"get": {}}}}')
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=tmp_path):
        yield tmp_path


# --- parsing and ordering ---


@pytest.mark.parametrize(
    ("raw", "normalized"),
    [
        ("26.7.11p3", "26.7.11"),
        ("26.7.11p3_1", "26.7.11"),
        ("26.7.11_3", "26.7.11"),
        ("27.1.b_12", "27.1.b"),
        ("26.7.r2", "26.7.r2"),
        ("26.7.11", "26.7.11"),
    ],
)
def test_normalize_version_strips_hotfix_and_patch_suffixes(raw: str, normalized: str) -> None:
    assert _normalize_version(raw) == normalized


def test_hotfix_and_patch_suffix_share_the_release_key() -> None:
    assert _version_key("26.7.11p3") == _version_key("26.7.11") == _version_key("26.7.11_3")
    assert _version_key("26.7.11p3_1") == _version_key("26.7.11")
    assert _version_key("v26.7.11") == _version_key("26.7.11")


def test_prereleases_order_before_their_release() -> None:
    order = ["27.1.a", "27.1.b", "27.1.r1", "27.1.r2", "27.1", "27.1.1"]
    keys = [_version_key(v) for v in order]
    assert keys == sorted(keys)
    assert len(set(keys)) == len(keys)
    assert _version_key("26.7.11") < _version_key("27.1.a")
    assert _version_key("27.1.b_12") == _version_key("27.1.b")


@pytest.mark.parametrize(
    "bad", ["", "26", "26.7.x", "26.7.11p", "26.7.11.1", "26.7\n", " 26.7", "26.7.r2x", "x"]
)
def test_version_key_rejects_non_versions(bad: str) -> None:
    with pytest.raises(ValueError, match="Invalid version format"):
        _version_key(bad)


# --- one resolution rule ---


@pytest.mark.parametrize("version", ["26.7.11p3", "26.7.11p3_1", "26.7.11_3", "v26.7.11"])
def test_hotfix_resolves_to_its_release(specs_dir: Path, version: str) -> None:
    assert find_best_matching_spec(version).name == "opnsense-26.7.11.json"
    assert is_version_covered(version)
    assert endpoint_exists("a/b/c", version=version)
    assert resolve_validation_spec(version).name == "opnsense-26.7.11.json"


def test_hotfix_between_specs_floors(specs_dir: Path) -> None:
    assert find_best_matching_spec("26.7.8p2").name == "opnsense-26.7.5.json"
    assert not is_version_covered("26.7.8p2")


def test_release_candidate_falls_back_to_older_series(
    specs_dir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """26.7.r2 sorts below every 26.7.x spec, so the previous series answers."""
    with caplog.at_level(logging.WARNING, logger="opnsense_openapi.specs"):
        path = find_best_matching_spec("26.7.r2")
    assert path.name == "opnsense-25.7.6.json"
    assert len([r for r in caplog.records if "No bundled spec" in r.getMessage()]) == 1
    assert not is_version_covered("26.7.r2")
    assert endpoint_exists("a/b/c", version="26.7.r2")


@pytest.mark.parametrize("version", ["27.1", "27.1.b", "27.1.b_12", "27.1.3", "v27.1"])
def test_unbundled_series_falls_back_with_warning(
    specs_dir: Path, caplog: pytest.LogCaptureFixture, version: str
) -> None:
    with caplog.at_level(logging.WARNING, logger="opnsense_openapi.specs"):
        assert find_best_matching_spec(version).name == "opnsense-26.7.11.json"
        assert find_best_matching_spec(version, mode="highest").name == "opnsense-26.7.11.json"
    assert len([r for r in caplog.records if "No bundled spec" in r.getMessage()]) == 2
    assert not is_version_covered(version)
    assert endpoint_exists("a/b/c", version=version)
    assert resolve_validation_spec(version).name == "opnsense-26.7.11.json"


def test_bundled_series_does_not_warn(specs_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="opnsense_openapi.specs"):
        find_best_matching_spec("26.7.8")
        find_best_matching_spec("26.7.99p1")
    assert not caplog.records


def test_version_older_than_every_spec_is_an_error(specs_dir: Path) -> None:
    with pytest.raises(FileNotFoundError, match=r"No spec found at or below version 24\.1\.1"):
        find_best_matching_spec("24.1.1")
    with pytest.raises(FileNotFoundError):
        endpoint_exists("a/b/c", version="24.1.1")
    with pytest.raises(RuntimeError, match=r"no bundled spec at or below version '24.1.1'"):
        resolve_validation_spec("24.1.1")
    assert not is_version_covered("24.1.1")


@pytest.mark.parametrize("bad", ["26.7.x", "26", "../../x", "26.7\n", ""])
def test_not_a_version_raises_one_documented_error(specs_dir: Path, bad: str) -> None:
    with pytest.raises(InvalidVersionError, match="Invalid version format"):
        find_best_matching_spec(bad)
    with pytest.raises(FileNotFoundError):
        endpoint_exists("a/b/c", version=bad)
    with pytest.raises(RuntimeError, match="invalid version"):
        resolve_validation_spec(bad)
    assert is_version_covered(bad) is False


def test_newest_spec_version_is_series_scoped(specs_dir: Path) -> None:
    assert newest_spec_version("26.7") == "26.7.11"
    with pytest.raises(FileNotFoundError):
        newest_spec_version("27.1")
    for not_a_series in ("26.7.11p3", "26.7.r2", "27.1.b"):
        with pytest.raises(ValueError, match="major_minor"):
            newest_spec_version(not_a_series)


# --- release-version validation for download/generate ---


@pytest.mark.parametrize("bad", ["24.7\n", "24.7 ", "\n24.7", "24.7.1\n"])
def test_validate_version_rejects_trailing_newline_and_space(bad: str) -> None:
    assert not validate_version(bad)


def test_normalize_release_version_strips_v() -> None:
    assert normalize_release_version("v24.7") == "24.7"
    assert normalize_release_version("24.7.1") == "24.7.1"
    with pytest.raises(ValueError, match="Invalid version format"):
        normalize_release_version("24.7\n")


@pytest.mark.parametrize("command", ["download", "generate", "setup"])
@pytest.mark.parametrize("bad", ["24.7\n", "26.7.r2", "nope"])
def test_cli_rejects_invalid_release_version_without_traceback(command: str, bad: str) -> None:
    with patch("opnsense_openapi.pipeline.SourceDownloader") as downloader:
        result = runner.invoke(app, [command, bad])
    assert result.exit_code == 1
    assert "Invalid version format" in result.stderr
    assert isinstance(result.exception, SystemExit)
    downloader.assert_not_called()


def test_cli_generate_names_the_spec_without_v_prefix(tmp_path: Path) -> None:
    with (
        patch("opnsense_openapi.pipeline.SourceDownloader") as downloader,
        patch("opnsense_openapi.pipeline.ControllerParser"),
        patch("opnsense_openapi.pipeline.OpenApiGenerator") as generator,
    ):
        downloader.return_value.download.return_value = tmp_path / "a" / "b" / "controllers"
        generator.return_value.generate.return_value = tmp_path / "out.json"
        result = runner.invoke(app, ["generate", "v24.7", "--output", str(tmp_path)])
    assert result.exit_code == 0, result.output
    downloader.return_value.download.assert_called_once_with("24.7", force=False)
    assert generator.return_value.generate.call_args.args[1] == "24.7"


@pytest.mark.parametrize("command", ["serve-docs", "build-client"])
def test_cli_spec_lookup_reports_invalid_version_without_traceback(
    command: str, tmp_path: Path
) -> None:
    args = {
        "serve-docs": ["serve-docs", "--no-auto-detect", "--version", "26.7.zz"],
        "build-client": ["build-client", "--version", "26.7.zz", "--output", str(tmp_path)],
    }[command]
    result = runner.invoke(app, args)
    assert result.exit_code == 1
    assert "Invalid version format: 26.7.zz" in result.stderr
    assert isinstance(result.exception, SystemExit)
