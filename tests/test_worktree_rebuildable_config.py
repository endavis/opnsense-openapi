"""The project's worktree-rebuildable names let `pr_merge` remove a worktree (#237)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tools.doit.git import _project_rebuildable, _worktree_leftovers

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_project_pyproject_lists_opnsense_source() -> None:
    assert _project_rebuildable(REPO_ROOT / "pyproject.toml") == ("opnsense_source",)


@pytest.fixture
def worktree(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text("tmp/\n")
    source = tmp_path / "tmp" / "opnsense_source" / "24.7" / "src"
    source.mkdir(parents=True)
    (source / "file.xml").write_text("x")
    git = ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "add", ".gitignore"], check=True)
    subprocess.run([*git, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "init"], check=True)
    return tmp_path


def test_opnsense_source_is_not_a_leftover_with_project_names(worktree: Path) -> None:
    extra = _project_rebuildable(REPO_ROOT / "pyproject.toml")
    assert _worktree_leftovers(worktree, extra) == []


def test_opnsense_source_is_a_leftover_without_project_names(worktree: Path) -> None:
    leftovers = _worktree_leftovers(worktree, ())
    assert any("opnsense_source" in line for line in leftovers)


def test_agents_content_stays_protected(worktree: Path) -> None:
    notes = worktree / "tmp" / "agents" / "claude"
    notes.mkdir(parents=True)
    (notes / "notes.md").write_text("keep")
    extra = _project_rebuildable(REPO_ROOT / "pyproject.toml")
    leftovers = _worktree_leftovers(worktree, extra)
    assert any("tmp/agents" in line for line in leftovers)
    assert not any("opnsense_source" in line for line in leftovers)
