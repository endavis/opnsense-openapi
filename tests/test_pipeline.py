"""Tests for the download, parse, generate and version-detection steps behind the CLI."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import typer.main

from opnsense_openapi.cli import app
from opnsense_openapi.pipeline import (
    detect_firewall_version,
    download_source,
    generate_spec,
    models_dir_for,
)


def test_download_source_passes_cache_and_force() -> None:
    with patch("opnsense_openapi.pipeline.SourceDownloader") as downloader:
        downloader.return_value.download.return_value = Path("controllers")

        result = download_source("24.7", Path("cache"), force=True)

    downloader.assert_called_once_with(cache_dir=Path("cache"))
    downloader.return_value.download.assert_called_once_with("24.7", force=True)
    assert result == Path("controllers")


def test_download_source_lets_runtime_errors_through() -> None:
    with patch("opnsense_openapi.pipeline.SourceDownloader") as downloader:
        downloader.return_value.download.side_effect = RuntimeError("no network")

        with pytest.raises(RuntimeError, match="no network"):
            download_source("24.7")


def test_models_dir_is_found_next_to_the_controllers(tmp_path: Path) -> None:
    controllers = tmp_path / "mvc" / "app" / "controllers"
    controllers.mkdir(parents=True)
    models = tmp_path / "mvc" / "models"

    assert models_dir_for(controllers) is None

    models.mkdir()
    assert models_dir_for(controllers) == models


def test_generate_spec_reports_in_order_and_returns_the_result(tmp_path: Path) -> None:
    controllers = tmp_path / "mvc" / "app" / "controllers"
    controllers.mkdir(parents=True)
    (tmp_path / "mvc" / "models").mkdir()
    events: list[object] = []
    with (
        patch("opnsense_openapi.pipeline.ControllerParser") as parser,
        patch("opnsense_openapi.pipeline.OpenApiGenerator") as generator,
    ):
        parser.return_value.parse_directory.return_value = [object(), object()]

        def fake_generate(*args: object, **kwargs: object) -> Path:
            events.append("generate")
            return tmp_path / "spec.json"

        generator.return_value.generate.side_effect = fake_generate

        result = generate_spec(
            controllers,
            "24.7",
            tmp_path / "out",
            on_parsed=events.append,
            on_models_dir=events.append,
        )

    assert events == [2, tmp_path / "mvc" / "models", "generate"]
    assert (result.output_file, result.controller_count) == (tmp_path / "spec.json", 2)
    assert result.models_dir == tmp_path / "mvc" / "models"
    generator.assert_called_once_with(tmp_path / "out")
    assert generator.return_value.generate.call_args.kwargs["models_dir"] == result.models_dir


def test_generate_spec_without_models_dir_and_callbacks(tmp_path: Path) -> None:
    controllers = tmp_path / "mvc" / "app" / "controllers"
    controllers.mkdir(parents=True)
    with (
        patch("opnsense_openapi.pipeline.ControllerParser") as parser,
        patch("opnsense_openapi.pipeline.OpenApiGenerator") as generator,
    ):
        parser.return_value.parse_directory.return_value = []

        result = generate_spec(controllers, "24.7", tmp_path)

    assert result.models_dir is None
    assert generator.return_value.generate.call_args.kwargs["models_dir"] is None


def test_detect_firewall_version_returns_the_detected_version_and_closes() -> None:
    with patch("opnsense_openapi.client.OPNsenseClient") as client_cls:
        client_cls.return_value._detected_version = "26.7.11"

        version = detect_firewall_version("https://fw.invalid", "k", "s", verify_ssl=True)

    assert version == "26.7.11"
    client_cls.assert_called_once_with(
        base_url="https://fw.invalid",
        api_key="k",
        api_secret="s",
        verify_ssl=True,
        auto_detect_version=True,
    )
    client_cls.return_value.close.assert_called_once_with()


def test_detect_firewall_version_returns_none_when_not_reported() -> None:
    with patch("opnsense_openapi.client.OPNsenseClient") as client_cls:
        client_cls.return_value._detected_version = None

        assert detect_firewall_version("https://fw.invalid", "k", "s", verify_ssl=False) is None


def test_detect_firewall_version_closes_the_client_when_reading_fails() -> None:
    client = MagicMock()
    type(client)._detected_version = property(lambda self: (_ for _ in ()).throw(KeyError("x")))
    with (
        patch("opnsense_openapi.client.OPNsenseClient", return_value=client),
        pytest.raises(KeyError),
    ):
        detect_firewall_version("https://fw.invalid", "k", "s", verify_ssl=True)

    client.close.assert_called_once_with()


def test_log_level_help_says_the_debug_variable_must_hold_a_true_value() -> None:
    command = typer.main.get_command(app)
    option = next(param for param in command.params if param.name == "log_level")
    help_text = str(getattr(option, "help", ""))

    assert "DEBUG env var holds a true value" in help_text
    assert "DEBUG=false keeps INFO" in help_text
