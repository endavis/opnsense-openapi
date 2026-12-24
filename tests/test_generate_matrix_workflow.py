"""Structural tests for the generate-matrix workflow."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

WORKFLOW_PATH = Path(__file__).parent.parent / ".github" / "workflows" / "generate-matrix.yml"


def _load() -> dict[Any, Any]:
    # PyYAML parses the ``on`` key as the boolean True.
    data: dict[Any, Any] = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
    return data


def test_matrix_comes_from_versions_job() -> None:
    job = _load()["jobs"]["generate-matrix"]
    assert job["needs"] == "versions"
    matrix = job["strategy"]["matrix"]["opnsense-version"]
    assert matrix == "${{ fromJSON(needs.versions.outputs.versions) }}"


def test_versions_job_exposes_output() -> None:
    job = _load()["jobs"]["versions"]
    assert job["outputs"]["versions"] == "${{ steps.select.outputs.versions }}"
    assert "select" in [s.get("id") for s in job["steps"]]


def test_select_step_does_not_mask_failures() -> None:
    steps = _load()["jobs"]["versions"]["steps"]
    run = next(s["run"] for s in steps if s.get("id") == "select")
    assert 'echo "versions=$(' not in run
    assert "versions=$(uv run python tools/generate_matrix_versions.py)" in run


def test_pull_request_paths_include_selection_logic() -> None:
    paths = _load()[True]["pull_request"]["paths"]
    assert "src/opnsense_openapi/specs.py" in paths
    assert "tools/generate_matrix_versions.py" in paths


def _steps(job: str) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = _load()["jobs"][job]["steps"]
    return steps


def test_matrix_job_fails_on_a_diff_of_its_spec() -> None:
    steps = _steps("generate-matrix")
    names = [s.get("name", "") for s in steps]
    generate = next(i for i, n in enumerate(names) if n.startswith("Generate spec"))
    diff = next(i for i, s in enumerate(steps) if "git diff --exit-code" in s.get("run", ""))
    assert diff > generate
    run = steps[diff]["run"]
    assert "src/opnsense_openapi/specs/opnsense-${{ matrix.opnsense-version }}.json" in run
    assert "continue-on-error" not in steps[diff]


def test_pull_request_paths_cover_every_input_of_the_generator() -> None:
    paths = _load()[True]["pull_request"]["paths"]
    for needed in (
        "src/opnsense_openapi/utils.py",
        "src/opnsense_openapi/parser/**",
        "src/opnsense_openapi/generator/**",
        "src/opnsense_openapi/downloader/**",
        "src/opnsense_openapi/specs/**",
    ):
        assert needed in paths


def test_manual_run_can_cover_every_version() -> None:
    dispatch = _load()[True]["workflow_dispatch"]
    option = dispatch["inputs"]["all_versions"]
    assert option["type"] == "boolean"
    assert option["default"] is False
    jobs = _load()["jobs"]
    assert jobs["regenerate-all"]["if"] == "${{ inputs.all_versions }}"
    assert jobs["versions"]["if"] == "${{ !inputs.all_versions }}"
    runs = [s.get("run", "") for s in _steps("regenerate-all")]
    assert any("doit code_specs_regenerate" in r for r in runs)
    assert any("git diff --exit-code -- src/opnsense_openapi/specs" in r for r in runs)
    assert any("-m all_bundled_specs" in r for r in runs)


def test_sdist_is_checked() -> None:
    runs = [s.get("run", "") for s in _steps("sdist-check")]
    assert "uv run doit package_sdist_check" in runs
    checkout = next(s for s in _steps("sdist-check") if "actions/checkout" in s.get("uses", ""))
    assert checkout["with"]["fetch-depth"] == 0
