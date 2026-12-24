"""Tests for ``tests/opnsense_source.py``, the shared source fixture of the source tests."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import pytest
from opnsense_source import download_lock, materialize_source, running_in_ci

from opnsense_openapi.downloader.source_downloader import DownloadError


class FakeDownloader:
    """Stands in for ``SourceDownloader``; counts downloads and can fail."""

    calls = 0
    active = 0
    overlapped = False
    failure: Exception | None = None

    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = cache_dir

    def download(self, version: str) -> Path:
        cls = type(self)
        cls.active += 1
        cls.overlapped = cls.overlapped or cls.active > 1
        try:
            time.sleep(0.05)
            if cls.failure is not None:
                raise cls.failure
            cls.calls += 1
            return self.cache_dir / version
        finally:
            cls.active -= 1


@pytest.fixture(autouse=True)
def _reset() -> None:
    FakeDownloader.calls = 0
    FakeDownloader.active = 0
    FakeDownloader.overlapped = False
    FakeDownloader.failure = None


@pytest.mark.parametrize(
    ("value", "expected"),
    [("true", True), ("1", True), ("yes", True), ("", False), ("false", False), ("0", False)],
)
def test_running_in_ci_reads_the_ci_variable(value: str, expected: bool) -> None:
    assert running_in_ci({"CI": value}) is expected
    assert running_in_ci({}) is False


def test_returns_the_download(tmp_path: Path) -> None:
    root = materialize_source("1.0", tmp_path, ci=False, downloader=FakeDownloader)
    assert root == tmp_path / "1.0"
    assert list(tmp_path.glob("*.lock")) == [] and list(tmp_path.glob(".*.lock")) == []


def test_failure_skips_outside_ci(tmp_path: Path) -> None:
    FakeDownloader.failure = DownloadError("no network")
    with pytest.raises(pytest.skip.Exception, match="no network"):
        materialize_source("1.0", tmp_path, ci=False, downloader=FakeDownloader)


def test_failure_fails_in_ci(tmp_path: Path) -> None:
    FakeDownloader.failure = DownloadError("no network")
    with pytest.raises(pytest.fail.Exception, match="no network"):
        materialize_source("1.0", tmp_path, ci=True, downloader=FakeDownloader)


def test_ci_is_read_from_the_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    FakeDownloader.failure = OSError("disk")
    monkeypatch.setenv("CI", "true")
    with pytest.raises(pytest.fail.Exception):
        materialize_source("1.0", tmp_path, downloader=FakeDownloader)
    monkeypatch.delenv("CI")
    with pytest.raises(pytest.skip.Exception):
        materialize_source("1.0", tmp_path, downloader=FakeDownloader)


def test_a_failed_download_releases_the_lock(tmp_path: Path) -> None:
    FakeDownloader.failure = DownloadError("x")
    with pytest.raises(pytest.skip.Exception):
        materialize_source("1.0", tmp_path, ci=False, downloader=FakeDownloader)
    FakeDownloader.failure = None
    assert materialize_source("1.0", tmp_path, ci=False, downloader=FakeDownloader)


def test_workers_do_not_download_at_the_same_time(tmp_path: Path) -> None:
    errors: list[BaseException] = []

    def work() -> None:
        try:
            materialize_source("1.0", tmp_path, ci=True, downloader=FakeDownloader)
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert FakeDownloader.overlapped is False
    assert FakeDownloader.calls == 4  # each takes its turn; the real downloader reuses the cache


def test_a_stale_lock_is_taken_over(tmp_path: Path) -> None:
    lock = tmp_path / ".1.0.fixture.lock"
    lock.write_text("")
    os.utime(lock, (1, 1))
    with download_lock(tmp_path, "1.0", timeout=5, poll=0.01, stale=60):
        assert lock.exists()
    assert not lock.exists()


def test_waiting_too_long_for_the_lock_times_out(tmp_path: Path) -> None:
    with (
        download_lock(tmp_path, "1.0"),
        pytest.raises(TimeoutError),
        download_lock(tmp_path, "1.0", timeout=0.1, poll=0.01),
    ):
        pass


def test_a_lock_timeout_is_a_failure_in_ci(tmp_path: Path) -> None:
    with (
        download_lock(tmp_path, "1.0"),
        pytest.raises(pytest.fail.Exception, match="Timed out"),
    ):
        materialize_source("1.0", tmp_path, ci=True, downloader=FakeDownloader, timeout=0.1)
