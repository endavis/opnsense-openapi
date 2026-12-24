"""Tests for the TLS verification setting and how every command passes it to the client."""

from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from opnsense_openapi.cli import app
from opnsense_openapi.tls import (
    VERIFY_SSL_ENV,
    InvalidVerifySettingError,
    parse_verify_setting,
    resolve_verify_ssl,
)

runner = CliRunner()

SECRET_LOOKING_VALUE = "maybe-s3cret"

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _help_text(command: str) -> str:
    """Return a command's help without colour codes, which split option names on GitHub Actions."""
    result = runner.invoke(app, [command, "--help"], terminal_width=200)
    assert result.exit_code == 0
    return _ANSI.sub("", result.stdout)


# === The helper ===


@pytest.mark.parametrize("raw", ["1", "true", "TRUE", "Yes", "on", " On "])
def test_true_like_values_verify(raw: str) -> None:
    assert resolve_verify_ssl(environ={VERIFY_SSL_ENV: raw}) is True


@pytest.mark.parametrize("raw", ["0", "false", "False", "NO", "off", " Off "])
def test_false_like_values_turn_verification_off(raw: str) -> None:
    assert resolve_verify_ssl(environ={VERIFY_SSL_ENV: raw}) is False


@pytest.mark.parametrize("environ", [{}, {VERIFY_SSL_ENV: ""}, {VERIFY_SSL_ENV: "  "}])
def test_unset_or_empty_verifies(environ: dict[str, str]) -> None:
    assert resolve_verify_ssl(environ=environ) is True


def test_insecure_option_wins_over_the_variable() -> None:
    assert resolve_verify_ssl(insecure=True, environ={VERIFY_SSL_ENV: "true"}) is False


def test_insecure_option_skips_reading_an_invalid_variable() -> None:
    assert resolve_verify_ssl(insecure=True, environ={VERIFY_SSL_ENV: "bogus"}) is False


def test_unrecognised_value_is_an_error_naming_the_variable_not_the_value() -> None:
    with pytest.raises(InvalidVerifySettingError) as caught:
        resolve_verify_ssl(environ={VERIFY_SSL_ENV: SECRET_LOOKING_VALUE})

    message = str(caught.value)
    assert VERIFY_SSL_ENV in message
    assert SECRET_LOOKING_VALUE not in message
    assert "false" in message


def test_resolve_reads_the_process_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(VERIFY_SSL_ENV, "off")

    assert resolve_verify_ssl() is False


def test_parse_returns_none_for_unset() -> None:
    assert parse_verify_setting(None) is None


# === Commands ===

CREDS = {"OPNSENSE_URL": "https://fw.invalid", "OPNSENSE_API_KEY": "k", "OPNSENSE_API_SECRET": "s"}


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name in (*CREDS, VERIFY_SSL_ENV):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def _set_creds(env: pytest.MonkeyPatch) -> None:
    for name, value in CREDS.items():
        env.setenv(name, value)


def _validate(args: list[str]) -> tuple[object, MagicMock]:
    with (
        patch("opnsense_openapi.client.OPNsenseClient") as client_cls,
        patch("opnsense_openapi.cli.find_best_matching_spec", side_effect=FileNotFoundError),
    ):
        result = runner.invoke(app, ["validate", "--version", "25.7.6", *args])
    return result, client_cls


def _build_client(args: list[str], tmp_path: Path) -> tuple[object, MagicMock]:
    with (
        patch("opnsense_openapi.client.OPNsenseClient") as client_cls,
        patch("opnsense_openapi.cli.client_builder.build_client") as build,
    ):
        client_cls.return_value._detected_version = "25.7.6"
        build.return_value = MagicMock(
            project_dir=tmp_path, spec_version="25.7.6", import_root=tmp_path, generator_version="1"
        )
        result = runner.invoke(app, ["build-client", "-o", str(tmp_path), *args])
    return result, client_cls


def _serve(args: list[str], tmp_path: Path) -> tuple[object, MagicMock]:
    spec = tmp_path / "spec.json"
    spec.write_text("{}", encoding="utf-8")
    with (
        patch("opnsense_openapi.client.OPNsenseClient") as client_cls,
        patch("opnsense_openapi.cli.find_best_matching_spec", return_value=spec),
        patch("opnsense_openapi.docs_server.create_app"),
    ):
        client_cls.return_value._detected_version = "25.7.6"
        result = runner.invoke(app, ["serve-docs", *args])
    return result, client_cls


def _verify_values(client_cls: MagicMock) -> list[bool]:
    return [call.kwargs["verify_ssl"] for call in client_cls.call_args_list]


@pytest.mark.parametrize(
    ("variable", "args", "expected"),
    [
        (None, [], True),
        ("true", [], True),
        ("1", [], True),
        ("yes", [], True),
        ("false", [], False),
        ("0", [], False),
        ("no", [], False),
        ("off", [], False),
        (None, ["--insecure"], False),
        ("true", ["--insecure"], False),
    ],
)
@pytest.mark.parametrize("command", ["validate", "build-client", "serve-docs"])
def test_every_command_passes_the_setting_to_the_client(
    env: pytest.MonkeyPatch,
    tmp_path: Path,
    command: str,
    variable: str | None,
    args: list[str],
    expected: bool,
) -> None:
    _set_creds(env)
    if variable is not None:
        env.setenv(VERIFY_SSL_ENV, variable)

    if command == "validate":
        _, client_cls = _validate(args)
    elif command == "build-client":
        _, client_cls = _build_client(args, tmp_path)
    else:
        _, client_cls = _serve(args, tmp_path)

    assert _verify_values(client_cls)
    assert set(_verify_values(client_cls)) == {expected}


@pytest.mark.parametrize("command", ["validate", "build-client", "serve-docs"])
def test_invalid_value_is_an_error_that_does_not_echo_the_value(
    env: pytest.MonkeyPatch, tmp_path: Path, command: str
) -> None:
    _set_creds(env)
    env.setenv(VERIFY_SSL_ENV, SECRET_LOOKING_VALUE)

    if command == "validate":
        result, client_cls = _validate([])
    elif command == "build-client":
        result, client_cls = _build_client([], tmp_path)
    else:
        result, client_cls = _serve([], tmp_path)

    assert result.exit_code == 1  # type: ignore[attr-defined]
    assert VERIFY_SSL_ENV in result.stderr  # type: ignore[attr-defined]
    assert SECRET_LOOKING_VALUE not in result.stderr + result.stdout  # type: ignore[attr-defined]
    client_cls.assert_not_called()


@pytest.mark.parametrize("command", ["validate", "build-client", "serve-docs"])
def test_warning_goes_to_stderr_only_when_verification_is_off(
    env: pytest.MonkeyPatch, tmp_path: Path, command: str
) -> None:
    _set_creds(env)

    def run(args: list[str]) -> object:
        runs = {
            "validate": lambda: _validate(args),
            "build-client": lambda: _build_client(args, tmp_path),
            "serve-docs": lambda: _serve(args, tmp_path),
        }
        return runs[command]()[0]

    off = run(["--insecure"])
    on = run([])

    assert "certificate verification is off" in off.stderr  # type: ignore[attr-defined]
    assert "certificate verification is off" not in off.stdout  # type: ignore[attr-defined]
    assert "certificate verification is off" not in on.stderr  # type: ignore[attr-defined]


def test_warning_names_the_setting_when_the_variable_turns_verification_off(
    env: pytest.MonkeyPatch,
) -> None:
    _set_creds(env)
    env.setenv(VERIFY_SSL_ENV, "false")

    result, _ = _validate([])

    assert "certificate verification is off" in result.stderr  # type: ignore[attr-defined]


# === No built-in firewall address ===


def test_build_client_without_version_or_url_asks_for_one(
    env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, client_cls = _build_client([], tmp_path)

    assert result.exit_code == 1  # type: ignore[attr-defined]
    assert "--version" in result.stderr  # type: ignore[attr-defined]
    assert "OPNSENSE_URL" in result.stderr  # type: ignore[attr-defined]
    client_cls.assert_not_called()


def test_build_client_with_version_never_reads_the_setting(
    env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env.setenv(VERIFY_SSL_ENV, SECRET_LOOKING_VALUE)

    with patch("opnsense_openapi.cli.client_builder.build_client") as build:
        build.return_value = MagicMock(
            project_dir=tmp_path, spec_version="25.7.6", import_root=tmp_path, generator_version="1"
        )
        result = runner.invoke(app, ["build-client", "-o", str(tmp_path), "--version", "25.7.6"])

    assert result.exit_code == 0


def test_serve_docs_without_url_does_not_contact_a_built_in_address(
    env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result, client_cls = _serve([], tmp_path)

    assert result.exit_code == 0  # type: ignore[attr-defined]
    assert "OPNSENSE_URL is not set" in result.stdout  # type: ignore[attr-defined]
    client_cls.assert_not_called()


def test_setup_has_no_insecure_option() -> None:
    """setup downloads source from GitHub and contacts no firewall."""
    assert "--insecure" not in _help_text("setup")


@pytest.mark.parametrize("command", ["validate", "build-client", "serve-docs"])
def test_insecure_option_is_documented_in_help(command: str) -> None:
    help_text = _help_text(command)

    assert "--insecure" in help_text
    assert VERIFY_SSL_ENV in help_text
