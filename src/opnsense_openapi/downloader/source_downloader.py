"""Download OPNsense source code from GitHub."""

import logging
import os
import shutil
import subprocess  # nosec B404  # git CLI invoked with argv list; no shell=True
import tempfile
from pathlib import Path

from ..specs import _version_key
from ..utils import normalize_release_version, validate_version

logger = logging.getLogger(__name__)

COMPLETE_MARKER = ".opnsense-openapi-complete"
"""File written into a version directory once its download is whole."""

DEFAULT_CLONE_TIMEOUT = 600.0
DEFAULT_LIST_TIMEOUT = 60.0


class DownloadError(RuntimeError):
    """A source download or git operation failed."""


class GitNotFoundError(DownloadError):
    """The ``git`` executable is not installed or not on ``PATH``."""


class GitTimeoutError(DownloadError):
    """A git command did not finish within its time limit."""


class TagNotFoundError(DownloadError):
    """The repository has no tag with the requested name."""


class SourceDownloader:
    """Download and manage OPNsense source code from GitHub."""

    GITHUB_REPO = "https://github.com/opnsense/core.git"
    CONTROLLERS_PATH = "src/opnsense/mvc/app/controllers/OPNsense"

    def __init__(
        self,
        cache_dir: Path | None = None,
        clone_timeout: float = DEFAULT_CLONE_TIMEOUT,
        list_timeout: float = DEFAULT_LIST_TIMEOUT,
    ) -> None:
        """Initialize source downloader.

        Args:
            cache_dir: Directory to cache downloaded sources (defaults to tmp/)
            clone_timeout: Seconds a clone may take before it is abandoned.
            list_timeout: Seconds listing the remote tags may take.
        """
        self.cache_dir = cache_dir or Path("tmp/opnsense_source")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.clone_timeout = clone_timeout
        self.list_timeout = list_timeout

    def download(self, version: str, force: bool = False) -> Path:
        """Download OPNsense source for a specific version.

        The clone goes into a temporary directory inside the cache and is
        renamed into place once whole, so an interrupted download never leaves
        a half-filled version directory, and two processes downloading the same
        version do not disturb each other.

        Args:
            version: OPNsense version (e.g., "24.7", "24.1.1")
            force: Force re-download even if cached

        Returns:
            Path to controllers directory

        Raises:
            ValueError: If version string format is invalid
            GitNotFoundError: If git is not installed.
            GitTimeoutError: If git does not finish in time.
            TagNotFoundError: If the repository has no such tag.
            DownloadError: If git fails for any other reason.
        """
        version = normalize_release_version(version)
        version_dir = self.cache_dir / version
        controllers_dir = version_dir / self.CONTROLLERS_PATH

        if not force and self._is_complete(version_dir):
            logger.info("Using cached source for version %s", version)
            return controllers_dir

        logger.info("Downloading OPNsense %s source from GitHub...", version)
        staging = Path(
            tempfile.mkdtemp(prefix=f".{version}.", suffix=".partial", dir=self.cache_dir)
        )
        try:
            self._clone_version(version, staging)
            if not (staging / self.CONTROLLERS_PATH).is_dir():
                raise DownloadError(
                    f"Controllers directory not found after download: {controllers_dir}"
                )
            (staging / COMPLETE_MARKER).write_text(f"{version}\n", encoding="utf-8")
            self._install(staging, version_dir, force)
        finally:
            shutil.rmtree(staging, ignore_errors=True)

        logger.info("Successfully downloaded to %s", controllers_dir)
        return controllers_dir

    def _clone_version(self, version: str, target_dir: Path) -> None:
        """Clone the tag for ``version``, trying the plain name then ``v``-prefixed.

        Args:
            version: Release version without a ``v`` prefix.
            target_dir: Empty directory to clone into.

        Raises:
            DownloadError: If neither tag can be cloned. Only a missing tag
                moves on to the next name; any other failure stops here.
        """
        try:
            self._git_clone_tag(version, target_dir)
            return
        except TagNotFoundError:
            logger.debug("No tag %s; trying v%s", version, version)
        try:
            self._git_clone_tag(f"v{version}", target_dir)
        except TagNotFoundError as exc:
            raise TagNotFoundError(
                f"Failed to download OPNsense version {version}: "
                f"the repository has neither a {version} nor a v{version} tag."
            ) from exc

    def _is_complete(self, version_dir: Path) -> bool:
        """Tell whether ``version_dir`` holds a whole download.

        Downloads made by this version carry a marker file. A directory from an
        earlier version has none, so it counts as complete when its controllers
        directory holds PHP files and git reports no tracked file missing from
        the checkout.

        Args:
            version_dir: ``<cache>/<version>``.

        Returns:
            ``True`` when the directory can be reused.
        """
        if (version_dir / COMPLETE_MARKER).is_file():
            return True
        controllers_dir = version_dir / self.CONTROLLERS_PATH
        if not (version_dir / ".git").exists() or not controllers_dir.is_dir():
            return False
        if next(controllers_dir.rglob("*.php"), None) is None:
            return False
        try:
            result = subprocess.run(
                ["git", "-C", str(version_dir), "ls-files", "--deleted"],
                check=True,
                capture_output=True,
                text=True,
                timeout=self.list_timeout,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return not result.stdout.strip()

    def _install(self, staging: Path, version_dir: Path, force: bool) -> None:
        """Move a finished download to ``version_dir``.

        If another process finished the same version first and ``force`` is
        off, its copy is kept and ``staging`` is left for the caller to remove.

        Args:
            staging: Whole download, marker included.
            version_dir: Final location.
            force: Replace what is already there.

        Raises:
            DownloadError: If the directory cannot be put in place.
        """
        for _ in range(2):
            if version_dir.exists():
                if not force and self._is_complete(version_dir):
                    logger.info("Version already downloaded by another process")
                    return
                self._remove(version_dir)
            try:
                os.rename(staging, version_dir)
            except OSError as exc:
                # Another process put a directory there between the check and rename.
                if version_dir.exists() and not force and self._is_complete(version_dir):
                    return
                last: OSError = exc
                continue
            return
        raise DownloadError(f"Could not move the download into {version_dir}: {last}") from last

    def _remove(self, path: Path) -> None:
        """Remove ``path`` by renaming it aside first, so it is never half-visible.

        Args:
            path: Directory to remove.
        """
        trash = Path(tempfile.mkdtemp(prefix=f".{path.name}.", suffix=".old", dir=self.cache_dir))
        try:
            os.rename(path, trash / "old")
        except FileNotFoundError:
            pass  # another process removed it first
        except OSError:
            logger.debug("Could not move %s aside; removing in place", path, exc_info=True)
            shutil.rmtree(path, ignore_errors=True)
        finally:
            shutil.rmtree(trash, ignore_errors=True)

    def _git_clone_tag(self, tag: str, target_dir: Path) -> None:
        """Clone repository at specific tag.

        Args:
            tag: Git tag to clone
            target_dir: Target directory for clone

        Raises:
            GitNotFoundError: If git is not installed.
            GitTimeoutError: If the clone exceeds ``clone_timeout``.
            TagNotFoundError: If the repository has no such tag.
            DownloadError: If git fails for another reason, such as a network error.
        """
        try:
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--depth",
                    "1",
                    "--branch",
                    tag,
                    self.GITHUB_REPO,
                    str(target_dir),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=self.clone_timeout,
            )
        except FileNotFoundError as e:
            raise GitNotFoundError("git is not installed or not on PATH") from e
        except subprocess.TimeoutExpired as e:
            raise GitTimeoutError(
                f"git clone of tag {tag} did not finish within {self.clone_timeout:g}s"
            ) from e
        except subprocess.CalledProcessError as e:
            stderr = (e.stderr or "").strip()
            if "not found in upstream" in stderr:
                raise TagNotFoundError(f"Tag {tag} not found: {stderr}") from e
            raise DownloadError(f"Git clone of tag {tag} failed: {stderr}") from e

    def get_available_versions(self) -> list[str]:
        """Get list of available OPNsense versions from GitHub tags.

        Only release tags (``XX.X`` or ``XX.X.X``, with an optional ``v``) are
        returned, newest first. Pre-releases, hotfix tags and peeled refs are
        left out.

        Returns:
            List of version strings

        Raises:
            GitNotFoundError: If git is not installed.
            GitTimeoutError: If listing does not finish in time.
            DownloadError: If git fails.
        """
        try:
            result = subprocess.run(
                ["git", "ls-remote", "--tags", self.GITHUB_REPO],
                check=True,
                capture_output=True,
                text=True,
                timeout=self.list_timeout,
            )
        except FileNotFoundError as e:
            raise GitNotFoundError("git is not installed or not on PATH") from e
        except subprocess.TimeoutExpired as e:
            raise GitTimeoutError(
                f"Listing remote tags did not finish within {self.list_timeout:g}s"
            ) from e
        except subprocess.CalledProcessError as e:
            raise DownloadError(f"Failed to list available versions: {e.stderr}") from e

        versions: set[str] = set()
        for line in result.stdout.split("\n"):
            if "refs/tags/" not in line:
                continue
            tag = line.split("refs/tags/")[-1].strip()
            if validate_version(tag):
                versions.add(tag.removeprefix("v"))
        return sorted(versions, key=_version_key, reverse=True)

    def clean_cache(self, version: str | None = None) -> None:
        """Clean downloaded source cache.

        Args:
            version: Specific version to clean, or None to clean all

        Raises:
            ValueError: If ``version`` is given and is not a version string.
        """
        if version is not None:
            version = normalize_release_version(version)
            version_dir = self.cache_dir / version
            if version_dir.exists():
                logger.info("Cleaning cache for version %s", version)
                shutil.rmtree(version_dir)
        else:
            if self.cache_dir.exists():
                logger.info("Cleaning all cached sources")
                shutil.rmtree(self.cache_dir)
                self.cache_dir.mkdir(parents=True, exist_ok=True)
