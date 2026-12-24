---
title: Architecture
description: How the OPNsense OpenAPI generator turns PHP controllers and model XML into a spec, and how the client uses it
audience:
  - contributors
tags:
  - architecture
  - internals
  - parser
  - generator
---

# Architecture

The package does two jobs. The **generator** reads the OPNsense source for one release and
writes an OpenAPI 3.0.3 JSON file. The **client side** reads the committed JSON files (they ship
in the wheel) to look up, describe and call endpoints. Nothing is generated at run time
([ADR-0006](../decisions/0006-opnsenseclient-is-the-only-client-typed-clients-are-built-on-request.md)).

This page says which module does what. The rules that decide a spec's contents are on
[Heuristic Schema Generation](heuristics.md) and are not repeated here.

## The generation pipeline

```
download  ->  parse controllers  ->  generate spec  ->  committed spec
```

| Step | Module | Responsibility |
|------|--------|----------------|
| Download | `src/opnsense_openapi/downloader/source_downloader.py` | Clone the OPNsense core tag into a cache directory, clone first and rename into place so an interrupted download leaves nothing half-filled. |
| Parse | `src/opnsense_openapi/parser/controller_parser.py` | Index every PHP class under the controllers tree and emit one `ApiController` per concrete API controller. |
| Generate | `src/opnsense_openapi/generator/openapi_generator.py` | Turn the controllers and the model XML files into the spec. |
| Orchestrate | `pipeline.py` | `download_source()` and `generate_spec()` chain the steps and report nothing themselves. |
| Command line | `cli.py` | The `download` and `generate` commands call the pipeline and print results. |

The commands in `cli.py` print and exit; the steps themselves live in `pipeline.py`, so each
sequence is written once.

### Parser

`ControllerParser.parse_directory` works in two passes.

1. Index every `*.php` class under the controllers root, including `Base/`: its parent, `use`
   imports, own `*Action` methods, model properties and the facts about each method body.
2. Emit each concrete (non-abstract) `Api/*Controller`, with its own actions first and then each
   ancestor's, nearest first. A name already present is skipped case-insensitively, so a subclass
   override wins. Model properties come from the nearest class that declares them. A parent that
   cannot be found logs one warning per class and ends the walk.

Everything is read with regular expressions and brace matching, not a PHP parser
([ADR-0004](../decisions/0004-the-php-is-parsed-with-regular-expressions-not-a-php-parser.md)). The
work is split over small modules:

| Module | Reads |
|--------|-------|
| `src/opnsense_openapi/parser/controller_parser.py` | Classes, inheritance, action signatures, docblocks, the model properties; builds `ApiController` and `ApiEndpoint`. |
| `src/opnsense_openapi/parser/method_gate.py` | The request-method checks in a body (`blank_literals()` first blanks comments and strings; `gate_of()` answers which of GET and POST the action works for). |
| `src/opnsense_openapi/parser/body_facts.py` | The literal arguments of `addBase`, `setBase`, `getBase` and `searchBase`, and the names read from the request. |
| `src/opnsense_openapi/parser/call_hook.py` | A controller's `__call` hook: alias hooks and name-parameter hooks. |

`ApiEndpoint` and `ApiController` are the hand-off to the generator; their fields are described
in their docstrings. The facts each one carries and the order in which the PHP and the name are
consulted are on the heuristics page.

### Generator

`OpenApiGenerator.generate` builds the document skeleton (info, server, the `StatusResponse` and
`OptionFieldObject` components, the two security schemes), processes each controller, and writes
`opnsense-<version>.json` with a trailing newline, so output is byte-identical across machines.

For each controller `_process_controller` does three things:

1. `_resolve_model` finds the model XML and parses it into a schema component
   (`_parse_xml_model`, which resolves enums, including external `Source` files).
2. For an action that names an item inside the model, `_item_schema` moves that item into a
   component of its own.
3. `_add_path_to_spec` builds the operations: the path variants, the methods, the parameters, the
   response and the request body. This is where the response rules live.

The generator also writes the extensions the client reads: `x-opnsense-inferred`,
`x-opnsense-inferred-body-key` and the top-level `x-opnsense-dynamic-controllers`.

### Shared helpers

`utils.py` holds `name_has_word()`, which every name-based rule in the parser and generator goes
through, and the path-segment encoding the client uses.

## The client side

| Module | Responsibility |
|--------|----------------|
| `specs.py` | Find the bundled spec files and resolve a version to one (floor matching, [ADR-0001](../decisions/0001-spec-matching-floor-over-highest-module-path-keyed-by-resolved-spec-version.md), [Spec Version Resolution](spec-version-resolution.md)). |
| `endpoints.py` | Connection-free lookup: `endpoint_exists()`, suggestions, `diff_specs()`, and the readers of the generator's extensions. |
| `operations.py` | Read operations out of a spec: list, describe, check a body. It never sends a request. |
| `src/opnsense_openapi/client/base.py` | `OPNsenseClient`: the only object that sends requests. Strict mode checks each call against the spec. |
| `validator.py` | `SpecValidator` compares a spec with a live firewall's responses. |
| `client_builder.py` | Runs the external `openapi-python-client` on a bundled spec, on request. |
| `docs_server.py` | The Swagger UI server for the bundled specs and its request proxy. |
| `tls.py` | The certificate-verification setting shared by every command that contacts a firewall. |
| `logging.py` | Console and optional JSON-file logging for the CLI. |

## Regenerating all committed specs

Every generator or parser change that can alter output is followed by a full regeneration of
`src/opnsense_openapi/specs/`
([ADR-0005](../decisions/0005-every-generated-spec-is-committed-and-shipped-and-regenerated-after-every-generator-fix.md)):

```bash
uv run doit code_generate -v 26.7.11                    # one version into tmp/generated
uv run doit code_specs_regenerate                       # every bundled version
uv run doit code_specs_regenerate -v 26.7.11 -v 26.7.7  # chosen versions
uv run doit code_specs_regenerate --jobs 2              # versions in parallel
```

Each version is generated into a scratch directory and moved over its spec only on success, so a
failed version keeps its committed spec. The other versions still run, a summary lists the
failures, and the task exits non-zero if any failed.

### Checking that the committed specs are current

The committed specs are the generator's output, and CI fails when they are not:

- `.github/workflows/generate-matrix.yml` regenerates the newest spec of every series and
  runs `git diff --exit-code` on the file. It runs when the downloader, parser, generator,
  `utils.py`, the specs themselves or the workflow change. A failure means a generator change
  was not followed by `doit code_specs_regenerate`.
- A manual run of that workflow with `all_versions` set regenerates every committed spec with
  `doit code_specs_regenerate`, fails on any difference, and runs the checks marked
  `all_bundled_specs` for every version.
- The same workflow runs `doit package_sdist_check`, which builds the source distribution and
  the wheel from it and checks that all specs are in them and that the wheel installs.
- The normal test run validates the newest spec of each series as OpenAPI 3.0, sends one mocked
  call per operation of the newest spec (and one per HTTP method of the others) through the
  client, and, with the OPNsense source, compares the newest spec with the PHP:
  `tests/test_bundled_spec_against_source.py` checks that every declared action is published,
  that the methods the PHP checks are published, and that request-body keys are those the PHP
  passes to `addBase`/`setBase`. `uv run pytest -m all_bundled_specs` repeats the first two
  for every version.

## Programmatic use

```python
from pathlib import Path

from opnsense_openapi.generator import OpenApiGenerator
from opnsense_openapi.parser import ControllerParser

root = Path("tmp/opnsense_source/25.7.6/src/opnsense/mvc/app")
controllers = ControllerParser().parse_directory(root / "controllers")
spec_path = OpenApiGenerator(Path("output")).generate(
    controllers, version="25.7.6", models_dir=root / "models"
)
```

`models_dir` is optional; without it no action has a model and every schema is the generic one.
The library class `UIModelGrid` is read from `app/library` beside the controllers when it is there.

## A worked example

This controller and model were run through `ControllerParser.parse_directory` and
`OpenApiGenerator.generate`; the JSON below is the output, abridged only by leaving out the
`tags`, `summary`, `description` and `parameters` keys of each operation.

```php
class ThingController extends ApiMutableModelControllerBase
{
    protected static $internalModelClass = 'OPNsense\Demo\Thing';
    protected static $internalModelName = 'thing';

    public function searchItemAction()
    {
        return $this->searchBase("things.thing", ["name"]);
    }

    public function getItemAction($uuid = null)
    {
        return $this->getBase("thing", "things.thing", $uuid);
    }

    public function exportAction()
    {
        if ($this->request->isPost()) {
            return $this->backup($this->request->getPost("format", "string"));
        }
        return [];
    }

    public function rebootAction()
    {
        $this->backend->run();
    }
}
```

The model has `<things><thing type="ArrayField">` with `name`, `enabled` (`BooleanField`), `port`
(`IntegerField`) and `mode` (`OptionField`). The parser reads:

| Action | Methods | Stated by the PHP | Facts |
|--------|---------|-------------------|-------|
| `searchItem` | GET, POST | no (`search*` with no check) | `searchBase`, item path `things.thing` |
| `getItem` | GET | no (name guess) | `getBase`, response key `thing`, optional `uuid` |
| `export` | POST | yes (`isPost()`) | form field `format` |
| `reboot` | POST | no (name guess) | none |

The generator then emits these paths: `searchItem`, `getItem` and `getItem/{uuid}`, `export`
and `reboot`, all under `/api/demo/thing/`. Two of the operations:

```json
"/api/demo/thing/getItem/{uuid}": {
  "get": {
    "operationId": "Demo_Thing_getItem",
    "responses": {"200": {"description": "Successful response", "content": {"application/json": {
      "schema": {"type": "object", "properties": {
        "thing": {"$ref": "#/components/schemas/OPNsenseDemoThingThingsThing"}}}}}}},
    "x-opnsense-inferred": true
  }
}
```

```json
"/api/demo/thing/export": {
  "post": {
    "operationId": "Demo_Thing_export",
    "responses": {"200": {"description": "Successful response", "content": {"application/json": {
      "schema": {"type": "object", "additionalProperties": true,
                 "description": "Export data or file content"}}}}},
    "requestBody": {"content": {"application/json": {"schema": {"type": "object",
      "properties": {"format": {"type": "string"}}}}}}
  }
}
```

`getItem` carries `x-opnsense-inferred` because the PHP checks no request method and GET came
from the name. `export` states POST, so it has no marker. `searchItem` gets a `POST` operation
and a `GET` operation (`Demo_Thing_searchItem_get`) and no marker, because both methods are
listed. `reboot` has no response `content` at all: no rule matches its name. The schemas
`OPNsenseDemoThing`, `OPNsenseDemoThingThingsThing` (the item) and
`OPNsenseDemoThingThingsThingSearch` are components of the spec.

## Design decisions

- The PHP is parsed with regular expressions
  ([ADR-0004](../decisions/0004-the-php-is-parsed-with-regular-expressions-not-a-php-parser.md)).
- What the PHP states comes first and the action name is the fallback
  ([ADR-0002](../decisions/0002-what-the-php-declares-comes-first-the-name-is-a-fallback.md)).
  Why most operations are POST, and when they are not, is under
  [HTTP Method](heuristics.md#http-method).
- Every spec is committed, shipped and regenerated after each generator fix
  ([ADR-0005](../decisions/0005-every-generated-spec-is-committed-and-shipped-and-regenerated-after-every-generator-fix.md)).
- A schema is generic when nothing more is known (`additionalProperties: true` for reads,
  `StatusResponse` for mutations), so the spec is complete even where it is not detailed.

## Extending the generator

A new response rule goes into `_add_path_to_spec`, at the position its precedence needs; see
[Adding a rule](heuristics.md#adding-a-rule). A new fact read from the PHP goes into the parser
module that reads that kind of fact, then onto `ApiEndpoint`, then into the generator.

## Testing

- `tests/test_openapi_generator_golden.py` compares output byte for byte with the golden files in
  `tests/fixtures/generator_golden/`: `expected_parsed.json` for small PHP controllers run through
  the parser and the generator, and `expected.json` for controllers built in the test, which pin
  the name rules one keyword at a time.
- `tests/test_spec_path_routing.py` checks that every path in the latest committed spec maps to
  a real controller file; see [Spec Path Routing](spec-path-routing.md#spec-path-routing-lint).
- `tests/test_generator_docs_match_code.py` checks that this page and the heuristics page name
  only modules, functions and extensions the package has.

## References

- [OPNsense API documentation](https://docs.opnsense.org/development/api.html)
- [OpenAPI 3.0 specification](https://swagger.io/specification/)
- [OPNsense source code](https://github.com/opnsense/core)
