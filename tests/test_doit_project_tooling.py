"""Tests for ``code_generate`` and the sdist/wheel check in tools/doit/project.py (#303)."""

import io
import subprocess
import tarfile
import tomllib
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from tools.doit import project
from tools.doit.project import (
    SCRATCH_OUTPUT_DIR,
    SPECS_DIR,
    check_package_build,
    generate_command,
    missing_specs_in_wheel,
    sdist_problems,
    task_code_generate,
)

ROOT = Path(__file__).resolve().parents[1]


# --- code_generate -----------------------------------------------------------


def test_generate_defaults_to_scratch_directory_not_bundled_specs() -> None:
    command = generate_command("26.7.11", None, bundled=False)
    assert command[-2:] == ["--output", str(SCRATCH_OUTPUT_DIR)]
    assert str(SPECS_DIR) not in command


def test_generate_honours_explicit_output() -> None:
    command = generate_command("26.7.11", Path("out"), bundled=False)
    assert command[-2:] == ["--output", str(Path("out"))]


def test_generate_writes_bundled_spec_only_when_asked() -> None:
    command = generate_command("26.7.11", None, bundled=True)
    assert command[-2:] == ["--output", str(SPECS_DIR)]


def test_generate_rejects_bundled_with_output() -> None:
    with pytest.raises(ValueError, match="cannot be used together"):
        generate_command("26.7.11", Path("out"), bundled=True)


@pytest.mark.parametrize("version", ["", "latest", "26.7; rm", "../x"])
def test_generate_rejects_missing_or_malformed_version(version: str) -> None:
    with pytest.raises(ValueError):
        generate_command(version, None, bundled=False)


def test_generate_task_has_no_default_version_and_honest_help() -> None:
    task = task_code_generate()
    params = {p["name"]: p for p in task["params"]}
    assert params["version"]["default"] == ""
    assert params["bundled"]["default"] is False
    assert "wrapper" not in (task_code_generate.__doc__ or "").lower()
    assert "24.7" not in str(task)


def test_run_generate_runs_the_command_and_reports_exit_status() -> None:
    with patch.object(project.subprocess, "run") as run:
        run.return_value = MagicMock(returncode=0)
        assert project._run_generate("26.7.11", "", False) is True
        assert run.call_args.args[0][-2:] == ["--output", str(SCRATCH_OUTPUT_DIR)]
        run.return_value = MagicMock(returncode=2)
        assert project._run_generate("26.7.11", "", False) is False


def test_run_generate_without_version_fails_without_running(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with patch.object(project.subprocess, "run") as run:
        assert project._run_generate("", "", False) is False
    run.assert_not_called()
    assert "version is required" in capsys.readouterr().err


def test_run_generate_reports_a_missing_uv(capsys: pytest.CaptureFixture[str]) -> None:
    with patch.object(project.subprocess, "run", side_effect=FileNotFoundError("uv")):
        assert project._run_generate("26.7.11", "", False) is False
    assert "could not run generate" in capsys.readouterr().err


def test_run_generate_reports_a_timeout() -> None:
    with patch.object(project.subprocess, "run", side_effect=subprocess.TimeoutExpired("uv", 1)):
        assert project._run_generate("26.7.11", "", False) is False


# --- sdist and wheel contents -----------------------------------------------


def _wheel(path: Path, names: list[str]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            archive.writestr(name, "{}")
    return path


def _sdist(path: Path, names: list[str]) -> Path:
    with tarfile.open(path, "w:gz") as archive:
        for name in names:
            info = tarfile.TarInfo(f"pkg-1.0/{name}")
            data = b"x"
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return path


GOOD_SDIST = [
    "pyproject.toml",
    "README.md",
    "LICENSE",
    "src/opnsense_openapi/__init__.py",
    "tests/test_x.py",
]


def test_wheel_with_every_spec_passes(tmp_path: Path) -> None:
    specs = tmp_path / "specs"
    specs.mkdir()
    for name in ("opnsense-1.0.json", "opnsense-2.0.json"):
        (specs / name).write_text("{}")
    wheel = _wheel(
        tmp_path / "w.whl",
        [f"opnsense_openapi/specs/{n}" for n in ("opnsense-1.0.json", "opnsense-2.0.json")],
    )
    assert missing_specs_in_wheel(wheel, specs) == []


def test_wheel_missing_a_spec_names_it(tmp_path: Path) -> None:
    specs = tmp_path / "specs"
    specs.mkdir()
    (specs / "opnsense-1.0.json").write_text("{}")
    (specs / "opnsense-2.0.json").write_text("{}")
    wheel = _wheel(tmp_path / "w.whl", ["opnsense_openapi/specs/opnsense-1.0.json"])
    assert missing_specs_in_wheel(wheel, specs) == ["opnsense-2.0.json"]


def test_sdist_with_package_tests_and_metadata_passes(tmp_path: Path) -> None:
    assert sdist_problems(_sdist(tmp_path / "s.tar.gz", GOOD_SDIST)) == []


def test_sdist_missing_parts_and_holding_tooling_is_reported(tmp_path: Path) -> None:
    names = ["pyproject.toml", "src/opnsense_openapi/__init__.py", ".claude/x.md", ".github/y.yml"]
    problems = sdist_problems(_sdist(tmp_path / "s.tar.gz", names))
    assert "source distribution lacks tests/" in problems
    assert "source distribution lacks LICENSE" in problems
    assert "source distribution holds .claude/" in problems
    assert "source distribution holds .github/" in problems


def test_check_package_build_needs_exactly_one_of_each(tmp_path: Path) -> None:
    assert "expected one sdist and one wheel" in check_package_build(tmp_path)[0]


def test_check_package_build_combines_both_checks(tmp_path: Path) -> None:
    specs = tmp_path / "specs"
    specs.mkdir()
    (specs / "opnsense-1.0.json").write_text("{}")
    dist = tmp_path / "dist"
    dist.mkdir()
    _sdist(dist / "s.tar.gz", GOOD_SDIST)
    _wheel(dist / "w.whl", ["opnsense_openapi/__init__.py"])
    assert check_package_build(dist, specs) == ["wheel lacks spec opnsense-1.0.json"]


# --- the repository's own packaging configuration ---------------------------


def _hatch() -> dict[str, dict[str, list[str]]]:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    targets: dict[str, dict[str, list[str]]] = data["tool"]["hatch"]["build"]["targets"]
    return targets


def test_wheel_packages_cover_every_bundled_spec() -> None:
    packages = [Path(p) for p in _hatch()["wheel"]["packages"]]
    specs = list((ROOT / SPECS_DIR).glob("opnsense-*.json"))
    assert specs
    for spec in specs:
        assert any(pkg in spec.relative_to(ROOT).parents for pkg in packages), spec.name


def test_wheel_does_not_repeat_the_specs_in_an_include() -> None:
    assert "include" not in _hatch()["wheel"]


def test_sdist_includes_package_tests_and_metadata_only() -> None:
    include = set(_hatch()["sdist"]["include"])
    wanted = {"/src/opnsense_openapi", "/tests", "/pyproject.toml", "/README.md", "/LICENSE"}
    assert wanted <= include
    assert not {entry for entry in include if entry.startswith(("/.", "/docs", "/tools"))}


def test_package_sdist_check_task_is_defined() -> None:
    assert project.task_package_sdist_check()["actions"] == [project._run_package_sdist_check]
