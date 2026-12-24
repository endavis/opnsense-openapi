"""Read what a controller's ``__call`` hook serves.

The dispatcher hands any action a controller does not declare to its ``__call($name,
$arguments)`` method, when it has one (``Mvc/Dispatcher.php``, ``resolve()``). Two shapes in
OPNsense are written plainly enough to be read with regular expressions (no PHP parser):

* An **alias** hook maps one action name onto another, for backwards compatibility:
  ``preg_replace('/Dot/', 'Forward', $method)`` serves ``searchDot`` with ``searchForward``.
* A **name-parameter** hook uses the action segment itself as a value and the following URL
  segments as ``$arguments``: ``$module = substr($name, 0, strlen($name) - 6)`` and
  ``$scope = count($arguments) > 0 ? $arguments[0] : ""``.

Anything else is a hook the parser cannot enumerate; the controller is then marked dynamic.
The functions work on text whose comments and string contents were blanked by
:func:`~opnsense_openapi.parser.method_gate.blank_literals` and read literal arguments from
the same text as written (same indexes), as ADR-0002 describes.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

_HOOK = re.compile(r"function\s+__call\s*\(([^)]*)\)", re.IGNORECASE)
_PARAMETER = re.compile(r"\$(\w+)")
_SELECTOR = r"\s*(?:===?)\s*(['\"])(\s*)\1"


@dataclass(frozen=True)
class CallHook:
    """The ``__call`` method of a controller class."""

    parameters: tuple[str, ...]  # names of ``$name`` and ``$arguments``, as the method calls them
    raw: str  # the brace-matched body, as written
    blank: str  # the same body with comments and string contents blanked (same length)


@dataclass(frozen=True)
class NameShape:
    """A hook that takes values from the action name and from the call arguments."""

    parameters: tuple[str, ...]  # the name variable, then the argument variables, in order
    # Literal values a parameter is compared with (``$action == "clear"``), in source order
    selectors: dict[str, tuple[str, ...]] = field(default_factory=dict)


def find_hook(content: str, clean: str, body_of: Callable[[str, int], str]) -> CallHook | None:
    """Return the ``__call`` hook of a class, or None when it declares none.

    Args:
        content: PHP file content
        clean: The same content with literals blanked
        body_of: Reads the brace-matched body that follows a signature

    Returns:
        The hook, or None
    """
    match = _HOOK.search(clean)
    if match is None:
        return None
    body = body_of(clean, match.end())
    if not body:
        return None
    start = clean.find("{", match.end())
    parameters = tuple(_PARAMETER.findall(match.group(1)))
    return CallHook(parameters, content[start : start + len(body)], body)


def alias_of(hook: CallHook) -> tuple[str, str] | None:
    """Return ``(served, answered)`` words when the hook maps one action name onto another.

    ``preg_replace('/Dot/', 'Forward', $method)`` gives ``("Dot", "Forward")``: an action
    whose name has ``Dot`` is answered by the action with ``Forward`` there. A pattern that is
    not one plain word is not read.
    """
    if not hook.parameters:
        return None
    pattern = re.compile(
        r"preg_replace\s*\(\s*(['\"])(\s*)\1\s*,\s*(['\"])(\s*)\3\s*,\s*\$"
        + re.escape(hook.parameters[0])
        + r"\s*\)"
    )
    found = pattern.search(hook.blank)
    if found is None:
        return None
    served = re.fullmatch(r"/(\w+)/", hook.raw[found.start(2) : found.end(2)])
    answered = re.fullmatch(r"\w+", hook.raw[found.start(4) : found.end(4)])
    if served is None or answered is None:
        return None
    return served.group(1), answered.group(0)


def name_shape_of(hook: CallHook) -> NameShape | None:
    """Return the parameters of a hook that reads the action name and the call arguments.

    The action segment names the first parameter (``$module``) when the hook strips the
    ``Action`` suffix from ``$name``; each ``$x = count($arguments) > N ? $arguments[N] : ...``
    names the next one, and the indexes must run from 0 without a gap.
    """
    if len(hook.parameters) < 2:
        return None
    name, arguments = (re.escape(p) for p in hook.parameters[:2])
    stripped = re.search(
        rf"\$(\w+)\s*=\s*substr\s*\(\s*\${name}\s*,\s*0\s*,\s*strlen\s*\(\s*\${name}\s*\)"
        r"\s*-\s*6\s*\)",
        hook.blank,
    )
    if stripped is None:
        return None
    parameters = [stripped.group(1)]
    pattern = re.compile(
        rf"\$(\w+)\s*=\s*count\s*\(\s*\${arguments}\s*\)\s*>\s*(\d+)\s*\?\s*"
        rf"\${arguments}\s*\[\s*(\d+)\s*\]"
    )
    indexed = [(int(m.group(2)), int(m.group(3)), m.group(1)) for m in pattern.finditer(hook.blank)]
    for expected, (limit, index, variable) in enumerate(sorted(indexed)):
        if limit != index or index != expected or variable in parameters:
            return None
        parameters.append(variable)
    selectors: dict[str, tuple[str, ...]] = {}
    for variable in parameters:
        values: list[str] = []
        for compared in re.finditer(rf"\${re.escape(variable)}\b{_SELECTOR}", hook.blank):
            value = hook.raw[compared.start(2) : compared.end(2)]
            if value and value not in values:
                values.append(value)
        if values:
            selectors[variable] = tuple(values)
    return NameShape(tuple(parameters), selectors)
