"""The architecture and heuristics pages name only what the package has.

Both pages describe the parser and the generator. What drifts first is a name: a method that
was renamed, a field type the code maps differently, a count that was true once. These checks
read the two pages and compare the names they use with the package, so a rename that leaves
the text behind fails here.

Four things are checked:

* a backticked ``module.py`` names a module of the package;
* a backticked ``function_name()`` or ``Class.method()``, a dotted ``opnsense_openapi...``
  name, and a ``parser.name(...)`` or ``generator.name(...)`` call in a Python block name
  something the package defines;
* a backticked ``x-opnsense-...`` extension appears in the source;
* the field-type table agrees with ``TYPE_MAP``;
* the prose carries no line number, percentage or endpoint count.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PACKAGE = REPO_ROOT / "src" / "opnsense_openapi"
PAGES = [
    REPO_ROOT / "docs" / "development" / "architecture.md",
    REPO_ROOT / "docs" / "development" / "heuristics.md",
]

BACKTICKED = re.compile(r"`([^`\n]+)`")
CALL = re.compile(r"^(?:([A-Z]\w*)\.)?([a-z_][a-z0-9_]*)\(\)$")
MODULE_FILE = re.compile(r"^[a-z_][a-z0-9_]*\.py$")
DOTTED = re.compile(r"^opnsense_openapi(?:\.\w+)+$")
EXTENSION = re.compile(r"^x-opnsense-[a-z-]+$")
PYTHON_BLOCK = re.compile(r"```python\n(.*?)```", re.DOTALL)
OWN_CALL = re.compile(r"\b(?:parser|generator)\.(\w+)\(")


def _type_map() -> dict[str, str]:
    """The ``type`` each field of ``TYPE_MAP`` gets, read from the source without importing it."""
    tree = ast.parse((PACKAGE / "generator" / "openapi_generator.py").read_text("utf-8"))
    values: dict[str, ast.expr] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            values[node.targets[0].id] = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value:
            values[node.target.id] = node.value
    table = values["TYPE_MAP"]
    assert isinstance(table, ast.Dict)
    result: dict[str, str] = {}
    for key, value in zip(table.keys, table.values, strict=True):
        assert isinstance(key, ast.Constant)
        if isinstance(value, ast.Name):
            value = values[value.id]
        assert isinstance(value, ast.Dict)
        fields = {
            k.value: v.value
            for k, v in zip(value.keys, value.values, strict=True)
            if isinstance(k, ast.Constant) and isinstance(v, ast.Constant)
        }
        result[str(key.value)] = str(fields["type"])
    return result


def _defined_names() -> set[str]:
    """Every function, class, method, constant and field name the package defines."""
    names: set[str] = set()
    for path in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                names.add(node.name)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                names.add(node.target.id)
            elif isinstance(node, ast.Assign):
                names.update(t.id for t in node.targets if isinstance(t, ast.Name))
    return names


def _prose(text: str) -> str:
    """The page without fenced blocks."""
    return re.sub(r"```.*?```", "", text, flags=re.DOTALL)


def _tokens(text: str) -> list[str]:
    return BACKTICKED.findall(_prose(text))


@pytest.fixture(scope="module")
def names() -> set[str]:
    return _defined_names()


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_named_modules_exist(page: Path) -> None:
    """A backticked ``name.py`` is a module of the package."""
    modules = {path.name for path in PACKAGE.rglob("*.py")}
    missing = sorted(t for t in _tokens(page.read_text("utf-8")) if MODULE_FILE.match(t))
    assert [t for t in missing if t not in modules] == []


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_named_functions_exist(page: Path, names: set[str]) -> None:
    """A backticked ``function()``, ``Class.method()`` or dotted name is defined."""
    text = page.read_text("utf-8")
    wrong: list[str] = []
    for token in _tokens(text):
        call = CALL.match(token)
        if call:
            owner, name = call.groups()
            if name not in names or (owner is not None and owner not in names):
                wrong.append(token)
        elif DOTTED.match(token):
            location = PACKAGE.joinpath(*token.split(".")[1:])
            known = location.with_suffix(".py").exists() or location.is_dir()
            if not known and token.rsplit(".", 1)[-1] not in names:
                wrong.append(token)
    for block in PYTHON_BLOCK.findall(text):
        wrong.extend(f"{name}()" for name in OWN_CALL.findall(block) if name not in names)
    assert wrong == []


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_named_extensions_exist(page: Path) -> None:
    """A backticked ``x-opnsense-...`` marker is one the source writes or reads."""
    source = "\n".join(p.read_text("utf-8") for p in PACKAGE.rglob("*.py"))
    wrong = [t for t in _tokens(page.read_text("utf-8")) if EXTENSION.match(t) and t not in source]
    assert wrong == []


def test_field_type_table_matches_type_map() -> None:
    """Each row of the field-type table gives the type ``TYPE_MAP`` gives that field."""
    text = (REPO_ROOT / "docs" / "development" / "heuristics.md").read_text("utf-8")
    rows = dict(re.findall(r"^\| `(\w+Field)` \| `(\w+)` \|", text, flags=re.MULTILINE))
    assert rows, "the field-type table is missing"
    assert rows == _type_map()


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_no_line_numbers_percentages_or_counts(page: Path) -> None:
    """Prose has no line number, percentage or endpoint count: they go stale."""
    text = _prose(page.read_text("utf-8"))
    patterns = [
        r"\bLines? \d+",
        r"\bline \d+",
        r"\d+(?:\.\d+)?\s?%",
        r"\b\d{2,}\s+(?:endpoints|controllers|specs)\b",
        r"~\d+\s?(?:s|MB|KB)\b",
    ]
    found = [m.group(0) for pattern in patterns for m in re.finditer(pattern, text)]
    assert found == []


def test_generator_package_docstring_describes_the_output() -> None:
    """The package docstring says what the generator writes: an OpenAPI specification."""
    init = (PACKAGE / "generator" / "__init__.py").read_text("utf-8")
    docstring = ast.get_docstring(ast.parse(init)) or ""
    assert "OpenAPI" in docstring
    assert "client classes" not in docstring
