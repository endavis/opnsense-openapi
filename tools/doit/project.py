"""Project-specific doit tasks for opnsense-openapi.

Tasks here are NOT part of pyproject-template and will not be overwritten
during template syncs. Add project-specific workflows in this file.
"""

import os
import re
import shutil
import subprocess  # nosec B404  # subprocess runs the generate command with list args
import sys
import tempfile
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from doit.tools import title_with_actions


def task_code_generate() -> dict[str, Any]:
    """Generate Python wrapper for a specific OPNsense version."""
    return {
        "actions": ["uv run opnsense-openapi generate %(version)s"],
        "params": [
            {
                "name": "version",
                "short": "v",
                "long": "version",
                "default": "24.7",
                "help": "OPNsense version to generate the wrapper for (e.g. 24.7, 25.1).",
            }
        ],
        "title": title_with_actions,
        "verbosity": 2,
    }


SPECS_DIR = Path("src/opnsense_openapi/specs")
CACHE_DIR = Path("tmp/opnsense_source")
DEFAULT_JOBS = 3
GENERATE_TIMEOUT_SECONDS = 1800
_VERSION_PATTERN = re.compile(r"[0-9][0-9A-Za-z.]*")

GenerateFn = Callable[[str, Path, Path], None]


class GenerateError(RuntimeError):
    """Generating one version's spec failed."""


def committed_versions(specs_dir: Path) -> list[str]:
    """Return the versions that have a spec in *specs_dir*, oldest first."""
    found = [path.stem.removeprefix("opnsense-") for path in specs_dir.glob("opnsense-*.json")]
    return sorted(found, key=_version_key)


def _version_key(version: str) -> tuple[tuple[int, str], ...]:
    """Sort key that orders 26.1.2 before 26.1.10."""
    return tuple((int(p), "") if p.isdigit() else (-1, p) for p in version.split("."))


def generate_with_cli(version: str, output_dir: Path, cache_dir: Path) -> None:
    """Run ``opnsense-openapi generate`` for *version* in its own process.

    Raises:
        GenerateError: The command failed or timed out. The message ends with the
            tail of its output.
    """
    command = [
        "uv",
        "run",
        "opnsense-openapi",
        "generate",
        version,
        "--output",
        str(output_dir),
        "--cache",
        str(cache_dir),
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=GENERATE_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GenerateError(f"could not run generate for {version}: {exc}") from exc
    if result.returncode != 0:
        tail = "\n".join((result.stdout + result.stderr).strip().splitlines()[-5:])
        raise GenerateError(f"generate exited {result.returncode}: {tail}")


def _regenerate_one(
    version: str, specs_dir: Path, cache_dir: Path, work_root: Path, generate: GenerateFn
) -> None:
    """Generate one version into a scratch directory, then move the spec into place.

    The committed spec is replaced only when generation succeeds. A source clone that
    this call created is removed afterwards; one already in the cache is left alone.

    Raises:
        GenerateError: Generation failed, or it wrote no spec.
    """
    name = f"opnsense-{version}.json"
    clone_dir = cache_dir / version
    preexisting = clone_dir.exists()
    scratch = Path(tempfile.mkdtemp(prefix=f"regen-{version}-", dir=work_root))
    try:
        generate(version, scratch, cache_dir)
        produced = scratch / name
        if not produced.is_file() or produced.stat().st_size == 0:
            raise GenerateError(f"generate wrote no {name}")
        target = specs_dir / name
        staged = target.with_name(target.name + ".tmp")
        try:
            shutil.copyfile(produced, staged)
            os.replace(staged, target)
        finally:
            staged.unlink(missing_ok=True)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
        if not preexisting:
            shutil.rmtree(clone_dir, ignore_errors=True)


def regenerate_specs(
    versions: Sequence[str],
    specs_dir: Path = SPECS_DIR,
    cache_dir: Path = CACHE_DIR,
    jobs: int = DEFAULT_JOBS,
    generate: GenerateFn = generate_with_cli,
) -> dict[str, str | None]:
    """Regenerate the spec for each of *versions*, running up to *jobs* at once.

    A failure never stops the others and never touches that version's committed spec.

    Returns:
        Maps each version to ``None`` on success or to the failure message.

    Raises:
        ValueError: *jobs* is below 1, or a version is not shaped like ``26.7.11``.
    """
    if jobs < 1:
        raise ValueError(f"jobs must be at least 1, got {jobs}")
    for version in versions:
        if not _VERSION_PATTERN.fullmatch(version):
            raise ValueError(f"not an OPNsense version: {version!r}")
    specs_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    work_root = Path(tempfile.mkdtemp(prefix="regenerate-specs-", dir=cache_dir.parent))
    outcome: dict[str, str | None] = {}

    def run(version: str) -> str | None:
        print(f"=== Regenerating {version} ===", flush=True)
        try:
            _regenerate_one(version, specs_dir, cache_dir, work_root, generate)
        except (GenerateError, OSError) as exc:
            print(f"FAILED: {version}: {exc} (committed spec left unchanged)", file=sys.stderr)
            return str(exc)
        return None

    try:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            for version, message in zip(versions, pool.map(run, versions), strict=True):
                outcome[version] = message
    finally:
        shutil.rmtree(work_root, ignore_errors=True)
    return outcome


def _run_regenerate(version: list[str] | None, jobs: int) -> bool:
    """The doit action behind ``code_specs_regenerate``: print a summary, return success."""
    versions = list(version or []) or committed_versions(SPECS_DIR)
    if not versions:
        print(f"No specs found under {SPECS_DIR}", file=sys.stderr)
        return False
    try:
        outcome = regenerate_specs(versions, SPECS_DIR, CACHE_DIR, jobs=jobs)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return False
    failed = [v for v, message in outcome.items() if message is not None]
    print("\n=== Summary ===")
    print(f"Versions:   {len(outcome)}")
    print(f"Succeeded:  {len(outcome) - len(failed)}")
    print(f"Failed:     {len(failed)}")
    for v in failed:
        print(f"  - {v}: {outcome[v]}")
    return not failed


def task_code_specs_regenerate() -> dict[str, Any]:
    """Regenerate the bundled specs with the current generator; exit non-zero on any failure."""
    return {
        "actions": [_run_regenerate],
        "params": [
            {
                "name": "version",
                "short": "v",
                "long": "version",
                "type": list,
                "default": [],
                "help": "Version to regenerate; repeat for several. Default: every bundled spec.",
            },
            {
                "name": "jobs",
                "short": "j",
                "long": "jobs",
                "type": int,
                "default": DEFAULT_JOBS,
                "help": f"Versions to regenerate in parallel (default {DEFAULT_JOBS}).",
            },
        ],
        "title": title_with_actions,
        "verbosity": 2,
    }
