"""Tests for the ``code_specs_regenerate`` doit task in tools/doit/project.py (#267)."""

import contextlib
import json
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tools.doit import project
from tools.doit.project import (
    GenerateError,
    committed_versions,
    generate_with_cli,
    regenerate_specs,
    task_code_specs_regenerate,
)


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    specs = tmp_path / "specs"
    cache = tmp_path / "tmp" / "cache"
    specs.mkdir()
    return specs, cache


def _fake(fail: set[str] | None = None, clone: bool = True) -> Callable[[str, Path, Path], None]:
    """Return a generate step that writes a spec, or fails for versions in *fail*."""
    fail = fail or set()

    def generate(version: str, output: Path, cache: Path) -> None:
        if clone:
            (cache / version).mkdir(parents=True, exist_ok=True)
            (cache / version / "file").write_text("source")
        if version in fail:
            raise GenerateError("boom")
        (output / f"opnsense-{version}.json").write_text(json.dumps({"v": version, "new": 1}))

    return generate


def test_all_succeed_replaces_specs_and_removes_own_clones(dirs: tuple[Path, Path]) -> None:
    specs, cache = dirs
    (specs / "opnsense-1.0.json").write_text("old")
    outcome = regenerate_specs(["1.0", "2.0"], specs, cache, jobs=2, generate=_fake())
    assert outcome == {"1.0": None, "2.0": None}
    assert json.loads((specs / "opnsense-1.0.json").read_text())["new"] == 1
    assert (specs / "opnsense-2.0.json").exists()
    assert not (cache / "1.0").exists()
    assert not (cache / "2.0").exists()
    assert list(specs.glob("*.tmp")) == []


def test_failure_keeps_committed_spec_and_others_still_run(dirs: tuple[Path, Path]) -> None:
    specs, cache = dirs
    (specs / "opnsense-1.0.json").write_text("old-1")
    (specs / "opnsense-2.0.json").write_text("old-2")
    outcome = regenerate_specs(["1.0", "2.0"], specs, cache, jobs=1, generate=_fake({"1.0"}))
    assert outcome["1.0"] == "boom"
    assert outcome["2.0"] is None
    assert (specs / "opnsense-1.0.json").read_text() == "old-1"
    assert json.loads((specs / "opnsense-2.0.json").read_text())["new"] == 1
    assert not (cache / "1.0").exists(), "partial clone made by the run is removed"


def test_preexisting_cache_is_never_deleted(dirs: tuple[Path, Path]) -> None:
    specs, cache = dirs
    (cache / "1.0").mkdir(parents=True)
    (cache / "1.0" / "keep").write_text("cached")
    (cache / "2.0").mkdir()
    (cache / "2.0" / "keep").write_text("cached")
    regenerate_specs(["1.0", "2.0"], specs, cache, generate=_fake({"2.0"}, clone=False))
    assert (cache / "1.0" / "keep").read_text() == "cached"
    assert (cache / "2.0" / "keep").read_text() == "cached"


def test_missing_output_counts_as_failure(dirs: tuple[Path, Path]) -> None:
    specs, cache = dirs
    (specs / "opnsense-1.0.json").write_text("old")

    def writes_nothing(version: str, output: Path, cache_dir: Path) -> None:
        return None

    outcome = regenerate_specs(["1.0"], specs, cache, generate=writes_nothing)
    assert outcome["1.0"] is not None
    assert (specs / "opnsense-1.0.json").read_text() == "old"


def test_failed_move_keeps_committed_spec(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    specs, cache = dirs
    (specs / "opnsense-1.0.json").write_text("old")

    def broken_replace(src: object, dst: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(project.os, "replace", broken_replace)
    outcome = regenerate_specs(["1.0"], specs, cache, generate=_fake())
    assert outcome["1.0"] is not None
    assert (specs / "opnsense-1.0.json").read_text() == "old"
    assert list(specs.glob("*.tmp")) == []


def test_jobs_bounds_parallelism(dirs: tuple[Path, Path]) -> None:
    specs, cache = dirs
    lock = threading.Lock()
    state = {"now": 0, "peak": 0}
    barrier = threading.Barrier(2, timeout=0.5)

    def generate(version: str, output: Path, cache_dir: Path) -> None:
        with lock:
            state["now"] += 1
            state["peak"] = max(state["peak"], state["now"])
        with contextlib.suppress(threading.BrokenBarrierError):
            barrier.wait()
        with lock:
            state["now"] -= 1
        (output / f"opnsense-{version}.json").write_text("{}")

    regenerate_specs(["1.0", "2.0", "3.0", "4.0"], specs, cache, jobs=2, generate=generate)
    assert state["peak"] == 2


@pytest.mark.parametrize("bad", ["../x", "1.0/../../y", "", "a b"])
def test_rejects_unsafe_versions(dirs: tuple[Path, Path], bad: str) -> None:
    specs, cache = dirs
    with pytest.raises(ValueError, match="not an OPNsense version"):
        regenerate_specs([bad], specs, cache, generate=_fake())


def test_rejects_zero_jobs(dirs: tuple[Path, Path]) -> None:
    specs, cache = dirs
    with pytest.raises(ValueError, match="jobs"):
        regenerate_specs(["1.0"], specs, cache, jobs=0, generate=_fake())


def test_committed_versions_sorted_numerically(tmp_path: Path) -> None:
    for name in ("26.1.10", "26.1.2", "25.7"):
        (tmp_path / f"opnsense-{name}.json").write_text("{}")
    assert committed_versions(tmp_path) == ["25.7", "26.1.2", "26.1.10"]


def _task_action() -> Callable[..., Any]:
    action: Callable[..., Any] = task_code_specs_regenerate()["actions"][0]
    return action


def test_action_returns_true_when_all_succeed(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    specs, cache = dirs
    (specs / "opnsense-1.0.json").write_text("old")
    monkeypatch.setattr(project, "SPECS_DIR", specs)
    monkeypatch.setattr(project, "CACHE_DIR", cache)
    monkeypatch.setattr(
        project, "regenerate_specs", _bind(regenerate_specs, generate=_fake()), raising=True
    )
    assert _task_action()(None, 1) is True
    assert "Failed:     0" in capsys.readouterr().out


def test_action_returns_false_when_any_fails(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    specs, cache = dirs
    (specs / "opnsense-1.0.json").write_text("old")
    (specs / "opnsense-2.0.json").write_text("old")
    monkeypatch.setattr(project, "SPECS_DIR", specs)
    monkeypatch.setattr(project, "CACHE_DIR", cache)
    monkeypatch.setattr(
        project, "regenerate_specs", _bind(regenerate_specs, generate=_fake({"2.0"})), raising=True
    )
    assert _task_action()(None, 1) is False
    out = capsys.readouterr()
    assert "Failed:     1" in out.out
    assert "- 2.0" in out.out
    assert (specs / "opnsense-2.0.json").read_text() == "old"


def test_action_accepts_explicit_versions(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    specs, cache = dirs
    (specs / "opnsense-1.0.json").write_text("old")
    monkeypatch.setattr(project, "SPECS_DIR", specs)
    monkeypatch.setattr(project, "CACHE_DIR", cache)
    monkeypatch.setattr(
        project, "regenerate_specs", _bind(regenerate_specs, generate=_fake()), raising=True
    )
    assert _task_action()(["3.0"], 1) is True
    assert (specs / "opnsense-3.0.json").exists()
    assert (specs / "opnsense-1.0.json").read_text() == "old"


def test_action_fails_on_bad_version_and_empty_specs(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    specs, cache = dirs
    monkeypatch.setattr(project, "SPECS_DIR", specs)
    monkeypatch.setattr(project, "CACHE_DIR", cache)
    assert _task_action()(None, 1) is False
    assert _task_action()(["../x"], 1) is False


def test_generate_with_cli_maps_failures(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    class Result:
        returncode = 1
        stdout = "out"
        stderr = "err"

    seen: list[list[str]] = []

    def fake_run(cmd: list[str], **_: object) -> Result:
        seen.append(cmd)
        return Result()

    monkeypatch.setattr(project.subprocess, "run", fake_run)
    with pytest.raises(GenerateError, match="exited 1"):
        generate_with_cli("1.0", tmp_path / "o", tmp_path / "c")
    assert seen[0][:5] == ["uv", "run", "opnsense-openapi", "generate", "1.0"]


def test_generate_with_cli_maps_os_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_run(*_: object, **__: object) -> None:
        raise FileNotFoundError("uv")

    monkeypatch.setattr(project.subprocess, "run", fake_run)
    with pytest.raises(GenerateError, match="could not run"):
        generate_with_cli("1.0", tmp_path, tmp_path)


def _bind(func: Callable[..., Any], **bound: Any) -> Callable[..., Any]:
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        return func(*args, **bound, **kwargs)

    return wrapper
