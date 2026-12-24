---
title: CLI Guide
description: The application's user-facing command-line interface and how to extend it
audience:
  - users
  - contributors
tags:
  - cli
  - usage
---

# CLI Guide

## Purpose

This page documents the **application's user-facing command-line
interface** — the `opnsense-openapi` console script shipped by the published
package. It covers the entry point, the module layout, how to add new
subcommands, and how to test them.

This page does **not** cover `doit`, which is a contributor-only
development task runner. For `doit` tasks, see the
[Doit Tasks Reference](../development/doit-tasks-reference.md). For the
architectural rationale behind the runtime/dev split, see
[Tooling Roles and Architectural Boundaries](../development/tooling-roles.md).

## Quick reference

After installing the package, the `opnsense-openapi` command is available on
your `PATH`:

```bash
$ opnsense-openapi greet
Hello, World!

$ opnsense-openapi greet --name Python
Hello, Python!

$ opnsense-openapi greet -n Python
Hello, Python!

$ opnsense-openapi --version
opnsense_openapi, version 0.0.0
```

During development, prefix invocations with `uv run` to use the project
virtual environment:

```bash
uv run opnsense-openapi greet --name Python
```

## Entry point and module layout

The CLI is registered in `pyproject.toml` as a console script:

```toml
[project.scripts]
opnsense-openapi = "opnsense_openapi.cli:main"
```

The script name on the left (`opnsense-openapi`) is the hyphen-cased
distribution name. The value on the right points at the `main` function
in `src/opnsense_openapi/cli.py`. When the package is installed (via `uv
sync`, `pip install`, etc.), the build backend generates an executable
shim that calls `opnsense_openapi.cli.main()`.

The CLI module lives at `src/opnsense_openapi/cli.py` and is a single file
for the baseline template. Larger projects may split it into a
`cli/` package with one file per subcommand group.

## How the CLI is structured

The CLI uses [click](https://click.palletsprojects.com/) as its
framework. The top-level entry point is a `click.Group` named `main`, and
subcommands attach to it via the `@main.command()` decorator:

```python
import click

from opnsense_openapi import __version__
from opnsense_openapi.core import greet as _greet


@click.group()
@click.version_option(version=__version__)
def main() -> None:
    """opnsense_openapi command-line interface."""


@main.command()
@click.option("--name", "-n", default="World", show_default=True, help="Name to greet.")
def greet(name: str) -> None:
    """Print a greeting for NAME."""
    click.echo(_greet(name))
```

Key properties:

- **`main` is a `click.Group`.** This is what `[project.scripts]` points
  at. It has no behavior of its own — it dispatches to subcommands.
- **`@click.version_option(version=__version__)`** wires up `--version`
  with the package's own `__version__`, which is derived from the git tag,
  so the version never drifts out of sync with it. It needs no distribution
  lookup, so it works when the PyPI name differs from the import name.
- **Subcommands call into the runtime package.** The `greet` command
  delegates to `opnsense_openapi.core.greet`. The CLI layer handles parsing
  and output; the core module owns the logic. This keeps the core
  testable without invoking click and makes the CLI a thin presentation
  layer.

For the rationale behind choosing click (versus `argparse` or `typer`),
see [ADR-9014: Use click for application CLI](../decisions/9014-use-click-for-application-cli.md).

**In this project** the CLI is built with Typer, not click; see
[ADR-0003](../decisions/0003-the-cli-uses-typer-replacing-the-templates-click-choice-for-this-project.md).

## How to add a new subcommand

1. **Open `src/opnsense_openapi/cli.py`.**
2. **Write a function decorated with `@main.command()`.** Add options
   and arguments with `@click.option` / `@click.argument`.
3. **Delegate to a function in the runtime package.** Do not put business
   logic in `cli.py` — call into `opnsense_openapi.core` (or a new module)
   and use the CLI function as a thin adapter.
4. **Add tests in `tests/test_cli_comprehensive.py`** (see [Testing CLI commands](#testing-cli-commands)
   below).

Example: adding a `shout` subcommand that uppercases a name and greets
it loudly.

```python
# src/opnsense_openapi/cli.py

@main.command()
@click.argument("name")
@click.option("--exclaim", "-e", default=1, show_default=True, help="Number of !s.")
def shout(name: str, exclaim: int) -> None:
    """Print an uppercase greeting for NAME."""
    message = _greet(name.upper())
    click.echo(message + "!" * (exclaim - 1))
```

Usage:

```bash
$ opnsense-openapi shout python --exclaim 3
Hello, PYTHON!!!
```

## Testing CLI commands

Use click's in-process `CliRunner` to invoke the CLI without spawning a
subprocess. This is faster than `subprocess.run`, has no shell-quoting
pitfalls, and gives you direct access to exit codes and captured output.

```python
# tests/test_cli_comprehensive.py
from click.testing import CliRunner

from opnsense_openapi.cli import main


def test_greet_default_name() -> None:
    """greet with no arguments prints the default greeting."""
    runner = CliRunner()
    result = runner.invoke(main, ["greet"])
    assert result.exit_code == 0
    assert result.output == "Hello, World!\n"


def test_greet_custom_name_long_option() -> None:
    """greet --name substitutes the provided name."""
    runner = CliRunner()
    result = runner.invoke(main, ["greet", "--name", "Python"])
    assert result.exit_code == 0
    assert result.output == "Hello, Python!\n"
```

What to cover for every new subcommand:

- **Happy path** with default arguments (exit code 0, expected output).
- **Each option**, long form and short form.
- **`--help`** — exit code 0 and the option text appears.
- **Error paths** — missing required arguments, invalid values. Click
  returns a non-zero exit code and writes a usage message to
  `result.output`.

## See also

- [Usage Guide](basics.md) — importing the package as a library.
- [API Reference](../reference/api.md) — full API documentation.
- [Doit Tasks Reference](../development/doit-tasks-reference.md) — the
  contributor-only task runner. Not the same thing as this page.
- [Tooling Roles and Architectural Boundaries](../development/tooling-roles.md) —
  why runtime CLI and dev tooling are kept separate.
- [ADR-9014: Use click for application CLI](../decisions/9014-use-click-for-application-cli.md)
