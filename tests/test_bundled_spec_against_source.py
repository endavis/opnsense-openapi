"""The newest bundled spec against the PHP of its own OPNsense version.

Each check reads the controller files with plain regular expressions, independently of the
parser, and compares the result with the committed spec (not with a freshly generated one).
The source comes from the shared ``opnsense_source`` fixture.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from test_body_key_from_php import _php_stated_keys

from opnsense_openapi import get_spec_path
from opnsense_openapi.parser.method_gate import blank_literals
from opnsense_openapi.utils import to_snake_case

_NAMESPACE = re.compile(r"^namespace\s+OPNsense\\(\w+)\\Api;", re.M)
_CLASS = re.compile(r"^(abstract\s+)?class\s+(\w+)Controller\b", re.M)
_ACTION = re.compile(
    r"^[ \t]*(?:(public|protected|private)\s+)?(?:(static)\s+)?function\s+(\w+)Action\s*\(",
    re.M,
)
_ANY_FUNCTION = re.compile(r"^[ \t]*(?:(?:public|protected|private|static|abstract)\s+)*function\s")
_IS_POST = re.compile(r"->isPost\(\)")
_IS_GET = re.compile(r"->isGet\(\)")


@dataclass(frozen=True)
class PhpAction:
    """An action declared in a controller file."""

    base: str
    name: str
    body: str
    file: str

    @property
    def path(self) -> str:
        return f"{self.base}/{self.name}"


def _declared_actions(root: Path) -> list[PhpAction]:
    """Read every public action declared in a concrete ``Api`` controller file."""
    found: list[PhpAction] = []
    for php in sorted(root.rglob("*Controller.php")):
        raw = php.read_text(encoding="utf-8")
        text = blank_literals(raw)
        namespace, cls = _NAMESPACE.search(text), _CLASS.search(text)
        if not namespace or not cls or cls.group(1):
            continue
        base = f"/api/{namespace.group(1).lower()}/{to_snake_case(cls.group(2))}"
        matches = [m for m in _ACTION.finditer(text) if m.group(1) in (None, "public")]
        for match in matches:
            if match.group(2):
                continue
            tail = text[match.end() :]
            end = next(
                (m.start() for m in re.finditer(r"^.*$", tail, re.M) if _ANY_FUNCTION.match(m[0])),
                len(tail),
            )
            found.append(PhpAction(base, match.group(3), tail[:end], php.name))
    return found


def _paths_of(spec: dict[str, Any], action: PhpAction) -> list[str]:
    """Spec paths of an action: its own and the ones with optional parameters."""
    own = action.path
    return [p for p in spec["paths"] if p == own or p.startswith(own + "/{")]


@pytest.fixture(scope="module")
def spec(opnsense_source_version: str) -> dict[str, Any]:
    return json.loads(get_spec_path(opnsense_source_version).read_text(encoding="utf-8"))  # type: ignore[no-any-return]


@pytest.mark.requires_opnsense_source
def test_every_declared_action_is_published(spec: dict[str, Any], opnsense_source: Path) -> None:
    """Every public action a controller file declares has a path in the bundled spec."""
    actions = _declared_actions(opnsense_source)
    assert len(actions) > 800
    missing = sorted(f"{a.path} ({a.file})" for a in actions if not _paths_of(spec, a))
    assert missing == []


@pytest.mark.requires_opnsense_source
def test_every_published_path_belongs_to_an_action_or_a_call_hook(
    spec: dict[str, Any], opnsense_source: Path
) -> None:
    """Every bundled path names a declared action, an inherited one, or a ``__call`` action.

    Inherited actions (``searchAction`` of ``ApiMutableModelControllerBase`` and the like) are
    not declared in the controller's own file, so a path is accounted for when its controller
    is a known one. A controller named in no file is a failure.
    """
    controllers = {a.base for a in _declared_actions(opnsense_source)}
    for php in opnsense_source.rglob("*Controller.php"):
        text = blank_literals(php.read_text(encoding="utf-8"))
        namespace, cls = _NAMESPACE.search(text), _CLASS.search(text)
        if namespace and cls:
            controllers.add(f"/api/{namespace.group(1).lower()}/{to_snake_case(cls.group(2))}")
    unknown = sorted(
        path
        for path in spec["paths"]
        if not any(path.startswith(base + "/") for base in controllers)
    )
    assert unknown == []


@pytest.mark.requires_opnsense_source
def test_published_methods_include_the_one_the_php_checks(
    spec: dict[str, Any], opnsense_source: Path
) -> None:
    """An action whose own body checks only ``isPost()`` (or only ``isGet()``) is published so.

    Actions that mention both, or neither, are not judged here: a helper or a parent class may
    do the check, and ``test_method_from_body`` follows those.
    """
    wrong: list[str] = []
    judged = 0
    for action in _declared_actions(opnsense_source):
        post, get = bool(_IS_POST.search(action.body)), bool(_IS_GET.search(action.body))
        if post == get:
            continue
        expected = "post" if post else "get"
        for path in _paths_of(spec, action):
            judged += 1
            published = sorted(spec["paths"][path])
            if expected not in published:
                wrong.append(f"{path}: PHP checks {expected}, spec has {published}")
    assert judged > 200
    assert wrong == []


@pytest.mark.requires_opnsense_source
def test_published_body_keys_are_the_ones_the_php_passes_to_the_base_methods(
    spec: dict[str, Any], opnsense_source: Path
) -> None:
    """A body of ``addBase``/``setBase`` actions is wrapped in the key the PHP names."""
    stated = _php_stated_keys(opnsense_source)
    wrong: list[str] = []
    checked = 0
    for path, item in spec["paths"].items():
        action = "/".join(path.split("/")[:5])
        if action not in stated:
            continue
        for method, operation in item.items():
            body = operation.get("requestBody")
            if not body:
                continue
            properties = body["content"]["application/json"]["schema"].get("properties")
            if not properties:
                continue
            checked += 1
            if list(properties) != [stated[action]]:
                wrong.append(f"{method.upper()} {path}: {list(properties)}, PHP {stated[action]}")
    assert checked > 100
    assert wrong == []
