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
| Request-body wrapper key | the key the PHP passes to `addBase`/`setBase`, or `$internalModelName` for an action that reads the whole model | the controller name |
| Model file | the model class the parser extracted (`$internalModelClass`) | the model file named after the controller |

A fact that comes from the name is a guess and is recorded as one: the parsed endpoint
carries `method_from_php`, false when the method came from the name, and `body_key_from_php`,
false when the body key is the controller name (or absent). The spec publishes both: an
operation whose single method is a guess carries `x-opnsense-inferred: true`, and a request body
wrapped under the controller name carries `x-opnsense-inferred-body-key: true`. Strict mode and
`endpoint_exists` accept GET or POST on an operation with the first marker.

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
- Request-body keys, model files and item paths follow the same rule (#270, #291). The
  published body key of an `add`/`set` action is now the first argument of `addBase`/`setBase`
  (or `$internalModelName`), so it differs from the earlier controller-name key for most
  modelled bodies; callers that built a body from the spec under the old key must use the new
  one.
- A controller that declares `$internalModelClass` gets that model file, and none when the file
  is absent. Controllers that declare the same class share one schema, named after the class.
- An `add`/`set`/`get`/`search` action is described with the item its PHP names (the second
  argument of `addBase`/`setBase`/`getBase`, the first of `searchBase`) instead of the whole
  model, falling back to the whole model when the path does not resolve.
- `getItem`-style actions return one item under the key `getBase` names; they are no longer
  described with the paginated search response.

- An action the PHP serves through `__call` is listed when its hook can be read, and its controller
  is marked `x-opnsense-dynamic-controllers` when it cannot. Strict mode warns for an unknown
  action of a marked controller. A keyword-less method is public, as in PHP.
- The literal names an action passes to `get`, `getQuery` and `getPost` are published as optional
  query parameters and request-body properties; a modelled body is not changed.
- Names are matched as whole words of the camelCase name, so `reset` is not a `set`.

### Implementation notes

- `src/opnsense_openapi/parser/body_facts.py` reads the calls and `getPost` reads of every method body on text whose
  literals were blanked by `method_gate.blank_literals` (same indexes, so the literal
  arguments are read from the raw text). `follow` merges an action with the own methods it
  calls: `$this->helper()` resolves from the concrete class, `parent::name()` above the class
  that made the call, and a call cycle ends.
- `ControllerParser._with_body_facts` picks the call an action is about (a mutation outranks the
  `getBase` before it) and sets `body_key`, `body_key_from_php`, `base_call`, `item_path` and
  `response_key` on the endpoint. `_php_class_name` turns `\\` into one separator and drops a
  leading one.
- `OpenApiGenerator._resolve_model` and `_parse_declared_model` resolve the file;
  `_item_schema` moves the item node into a component and leaves a `$ref` in the model.

## Related Issues

- Issue #269: take the HTTP method from the PHP body
- Issue #270: body key and model file from the PHP
- Issue #291: describe item bodies with the item's own schema
- Issue #292: list query and form parameters the PHP reads
- Issue #290: mark guessed methods and body keys, strict mode accepts either method
- Issue #271: actions served through `__call` and declared without `public`

## Related Documentation

- [Heuristic Schema Generation: HTTP method](../development/heuristics.md#http-method)
- [Heuristic Schema Generation: Query parameters and form fields](../development/heuristics.md#query-parameters-and-form-fields)
- [Heuristic Schema Generation: Marking a guess](../development/heuristics.md#marking-a-guess)
- [Architecture: Why Mostly POST Methods?](../development/architecture.md#why-mostly-post-methods)
- [Heuristic Schema Generation: Body key, model and item](../development/heuristics.md#body-key-model-and-item)
- [Heuristic Schema Generation: Actions served through the call hook](../development/heuristics.md#actions-served-through-the-call-hook)
- `src/opnsense_openapi/parser/method_gate.py`, `src/opnsense_openapi/parser/call_hook.py`, `src/opnsense_openapi/parser/body_facts.py`,
  `src/opnsense_openapi/parser/controller_parser.py`,
  `src/opnsense_openapi/generator/openapi_generator.py`
