"""Read which model key and item path an action's PHP body names.

OPNsense actions hand the work to the base controller's ``addBase``/``setBase``/``getBase``/
``searchBase``, and each states in a literal argument the key the request body is read under
(``addBase("job", "jobs.job")``) and where the item sits inside the model. The inherited
``set`` action reads the body under ``$internalModelName``. This module reads those arguments
with regular expressions, on text that :func:`blank_literals` blanked, so a call inside a
string or comment is not mistaken for code (ADR-0002).
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from .method_gate import match_bracket

_BASE_CALL = re.compile(
    r"(?:\$this\s*->|parent\s*::|self\s*::|static\s*::)\s*(add|set|get|search)Base\s*\("
)
# The request object is ``$this->request`` in a controller and a ``$request`` argument in the
# library classes a controller hands the request to.
_REQUEST = r"(?:\$this\s*->\s*request|\$request)"
_POST_READ = re.compile(_REQUEST + r"\s*->\s*getPost\s*\(")
_QUERY_READ = re.compile(_REQUEST + r"\s*->\s*(?:get|getQuery)\s*\(")
# A model grid binds the request itself: the controller calls ``$grid->fetchBindRequest(...)``.
_GRID_CALL = re.compile(r"->\s*fetchBindRequest\s*\(")
_OWN_CALL = re.compile(r"(\$this\s*->|self\s*::|static\s*::|parent\s*::)\s*(\w+)\s*\(")
_LITERAL = re.compile(r"""\s*(['"])(.*)\1\s*\Z""", re.DOTALL)
_MODEL_NAME_REF = re.compile(r"\s*(?:static|self)\s*::\s*\$internalModelName\s*\Z")


@dataclass(frozen=True)
class BaseCall:
    """One ``addBase``/``setBase``/``getBase``/``searchBase`` call with literal arguments."""

    kind: str  # "add", "set", "get" or "search"
    key: str | None  # first argument of add/set/getBase; None for searchBase or non-literals
    path: str | None  # item path inside the model; None when not a literal


@dataclass
class MethodFacts:
    """What one method body names, in source order."""

    calls: list[BaseCall] = field(default_factory=list)
    # Keys read from the request body; None stands for ``$internalModelName``
    reads: list[str | None] = field(default_factory=list)
    # Own methods the body calls: (lower-case name, whether called as ``parent::name()``)
    own_calls: list[tuple[str, bool]] = field(default_factory=list)
    # Names the body reads with a literal first argument: ``get``/``getQuery`` and ``getPost``,
    # each with the literal filter (``"int"``) when there is one
    queries: dict[str, str | None] = field(default_factory=dict)
    posts: dict[str, str | None] = field(default_factory=dict)
    # True when the body hands the request to a model grid (``fetchBindRequest``)
    uses_grid: bool = False


def _remember(found: dict[str, str | None], name: str, kind: str | None) -> None:
    """Record a name read, keeping the first filter that is stated."""
    if found.get(name) is None:
        found[name] = kind


def _arguments(blank: str, open_paren: int) -> list[tuple[int, int]]:
    """Return the ``(start, end)`` span of each top-level argument of the call at ``open_paren``."""
    close = match_bracket(blank, open_paren)
    spans: list[tuple[int, int]] = []
    depth = 0
    start = open_paren + 1
    for index in range(open_paren + 1, close):
        char = blank[index]
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char == "," and depth == 0:
            spans.append((start, index))
            start = index + 1
    spans.append((start, close))
    return [(s, e) for s, e in spans if blank[s:e].strip()]


def _literal(raw: str, span: tuple[int, int] | None) -> str | None:
    """Return the value of a plain string literal argument, or None for anything else."""
    if span is None:
        return None
    match = _LITERAL.fullmatch(raw[span[0] : span[1]])
    if not match:
        return None
    quote, value = match.groups()
    if quote in value or (quote == '"' and "$" in value):
        return None
    return value


def scan_body(raw: str, blank: str) -> MethodFacts:
    """Collect the base-controller calls, body reads and own calls of one method body.

    Args:
        raw: The body, as written
        blank: The same body with comments and string contents blanked (same length)

    Returns:
        The facts, each list in source order
    """
    facts = MethodFacts()
    for call in _BASE_CALL.finditer(blank):
        spans = _arguments(blank, call.end() - 1)
        kind = call.group(1)
        if kind == "search":
            facts.calls.append(BaseCall(kind, None, _literal(raw, spans[0] if spans else None)))
            continue
        key = _literal(raw, spans[0] if spans else None)
        path = _literal(raw, spans[1] if len(spans) > 1 else None)
        facts.calls.append(BaseCall(kind, key, path))
    for read in _QUERY_READ.finditer(blank):
        spans = _arguments(blank, read.end() - 1)
        if spans and (name := _literal(raw, spans[0])) is not None:
            _remember(facts.queries, name, _literal(raw, spans[1] if len(spans) > 1 else None))
    for read in _POST_READ.finditer(blank):
        spans = _arguments(blank, read.end() - 1)
        if spans and (name := _literal(raw, spans[0])) is not None:
            _remember(facts.posts, name, _literal(raw, spans[1] if len(spans) > 1 else None))
        # ``getPost("enabled", "int", null)`` reads one flat field, not a wrapper key.
        if len(spans) != 1:
            continue
        if _MODEL_NAME_REF.fullmatch(blank[spans[0][0] : spans[0][1]]):
            facts.reads.append(None)
        elif (key := _literal(raw, spans[0])) is not None:
            facts.reads.append(key)
    facts.uses_grid = _GRID_CALL.search(blank) is not None
    facts.own_calls = [
        (m.group(2).lower(), m.group(1).startswith("parent")) for m in _OWN_CALL.finditer(blank)
    ]
    return facts


def follow(
    name: str,
    level: int,
    chain: Sequence[Mapping[str, MethodFacts]],
    *,
    _seen: set[tuple[str, int]] | None = None,
) -> MethodFacts:
    """Merge the facts of a method with those of the own methods it calls.

    A ``$this->helper()`` call is looked up from the concrete class (the first of ``chain``),
    as PHP dispatches it; ``parent::name()`` is looked up above the class that made the call.

    Args:
        name: Lower-case method name to start from (``addjobaction``)
        level: Position in ``chain`` of the class whose method is read
        chain: Facts of the concrete class and each ancestor, nearest first
        _seen: Methods already visited (loop guard)

    Returns:
        The facts of the method followed by those of the methods it reaches, in call order
    """
    seen = _seen if _seen is not None else set()
    merged = MethodFacts()
    here = next((i for i in range(level, len(chain)) if name in chain[i]), None)
    if here is None or (name, here) in seen:
        return merged
    seen.add((name, here))
    own = chain[here][name]
    merged.calls.extend(own.calls)
    merged.reads.extend(own.reads)
    merge_reads(merged, own)
    for callee, via_parent in own.own_calls:
        nested = follow(callee, here + 1 if via_parent else 0, chain, _seen=seen)
        merged.calls.extend(nested.calls)
        merged.reads.extend(nested.reads)
        merge_reads(merged, nested)
    return merged


def merge_reads(into: MethodFacts, other: MethodFacts) -> None:
    """Add the names ``other`` reads to ``into``, in order."""
    into.uses_grid = into.uses_grid or other.uses_grid
    for name, kind in other.queries.items():
        _remember(into.queries, name, kind)
    for name, kind in other.posts.items():
        _remember(into.posts, name, kind)
