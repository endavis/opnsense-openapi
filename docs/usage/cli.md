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

## Browsing the API with `serve-docs`

`opnsense-openapi serve-docs` serves Swagger UI for a bundled spec (needs the `ui` extra:
`uv pip install opnsense-openapi[ui]`) and prints the address to open, by default
`http://127.0.0.1:8080/api/docs`.

| Option | Default | Meaning |
| --- | --- | --- |
| `--version`, `-v` | detected, else latest bundled | Spec version to serve. |
| `--no-auto-detect` | off | Do not ask the firewall for its version (needs `--version`). |
| `--list`, `-l` | off | Print the bundled spec versions and exit. |
| `--port`, `-p` | `8080` | Port to listen on. |
| `--host`, `-h` | `127.0.0.1` | Address to listen on. Anything other than `localhost` or a loopback IP needs `--allow-remote`; without it the command exits with status 1. |
| `--allow-remote` | off | Accept a non-loopback `--host`. Every client that can open the page can then use the proxy with the configured API key. |
| `--allowed-host` | none | An extra host name clients use to reach the server (repeatable). Needed with a wildcard `--host` such as `0.0.0.0`, where the server cannot know its own names. |
| `--insecure` | off | Do not verify the firewall's TLS certificate. See [TLS certificates](#tls-certificates-for-commands-that-contact-a-firewall). |

When `OPNSENSE_URL`, `OPNSENSE_API_KEY` and `OPNSENSE_API_SECRET` are set, "Try it out" sends
requests to the firewall through the server at `/proxy/api/...`. The proxy accepts a request
only from the page it serves:

- `Host` is one the server was started for (`localhost`, `127.0.0.1`, `[::1]` and the `--host`
  value, each with the port, plus any `--allowed-host`), and `Origin`, when present, is the
  server's own.
- The page sends a random per-run token in the `X-Docs-Token` header. The token is in the page
  markup only: it is not in a URL, a log line or the command output.
- The path is under `/api/` after decoding and has no `.` or `..` segment, also when
  percent-encoded. Other paths get 404 (or 403 for a dot segment).
- Only `GET`, `POST`, `PUT`, `DELETE` and `PATCH` are proxied.
- No `Access-Control-*` header is sent, so pages from other origins cannot read responses. The
  page and the spec are not framable and not readable cross-origin.

A refused request gets 403 and never reaches the firewall. The proxy passes the upstream status,
content type and body (JSON, form or empty) through, keeps repeated query parameters, and leaves
cookies and hop-by-hop headers out in both directions. A connection error becomes 502.

## TLS certificates for commands that contact a firewall

`validate`, `serve-docs` and `build-client` (when it detects the version from `OPNSENSE_URL`)
verify the firewall's certificate. The setting is read in one order: the `--insecure` option
(verification off), then `OPNSENSE_VERIFY_SSL` (`1`, `true`, `yes`, `on` verify; `0`, `false`,
`no`, `off` do not; case-insensitive; any other value exits with status 1 and names the variable),
then the default, which is to verify. A warning goes to stderr when verification is off.

To use a self-signed or private-CA certificate, trust it: `export SSL_CERT_FILE=/path/to/ca.pem`.
Use `--insecure` only for a certificate you cannot trust on a path you control. See
[Client Usage](generated-client.md#tls-certificates). `build-client` without `--version` needs
`OPNSENSE_URL` (and the credentials); there is no built-in firewall address, and `setup` contacts
no firewall.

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
