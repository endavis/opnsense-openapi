---
title: "ADR-0004: The PHP is parsed with regular expressions, not a PHP parser"
description: The parser reads OPNsense PHP controllers with regular expressions and brace matching, not with a PHP parser.
date: 2026-12-24
audience:
  - contributors
tags:
  - adr
  - parser
---

# ADR-0004: The PHP is parsed with regular expressions, not a PHP parser

## Status

Accepted

## Decision

The parser reads OPNsense PHP controllers and models with regular expressions and brace
matching (`src/opnsense_openapi/parser/controller_parser.py` and `method_gate.py`). The project
does not depend on a PHP parser, whether a non-Python tool or a Python implementation.

Literals (strings and comments) are blanked before brace matching, so quotes, braces and
keywords inside them cannot confuse the reader.

## Rationale

OPNsense controllers follow a narrow, regular layout: one controller class per file, actions
declared as `public function nameAction()`, and a small set of base-class properties
(`$internalModelClass`, `$internalModelName`). What the generator needs from them (class and
action names, request-method checks, request keys, model class, parent class) is found by
matching that layout. A PHP parser would add a non-Python dependency or a large pure-Python one
to read a few constructs.

The problems that came up in this area were about which facts to extract (inheritance, GET and
POST together, parameters), not about the expressions failing to read PHP. An audit of the
26.7.11 source found two cases the expressions misread, which are tracked in #271: controllers
that answer through `__call`, and actions declared without a visibility keyword.

## Consequences

- The reader is correct for the layout OPNsense uses and can misread code written in another
  shape. An unrecognised shape must fall back to a documented default, as
  [ADR-0002](0002-what-the-php-declares-comes-first-the-name-is-a-fallback.md) requires, and not
  raise.
- A new source version can contain a construct the expressions do not cover. The way to find out
  is to regenerate its spec and compare it with the previous one (see
  [ADR-0005](0005-every-generated-spec-is-committed-and-shipped-and-regenerated-after-every-generator-fix.md)).
- Revisit this decision if a construct appears that brace matching cannot read, not because a
  single expression needs a fix.

## Related Issues

- Issue #304: record the Typer CLI, regex parsing and bundled-spec decisions in ADRs
- Issue #271: include `__call` and keyword-less controller actions in generated specs
- Issue #266: follow-up work from the v0.9.0 code audit

## Related Documentation

- [Architecture: Design Decisions](../development/architecture.md#design-decisions)
- [ADR-0002: What the PHP declares comes first](0002-what-the-php-declares-comes-first-the-name-is-a-fallback.md)
- `src/opnsense_openapi/parser/controller_parser.py`, `src/opnsense_openapi/parser/method_gate.py`
