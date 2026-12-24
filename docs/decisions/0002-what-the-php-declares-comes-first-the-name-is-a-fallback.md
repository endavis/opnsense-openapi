---
title: "ADR-0002: What the PHP declares comes first, the name is a fallback"
description: The generator takes each fact about an action from the PHP source when the source states it, and from the action name only when it does not.
date: 2026-12-24
audience:
  - contributors
tags:
  - adr
  - parser
  - generator
---

# ADR-0002: What the PHP declares comes first, the name is a fallback

## Status

Accepted

## Decision

For every fact the generator publishes about an action, the source is read in this order:

1. **What the PHP declares.** The action body (and the helpers and parent actions it
   delegates to), the controller's `$internalModelClass` and `$internalModelName`, and the
   keys the code reads from the request.
2. **A name-based guess,** only when the PHP states nothing.

The rule covers three facts today:

| Fact | The PHP declares it with | Fallback |
|------|--------------------------|----------|
| HTTP method | `$this->request->isPost()` / `isGet()` checks in the body, or in a helper or parent action the body calls | substrings of the action name, matched as whole words |
| Request-body wrapper key | the key the PHP passes to `addBase`/`setBase` or reads with `getPost` (or `$internalModelName`) | the controller name |
| Model file | the model class the parser extracted (`$internalModelClass`) | the model file named after the controller |

A fact that comes from the name is a guess and is recorded as one: the parsed endpoint
carries `method_from_php`, false when the method came from the name. A later change may
publish that flag in the spec so strict mode and readers can tell a stated fact from a guess.

Where the PHP states a fact, it overrides the name even when the name looks conclusive:
`saveWidgets` is POST because its body only acts on POST, whatever its name contains.

## Rationale

A name carries no guarantee. Substring rules published `saveWidgets` and `updateBlocklist`
as GET (they contain "get" and "list") and published 17 download and statistics actions as
POST although their bodies act only on GET. The same mistake recurs wherever a name is used
where the source states the answer. The parser already brace-matches each action body and
already extracts the model class, so reading the declaration costs a regular expression, not
a PHP parser.

Methods are decided as follows. A request-method check that wraps the action's work
restricts it to that method. An early `if (!isPost()) { return ...; }` restricts what follows
it. When work also happens outside any check, the action accepts both methods (a read that
does extra work on POST). Statements that only prepare (locks, `new`, literal results) or
reject (an HTTP status) do not count as work. A call to a helper whose own body is gated is
gated the same way.

## Consequences

- The published method of every action whose PHP states one can differ from the earlier
  guess; strict-mode callers see the change. The affected endpoints of 26.7.11 are listed
  in the pull request that introduced the rule.
- A body written in a shape the reader does not recognise is not an error: it falls back
  to the name, as before.
- Whether an action with no check at all should list both methods is a separate question
  (#266).
- Request-body keys and model files follow the same rule when they are implemented (#270).

## Related Issues

- Issue #269: take the HTTP method from the PHP body
- Issue #270: body key and model file from the PHP

## Related Documentation

- [Heuristic Schema Generation: HTTP method](../development/heuristics.md#http-method)
- [Architecture: Why Mostly POST Methods?](../development/architecture.md#why-mostly-post-methods)
- `src/opnsense_openapi/parser/method_gate.py`, `src/opnsense_openapi/parser/controller_parser.py`
