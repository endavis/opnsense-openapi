"""One shared OPNsense source checkout for the ``requires_opnsense_source`` tests.

``materialize_source`` downloads the source of a version once per machine, however many
pytest-xdist workers ask at the same time, and tells a missing network apart from a
test failure: a developer without network skips, CI fails.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol

import pytest

from opnsense_openapi.downloader.source_downloader import SourceDownloader

DEFAULT_CACHE_DIR = Path("tmp/opnsense_source")
LOCK_TIMEOUT = 900.0
"""Seconds to wait for another worker's download before giving up."""
LOCK_POLL = 0.2
LOCK_STALE = 1800.0
"""Age in seconds after which a lock file is taken to belong to a dead worker."""


class Downloads(Protocol):
    """What the fixture needs from a downloader."""

    def download(self, version: str) -> Path:
        """Return the controllers directory of ``version``."""
        ...


def running_in_ci(environ: dict[str, str] | os._Environ[str] | None = None) -> bool:
    """Return whether ``CI`` is set to a non-empty value other than ``false`` or ``0``."""
    value = (environ if environ is not None else os.environ).get("CI", "")
    return value.strip().lower() not in {"", "0", "false"}


@contextmanager
def download_lock(
    cache_dir: Path,
    version: str,
    *,
    timeout: float = LOCK_TIMEOUT,
    poll: float = LOCK_POLL,
    stale: float = LOCK_STALE,
) -> Iterator[None]:
    """Hold an exclusive lock file for ``version`` while the body runs.

    The lock is a file created with ``O_EXCL``, so it works on every platform and between
    processes. A lock older than ``stale`` seconds belongs to a dead worker and is taken over.

    Raises:
        TimeoutError: If the lock is not free after ``timeout`` seconds.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    lock = cache_dir / f".{version}.fixture.lock"
    deadline = time.monotonic() + timeout
    while True:
        try:
            handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > stale:
                    lock.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() > deadline:
                raise TimeoutError(f"Timed out waiting for {lock}") from None
            time.sleep(poll)
            continue
        os.close(handle)
        break
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def materialize_source(
    version: str,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    *,
    ci: bool | None = None,
    downloader: Callable[[Path], Downloads] = SourceDownloader,
    timeout: float = LOCK_TIMEOUT,
) -> Path:
    """Return the controllers directory of ``version``, downloading it under a lock.

    Args:
        version: OPNsense version to fetch.
        cache_dir: Directory the source is cached in.
        ci: Whether this is a CI run; defaults to the ``CI`` environment variable.
        downloader: Factory for the downloader, given ``cache_dir``.
        timeout: Seconds to wait for the lock.

    Returns:
        The controllers directory.

    Raises:
        pytest.skip.Exception: Outside CI, when the source cannot be fetched.
        pytest.fail.Exception: In CI, when it cannot.
    """
    in_ci = running_in_ci() if ci is None else ci
    try:
        with download_lock(cache_dir, version, timeout=timeout):
            return downloader(cache_dir).download(version)
    except (RuntimeError, OSError, TimeoutError) as exc:
        message = f"Unable to materialize OPNsense source for {version}: {exc}"
        if in_ci:
            pytest.fail(message, pytrace=False)
        pytest.skip(message)
