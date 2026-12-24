"""The scripts under ``examples/`` run against a mock transport, without a firewall (#297).

Each example's ``main`` takes a transport, and each script accepts ``--mock``. These tests
call ``main`` with the mock transport from ``examples/mock_firewall.py`` and also run each
script as a user would, so an import that does not exist or a changed client method fails here.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = REPO_ROOT / "examples"
SCRIPTS = ("basic_usage", "diagnose_api", "openapi_example")


def _mock(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Import ``examples/mock_firewall.py``, which sits outside any package."""
    monkeypatch.syspath_prepend(str(EXAMPLES))
    return importlib.import_module("mock_firewall")


def _load(name: str, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(EXAMPLES))
    spec = importlib.util.spec_from_file_location(f"examples_{name}", EXAMPLES / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def _no_firewall_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("OPNSENSE_URL", "OPNSENSE_API_KEY", "OPNSENSE_API_SECRET", "OPNSENSE_VERSION"):
        monkeypatch.delenv(name, raising=False)


def test_every_example_is_covered() -> None:
    """A new script under examples/ must be added to SCRIPTS."""
    found = {p.stem for p in EXAMPLES.glob("*.py")} - {"mock_firewall"}
    assert found == set(SCRIPTS)


@pytest.mark.parametrize("name", ["basic_usage", "openapi_example"])
def test_client_examples_complete_against_the_mock(
    name: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = _load(name, monkeypatch)
    module.main(_mock(monkeypatch).mock_transport())

    output = capsys.readouterr().out
    assert "Example completed successfully" in output
    assert "Error" not in output


def test_basic_usage_reads_the_mock_firmware_info(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    mock = _mock(monkeypatch)

    _load("basic_usage", monkeypatch).main(mock.mock_transport())

    assert f"OPNsense Version: {mock.MOCK_VERSION}" in capsys.readouterr().out


def test_diagnose_api_reports_the_version_from_the_mock(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    mock = _mock(monkeypatch)

    _load("diagnose_api", monkeypatch).main(mock.mock_transport())

    output = capsys.readouterr().out
    assert f"Found version: {mock.MOCK_VERSION}" in output
    assert "No successful endpoints" not in output


@pytest.mark.parametrize("key", ["qzkey", "qzkey-longer-than-ten-characters"])
def test_diagnose_api_says_credentials_are_set_without_their_values(
    key: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("OPNSENSE_API_KEY", key)
    monkeypatch.setenv("OPNSENSE_API_SECRET", "qzsecret-value")

    _load("diagnose_api", monkeypatch).main(_mock(monkeypatch).mock_transport())

    output = capsys.readouterr().out
    assert "API Key: set\n" in output
    assert "API Secret: set\n" in output
    # Every value starts with "qz", so this also catches a shortened one.
    assert "qz" not in output


def test_diagnose_api_names_the_credentials_that_are_not_set(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _load("diagnose_api", monkeypatch).main(_mock(monkeypatch).mock_transport())

    output = capsys.readouterr().out
    assert "API Key: not set (OPNSENSE_API_KEY)" in output
    assert "API Secret: not set (OPNSENSE_API_SECRET)" in output


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("basic_usage", "Example completed successfully"),
        ("diagnose_api", "Found version: 26.7.11"),
        ("openapi_example", "Example completed successfully"),
    ],
)
def test_script_runs_with_mock_flag(name: str, expected: str) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("OPNSENSE_")}
    result = subprocess.run(
        [sys.executable, str(EXAMPLES / f"{name}.py"), "--mock"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
        cwd=REPO_ROOT,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert "Traceback" not in result.stderr
    assert expected in result.stdout
