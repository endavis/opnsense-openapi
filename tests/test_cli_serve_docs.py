"""Tests for the ``serve-docs`` CLI command.

Covers argument validation, the missing ``ui`` extra, spec lookup, the ``--host`` rules and
the hand-off to the app factory. The routes themselves are tested in ``test_docs_server.py``.
"""

from __future__ import annotations

import builtins
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from opnsense_openapi.cli import app

runner = CliRunner()


# === --list / --no-auto-detect arg validation (no Flask required) ===


def test_serve_docs_list_versions_exits_zero() -> None:
    """``--list`` must print available versions and return without invoking Flask."""
    fake_versions = ["24.7.0", "25.1.0"]
    with patch("opnsense_openapi.cli.list_available_specs", return_value=fake_versions):
        result = runner.invoke(app, ["serve-docs", "--list"])

    assert result.exit_code == 0
    assert "Available OPNsense API spec versions" in result.stdout
    for version in fake_versions:
        assert version in result.stdout


def test_serve_docs_no_auto_detect_without_version_errors() -> None:
    """``--no-auto-detect`` requires ``--version`` per cli.py argument-validation logic."""
    result = runner.invoke(app, ["serve-docs", "--no-auto-detect"])

    assert result.exit_code == 1
    assert "--no-auto-detect requires --version" in result.stderr


# === Missing 'ui' extra: Flask import fails ===


def test_serve_docs_missing_flask_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    """When Flask is not installed, ``serve-docs`` exits with the install hint."""
    real_import = builtins.__import__

    def fake_import(name: str, *args: object, **kwargs: object) -> object:
        if name == "flask" or name.startswith("flask"):
            raise ImportError("No module named 'flask'")
        if name == "flask_swagger_ui" or name.startswith("flask_swagger_ui"):
            raise ImportError("No module named 'flask_swagger_ui'")
        return real_import(name, *args, **kwargs)  # type: ignore[arg-type]

    # Drop any stale flask modules from sys.modules so the import-from path runs.
    for mod_name in list(sys.modules):
        if mod_name.startswith(("flask", "flask_swagger_ui")):
            monkeypatch.delitem(sys.modules, mod_name, raising=False)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    result = runner.invoke(app, ["serve-docs", "--no-auto-detect", "--version", "25.7.6"])

    assert result.exit_code == 1
    assert "Flask dependencies not installed" in result.stderr
    assert "uv pip install opnsense-openapi[ui]" in result.stdout


# === Spec lookup failures (post-Flask import) ===


def test_serve_docs_no_spec_for_explicit_version() -> None:
    """An explicit ``--version`` whose spec is missing prints the unavailable error."""
    # Force find_best_matching_spec to raise FileNotFoundError so the typer.Exit branch fires.
    with (
        patch("opnsense_openapi.cli.find_best_matching_spec", side_effect=FileNotFoundError),
        patch("opnsense_openapi.cli.list_available_specs", return_value=["24.7.0"]),
    ):
        result = runner.invoke(app, ["serve-docs", "--no-auto-detect", "--version", "99.9.9"])

    assert result.exit_code == 1
    assert "No spec file found for version 99.9.9" in result.stderr
    # Helpful message lists known versions
    assert "Available versions" in result.stdout


def test_serve_docs_no_specs_at_all() -> None:
    """When auto-detect fails AND no specs are on disk, ``serve-docs`` errors out.

    This exercises the ``available = list_available_specs()`` empty branch.
    """
    # Auto-detection raises so version_to_use stays None.
    with (
        patch("opnsense_openapi.cli.list_available_specs", return_value=[]),
        patch(
            "opnsense_openapi.client.OPNsenseClient",
            side_effect=Exception("no network"),
        ),
    ):
        result = runner.invoke(app, ["serve-docs"])

    assert result.exit_code == 1
    assert "No spec files found in specs directory" in result.stderr


def test_serve_docs_auto_detect_picks_latest(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """When auto-detect fails but specs exist, the latest spec is used.

    Tests the ``available[-1]`` branch when ``version_to_use`` is None.
    Stops execution with ``flask_app.run`` patched out so the test doesn't block.
    """
    spec_file = tmp_path / "spec.json"  # the spec is read before the server starts
    spec_file.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("OPNSENSE_URL", "")  # Ensure proxy config does not fire
    monkeypatch.setenv("OPNSENSE_API_KEY", "")
    monkeypatch.setenv("OPNSENSE_API_SECRET", "")

    with (
        patch("opnsense_openapi.cli.list_available_specs", return_value=["24.7.0", "25.1.0"]),
        patch("opnsense_openapi.cli.find_best_matching_spec", return_value=spec_file),
        patch(
            "opnsense_openapi.client.OPNsenseClient",
            side_effect=Exception("no network"),
        ),
        # Stub Flask to avoid running an actual server.
        patch("flask.Flask") as flask_cls,
        patch("flask_swagger_ui.get_swaggerui_blueprint", return_value=MagicMock()),
    ):
        flask_app_instance = MagicMock()
        flask_cls.return_value = flask_app_instance

        result = runner.invoke(app, ["serve-docs"])

    # The command should reach Flask startup; we assert the latest version was selected.
    assert "Using latest available spec: 25.1.0" in result.stdout
    flask_app_instance.run.assert_called_once()


# === --host rules and the hand-off to the factory ===


def _serve(
    args: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[object, MagicMock]:
    for name in ("OPNSENSE_URL", "OPNSENSE_API_KEY", "OPNSENSE_API_SECRET"):
        monkeypatch.delenv(name, raising=False)
    spec_file = tmp_path / "spec.json"
    spec_file.write_text('{"paths": {}}', encoding="utf-8")
    with (
        patch("opnsense_openapi.cli.find_best_matching_spec", return_value=spec_file),
        patch("opnsense_openapi.docs_server.create_app") as create_app,
    ):
        result = runner.invoke(
            app, ["serve-docs", "--no-auto-detect", "--version", "25.7.6", *args]
        )
    return result, create_app


def test_serve_docs_runs_the_app_from_the_factory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result, create_app = _serve(["--port", "9001"], tmp_path, monkeypatch)

    assert result.exit_code == 0  # type: ignore[attr-defined]
    spec, client, settings = create_app.call_args.args
    assert (spec, client) == ({"paths": {}}, None)
    assert (settings.host, settings.port) == ("127.0.0.1", 9001)
    create_app.return_value.run.assert_called_once_with(host="127.0.0.1", port=9001, debug=False)


def test_serve_docs_does_not_print_the_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result, create_app = _serve([], tmp_path, monkeypatch)

    token = create_app.call_args.args[2].token
    assert token not in result.stdout  # type: ignore[attr-defined]
    assert token not in result.stderr  # type: ignore[attr-defined]


@pytest.mark.parametrize("host", ["0.0.0.0", "192.0.2.5", "docs.example"])
def test_serve_docs_refuses_non_loopback_host_without_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, host: str
) -> None:
    result, create_app = _serve(["--host", host], tmp_path, monkeypatch)

    assert result.exit_code == 1  # type: ignore[attr-defined]
    assert "--allow-remote" in result.stderr  # type: ignore[attr-defined]
    create_app.assert_not_called()


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "::1"])
def test_serve_docs_accepts_loopback_host_without_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, host: str
) -> None:
    result, create_app = _serve(["--host", host], tmp_path, monkeypatch)

    assert result.exit_code == 0  # type: ignore[attr-defined]
    create_app.assert_called_once()


def test_serve_docs_allow_remote_passes_extra_hosts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result, create_app = _serve(
        ["--host", "0.0.0.0", "--allow-remote", "--allowed-host", "docs.lan"],
        tmp_path,
        monkeypatch,
    )

    assert result.exit_code == 0  # type: ignore[attr-defined]
    assert create_app.call_args.args[2].extra_hosts == ("docs.lan",)
    assert "docs.lan:8080" in result.stdout  # type: ignore[attr-defined]


def test_serve_docs_unreadable_spec_exits_one(tmp_path: Path) -> None:
    with patch("opnsense_openapi.cli.find_best_matching_spec", return_value=tmp_path / "no.json"):
        result = runner.invoke(app, ["serve-docs", "--no-auto-detect", "--version", "25.7.6"])

    assert result.exit_code == 1
    assert "Could not read spec" in result.stderr
