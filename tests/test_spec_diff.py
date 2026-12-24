"""Tests for the spec diff library function and CLI command."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

import opnsense_openapi
from opnsense_openapi import SpecDiff, diff_specs
from opnsense_openapi.cli import app

runner = CliRunner()
FakeSpecs = Callable[[dict[str, dict[str, dict[str, object]]]], Path]

SPECS: dict[str, dict[str, dict[str, object]]] = {
    "30.1.1": {
        "/api/core/a/keep": {"get": {}},
        "/api/core/a/gone": {"post": {}},
        "/api/fw/b/multi": {"get": {}},
    },
    "30.1.5": {
        "/api/core/a/keep": {"get": {}},
        "/api/core/a/new": {"post": {}},
        "/api/fw/b/multi": {"get": {}, "post": {}},
    },
}


def test_added_and_removed(fake_specs: FakeSpecs) -> None:
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(SPECS)):
        result = diff_specs("30.1.1", "30.1.5")
    assert isinstance(result, SpecDiff)
    assert result.added == [("/api/core/a/new", "POST"), ("/api/fw/b/multi", "POST")]
    assert result.removed == [("/api/core/a/gone", "POST")]
    assert not result.is_empty
    assert result.from_spec.name == "opnsense-30.1.1.json"


def test_identical_is_empty(fake_specs: FakeSpecs) -> None:
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(SPECS)):
        result = diff_specs("30.1.5", "30.1.5")
    assert result.is_empty


def test_floor_and_suffix_resolution(fake_specs: FakeSpecs) -> None:
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(SPECS)):
        result = diff_specs("30.1.3", "30.1.5_2")
    assert result.from_spec.name == "opnsense-30.1.1.json"
    assert result.to_spec.name == "opnsense-30.1.5.json"
    assert result.added


def test_module_filter(fake_specs: FakeSpecs) -> None:
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(SPECS)):
        result = diff_specs("30.1.1", "30.1.5", module="CORE")
    assert result.added == [("/api/core/a/new", "POST")]
    assert result.removed == [("/api/core/a/gone", "POST")]


def test_unknown_module_raises(fake_specs: FakeSpecs) -> None:
    with (
        patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(SPECS)),
        pytest.raises(ValueError, match="Unknown module"),
    ):
        diff_specs("30.1.1", "30.1.5", module="nope")


def test_unknown_version_raises(fake_specs: FakeSpecs) -> None:
    with (
        patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(SPECS)),
        pytest.raises(FileNotFoundError),
    ):
        diff_specs("1.0.0", "30.1.5")


def test_exports() -> None:
    assert "diff_specs" in opnsense_openapi.__all__
    assert "SpecDiff" in opnsense_openapi.__all__


def test_cli_text_real_specs() -> None:
    result = runner.invoke(app, ["diff", "26.1.6", "26.1.11"])
    assert result.exit_code == 0
    assert "Comparing opnsense-26.1.6.json -> opnsense-26.1.11.json" in result.output


def test_cli_text_format(fake_specs: FakeSpecs) -> None:
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(SPECS)):
        result = runner.invoke(app, ["diff", "30.1.1", "30.1.5"])
    assert result.exit_code == 0
    lines = result.output.splitlines()
    assert lines[0] == "Comparing opnsense-30.1.1.json -> opnsense-30.1.5.json"
    assert "core:" in lines
    assert "  + POST /api/core/a/new" in lines
    assert "  - POST /api/core/a/gone" in lines
    assert lines[-1] == "2 added, 1 removed"


def test_cli_json(fake_specs: FakeSpecs) -> None:
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(SPECS)):
        result = runner.invoke(app, ["diff", "30.1.1", "30.1.5", "--format", "json", "-m", "core"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["from"] == {"version": "30.1.1", "spec": "opnsense-30.1.1.json"}
    assert data["to"] == {"version": "30.1.5", "spec": "opnsense-30.1.5.json"}
    assert data["module"] == "core"
    assert data["added"] == [{"method": "POST", "path": "/api/core/a/new"}]
    assert data["removed"] == [{"method": "POST", "path": "/api/core/a/gone"}]


def test_cli_module_header(fake_specs: FakeSpecs) -> None:
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(SPECS)):
        result = runner.invoke(app, ["diff", "30.1.1", "30.1.5", "-m", "core"])
    assert result.output.splitlines()[0].endswith("(module: core)")
    assert "fw:" not in result.output


def test_cli_unknown_version(fake_specs: FakeSpecs) -> None:
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(SPECS)):
        result = runner.invoke(app, ["diff", "1.0.0", "30.1.5"])
    assert result.exit_code == 1
    assert "Available versions: 30.1.1, 30.1.5" in result.output


def test_cli_unknown_module(fake_specs: FakeSpecs) -> None:
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(SPECS)):
        result = runner.invoke(app, ["diff", "30.1.1", "30.1.5", "-m", "nope"])
    assert result.exit_code == 1
    assert "Unknown module" in result.output


def test_cli_identical(fake_specs: FakeSpecs) -> None:
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(SPECS)):
        result = runner.invoke(app, ["diff", "30.1.5", "30.1.5"])
    assert result.exit_code == 0
    assert "No endpoint changes." in result.output


RENAME_SPECS: dict[str, dict[str, dict[str, object]]] = {
    "30.1.1": {
        "/api/auth/user/del/{uuid}": {"post": {}},
        "/api/fw/b/searchItem": {"get": {}},
        "/api/fw/b/gone": {"get": {}},
        "/api/fw/b/multi/{id}": {"get": {}, "post": {}},
    },
    "30.1.5": {
        "/api/auth/user/del/{uuids}": {"post": {}},
        "/api/fw/b/search_item": {"get": {}},
        "/api/fw/b/new": {"get": {}},
        "/api/fw/b/multi/{name}": {"get": {}},
    },
}


def test_renames_are_reported_separately(fake_specs: FakeSpecs) -> None:
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(RENAME_SPECS)):
        result = diff_specs("30.1.1", "30.1.5")
    assert result.renamed == [
        ("/api/auth/user/del/{uuid}", "/api/auth/user/del/{uuids}", "POST"),
        ("/api/fw/b/multi/{id}", "/api/fw/b/multi/{name}", "GET"),
        ("/api/fw/b/searchItem", "/api/fw/b/search_item", "GET"),
    ]
    assert result.added == [("/api/fw/b/new", "GET")]
    # POST of multi/{id} has no counterpart: it is a real removal, not a rename
    assert result.removed == [("/api/fw/b/gone", "GET"), ("/api/fw/b/multi/{id}", "POST")]
    assert not result.is_empty


def test_only_renames_is_not_empty(fake_specs: FakeSpecs) -> None:
    specs = {k: {p: v for p, v in s.items() if "del" in p} for k, s in RENAME_SPECS.items()}
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(specs)):
        result = diff_specs("30.1.1", "30.1.5")
    assert result.added == [] and result.removed == []
    assert len(result.renamed) == 1
    assert not result.is_empty


def test_module_filter_uses_router_module(fake_specs: FakeSpecs) -> None:
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(RENAME_SPECS)):
        result = diff_specs("30.1.1", "30.1.5", module="AUTH")
    assert [r[2] for r in result.renamed] == ["POST"]
    assert result.added == [] and result.removed == []


def test_cli_renames(fake_specs: FakeSpecs) -> None:
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs(RENAME_SPECS)):
        text = runner.invoke(app, ["diff", "30.1.1", "30.1.5"])
        as_json = runner.invoke(app, ["diff", "30.1.1", "30.1.5", "--format", "json"])
    lines = text.output.splitlines()
    assert "  ~ POST /api/auth/user/del/{uuid} -> /api/auth/user/del/{uuids}" in lines
    assert "  + GET /api/fw/b/new" in lines
    assert lines[-1] == "1 added, 2 removed, 3 renamed"
    data = json.loads(as_json.output)
    assert {
        "method": "POST",
        "from": "/api/auth/user/del/{uuid}",
        "to": "/api/auth/user/del/{uuids}",
    } in data["renamed"]
    assert data["added"] == [{"method": "GET", "path": "/api/fw/b/new"}]


@pytest.mark.parametrize(
    ("old", "new", "renamed"),
    [("26.7.10", "26.7.11", 5), ("26.1.8", "26.1.9", 7)],
)
def test_real_specs_report_parameter_renames(old: str, new: str, renamed: int) -> None:
    result = diff_specs(old, new)
    assert len(result.renamed) == renamed
    assert all(a.endswith("{uuid}") and b.endswith("{uuids}") for a, b, _ in result.renamed)
    assert not result.removed
