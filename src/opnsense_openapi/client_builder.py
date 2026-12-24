"""Build a typed Python client from a bundled spec with the external ``openapi-python-client``.

``opnsense-openapi build-client`` and ``opnsense-openapi setup`` both use :func:`build_client`.
The generator is not a dependency of this package: it must be installed separately (for
example ``uv tool install "openapi-python-client>=0.28,<0.31"``) and its version is checked
against the range this package was tested with.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess  # nosec B404  # the executable comes from shutil.which; args are a list
import tempfile
from dataclasses import dataclass
from pathlib import Path

from opnsense_openapi.specs import find_best_matching_spec, version_from_spec_path

logger = logging.getLogger(__name__)

GENERATOR_EXECUTABLE = "openapi-python-client"
"""Name of the generator's command-line program."""

PACKAGE_NAME = "opnsense_openapi_client"
"""Python package name of every generated client."""

META_TYPES = ("none", "poetry", "setup", "pdm", "uv")
"""Values of the generator's ``--meta`` option."""

DEFAULT_META = "none"
"""Write the package only, with no packaging metadata."""

MIN_GENERATOR_VERSION = (0, 28, 0)
"""Oldest generator version this package was tested with."""

MAX_GENERATOR_VERSION = (0, 31, 0)
"""First generator version above the tested range (exclusive bound)."""

GENERATOR_TIMEOUT = 600.0
"""Seconds the generator may run."""

_VERSION_OUTPUT_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)")
_PACKAGE_VERSION_RE = re.compile(r"\d+\.\d+(\.\d+)?", re.ASCII)
_STDERR_LIMIT = 4000


class ClientBuildError(RuntimeError):
    """The typed client could not be built."""


@dataclass(frozen=True)
class BuildResult:
    """What :func:`build_client` produced.

    Attributes:
        spec_path: The spec the client was generated from.
        spec_version: The version of that spec (the resolved version, not the one asked for).
        generator_version: Version string reported by the generator.
        project_dir: Directory the generator wrote.
        import_root: Directory to put on ``sys.path`` to ``import opnsense_openapi_client``.
    """

    spec_path: Path
    spec_version: str
    generator_version: str
    project_dir: Path
    import_root: Path


def generator_version_range() -> str:
    """Return the tested generator range as a pip specifier, e.g. ``>=0.28.0,<0.31.0``."""
    low = ".".join(map(str, MIN_GENERATOR_VERSION))
    high = ".".join(map(str, MAX_GENERATOR_VERSION))
    return f">={low},<{high}"


def find_generator() -> str:
    """Return the path of the generator executable.

    Raises:
        ClientBuildError: If it is not on ``PATH``.
    """
    found = shutil.which(GENERATOR_EXECUTABLE)
    if found is None:
        raise ClientBuildError(
            f"{GENERATOR_EXECUTABLE!r} is not on PATH. Install it, for example with: "
            f'uv tool install "{GENERATOR_EXECUTABLE}{generator_version_range()}"'
        )
    return found


def read_generator_version(executable: str, timeout: float = 60.0) -> str:
    """Ask the generator for its version.

    Args:
        executable: Path of the generator.
        timeout: Seconds to wait.

    Returns:
        The version string, e.g. ``"0.29.1"``.

    Raises:
        ClientBuildError: If the program does not run or prints no version.
    """
    try:
        done = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ClientBuildError(f"Could not run {executable} --version: {exc}") from exc
    match = _VERSION_OUTPUT_RE.search(done.stdout)
    if done.returncode != 0 or match is None:
        raise ClientBuildError(
            f"Could not read the version of {GENERATOR_EXECUTABLE} from "
            f"{executable} --version (exit {done.returncode}): "
            f"{_tail(done.stdout + done.stderr)}"
        )
    return match.group(0)


def check_generator_version(version: str, *, allow_untested: bool = False) -> str | None:
    """Check a generator version against the tested range.

    Args:
        version: Version string such as ``"0.29.1"``.
        allow_untested: Turn the failure for an untested version into a warning.

    Returns:
        A warning text when an untested version was allowed, otherwise ``None``.

    Raises:
        ClientBuildError: If the version is outside the tested range and not allowed.
    """
    match = _VERSION_OUTPUT_RE.fullmatch(version)
    parsed = tuple(int(part) for part in match.groups()) if match else None
    if parsed is not None and MIN_GENERATOR_VERSION <= parsed < MAX_GENERATOR_VERSION:
        return None
    message = (
        f"{GENERATOR_EXECUTABLE} {version} is outside the tested range {generator_version_range()}"
    )
    if not allow_untested:
        raise ClientBuildError(f"{message}. Install a tested version or allow an untested one.")
    logger.warning(message)
    return message


def project_dir_for(output_dir: Path, meta: str) -> tuple[Path, Path]:
    """Return where the generator writes and what to put on ``sys.path`` to import it.

    With ``--meta none`` the generator writes the package itself into the directory it is
    given, so the directory is named after the package and the import root is ``output_dir``.
    With any other value it writes a project directory that holds the package.

    Args:
        output_dir: The directory the user chose.
        meta: A value of :data:`META_TYPES`.

    Returns:
        ``(project_dir, import_root)``.
    """
    if meta == "none":
        return output_dir / PACKAGE_NAME, output_dir
    project = output_dir / PACKAGE_NAME.replace("_", "-")
    return project, project


def build_generator_command(
    executable: str,
    spec_path: Path,
    project_dir: Path,
    config_path: Path,
    *,
    meta: str = DEFAULT_META,
    overwrite: bool = False,
) -> list[str]:
    """Build the generator command line.

    Args:
        executable: Path of the generator.
        spec_path: The OpenAPI document.
        project_dir: Where the generator writes.
        config_path: Generator config file (package name and version).
        meta: A value of :data:`META_TYPES`.
        overwrite: Replace an existing ``project_dir``.

    Returns:
        The argument list.

    Raises:
        ClientBuildError: If ``meta`` is not a value the generator accepts.
    """
    if meta not in META_TYPES:
        raise ClientBuildError(
            f"Unknown --meta value {meta!r}; choose one of: {', '.join(META_TYPES)}"
        )
    command = [
        executable,
        "generate",
        "--path",
        str(spec_path),
        "--output-path",
        str(project_dir),
        "--meta",
        meta,
        "--config",
        str(config_path),
    ]
    if overwrite:
        command.append("--overwrite")
    return command


def _tail(text: str) -> str:
    """Return the end of ``text``, trimmed, for an error message."""
    text = text.strip()
    if len(text) <= _STDERR_LIMIT:
        return text or "<empty>"
    return "..." + text[-_STDERR_LIMIT:]


def _check_output_dir(output_dir: Path) -> Path:
    """Return ``output_dir`` resolved, refusing the installed package's own directory."""
    resolved = output_dir.expanduser().resolve()
    package_dir = Path(__file__).resolve().parent
    if resolved == package_dir or package_dir in resolved.parents:
        raise ClientBuildError(
            f"The output directory must not be inside the installed package ({package_dir}); "
            "choose a directory of your own."
        )
    return resolved


def build_client(
    version_or_spec: str | Path,
    output_dir: Path,
    *,
    meta: str = DEFAULT_META,
    overwrite: bool = False,
    allow_untested_generator: bool = False,
    timeout: float = GENERATOR_TIMEOUT,
) -> BuildResult:
    """Generate a typed client for an OPNsense version.

    Args:
        version_or_spec: An OPNsense version, resolved to a bundled spec with the shared
            resolver, or the path of a spec file.
        output_dir: Directory chosen by the user. It must not be inside this package.
        meta: The generator's ``--meta`` value.
        overwrite: Replace an existing client in ``output_dir``.
        allow_untested_generator: Only warn when the generator is outside the tested range.
        timeout: Seconds the generator may run.

    Returns:
        Where the client was written and what it was built from.

    Raises:
        ClientBuildError: If the generator is missing, untested, times out or fails, if the
            output directory is not allowed or already holds a client, or if no spec matches.
    """
    if isinstance(version_or_spec, Path):
        spec_path = version_or_spec
    else:
        try:
            spec_path = find_best_matching_spec(version_or_spec)
        except FileNotFoundError as exc:
            raise ClientBuildError(str(exc)) from exc
    spec_version = version_from_spec_path(spec_path)
    resolved_output = _check_output_dir(output_dir)
    project_dir, import_root = project_dir_for(resolved_output, meta)
    if project_dir.exists() and not overwrite:
        raise ClientBuildError(f"{project_dir} already exists; pass overwrite to replace it.")
    executable = find_generator()
    generator_version = read_generator_version(executable)
    check_generator_version(generator_version, allow_untested=allow_untested_generator)

    config: dict[str, str] = {"package_name_override": PACKAGE_NAME}
    if _PACKAGE_VERSION_RE.fullmatch(spec_version):
        config["package_version_override"] = spec_version
    resolved_output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="opnsense-openapi-") as scratch:
        config_path = Path(scratch) / "config.json"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        command = build_generator_command(
            executable, spec_path, project_dir, config_path, meta=meta, overwrite=overwrite
        )
        logger.info("Running %s for spec %s", GENERATOR_EXECUTABLE, spec_path.name)
        try:
            done = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired as exc:
            raise ClientBuildError(
                f"{GENERATOR_EXECUTABLE} did not finish within {timeout:g} seconds"
            ) from exc
        except OSError as exc:
            raise ClientBuildError(f"Could not run {GENERATOR_EXECUTABLE}: {exc}") from exc
    if done.returncode != 0:
        raise ClientBuildError(
            f"{GENERATOR_EXECUTABLE} failed with exit code {done.returncode} for "
            f"{spec_path.name}. Its error output:\n{_tail(done.stderr or done.stdout)}"
        )
    return BuildResult(
        spec_path=spec_path,
        spec_version=spec_version,
        generator_version=generator_version,
        project_dir=project_dir,
        import_root=import_root,
    )
