"""Tests for :mod:`opnsense_openapi.downloader.source_downloader`."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from opnsense_openapi.downloader.source_downloader import (
    COMPLETE_MARKER,
    DownloadError,
    GitNotFoundError,
    GitTimeoutError,
    SourceDownloader,
    TagNotFoundError,
)


def _fake_clone(_tag: str, target: Path) -> None:
    """Stand in for a clone: create the controllers tree under ``target``."""
    (target / SourceDownloader.CONTROLLERS_PATH).mkdir(parents=True, exist_ok=True)


def test_initializes_default_cache_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """SourceDownloader creates the default cache directory on init."""
    monkeypatch.chdir(tmp_path)
    downloader = SourceDownloader()
    assert downloader.cache_dir == Path("tmp/opnsense_source")
    assert downloader.cache_dir.exists()


def test_initializes_custom_cache_dir(tmp_path: Path) -> None:
    """SourceDownloader creates a caller-provided cache directory."""
    cache = tmp_path / "custom-cache"
    downloader = SourceDownloader(cache_dir=cache)
    assert downloader.cache_dir == cache
    assert cache.exists()


def test_download_rejects_invalid_version(tmp_path: Path) -> None:
    """download() raises ValueError for malformed version strings."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    with pytest.raises(ValueError, match="Invalid version format"):
        downloader.download("not-a-version")


def test_download_returns_cached_controllers_when_present(tmp_path: Path) -> None:
    """download() skips cloning when the controllers directory already exists."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    expected = tmp_path / "24.7" / SourceDownloader.CONTROLLERS_PATH
    expected.mkdir(parents=True)
    (tmp_path / "24.7" / COMPLETE_MARKER).write_text("24.7\n")

    with patch.object(downloader, "_git_clone_tag") as clone:
        result = downloader.download("24.7")

    assert result == expected
    clone.assert_not_called()


def test_download_removes_cache_when_force(tmp_path: Path) -> None:
    """download(force=True) wipes the version directory before re-cloning."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    version_dir = tmp_path / "24.7"
    controllers_dir = version_dir / SourceDownloader.CONTROLLERS_PATH
    controllers_dir.mkdir(parents=True)
    (version_dir / COMPLETE_MARKER).write_text("24.7\n")
    marker = version_dir / "stale.txt"
    marker.write_text("old")

    def fake_clone(_tag: str, target: Path) -> None:
        target.mkdir(parents=True, exist_ok=True)
        (target / SourceDownloader.CONTROLLERS_PATH).mkdir(parents=True, exist_ok=True)

    with patch.object(downloader, "_git_clone_tag", side_effect=fake_clone) as clone:
        downloader.download("24.7", force=True)

    assert not marker.exists()
    clone.assert_called_once()


def test_download_replaces_partial_cache_when_not_forced(tmp_path: Path) -> None:
    """A version dir with no marker and no controllers is replaced, not trusted."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    version_dir = tmp_path / "24.7"
    version_dir.mkdir()
    leftover = version_dir / "leftover.txt"
    leftover.write_text("partial")

    with patch.object(downloader, "_git_clone_tag", side_effect=_fake_clone) as clone:
        result = downloader.download("24.7")

    assert not leftover.exists()
    assert result == version_dir / SourceDownloader.CONTROLLERS_PATH
    assert (version_dir / COMPLETE_MARKER).is_file()
    clone.assert_called_once()


def test_download_falls_back_to_v_prefixed_tag(tmp_path: Path) -> None:
    """download() retries with a ``v``-prefixed tag when the plain tag fails."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    calls: list[str] = []

    def fake_clone(tag: str, target: Path) -> None:
        calls.append(tag)
        if tag == "24.7":
            raise TagNotFoundError("tag not found")
        target.mkdir(parents=True, exist_ok=True)
        (target / SourceDownloader.CONTROLLERS_PATH).mkdir(parents=True, exist_ok=True)

    with patch.object(downloader, "_git_clone_tag", side_effect=fake_clone):
        result = downloader.download("24.7")

    assert calls == ["24.7", "v24.7"]
    assert result.exists()


def test_download_raises_runtime_error_when_both_tags_fail(tmp_path: Path) -> None:
    """download() wraps both clone failures in a RuntimeError."""
    downloader = SourceDownloader(cache_dir=tmp_path)

    def fake_clone(_tag: str, _target: Path) -> None:
        raise TagNotFoundError("nope")

    with (
        patch.object(downloader, "_git_clone_tag", side_effect=fake_clone),
        pytest.raises(RuntimeError, match=r"Failed to download OPNsense version 24\.7"),
    ):
        downloader.download("24.7")


def test_download_raises_if_controllers_missing_after_clone(tmp_path: Path) -> None:
    """download() errors if the controllers directory is absent post-clone."""
    downloader = SourceDownloader(cache_dir=tmp_path)

    def fake_clone(_tag: str, target: Path) -> None:
        target.mkdir(parents=True, exist_ok=True)
        # Intentionally do NOT create controllers subtree.

    with (
        patch.object(downloader, "_git_clone_tag", side_effect=fake_clone),
        pytest.raises(DownloadError, match="Controllers directory not found"),
    ):
        downloader.download("24.7")


def test_git_clone_tag_invokes_git_with_expected_args(
    tmp_path: Path, mock_subprocess_run: MagicMock
) -> None:
    """_git_clone_tag shells out to git with the documented flags."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    target = tmp_path / "24.7"

    downloader._git_clone_tag("24.7", target)

    mock_subprocess_run.assert_called_once()
    args, kwargs = mock_subprocess_run.call_args
    assert args[0] == [
        "git",
        "clone",
        "--depth",
        "1",
        "--branch",
        "24.7",
        SourceDownloader.GITHUB_REPO,
        str(target),
    ]
    assert kwargs == {
        "check": True,
        "capture_output": True,
        "text": True,
        "timeout": downloader.clone_timeout,
    }


def test_git_clone_tag_wraps_called_process_error(
    tmp_path: Path, mock_subprocess_run: MagicMock
) -> None:
    """_git_clone_tag converts ``CalledProcessError`` into ``RuntimeError``."""
    mock_subprocess_run.side_effect = subprocess.CalledProcessError(
        returncode=128, cmd=["git"], stderr="fatal: bad tag"
    )
    downloader = SourceDownloader(cache_dir=tmp_path)
    with pytest.raises(DownloadError, match="fatal: bad tag"):
        downloader._git_clone_tag("24.7", tmp_path / "24.7")


def test_get_available_versions_filters_prereleases(
    tmp_path: Path, mock_subprocess_run: MagicMock
) -> None:
    """get_available_versions() drops RC, beta, alpha and peeled tags."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    mock_subprocess_run.return_value = MagicMock(
        returncode=0,
        stdout=(
            "abc refs/tags/24.7\n"
            "def refs/tags/24.7^{}\n"
            "ghi refs/tags/24.7-RC1\n"
            "jkl refs/tags/24.7-rc2\n"
            "mno refs/tags/24.7-beta1\n"
            "pqr refs/tags/24.1-alpha\n"
            "stu refs/tags/25.1\n"
            "zzz not-a-tag-line\n"
        ),
        stderr="",
    )

    versions = downloader.get_available_versions()

    assert versions == ["25.1", "24.7"]


def test_get_available_versions_raises_on_git_failure(
    tmp_path: Path, mock_subprocess_run: MagicMock
) -> None:
    """get_available_versions() wraps git failure into RuntimeError."""
    mock_subprocess_run.side_effect = subprocess.CalledProcessError(
        returncode=1, cmd=["git"], stderr="network error"
    )
    downloader = SourceDownloader(cache_dir=tmp_path)
    with pytest.raises(RuntimeError, match="network error"):
        downloader.get_available_versions()


def test_clean_cache_removes_specific_version(tmp_path: Path) -> None:
    """clean_cache(version) removes only the targeted version directory."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    (tmp_path / "24.7").mkdir()
    (tmp_path / "24.7" / "file").write_text("x")
    (tmp_path / "25.1").mkdir()

    downloader.clean_cache("24.7")

    assert not (tmp_path / "24.7").exists()
    assert (tmp_path / "25.1").exists()


def test_clean_cache_missing_version_is_noop(tmp_path: Path) -> None:
    """clean_cache(version) silently skips missing version directories."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    # No raise.
    downloader.clean_cache("99.99")


def test_clean_cache_removes_all_when_no_version(tmp_path: Path) -> None:
    """clean_cache() nukes the entire cache dir and recreates it empty."""
    cache = tmp_path / "cache"
    cache.mkdir()
    downloader = SourceDownloader(cache_dir=cache)
    (cache / "24.7").mkdir()
    (cache / "24.7" / "file").write_text("x")

    downloader.clean_cache()

    assert cache.exists()
    assert list(cache.iterdir()) == []


def test_clean_cache_all_handles_missing_cache_dir(tmp_path: Path) -> None:
    """clean_cache() is a no-op when the cache dir has already been removed."""
    cache = tmp_path / "cache"
    downloader = SourceDownloader(cache_dir=cache)
    # Remove the cache dir that __init__ created.
    cache.rmdir()
    assert not cache.exists()

    downloader.clean_cache()

    # Neither branch in the `else` block should raise.
    assert not cache.exists()


def test_download_invalid_version_error_message_is_exact(tmp_path: Path) -> None:
    """The invalid-version error tells the user the accepted formats, verbatim."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    expected = (
        "Invalid version format: not-a-version. "
        "Expected format: XX.X or XX.X.X (e.g., 24.7, 24.7.1)"
    )
    with pytest.raises(ValueError) as excinfo:
        downloader.download("not-a-version")
    assert str(excinfo.value) == expected


def test_get_available_versions_invokes_git_ls_remote_tags(
    tmp_path: Path, mock_subprocess_run: MagicMock
) -> None:
    """get_available_versions() runs ``git ls-remote --tags <repo>`` with check/capture/text."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    mock_subprocess_run.return_value = MagicMock(
        returncode=0,
        stdout="abc123\trefs/tags/24.7\ndef456\trefs/tags/25.1\n",
        stderr="",
    )

    versions = downloader.get_available_versions()

    mock_subprocess_run.assert_called_once()
    args, kwargs = mock_subprocess_run.call_args
    assert args[0] == ["git", "ls-remote", "--tags", SourceDownloader.GITHUB_REPO]
    assert kwargs == {
        "check": True,
        "capture_output": True,
        "text": True,
        "timeout": downloader.list_timeout,
    }
    assert versions == ["25.1", "24.7"]


def test_clean_cache_all_recreates_missing_parents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """clean_cache() recreates the cache dir even when its parents are gone too."""
    root = tmp_path / "outer"
    cache = root / "inner" / "cache"
    downloader = SourceDownloader(cache_dir=cache)
    real_rmtree = shutil.rmtree

    def rmtree_whole_tree(_path: Path) -> None:
        # Simulate the surrounding directories vanishing along with the cache.
        real_rmtree(root)

    monkeypatch.setattr(
        "opnsense_openapi.downloader.source_downloader.shutil.rmtree", rmtree_whole_tree
    )

    downloader.clean_cache()

    assert cache.is_dir()
    assert list(cache.iterdir()) == []


# --- failure handling -------------------------------------------------------


def test_failed_download_leaves_no_version_dir_or_staging(tmp_path: Path) -> None:
    """A failed clone leaves the cache exactly as it was, so the next try is clean."""
    downloader = SourceDownloader(cache_dir=tmp_path)

    def fail(_tag: str, target: Path) -> None:
        (target / "half").write_text("x")
        raise DownloadError("network down")

    with (
        patch.object(downloader, "_git_clone_tag", side_effect=fail),
        pytest.raises(DownloadError, match="network down"),
    ):
        downloader.download("24.7")

    assert list(tmp_path.iterdir()) == []
    with patch.object(downloader, "_git_clone_tag", side_effect=_fake_clone):
        downloader.download("24.7")
    assert (tmp_path / "24.7" / COMPLETE_MARKER).is_file()


def test_empty_leftover_dir_does_not_block_download(tmp_path: Path) -> None:
    """An empty ``<cache>/<version>`` directory is replaced by a real download."""
    (tmp_path / "26.7.11").mkdir()
    downloader = SourceDownloader(cache_dir=tmp_path)

    with patch.object(downloader, "_git_clone_tag", side_effect=_fake_clone):
        result = downloader.download("26.7.11")

    assert result.is_dir()


def test_network_error_is_not_reported_as_missing_version(tmp_path: Path) -> None:
    """A clone failure that is not a missing tag is raised as-is, with no second tag tried."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    tags: list[str] = []

    def fail(tag: str, _target: Path) -> None:
        tags.append(tag)
        raise DownloadError("Could not resolve host: github.com")

    with (
        patch.object(downloader, "_git_clone_tag", side_effect=fail),
        pytest.raises(DownloadError, match="Could not resolve host") as excinfo,
    ):
        downloader.download("24.7")

    assert tags == ["24.7"]
    assert "may not exist" not in str(excinfo.value)
    assert not isinstance(excinfo.value, TagNotFoundError)


def test_missing_tag_message_names_both_tags(tmp_path: Path) -> None:
    """When neither tag exists the error says so."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    with (
        patch.object(downloader, "_git_clone_tag", side_effect=TagNotFoundError("x")),
        pytest.raises(TagNotFoundError, match=r"neither a 24\.7 nor a v24\.7 tag"),
    ):
        downloader.download("24.7")


def test_git_clone_tag_classifies_missing_tag(
    tmp_path: Path, mock_subprocess_run: MagicMock
) -> None:
    """Git's "Remote branch ... not found" message becomes TagNotFoundError."""
    mock_subprocess_run.side_effect = subprocess.CalledProcessError(
        returncode=128,
        cmd=["git"],
        stderr="warning: Could not find remote branch 9.9 to clone.\n"
        "fatal: Remote branch 9.9 not found in upstream origin",
    )
    downloader = SourceDownloader(cache_dir=tmp_path)
    with pytest.raises(TagNotFoundError):
        downloader._git_clone_tag("9.9", tmp_path / "x")


def test_git_clone_tag_classifies_network_error(
    tmp_path: Path, mock_subprocess_run: MagicMock
) -> None:
    """Any other git failure is a DownloadError that is not TagNotFoundError."""
    mock_subprocess_run.side_effect = subprocess.CalledProcessError(
        returncode=128,
        cmd=["git"],
        stderr="fatal: unable to access: Could not resolve host: github.com",
    )
    downloader = SourceDownloader(cache_dir=tmp_path)
    with pytest.raises(DownloadError, match="resolve host") as excinfo:
        downloader._git_clone_tag("24.7", tmp_path / "x")
    assert not isinstance(excinfo.value, TagNotFoundError)


def test_missing_git_is_reported_clearly(tmp_path: Path, mock_subprocess_run: MagicMock) -> None:
    """A missing git executable raises GitNotFoundError, not FileNotFoundError."""
    mock_subprocess_run.side_effect = FileNotFoundError("git")
    downloader = SourceDownloader(cache_dir=tmp_path)
    with pytest.raises(GitNotFoundError, match="git is not installed"):
        downloader.download("24.7")
    with pytest.raises(GitNotFoundError):
        downloader.get_available_versions()
    assert list(tmp_path.iterdir()) == []


def test_clone_timeout_is_reported(tmp_path: Path, mock_subprocess_run: MagicMock) -> None:
    """A clone that outlives its time limit raises GitTimeoutError."""
    mock_subprocess_run.side_effect = subprocess.TimeoutExpired(cmd="git", timeout=5)
    downloader = SourceDownloader(cache_dir=tmp_path, clone_timeout=5)
    with pytest.raises(GitTimeoutError, match="within 5s"):
        downloader.download("24.7")
    assert list(tmp_path.iterdir()) == []


def test_list_timeout_is_reported(tmp_path: Path, mock_subprocess_run: MagicMock) -> None:
    """Listing tags raises GitTimeoutError when git hangs."""
    mock_subprocess_run.side_effect = subprocess.TimeoutExpired(cmd="git", timeout=1)
    downloader = SourceDownloader(cache_dir=tmp_path, list_timeout=1)
    with pytest.raises(GitTimeoutError):
        downloader.get_available_versions()


# --- recognising a complete cache -------------------------------------------


def _legacy_dir(tmp_path: Path, *, php: bool = True, git: bool = True) -> Path:
    version_dir = tmp_path / "26.7.11"
    controllers = version_dir / SourceDownloader.CONTROLLERS_PATH
    controllers.mkdir(parents=True)
    if php:
        (controllers / "Foo.php").write_text("<?php")
    if git:
        (version_dir / ".git").mkdir()
    return version_dir


def test_legacy_complete_cache_is_reused_without_marker(
    tmp_path: Path, mock_subprocess_run: MagicMock
) -> None:
    """A full checkout from an earlier version, with no marker, is reused."""
    version_dir = _legacy_dir(tmp_path)
    downloader = SourceDownloader(cache_dir=tmp_path)

    with patch.object(downloader, "_git_clone_tag") as clone:
        result = downloader.download("26.7.11")

    assert result == version_dir / SourceDownloader.CONTROLLERS_PATH
    clone.assert_not_called()
    assert mock_subprocess_run.call_args.args[0][-2:] == ["ls-files", "--deleted"]


def test_legacy_cache_with_missing_files_is_replaced(
    tmp_path: Path, mock_subprocess_run: MagicMock
) -> None:
    """A checkout where git reports deleted files is not trusted."""
    _legacy_dir(tmp_path)
    mock_subprocess_run.return_value = MagicMock(returncode=0, stdout="Makefile\n", stderr="")
    downloader = SourceDownloader(cache_dir=tmp_path)

    with patch.object(downloader, "_git_clone_tag", side_effect=_fake_clone) as clone:
        downloader.download("26.7.11")

    clone.assert_called_once()


@pytest.mark.parametrize("kwargs", [{"php": False}, {"git": False}])
def test_legacy_cache_missing_parts_is_not_complete(
    tmp_path: Path, kwargs: dict[str, bool]
) -> None:
    """No PHP files, or no git metadata, means the directory is not reused."""
    version_dir = _legacy_dir(tmp_path, **kwargs)
    downloader = SourceDownloader(cache_dir=tmp_path)
    assert downloader._is_complete(version_dir) is False


def test_legacy_check_without_git_is_not_complete(
    tmp_path: Path, mock_subprocess_run: MagicMock
) -> None:
    """When git cannot be run to verify a markerless directory, it is re-downloaded."""
    version_dir = _legacy_dir(tmp_path)
    mock_subprocess_run.side_effect = FileNotFoundError("git")
    downloader = SourceDownloader(cache_dir=tmp_path)
    assert downloader._is_complete(version_dir) is False


# --- concurrency -------------------------------------------------------------


def test_concurrent_download_keeps_the_winner(tmp_path: Path) -> None:
    """If another process finishes the version while we clone, its copy is kept intact."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    version_dir = tmp_path / "24.7"

    def clone_while_other_wins(_tag: str, target: Path) -> None:
        _fake_clone(_tag, target)
        # The other process installs its complete download first.
        (version_dir / SourceDownloader.CONTROLLERS_PATH).mkdir(parents=True)
        (version_dir / COMPLETE_MARKER).write_text("24.7\n")
        (version_dir / "theirs.txt").write_text("x")

    with patch.object(downloader, "_git_clone_tag", side_effect=clone_while_other_wins):
        result = downloader.download("24.7")

    assert result == version_dir / SourceDownloader.CONTROLLERS_PATH
    assert (version_dir / "theirs.txt").exists()
    assert [p.name for p in tmp_path.iterdir()] == ["24.7"]


def test_two_downloaders_sharing_a_cache_both_succeed(tmp_path: Path) -> None:
    """Two interleaved downloads of one version leave one whole directory and no staging."""
    first = SourceDownloader(cache_dir=tmp_path)
    second = SourceDownloader(cache_dir=tmp_path)

    def clone_with_nested_download(_tag: str, target: Path) -> None:
        _fake_clone(_tag, target)
        with patch.object(second, "_git_clone_tag", side_effect=_fake_clone):
            second.download("24.7")

    with patch.object(first, "_git_clone_tag", side_effect=clone_with_nested_download):
        result = first.download("24.7")

    assert result.is_dir()
    assert (tmp_path / "24.7" / COMPLETE_MARKER).is_file()
    assert [p.name for p in tmp_path.iterdir()] == ["24.7"]


def test_force_failure_keeps_existing_cache(tmp_path: Path) -> None:
    """A forced re-download that fails does not destroy the cached copy."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    with patch.object(downloader, "_git_clone_tag", side_effect=_fake_clone):
        downloader.download("24.7")

    with (
        patch.object(downloader, "_git_clone_tag", side_effect=DownloadError("offline")),
        pytest.raises(DownloadError),
    ):
        downloader.download("24.7", force=True)

    assert (tmp_path / "24.7" / COMPLETE_MARKER).is_file()


def test_download_accepts_v_prefix_and_uses_one_directory(tmp_path: Path) -> None:
    """``v24.7`` and ``24.7`` share a cache directory."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    with patch.object(downloader, "_git_clone_tag", side_effect=_fake_clone):
        downloader.download("v24.7")
    with patch.object(downloader, "_git_clone_tag") as clone:
        downloader.download("24.7")
    clone.assert_not_called()


# --- version listing --------------------------------------------------------


def test_get_available_versions_sorts_numerically_and_drops_opnsense_prereleases(
    tmp_path: Path, mock_subprocess_run: MagicMock
) -> None:
    """24.7.10 sorts above 24.7.9, and .rN, .a, .b and pN tags are excluded."""
    mock_subprocess_run.return_value = MagicMock(
        returncode=0,
        stdout=(
            "a\trefs/tags/24.7.9\n"
            "b\trefs/tags/24.7.10\n"
            "c\trefs/tags/24.7.r1\n"
            "d\trefs/tags/27.1.b\n"
            "e\trefs/tags/27.1.a\n"
            "f\trefs/tags/24.7.10p1\n"
            "g\trefs/tags/24.7.10_2\n"
            "h\trefs/tags/24.7\n"
            "i\trefs/tags/v24.1\n"
            "j\trefs/tags/24.1\n"
        ),
        stderr="",
    )
    downloader = SourceDownloader(cache_dir=tmp_path)

    assert downloader.get_available_versions() == ["24.7.10", "24.7.9", "24.7", "24.1"]


# --- clean_cache validation -------------------------------------------------


@pytest.mark.parametrize("bad", ["..", ".", "", "../x", "24.7/..", "24.7/../..", "/etc", "all"])
def test_clean_cache_rejects_non_versions(tmp_path: Path, bad: str) -> None:
    """clean_cache only accepts version strings; nothing is removed otherwise."""
    cache = tmp_path / "cache"
    downloader = SourceDownloader(cache_dir=cache)
    (cache / "24.7").mkdir()
    sibling = tmp_path / "sibling"
    sibling.mkdir()

    with pytest.raises(ValueError, match="Invalid version format"):
        downloader.clean_cache(bad)

    assert (cache / "24.7").exists()
    assert sibling.exists()


def test_clean_cache_accepts_v_prefix(tmp_path: Path) -> None:
    """clean_cache("v24.7") removes the 24.7 directory."""
    downloader = SourceDownloader(cache_dir=tmp_path)
    (tmp_path / "24.7").mkdir()
    downloader.clean_cache("v24.7")
    assert not (tmp_path / "24.7").exists()
