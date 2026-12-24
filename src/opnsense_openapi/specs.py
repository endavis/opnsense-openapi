"""Utilities for managing OPNsense API specification files.

This module owns spec discovery and version-to-spec resolution. The matching
strategy is documented in
[`docs/development/spec-version-resolution.md`](../../docs/development/spec-version-resolution.md)
and codified in ADR-0001.

Three rules drive the resolver:

1. **Suffixes are equivalent to the underlying release.** A ``_N``
   security-patch suffix (``26.1.6_2``) and a ``pN`` hotfix suffix
   (``26.7.11p3``, or combined ``26.7.11p3_1``) resolve to the same spec as
   the release without the suffix. A leading ``v`` is ignored.
2. **Pre-release tags order before their release.** OPNsense tags
   development builds ``X.Y.a``, ``X.Y.b`` and release candidates ``X.Y.rN``
   (``27.1.b``, ``26.7.r2``). They sort ``a`` < ``b`` < ``r`` < ``X.Y``.
3. **"Floor" matching is the default.** When no exact spec is committed,
   ``find_best_matching_spec`` returns the highest spec **at or below** the
   requested version in the same ``major.minor`` series. When that series has
   no spec at or below the version, it falls back, with a warning, to the
   newest older spec of any series. The previous "highest" behavior is still
   available via ``mode="highest"``.

A string that is not a version raises :class:`InvalidVersionError`, and a
version older than every bundled spec raises :class:`FileNotFoundError`.
"""

import logging
import re
from pathlib import Path
from typing import Literal

logger = logging.getLogger(__name__)

_SPEC_FILENAME_RE = re.compile(r"^opnsense-(?P<version>.+)\.json$")

# ``X.Y``, ``X.Y.Z`` or a pre-release ``X.Y.a`` / ``X.Y.b`` / ``X.Y.rN``, after
# ``_normalize_version`` has removed the ``pN`` and ``_N`` suffixes.
_VERSION_RE = re.compile(
    r"(?P<major>\d+)\.(?P<minor>\d+)"
    r"(?:\.(?:(?P<patch>\d+)|(?P<stage>[abr])(?P<stage_n>\d*)))?",
    re.ASCII,
)
_STAGE_ORDER = {"a": 0, "b": 1, "r": 2}
_RELEASE_STAGE = 3


class InvalidVersionError(FileNotFoundError):
    """The string is not an OPNsense version.

    A subclass of :class:`FileNotFoundError` so that callers who catch the
    documented "no spec for this version" error also catch it.
    """


def get_specs_dir() -> Path:
    """Get the directory containing OpenAPI spec files.

    Returns:
        Path to the specs directory
    """
    return Path(__file__).parent / "specs"


def list_available_specs() -> list[str]:
    """List all available OPNsense versions with specs.

    Returns:
        Sorted list of version strings (e.g., ['24.1', '24.7.1', '25.1'])
    """
    specs_dir = get_specs_dir()
    versions = []

    for spec_file in specs_dir.glob("opnsense-*.json"):
        # Extract version from filename: opnsense-24.7.1.json -> 24.7.1
        match = _SPEC_FILENAME_RE.match(spec_file.name)
        if match:
            versions.append(match.group("version"))

    return sorted(versions, key=_version_key)


def get_spec_path(version: str) -> Path:
    """Get the path to the OpenAPI spec file for a given version.

    Args:
        version: OPNsense version string (e.g., '24.7.1' or '24.7')

    Returns:
        Path to the spec file

    Raises:
        FileNotFoundError: If spec file for the version doesn't exist
    """
    specs_dir = get_specs_dir()
    spec_file = specs_dir / f"opnsense-{version}.json"

    if not spec_file.exists():
        raise FileNotFoundError(
            f"No spec file found for version {version}. "
            f"Available versions: {', '.join(list_available_specs())}"
        )

    return spec_file


def find_best_matching_spec(version: str, mode: Literal["highest", "floor"] = "floor") -> Path:
    """Find the best matching spec for a given version.

    This is the one resolution rule for every surface (the clients, the CLI
    and strict-mode endpoint validation). If a spec exists for exactly this
    release it is returned. Otherwise, within the requested ``major.minor``
    series, ``mode`` picks:

    - ``"floor"`` (default): the highest committed spec **at or below** the
      requested version, the closest earlier description of the box.
    - ``"highest"``: the highest committed spec of the series, for callers
      that want to bias toward newer surfaces (e.g. interactive docs).

    When the series has no spec to pick (a series with no bundled spec, or a
    pre-release that sorts below every spec of its series), the newest older
    spec of any series is returned and a warning is logged.

    ``_N`` and ``pN`` suffixes are ignored, a leading ``v`` is ignored, and a
    pre-release such as ``26.7.r2`` orders before ``26.7``.

    Args:
        version: OPNsense version string (e.g., '24.7.1', '26.1.6_2',
            '26.7.11p3' or '27.1.b').
        mode: Selection strategy. Default ``"floor"``.

    Returns:
        Path to the best matching spec file.

    Raises:
        InvalidVersionError: If ``version`` is not an OPNsense version string.
            It is a :class:`FileNotFoundError`.
        FileNotFoundError: If every bundled spec is newer than ``version``.
    """
    path, cross_series = _resolve_spec(version, mode)
    if cross_series:
        logger.warning(
            "No bundled spec for OPNsense %s; using the newest older spec, %s",
            version,
            path.name,
        )
    return path


def _resolve_spec(version: str, mode: Literal["highest", "floor"]) -> tuple[Path, bool]:
    """Resolve ``version`` to a spec file.

    Args:
        version: OPNsense version string.
        mode: Selection strategy within the version's series.

    Returns:
        ``(spec path, fell_back_across_series)``.

    Raises:
        InvalidVersionError: If ``version`` is not a version string.
        FileNotFoundError: If every bundled spec is newer than ``version``.
    """
    try:
        key = _version_key(version)
    except ValueError as exc:
        raise InvalidVersionError(f"Invalid version format: {version}") from exc

    available = list_available_specs()
    in_series = [v for v in available if _version_key(v)[:2] == key[:2]]

    if mode == "floor":
        below = [v for v in in_series if _version_key(v) <= key]
        if below:
            return get_spec_path(below[-1]), False
    else:
        exact = [v for v in in_series if _version_key(v) == key]
        if exact:
            return get_spec_path(exact[-1]), False
        if in_series:
            return get_spec_path(in_series[-1]), False

    older = [v for v in available if _version_key(v) <= key]
    if older:
        return get_spec_path(older[-1]), True

    detail = (
        f"Available {key[0]}.{key[1]}.x versions: {', '.join(in_series)}"
        if in_series
        else f"Available versions: {', '.join(available)}"
    )
    raise FileNotFoundError(f"No spec found at or below version {version} (mode='floor'). {detail}")


def version_from_spec_path(path: Path) -> str:
    """Extract the version string from an ``opnsense-{version}.json`` path.

    This is the inverse of :func:`get_spec_path`. The client auto-generator
    uses it to derive a stable module directory from the *resolved* spec
    rather than the raw user-provided version, so that distinct
    security-patch revisions of the same release share a single generated
    client.

    Args:
        path: Path whose filename matches ``opnsense-{version}.json``.

    Returns:
        The version segment (e.g., ``"26.1.6"``).

    Raises:
        ValueError: If the filename does not match the expected shape.
    """
    match = _SPEC_FILENAME_RE.match(path.name)
    if not match:
        raise ValueError(f"Path {path} does not match expected 'opnsense-{{version}}.json' shape")
    return match.group("version")


def _version_key(version: str) -> tuple[int, ...]:
    """Convert version string to sortable tuple.

    Trailing ``_N`` security-patch and ``pN`` hotfix suffixes on the **last**
    component are ignored, and so is a leading ``v``. A pre-release
    (``X.Y.a``, ``X.Y.b``, ``X.Y.rN``) sorts before ``X.Y``.

    Args:
        version: Version string like ``"24.7.1"``, ``"26.7.11p3"`` or
            ``"27.1.r2"``.

    Returns:
        ``(major, minor, patch, stage, stage_number)``. A release has stage 3
        and an absent patch is 0, so ``24.7`` and ``24.7.0`` compare equal.

    Raises:
        ValueError: If ``version`` is not a version string.
    """
    match = _VERSION_RE.fullmatch(_normalize_version(version.removeprefix("v")))
    if match is None:
        raise ValueError(f"Invalid version format: {version}")
    stage = match.group("stage")
    return (
        int(match.group("major")),
        int(match.group("minor")),
        int(match.group("patch") or 0),
        _STAGE_ORDER[stage] if stage else _RELEASE_STAGE,
        int(match.group("stage_n") or 0),
    )


_SUFFIX_RE = re.compile(r"(?:p\d+)?(?:_\d+)*$", re.ASCII)


def _normalize_version(version: str) -> str:
    """Strip trailing ``pN`` hotfix and ``_N`` security-patch suffixes.

    Only the last component is cleaned. ``26.7.11p3_1`` becomes ``26.7.11``.

    Args:
        version: Version string like ``"26.1.6_2"`` or ``"26.7.11p3"``.

    Returns:
        The version without the suffixes (e.g., ``"26.1.6"``).
    """
    head, sep, last = version.rpartition(".")
    return f"{head}{sep}{_SUFFIX_RE.sub('', last)}"


def newest_spec_version(major_minor: str | None = None) -> str:
    """Return the newest bundled spec version.

    Args:
        major_minor: Optional ``"X.Y"`` series (e.g., ``"26.1"``) to restrict
            the search to. When ``None``, the newest spec overall is returned.

    Returns:
        The newest matching version string (e.g., ``"26.1.11"``).

    Raises:
        ValueError: If ``major_minor`` is not of the form ``X.Y``.
        FileNotFoundError: If no bundled spec matches.
    """
    available = list_available_specs()
    if major_minor is not None:
        if not re.fullmatch(r"\d+\.\d+", major_minor):
            raise ValueError(f"major_minor must look like 'X.Y', got {major_minor!r}")
        available = [v for v in available if v == major_minor or v.startswith(f"{major_minor}.")]
    if not available:
        raise FileNotFoundError(
            f"No bundled spec found for {major_minor or 'any version'}. "
            f"Available versions: {', '.join(list_available_specs())}"
        )
    return available[-1]


_SERIES_SPEC_RE = re.compile(r"^opnsense-(\d+)\.(\d+)(?:\.(\d+))?\.json$")


def latest_spec_per_series(specs_dir: Path | None = None) -> list[str]:
    """Return the highest bundled version of every ``YY.M`` release series.

    Versions compare numerically, so ``24.7.12`` beats ``24.7.9``, and a bare
    ``24.7`` counts as ``24.7.0``. Files that do not match
    ``opnsense-<major>.<minor>[.<patch>].json`` exactly are ignored.

    Args:
        specs_dir: Directory to scan. Defaults to the bundled specs directory.

    Returns:
        One version string per series, in ascending order. Empty when no spec
        matches.
    """
    directory = specs_dir if specs_dir is not None else get_specs_dir()
    best: dict[tuple[int, int], str] = {}
    for path in directory.glob("opnsense-*.json"):
        match = _SERIES_SPEC_RE.match(path.name)
        if not match:
            continue
        version = path.name.removeprefix("opnsense-").removesuffix(".json")
        series = (int(match.group(1)), int(match.group(2)))
        current = best.get(series)
        if current is None or _version_key(version) > _version_key(current):
            best[series] = version
    return sorted(best.values(), key=_version_key)


def is_version_covered(version: str) -> bool:
    """Check whether a spec is bundled for exactly this OPNsense version.

    A ``_N`` security-patch or ``pN`` hotfix suffix is ignored. A version that
    only resolves through floor matching or the cross-series fallback (between
    two bundled specs, a pre-release, or in a series with no spec) is not
    covered, even though lookups resolve it to another spec. This never raises.

    Args:
        version: OPNsense version string (e.g., ``"26.1.6_2"`` or ``"26.7.11p3"``).

    Returns:
        ``True`` if a spec exists for exactly this version.
    """
    try:
        key = _version_key(version)
    except ValueError:
        return False
    return any(_version_key(v) == key for v in list_available_specs())
