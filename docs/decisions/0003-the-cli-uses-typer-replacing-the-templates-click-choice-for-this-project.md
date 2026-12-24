---
title: "ADR-0003: The CLI uses Typer, replacing the template's click choice for this project"
description: This project's command-line interface is built with Typer; this replaces ADR-9014 (click) for this repository.
date: 2026-12-24
audience:
  - contributors
tags:
  - adr
  - cli
---

# ADR-0003: The CLI uses Typer, replacing the template's click choice for this project

## Status

Accepted. Supersedes [ADR-9014](9014-use-click-for-application-cli.md) for this project.

## Decision

The `opnsense-openapi` command is built with **[Typer](https://typer.tiangolo.com/)**.
`src/opnsense_openapi/cli.py` defines a `typer.Typer` application, and
`[project.scripts]` points at it (`opnsense_openapi.cli:app`). Typer is a declared runtime
dependency of the package, and the CLI tests use `typer.testing.CliRunner`.

For this repository this record takes precedence over ADR-9014, which chooses click and lists
Typer as rejected. ADR-9014 is managed by the template and is left as it is; it still describes
the template's default. Where the two disagree, this ADR applies.

## Rationale

The CLI was written with Typer before the template's click convention existed, and its type-hint
based option declarations suit commands that take versions, paths and flags. Replacing the
framework would rewrite every command and its tests and would change no behaviour a user sees.
ADR-9014's reasons for preferring click (a thin, widely known decorator API, `CliRunner`) are
met by Typer, which is built on click and ships an equivalent test runner.

## Consequences

- `click` is not declared in `pyproject.toml`. The development tooling in `tools/` and the shared
  test configuration in `tests/` import `click` and `rich` (the template declares both). Declaring
  them for development is a separate change, tracked outside this record.
- [CLI Guide](../usage/cli.md) is template text and still describes click commands. Read it for
  the structure of a CLI layer, not for the framework calls.
- Template syncs may bring back click-based CLI examples. They do not change this decision.

## Related Issues

- Issue #304: record the Typer CLI, regex parsing and bundled-spec decisions in ADRs
- Issue #266: follow-up work from the v0.9.0 code audit

## Related Documentation

- [CLI Guide](../usage/cli.md)
- [ADR-9014: Use click for application CLI](9014-use-click-for-application-cli.md)
- `src/opnsense_openapi/cli.py`
