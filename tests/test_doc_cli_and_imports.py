"""The user docs name only commands, options and imports that exist (#297).

The user pages once described a ``greet`` command and ``from opnsense_openapi import greet``,
which came from the template and not from this package. No doc test read fenced code, so
nothing noticed. This module reads it:

- In shell blocks (``bash``, ``sh``, ``shell``, ``console``, ``text``) and in inline code, the
  first argument after ``opnsense-openapi`` must be a command of the real CLI, and each long
  option on that line must belong to that command or to the global options.
- In ``docs/usage/cli.md``, each ``## <command>`` section lists every long option of that
  command, and only options it has.
- In Python blocks, ``from opnsense_openapi... import name`` must import, and each name must
  exist.

Run against the pages as they were before #297, it reports ``greet``.
"""

from __future__ import annotations

import ast
import importlib
import re
import shlex
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import typer.main

REPO_ROOT = Path(__file__).resolve().parents[1]

DOC_FILES = sorted(
    [
        REPO_ROOT / "README.md",
        REPO_ROOT / "docs" / "index.md",
        *(REPO_ROOT / "docs" / "usage").glob("*.md"),
        *(REPO_ROOT / "docs" / "getting-started").glob("*.md"),
        *(REPO_ROOT / "docs" / "examples").glob("*.md"),
    ]
)

PROGRAM = "opnsense-openapi"
SHELL_LANGUAGES = {"bash", "sh", "shell", "console", "text"}
PYTHON_LANGUAGES = {"python", "py"}
FENCE = re.compile(r"^```(?P<lang>[\w+-]*)\s*$")
INLINE_CODE = re.compile(r"`([^`\n]+)`")
LONG_OPTION = re.compile(r"--[a-z][a-z0-9-]*")
PREFIX_WORDS = {"uv", "run", "env", "$", ">"}


@dataclass(frozen=True)
class Block:
    language: str
    text: str
    path: Path
    line: int


# This module reads the repository's markdown, which mutmut's copy of the tree does not hold, so
# it is not a mutation test. The package is loaded by name, not by an import statement, so
# tests/test_mutmut_config.py does not ask for it to be selected.
app = importlib.import_module("opnsense_openapi.cli").app


# Typer builds a click command tree. Which click module that is (the installed one or a copy
# bundled with Typer) depends on the Typer release, so the tree is read by attribute.
def _command_group() -> Any:
    return typer.main.get_command(app)


def _option_params(command: Any) -> list[Any]:
    return [p for p in command.params if getattr(p, "param_type_name", "") == "option"]


def _options(command: Any) -> set[str]:
    names: set[str] = set()
    for param in _option_params(command):
        names.update(o for o in (*param.opts, *param.secondary_opts) if o.startswith("--"))
    return names


def _takes_value(command: Any, option: str) -> bool:
    for param in _option_params(command):
        if option in (*param.opts, *param.secondary_opts):
            return not param.is_flag
    return False


def fenced_blocks(text: str, path: Path) -> Iterator[Block]:
    """Yield each fenced code block of a markdown text."""
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        match = FENCE.match(lines[index])
        if match is None:
            index += 1
            continue
        start = index
        index += 1
        body: list[str] = []
        while index < len(lines) and not lines[index].startswith("```"):
            body.append(lines[index])
            index += 1
        yield Block(match.group("lang"), "\n".join(body), path, start + 1)
        index += 1


def _logical_lines(text: str) -> Iterator[str]:
    pending = ""
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.endswith("\\"):
            pending += line[:-1] + " "
            continue
        yield pending + line
        pending = ""
    if pending:
        yield pending


def cli_problems(line: str, group: Any) -> list[str]:
    """Return what is wrong with the ``opnsense-openapi`` call on a line, if there is one."""
    try:
        tokens = shlex.split(line, comments=True)
    except ValueError:
        return []
    if PROGRAM not in tokens:
        return []
    start = tokens.index(PROGRAM)
    if any(t not in PREFIX_WORDS and "=" not in t for t in tokens[:start]):
        return []  # the program is an argument of something else, e.g. pip install
    rest = tokens[start + 1 :]
    problems: list[str] = []
    global_options = _options(group)
    command: Any = None
    index = 0
    while index < len(rest):
        token = rest[index]
        index += 1
        if token.startswith("--"):
            name = token.split("=", 1)[0]
            owner = command or group
            known = _options(owner) | ({"--help"} if command is None else set())
            if name not in known | {"--help"} and not (command is None and name in global_options):
                problems.append(f"unknown option {name} for {command.name if command else 'CLI'}")
            elif "=" not in token and _takes_value(owner, name):
                index += 1
            continue
        if token.startswith("-") or command is not None:
            continue
        if token.startswith("[") or token.isupper():
            continue
        command = group.commands.get(token)
        if command is None:
            problems.append(f"unknown command {token!r}")
            return problems
    if command is None and not problems:
        allowed = {"--version", "--help", "--install-completion", "--show-completion"}
        if not any(t in allowed for t in rest):
            problems.append("no command")
    return problems


def doc_cli_problems(text: str, path: Path) -> list[str]:
    """Return the problems with every command named in a markdown text."""
    group = _command_group()
    problems: list[str] = []
    for block in fenced_blocks(text, path):
        if block.language not in SHELL_LANGUAGES:
            continue
        for line in _logical_lines(block.text):
            stripped = line.strip()
            if block.language == "console":
                if not stripped.startswith("$ "):
                    continue
                stripped = stripped[2:]
            problems += [f"{path.name}:{block.line}: {p}" for p in cli_problems(stripped, group)]
    without_blocks = re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)
    for span in INLINE_CODE.findall(without_blocks):
        if span.startswith(f"{PROGRAM} "):
            problems += [f"{path.name}: `{span}`: {p}" for p in cli_problems(span, group)]
    return problems


def import_problems(text: str, path: Path) -> list[str]:
    """Return the ``opnsense_openapi`` imports in Python blocks that do not work."""
    problems: list[str] = []
    for block in fenced_blocks(text, path):
        if block.language not in PYTHON_LANGUAGES:
            continue
        try:
            tree = ast.parse(block.text)
        except SyntaxError as exc:
            problems.append(f"{path.name}:{block.line}: not valid Python: {exc.msg}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                problems += _check_from_import(node, path, block.line)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if _is_ours(alias.name):
                        problems += _check_module(alias.name, path, block.line)
    return problems


def _is_ours(module: str) -> bool:
    return module == "opnsense_openapi" or module.startswith("opnsense_openapi.")


def _check_module(name: str, path: Path, line: int) -> list[str]:
    try:
        importlib.import_module(name)
    except ImportError as exc:
        return [f"{path.name}:{line}: cannot import {name}: {exc}"]
    return []


def _check_from_import(node: ast.ImportFrom, path: Path, line: int) -> list[str]:
    assert node.module is not None
    if not _is_ours(node.module):
        return []
    try:
        module = importlib.import_module(node.module)
    except ImportError as exc:
        return [f"{path.name}:{line}: cannot import {node.module}: {exc}"]
    problems: list[str] = []
    for alias in node.names:
        if hasattr(module, alias.name):
            continue
        try:
            importlib.import_module(f"{node.module}.{alias.name}")
        except ImportError:
            problems.append(f"{path.name}:{line}: {node.module} has no name {alias.name!r}")
    return problems


def cli_guide_problems(text: str, path: Path) -> list[str]:
    """Check each ``## <command>`` section of the CLI guide against the real options."""
    group = _command_group()
    sections = re.split(r"^## ", text, flags=re.M)[1:]
    problems: list[str] = []
    seen: set[str] = set()
    for section in sections:
        title, _, body = section.partition("\n")
        named = re.search(r"`([a-z-]+)`", title)
        name = named.group(1) if named else title.strip()
        command = group.commands.get(name)
        if command is None:
            continue
        seen.add(name)
        documented = set(LONG_OPTION.findall(" ".join(INLINE_CODE.findall(body))))
        real = _options(command) - {"--help"}
        problems += [
            f"{path.name}: {name} documents {o}, which it does not have"
            for o in sorted(documented - real - _options(group))
        ]
        problems += [
            f"{path.name}: {name} does not document {o}" for o in sorted(real - documented)
        ]
    problems += [
        f"{path.name}: no section for command {c}" for c in sorted(set(group.commands) - seen)
    ]
    return problems


@pytest.mark.parametrize("path", DOC_FILES, ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_documented_commands_exist(path: Path) -> None:
    assert doc_cli_problems(path.read_text(encoding="utf-8"), path) == []


@pytest.mark.parametrize("path", DOC_FILES, ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_documented_imports_exist(path: Path) -> None:
    assert import_problems(path.read_text(encoding="utf-8"), path) == []


def test_cli_guide_documents_every_command_and_option() -> None:
    path = REPO_ROOT / "docs" / "usage" / "cli.md"
    assert cli_guide_problems(path.read_text(encoding="utf-8"), path) == []


def test_docs_are_scanned() -> None:
    names = {p.relative_to(REPO_ROOT).as_posix() for p in DOC_FILES}
    assert {"README.md", "docs/index.md", "docs/usage/cli.md", "docs/usage/basics.md"} <= names
    assert "docs/getting-started/installation.md" in names


class TestCheckerCatchesTheOldText:
    """The checkers report the placeholder text the docs had before #297."""

    PATH = Path("old.md")

    def test_greet_command(self) -> None:
        text = "```bash\n$ opnsense-openapi greet --name Python\nHello, Python!\n```\n"
        assert any("greet" in p for p in doc_cli_problems(text, self.PATH))

    def test_greet_command_with_uv_run(self) -> None:
        text = "```bash\nuv run opnsense-openapi greet --name Python\n```\n"
        assert any("greet" in p for p in doc_cli_problems(text, self.PATH))

    def test_unknown_option_of_a_real_command(self) -> None:
        text = "```bash\nopnsense-openapi diff 26.7.8 26.7.11 --colour\n```\n"
        assert any("--colour" in p for p in doc_cli_problems(text, self.PATH))

    def test_inline_unknown_command(self) -> None:
        assert doc_cli_problems("Run `opnsense-openapi shout x`.\n", self.PATH)

    def test_real_commands_pass(self) -> None:
        text = (
            "```bash\nopnsense-openapi --version\n"
            "uv run opnsense-openapi --log-level DEBUG diff 26.7.8 26.7.11 --format json\n"
            "opnsense-openapi build-client --output ./out \\\n  --meta uv\n"
            "pip install opnsense-openapi\n```\n"
        )
        assert doc_cli_problems(text, self.PATH) == []

    def test_import_of_a_missing_name(self) -> None:
        text = "```python\nfrom opnsense_openapi import greet\n```\n"
        assert any("greet" in p for p in import_problems(text, self.PATH))

    def test_import_of_a_missing_module(self) -> None:
        text = "```python\nfrom opnsense_openapi.core import greet\n```\n"
        assert any("opnsense_openapi.core" in p for p in import_problems(text, self.PATH))

    def test_real_imports_pass(self) -> None:
        text = (
            "```python\nfrom opnsense_openapi import OPNsenseClient, endpoint_exists\n"
            "from opnsense_openapi.tls import resolve_verify_ssl\nimport opnsense_openapi\n```\n"
        )
        assert import_problems(text, self.PATH) == []

    def test_guide_missing_an_option_and_a_command(self) -> None:
        text = "## diff\n\n| `--format` | x |\n"
        problems = cli_guide_problems(text, self.PATH)
        assert any("diff does not document --module" in p for p in problems)
        assert any("no section for command download" in p for p in problems)

    def test_guide_with_an_invented_option(self) -> None:
        text = "## diff\n\n`--format` `--module` `--colour`\n"
        assert any("--colour" in p for p in cli_guide_problems(text, self.PATH))
