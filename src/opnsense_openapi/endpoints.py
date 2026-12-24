"""Connection-free endpoint lookup against the bundled OpenAPI specs.

Nothing here touches the network: only the bundled spec JSON is read, and each
spec is parsed once per process. Versions resolve with floor matching (see
[`docs/development/spec-version-resolution.md`](../../docs/development/spec-version-resolution.md)).
"""

import difflib
import json
import re
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from opnsense_openapi.specs import (
    InvalidVersionError,
    _resolve_spec,
    find_best_matching_spec,
)

_REPEATED_SLASH_RE = re.compile(r"/{2,}")


def _resolve_spec_path(version: str) -> Path:
    """Resolve a version to a spec file with floor matching.

    Args:
        version: OPNsense version string.

    Returns:
        Path to the best matching spec.

    Raises:
        FileNotFoundError: If the version is malformed or older than every bundled spec.
    """
    try:
        return find_best_matching_spec(version, mode="floor")
    except InvalidVersionError as exc:
        raise FileNotFoundError(
            f"Invalid version {version!r}: expected X.Y, X.Y.Z or a pre-release such as X.Y.r2"
        ) from exc


INFERRED_METHOD_KEY = "x-opnsense-inferred"
"""Operation extension: the published method is a guess; the action takes GET or POST."""

DYNAMIC_CONTROLLERS_KEY = "x-opnsense-dynamic-controllers"
"""Spec extension: path prefixes (``/api/<module>/<controller>``) of controllers that answer
actions the spec does not list."""


class _SpecPaths(dict[str, frozenset[str]]):
    """Mapping of path to uppercase HTTP methods, with the markers the spec carries.

    Attributes:
        dynamic: ``(module key, controller key)`` of each controller the spec marks as
            answering actions it does not list (see ``DYNAMIC_CONTROLLERS_KEY``).
        inferred: Paths with an operation marked ``x-opnsense-inferred``.
    """

    dynamic: frozenset[tuple[str, str]]
    inferred: frozenset[str]

    def __init__(
        self,
        paths: dict[str, frozenset[str]],
        dynamic: frozenset[tuple[str, str]],
        inferred: frozenset[str] = frozenset(),
    ) -> None:
        super().__init__(paths)
        self.dynamic = dynamic
        self.inferred = inferred


@cache
def _load_spec_paths(spec_path: Path) -> _SpecPaths:
    """Load a spec file into a mapping of path to uppercase HTTP methods.

    Args:
        spec_path: Path to an ``opnsense-<version>.json`` file.

    Returns:
        Mapping of API path to the set of methods it supports.
    """
    with spec_path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    paths = data.get("paths", {})
    return _SpecPaths(
        {path: frozenset(m.upper() for m in ops) for path, ops in paths.items()},
        _dynamic_controllers(data.get(DYNAMIC_CONTROLLERS_KEY)),
        frozenset(
            path
            for path, ops in paths.items()
            if any(
                isinstance(op, dict) and op.get(INFERRED_METHOD_KEY) is True for op in ops.values()
            )
        ),
    )


def _dynamic_controllers(marked: object) -> frozenset[tuple[str, str]]:
    """Read the dynamic-controller marker of a spec; anything malformed marks nothing."""
    if not isinstance(marked, list):
        return frozenset()
    keys: set[tuple[str, str]] = set()
    for prefix in marked:
        segments = _route_segments(prefix) if isinstance(prefix, str) else []
        if len(segments) == 2:
            keys.add((_module_key(segments[0]), _controller_key(segments[1])))
    return frozenset(keys)


def _normalize_path(path: str) -> str:
    """Normalize a user-supplied endpoint path to the spec's ``/api/...`` form.

    Strips the query string and fragment, collapses repeated slashes, drops a
    trailing slash and ensures a leading ``/api/``.

    Args:
        path: Endpoint path, with or without leading slash or ``api/`` prefix.

    Returns:
        The normalized path, or an empty string if nothing remains.
    """
    path = path.split("#", 1)[0].split("?", 1)[0].strip()
    path = _REPEATED_SLASH_RE.sub("/", "/" + path).rstrip("/")
    if not path:
        return ""
    if path != "/api" and not path.startswith("/api/"):
        path = "/api" + path
    return path


_PARAM = "{}"
"""Placeholder for a ``{name}`` segment in a route key."""


def _is_param(segment: str) -> bool:
    """Return whether a path segment is a ``{param}`` template segment."""
    return segment.startswith("{") and segment.endswith("}")


def _ascii_upper(text: str) -> str:
    """Uppercase ASCII letters only, like PHP's ``ucwords``."""
    return "".join(c.upper() if "a" <= c <= "z" else c for c in text)


def _ascii_lower(text: str) -> str:
    """Lowercase ASCII letters only, like PHP's ``strcasecmp``."""
    return "".join(c.lower() if "A" <= c <= "Z" else c for c in text)


def _module_key(segment: str) -> str:
    """Return the comparison form of a module segment.

    The router drops underscores and finds the module directory with a
    case-insensitive search, so ``ipsec``, ``IPsec`` and ``ip_sec`` are one module.
    """
    return _ascii_lower(segment.replace("_", ""))


def _controller_key(segment: str) -> str:
    """Return the comparison form of a controller segment.

    The router capitalises the first letter of each underscore-separated word and
    drops the underscores, then looks for ``<Name>Controller.php`` on a
    case-sensitive filesystem. ``alias_util``, ``aliasUtil`` and ``AliasUtil`` are
    one controller; ``aliasutil`` is a different one.
    """
    return "".join(_ascii_upper(word[:1]) + word[1:] for word in segment.split("_"))


def _action_key(segment: str) -> str:
    """Return the comparison form of an action segment.

    The router drops underscores and lowercases the first letter, and PHP method
    names are case-insensitive, so ``searchItem``, ``search_item`` and
    ``SEARCHITEM`` are one action.
    """
    return _ascii_lower(segment.replace("_", ""))


_HEAD_KEYS = (_module_key, _controller_key, _action_key)


def _route_segments(path: str) -> list[str]:
    """Split a normalized ``/api/...`` path into the segments after ``/api``."""
    return [segment for segment in path.split("/")[2:] if segment]


def _route_key(path: str) -> tuple[str, ...]:
    """Return the key under which the router treats two paths as one endpoint.

    The first three segments are module, controller and action, compared as the
    router compares them (see ``_module_key``, ``_controller_key`` and
    ``_action_key``). Every later segment is a parameter value. In a spec path a
    ``{name}`` segment becomes a placeholder, so renaming a parameter does not
    change the key.

    Args:
        path: A normalized path (see ``_normalize_path``).

    Returns:
        The key tuple.
    """
    key: list[str] = []
    for position, segment in enumerate(_route_segments(path)):
        if _is_param(segment):
            key.append(_PARAM)
        elif position < len(_HEAD_KEYS):
            key.append(_HEAD_KEYS[position](segment))
        else:
            key.append(segment)
    return tuple(key)


@dataclass(frozen=True)
class _RouteIndex:
    """Spec paths indexed for router-style matching.

    Attributes:
        by_head: Paths whose module, controller and action are all literal,
            keyed by segment count and the three converted segments.
        wild_head: Paths with a ``{param}`` among the first three segments,
            keyed by segment count.
    """

    by_head: dict[tuple[int, str, str, str], tuple[tuple[str, tuple[str, ...]], ...]]
    wild_head: dict[int, tuple[tuple[str, tuple[str, ...]], ...]]


@cache
def _route_index(spec_path: Path) -> _RouteIndex:
    """Index every spec path for router-style matching.

    Args:
        spec_path: Path to a spec file.

    Returns:
        The index. Paths outside ``/api/`` and paths with fewer than three
        segments after it are only reachable by exact match.
    """
    by_head: dict[tuple[int, str, str, str], list[tuple[str, tuple[str, ...]]]] = {}
    wild: dict[int, list[tuple[str, tuple[str, ...]]]] = {}
    for path in _load_spec_paths(spec_path):
        if not path.startswith("/api/"):
            continue
        segments = tuple(_route_segments(path))
        if len(segments) < len(_HEAD_KEYS):
            continue
        head = segments[: len(_HEAD_KEYS)]
        entry = (path, segments)
        if any(_is_param(segment) for segment in head):
            wild.setdefault(len(segments), []).append(entry)
            continue
        key = (len(segments), _module_key(head[0]), _controller_key(head[1]), _action_key(head[2]))
        by_head.setdefault(key, []).append(entry)
    return _RouteIndex(
        by_head={key: tuple(items) for key, items in by_head.items()},
        wild_head={count: tuple(items) for count, items in wild.items()},
    )


@cache
def _template_index(spec_path: Path) -> dict[int, tuple[tuple[str, tuple[str, ...]], ...]]:
    """Index templated spec paths by segment count, for the literal fallback.

    Args:
        spec_path: Path to a spec file.

    Returns:
        Mapping of segment count to ``(path, segments)`` pairs for paths
        containing a ``{param}`` segment.
    """
    index: dict[int, list[tuple[str, tuple[str, ...]]]] = {}
    for path in _load_spec_paths(spec_path):
        if "{" not in path:
            continue
        segments = tuple(path.split("/"))
        index.setdefault(len(segments), []).append((path, segments))
    return {count: tuple(items) for count, items in index.items()}


def _match_literal_template(path: str, spec_path: Path) -> str | None:
    """Match templated spec paths segment by segment, comparing literals exactly.

    A ``{x}`` segment matches any non-empty segment. When several templates
    match, the one with the most literal segments wins. This is the matching
    used before the router rules were added; it stays as a fallback so that
    nothing that matched before stops matching.
    """
    segments = path.split("/")
    best: str | None = None
    best_literals = -1
    for candidate, cand_segments in _template_index(spec_path).get(len(segments), ()):
        literals = 0
        for cand_seg, seg in zip(cand_segments, segments, strict=True):
            if _is_param(cand_seg):
                if not seg:
                    break
            elif cand_seg == seg:
                literals += 1
            else:
                break
        else:
            if literals > best_literals:
                best, best_literals = candidate, literals
    return best


def _match_template(path: str, spec_path: Path) -> str | None:
    """Find the spec path the router would send a normalized path to.

    Module, controller and action are compared as the router compares them (see
    ``_route_key``). A ``{x}`` segment matches any non-empty segment, and the
    value keeps its case and underscores. When several templates match, the one
    with the most literal segments wins. A path the router rules do not match
    falls back to an exact-literal comparison, so this only ever accepts more
    than a plain string comparison would.

    Args:
        path: Normalized path (see ``_normalize_path``).
        spec_path: Spec file to match against.

    Returns:
        The matching spec path, or ``None``.
    """
    if path in _load_spec_paths(spec_path):
        return path
    return _match_router(path, spec_path) or _match_literal_template(path, spec_path)


def _match_router(path: str, spec_path: Path) -> str | None:
    """Match a path with the router rules; see ``_match_template``."""
    segments = _route_segments(path)
    if len(segments) < len(_HEAD_KEYS):
        return None
    index = _route_index(spec_path)
    head = (
        len(segments),
        _module_key(segments[0]),
        _controller_key(segments[1]),
        _action_key(segments[2]),
    )
    best: str | None = None
    best_literals = -1
    for candidate, cand_segments in (
        *index.by_head.get(head, ()),
        *index.wild_head.get(len(segments), ()),
    ):
        literals = 0
        for position, (cand_seg, seg) in enumerate(zip(cand_segments, segments, strict=True)):
            if _is_param(cand_seg):
                continue
            if position < len(_HEAD_KEYS):
                matches = _HEAD_KEYS[position](cand_seg) == _HEAD_KEYS[position](seg)
            else:
                matches = cand_seg == seg
            if not matches:
                break
            literals += 1
        else:
            if literals > best_literals:
                best, best_literals = candidate, literals
    return best


def endpoint_exists(path: str, method: str = "GET", *, version: str) -> bool:
    """Check whether an endpoint exists in the spec for an OPNsense version.

    The leading slash and ``api/`` prefix are optional; a trailing slash,
    repeated slashes and a query string are ignored. Templated segments such
    as ``{uuid}`` match any non-empty value, which keeps its case and
    underscores.

    The first three segments are compared as OPNsense's router (``Mvc/Router.php``
    and ``Mvc/Dispatcher.php``) resolves them, so a path the router would accept
    for a published endpoint is accepted here:

    - Module: underscores are dropped and the case is ignored
      (``ipsec`` equals ``IPsec``).
    - Controller: underscores are dropped and each word is capitalised, but the
      rest of the case matters (``alias_util`` equals ``aliasUtil`` and
      ``AliasUtil``, not ``aliasutil``).
    - Action: underscores are dropped and the case is ignored
      (``search_item`` equals ``searchItem``).

    Nothing else is relaxed: a missing or extra parameter segment still does
    not match, and the endpoint must be published in the spec.

    Args:
        path: Endpoint path (e.g., ``"core/tunables/addItem"``).
        method: HTTP method, compared case-insensitively.
        version: OPNsense version (e.g., ``"26.1.6"``, ``"26.1.6_2"`` or
            ``"26.7.11p3"``). A version in a series with no bundled spec is
            answered from the newest older spec, with a logged warning.

    Returns:
        ``True`` if the path exists in the resolved spec with that method. An operation
        marked ``x-opnsense-inferred`` (its method is a guess) also answers ``True`` for
        the other of GET and POST.

    Raises:
        FileNotFoundError: If the version is not a version string or is older
            than every bundled spec.
    """
    spec_path = _resolve_spec_path(version)
    found = _lookup(path, spec_path)
    if found is None:
        return False
    return method.strip().upper() in accepted_methods(spec_path, *found)


def _lookup(path: str, spec_path: Path) -> tuple[str, frozenset[str]] | None:
    """Match a user-supplied path against one spec file.

    Args:
        path: Endpoint path in any form ``endpoint_exists`` accepts.
        spec_path: Spec file to match against.

    Returns:
        ``(spec path template, allowed methods)``, or ``None`` if nothing matches.
    """
    normalized = _normalize_path(path)
    if not normalized:
        return None
    matched = _match_template(normalized, spec_path)
    if matched is None:
        return None
    return matched, _load_spec_paths(spec_path)[matched]


def accepted_methods(spec_path: Path, template: str, methods: frozenset[str]) -> frozenset[str]:
    """Return the methods an endpoint accepts: the published ones, and GET and POST when guessed.

    An action whose PHP checks no request method is served over GET and POST. The generator
    publishes one of them, chosen from the action name, and marks the operation
    ``x-opnsense-inferred``; the other one is accepted here. A spec without markers gives
    ``methods`` back.

    Args:
        spec_path: Spec file the endpoint comes from.
        template: The spec path that matched (``/api/core/firmware/status``).
        methods: The methods the spec publishes for it.

    Returns:
        The accepted methods.
    """
    if template in _load_spec_paths(spec_path).inferred:
        return methods | {"GET", "POST"}
    return methods


def is_dynamic_endpoint(path: str, spec_path: Path) -> bool:
    """Say whether the controller of a path answers actions the spec does not list.

    The spec marks such a controller (``x-opnsense-dynamic-controllers``) when its ``__call``
    hook serves any action name and the generator could not list them. The module and the
    controller are compared as the router compares them (see ``endpoint_exists``).

    Args:
        path: Endpoint path in any form ``endpoint_exists`` accepts.
        spec_path: Spec file to look in.

    Returns:
        ``True`` when the path names an action of a marked controller.
    """
    segments = _route_segments(_normalize_path(path))
    if len(segments) < len(_HEAD_KEYS):
        return False
    key = (_module_key(segments[0]), _controller_key(segments[1]))
    return key in _load_spec_paths(spec_path).dynamic


def resolve_validation_spec(version: str) -> Path:
    """Resolve the spec used to validate calls against a box of ``version``.

    Applies the same rule as :func:`opnsense_openapi.specs.find_best_matching_spec`:
    floor matching inside the box's ``major.minor`` series, then the newest
    older spec of any series. Unlike that function it does not log, because the
    client warns about every version that is not covered by a bundled spec.

    Args:
        version: OPNsense version string (``_N`` and ``pN`` suffixes ignored).

    Returns:
        Path to the spec file.

    Raises:
        RuntimeError: If the version is malformed or older than every bundled spec.
    """
    try:
        return _resolve_spec(version, "floor")[0]
    except InvalidVersionError as exc:
        raise RuntimeError(f"Cannot validate endpoints: invalid version {version!r}") from exc
    except FileNotFoundError as exc:
        raise RuntimeError(
            f"Cannot validate endpoints: no bundled spec at or below version {version!r}"
        ) from exc


def suggest_endpoints(path: str, spec_path: Path, limit: int = 3) -> list[str]:
    """Suggest the closest known paths in the same module as ``path``.

    Args:
        path: Endpoint path the caller used.
        spec_path: Spec file to draw suggestions from.
        limit: Maximum number of suggestions.

    Returns:
        Spec paths without the ``/api/`` prefix, closest first. Empty if the
        module is unknown or nothing is close.
    """
    normalized = _normalize_path(path)
    parts = normalized.split("/")
    if len(parts) < 3:
        return []
    module = _module_key(parts[2])
    candidates = [
        p[len("/api/") :]
        for p in _load_spec_paths(spec_path)
        if p.startswith("/api/") and _module_key(p.split("/")[2]) == module
    ]
    return difflib.get_close_matches(normalized[len("/api/") :], candidates, n=limit)


def _endpoint_set(spec_path: Path) -> set[tuple[str, str]]:
    """Return every ``(path, METHOD)`` pair of a spec file as a fresh set."""
    paths = _load_spec_paths(spec_path)
    return {(path, method) for path, methods in paths.items() for method in methods}


def _endpoint_module(path: str) -> str:
    """Return the lowercase module (first segment after ``/api/``), or ``""``."""
    if not path.startswith("/api/"):
        return ""
    return path.split("/")[2].lower()


def _endpoint_module_key(path: str) -> str:
    """Return the router's module comparison key for a spec path, or ``""``."""
    if not path.startswith("/api/"):
        return ""
    return _module_key(path.split("/")[2])


def list_spec_endpoints(version: str) -> list[tuple[str, str]]:
    """List every ``(path, METHOD)`` pair in the spec for an OPNsense version.

    Args:
        version: OPNsense version (resolved with floor matching).

    Returns:
        Sorted list of ``(path, METHOD)`` tuples with uppercase methods. The
        list is a fresh copy; mutating it does not affect the cache.

    Raises:
        FileNotFoundError: If the version cannot be resolved to a bundled spec.
    """
    return sorted(_endpoint_set(_resolve_spec_path(version)))


@dataclass(frozen=True)
class SpecDiff:
    """Endpoints added, removed and renamed between two bundled specs.

    Two paths that the router treats as one endpoint (see
    :func:`endpoint_exists`) and that differ only in a parameter name, the letter
    case of an action or the underscores of a segment, are one renamed endpoint.
    They appear in ``renamed`` and not in ``added`` or ``removed``.

    Attributes:
        from_version: Version requested as the baseline.
        to_version: Version requested as the target.
        from_spec: Resolved baseline spec file.
        to_spec: Resolved target spec file.
        added: Sorted ``(path, METHOD)`` pairs present only in the target.
        removed: Sorted ``(path, METHOD)`` pairs present only in the baseline.
        renamed: Sorted ``(old path, new path, METHOD)`` triples for an endpoint
            published under a different spelling in the target.
    """

    from_version: str
    to_version: str
    from_spec: Path
    to_spec: Path
    added: list[tuple[str, str]]
    removed: list[tuple[str, str]]
    renamed: list[tuple[str, str, str]] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        """Whether no endpoint was added, removed or renamed."""
        return not self.added and not self.removed and not self.renamed


def _pair_renames(
    removed: set[tuple[str, str]], added: set[tuple[str, str]]
) -> tuple[list[tuple[str, str]], list[tuple[str, str]], list[tuple[str, str, str]]]:
    """Split a raw diff into added, removed and renamed endpoints.

    A removed and an added endpoint with the same method and route key are one
    rename. If several share a key, they pair in sorted order and the surplus
    stays added or removed.

    Args:
        removed: ``(path, METHOD)`` pairs only in the baseline.
        added: ``(path, METHOD)`` pairs only in the target.

    Returns:
        ``(added, removed, renamed)``, each sorted.
    """
    removed_by_key: dict[tuple[tuple[str, ...], str], list[str]] = {}
    for path, method in sorted(removed):
        removed_by_key.setdefault((_route_key(path), method), []).append(path)
    still_added: list[tuple[str, str]] = []
    renamed: list[tuple[str, str, str]] = []
    for path, method in sorted(added):
        old_paths = removed_by_key.get((_route_key(path), method))
        if old_paths:
            renamed.append((old_paths.pop(0), path, method))
        else:
            still_added.append((path, method))
    still_removed = sorted(
        (path, method) for (_, method), paths in removed_by_key.items() for path in paths
    )
    return still_added, still_removed, sorted(renamed)


def diff_specs(from_version: str, to_version: str, *, module: str | None = None) -> SpecDiff:
    """Compare the endpoints of two bundled specs.

    Endpoints are ``(path, METHOD)`` pairs. An endpoint that exists in both
    specs under a different spelling (a renamed path parameter, a change of
    letter case or underscores in the module, controller or action) is reported
    in ``renamed`` and not as one removal plus one addition. Changes to
    parameters or request bodies are not reported.

    Args:
        from_version: Baseline OPNsense version (resolved with floor matching).
        to_version: Target OPNsense version (resolved with floor matching).
        module: Restrict the diff to one module, the first segment after
            ``/api/`` (case-insensitive, underscores ignored).

    Returns:
        The diff, with sorted ``added``, ``removed`` and ``renamed`` lists.

    Raises:
        FileNotFoundError: If either version cannot be resolved to a bundled spec.
        ValueError: If ``module`` is given and appears in neither spec.
    """
    from_spec = _resolve_spec_path(from_version)
    to_spec = _resolve_spec_path(to_version)
    old = _endpoint_set(from_spec)
    new = _endpoint_set(to_spec)
    if module is not None:
        wanted = _module_key(module.strip())
        if not any(_endpoint_module_key(path) == wanted for path, _ in old | new):
            raise ValueError(f"Unknown module {module!r}: not present in either spec")
        old = {e for e in old if _endpoint_module_key(e[0]) == wanted}
        new = {e for e in new if _endpoint_module_key(e[0]) == wanted}
    added, removed, renamed = _pair_renames(old - new, new - old)
    return SpecDiff(
        from_version=from_version,
        to_version=to_version,
        from_spec=from_spec,
        to_spec=to_spec,
        added=added,
        removed=removed,
        renamed=renamed,
    )
