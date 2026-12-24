---
title: Heuristic Schema Generation
description: The rules the generator uses to turn PHP controllers and model XML into spec operations, their precedence, and how a guess is marked
audience:
  - contributors
tags:
  - heuristics
  - internals
  - generator
---

# Heuristic Schema Generation

This page lists every rule that decides what a spec operation contains, in the order they are
applied, and what marks a guess. For which module does what, see [Architecture](architecture.md).

The principle is [ADR-0002](../decisions/0002-what-the-php-declares-comes-first-the-name-is-a-fallback.md):
**a fact the PHP states wins; the action name is only a fallback.** The PHP facts come first
below, then the name-based response rules.

## How names are matched

A name rule matches a **word** of the action name, not a stretch of letters inside one. The
name is split into camel-case and snake-case words (`toggleRuleset` is `toggle` and `ruleset`).
A keyword matches when a word **starts with** it, or when two neighbouring words together do
(`rawDump` for `rawdump`, `isEnabled` for `isenabled`). So `reset` is not a `set`, `toggleRuleset`
takes no request body, `saveWidgets` is not a `get` and `updateBlocklist` is not a `list`. An
all-lowercase name cannot be split, so a keyword that starts it counts (`setconfig`); where a
rule below says it matches at the end too, a noun keyword at the end of an all-lowercase name
counts as well (`upgradestatus`). The helper is `name_has_word()` in `opnsense_openapi.utils`.

## What the PHP states

### HTTP method

The method of each action is decided in the parser, before any response rule runs.

1. **The PHP body.** The parser reads the request-method checks of the action:
    - `if ($this->request->isPost() ...) { work }` restricts the action to POST, and `isGet()` to
      GET. Statements that only prepare (a lock, `new Backend()`, a literal `$result = [...]`) or
      reject (`$this->response->setStatusCode(400)`) are not work.
    - An early `if (!$this->request->isPost()) { return [...]; }` restricts what follows it.
    - `isGet() || isPost()` accepts both.
    - Work outside any check makes the action accept both.
    - A call to a helper or a parent action (`parent::setAction()`) whose own body is gated is
      gated the same way, even when the helper lives in a parent class.
2. **The action name,** when the body checks neither method. The name is GET if a word of it
   starts with `get`, `list`, `export`, `show`, `fetch`, `info`, `overview` or `status` (an
   all-lowercase name also counts when it ends with one). Everything else is POST, so
   `saveWidgets` and `updateBlocklist` are POST. `search*` and `find*` with no check accept GET
   and POST.

An action that accepts both methods gets an operation for each on the same path. The primary
operation keeps the `operationId`; the other gets a `_get` or `_post` suffix
(`Demo_Thing_searchItem_get`). A GET operation never has a request body.
`ApiEndpoint.method_from_php` records which of the two sources decided.

### Marking a guess

An action whose PHP checks no request method is served over GET and POST. The generator still
publishes one method, chosen from the name, and says so: each operation of such an action carries
`x-opnsense-inferred: true`. The marker is absent when the PHP stated the method, and absent when
the action already has operations for both methods (`search*` and `find*` with no check, or a body
that accepts both).

`endpoint_exists()` and strict mode accept either of GET and POST on a marked operation, and still
refuse the wrong method on an unmarked one. A spec without markers behaves as before.

A request body wrapped under the controller's name because the PHP names no key (see
[Body key, model and item](#body-key-model-and-item)) carries `x-opnsense-inferred-body-key: true`.
Strict mode ignores it; it tells a reader the key is a guess.

### Path parameters

Path parameters are not inferred from the action name. They come from the parsed PHP signature of
each `*Action` method.

- Each PHP parameter becomes one `/{name}` segment, in signature order.
- Trailing parameters with a PHP default are optional, so one path is emitted per valid prefix
  length, always including the required-only path (the bare path when every parameter has a
  default).
- The full-signature path keeps `{module}_{controller}_{action}` as its `operationId`; each shorter
  variant gets `_p{k}`, where `k` is the number of path parameters in that variant.
- A parameter named `uuid` is `{"type": "string", "format": "uuid"}`; every other parameter is
  `{"type": "string"}`. All path parameters are `required: true`.

| PHP signature | Paths |
|---------------|-------|
| `installAction($pkg_name)` | `.../install/{pkg_name}` |
| `getGatewayAction($uuid = null)` | `.../getGateway`, `.../getGateway/{uuid}` |
| `toggleAction($uuid, $enabled = null)` | `.../toggle/{uuid}`, `.../toggle/{uuid}/{enabled}` |

The controller segment of the path is the snake-case controller name; the module segment is
lower-case.

### Body key, model and item

The parser follows an action's body, and the helpers and parent actions it calls, for the facts
below.

**Body key.** The first `addBase`/`setBase` call whose first argument is a string literal names
the key the request body is read under (`addBase("job", "jobs.job")` reads `job`). An action that
reads `getPost(static::$internalModelName)`, such as the inherited `set`, reads the controller's
`$internalModelName`. Other `getPost("field")` reads are flat form fields and state nothing.
`ApiEndpoint.body_key` holds the key and `body_key_from_php` says whether the PHP stated it. When
it did not (a variable as the key, flat fields, a key other than the model's), the generator uses
the lower-case controller name and marks the operation `x-opnsense-inferred-body-key`.

**Response key.** The first argument of `getBase` (`job` for
`getBase("job", "jobs.job", $uuid)`) is the key a get action returns the item under; else
`$internalModelName`; else the lower-case controller name.

**Model file.** The class named by `$internalModelClass` names the file
(`OPNsense\IPsec\Swanctl` is `models/OPNsense/IPsec/Swanctl.xml`). A declared class whose file does
not exist, or whose name is not a plain namespace path, gets no model, and the controller's name
is not tried. Only a controller that declares none uses `models/OPNsense/{Module}/{Controller}.xml`,
and the module's own file (`{Module}.xml`) is used only by a controller whose base class name ends
in `ModelControllerBase`. Controllers that declare the same class share one schema, named after the
class without separators (`OPNsenseIPsecSwanctl`).

**Item.** The second argument of `addBase`/`setBase`/`getBase`, and the first of `searchBase`, is
the dotted path of the item inside the model. `_item_schema` moves the node at that path (the
`items` of an `ArrayField`, or a container) into a schema of its own named after the model and the
path (`OPNsenseCronCronJobsJob`), and the model refers to it. Two paths that spell one name get
`_2`, `_3`, in generation order. A path that does not resolve in the model leaves the whole model
as the item.

### Actions served through the call hook

The dispatcher gives a controller's `__call` hook every action the class does not declare, so
declared methods alone do not list what a controller serves. The parser reads the hook of a
concrete API controller (its own or the nearest ancestor's) in three ways:

- **Alias hook.** `preg_replace('/Dot/', 'Forward', $method)` answers each `...Dot...` action
  with the `...Forward...` action. The parser makes one action per declared `Forward` action
  (`searchDot` for `searchForward`) with the same parameters, methods and schemas. A name that does
  not map back to the declared one, or that a declared action already uses, gets none.
- **Name-parameter hook.** `$module = substr($name, 0, strlen($name) - 6)` plus
  `$scope = count($arguments) > 0 ? $arguments[0] : ""` makes the action segment a value and each
  following URL segment an argument. The parser makes one action whose name is a path parameter
  (`/api/diagnostics/log/{module}/{scope}`). An argument the code compares with literals selects a
  sub-action: it and the ones after it are optional, and the literals are named in its description.
  The methods come from the hook's request-method checks.
- **Anything else** is not listed. The controller is marked in the spec with the top-level
  extension `x-opnsense-dynamic-controllers`, a sorted list of `/api/<module>/<controller>`
  prefixes (absent when empty).

Strict mode sends a call to an action that is not in the spec when its controller is marked, with
a warning, instead of refusing it. A listed action called with an unaccepted method is still
refused.

Actions declared without a visibility keyword (`function fooAction`) are public by default and are
found. `private`, `protected` and `static` methods are skipped, as is a declaration inside a
comment or a string.

### Query parameters and form fields

The parser records every name passed as a string literal first argument to
`$this->request->get(...)` or `getQuery(...)` (query parameters) and to `getPost(...)` (form
fields), with the literal filter when there is one (`'int'` gives `integer`, anything else
`string`). It follows the helpers and parent actions the body calls, so the names
`searchRecordsetBase` reads belong to every action that calls it. A name that is not a string
literal, and the wrapper key of a modelled body, is not recorded. `ApiEndpoint.query_parameters`
and `body_parameters` hold them.

The generator publishes them as optional values:

- Query names are parameters (`"in": "query"`, `"required": false`) on every method and path of
  the action, after its path parameters. A name a path parameter already carries is not repeated.
- Form names are properties of the request body of every non-GET operation, none of them required.
  An action with no body gets an object with them, and a free-form body keeps its
  `additionalProperties` and gains them. A body modelled on the model (one wrapper key holding the
  item) is not changed.
- An action that calls `searchBase` hands the request to `UIModelGrid::fetchBindRequest`. When
  `app/library/OPNsense/Base/UIModelGrid.php` sits next to the controllers directory, the names it
  reads are added as query parameters of those actions; without the file nothing is added.

Only JSON is published as the body media type.

## Response rules

Rules are tried **in this order; the first match wins**. Each matches the action name as described
in [How names are matched](#how-names-are-matched). The function is
`OpenApiGenerator._add_path_to_spec`.

| # | Trigger (word starts with) | Response |
|---|----------------------------|----------|
| 1 | `start`, `stop`, `restart` | `{"response": string}`, `response` required |
| 2 | `reconfigure` | `{"status": "ok" or "failed"}`, `status` required |
| 3 | `status` (also at the end of an all-lowercase name) | `{"status": enum, "widget": object}`; `status` is required only when the name contains `widget` |
| 4 | the primary method is GET and the name has `arp`, `ndp`, `log`, `leases`, `sessions`, `states` or `routes` | array of free-form objects |
| 5 | `isenabled` | `{"enabled": "0" or "1"}` (a string) |
| 6 | `stats`, `info`, `overview`, `summary` (also at the end) | free-form object |
| 7 | `apply`, `flush`, `revert`, `savepoint`, `rollback`, `upload`, `generate`, `kill`, `disconnect`, `connect` | `StatusResponse` |
| 8 | `export`, `download`, `rawdump`, `dump`, `providers`, `accounts`, `templates` | free-form object |
| 9 | `list`, `aliases`, `countries`, `groups`, `users`, `categories` | see below |
| 10 | the controller has a model | see below |
| 11 | no model | see below |

Rules 1 to 3 are not tied to a base class: they match the name on any controller. Rule 4
applies only when the action's primary method is GET.

**Rule 9.** An action named exactly `list` on a controller with a model returns the paginated
search schema (`{ItemSchema}Search`, below). Any other match, or no model, returns a free-form
object.

**Rule 10, with a model.** What the PHP calls (`kind`) decides first; the name only when the PHP
calls none of the four base methods.

| Action | Response | Request body |
|--------|----------|--------------|
| calls `searchBase`, or the name has the word `search` or `find`, or ends with the word `item` (but is not a `get`, `add`, `set`, `del`, `toggle`, `update` or `remove` action) | `{ItemSchema}Search` | none |
| calls `getBase`, or the name has the word `get` | `{"<response key>": {ItemSchema}}` | none |
| calls `addBase` or `setBase`, or the name has `add`, `set`, `del`, `toggle` or `update` | `StatusResponse` | for `add`, `set`, `update` only: `{"<body key>": {ItemSchema}}` |

An action that matches none of these has no response `content`; `remove` is one (it is a mutation
only on a controller without a model). `{ItemSchema}` is the item the PHP names, else the whole model. The search schema is
`current`, `rowCount` and `total` (integers) and `rows`, an array of `{ItemSchema}`; its name is
the row schema plus `Search`.

**Rule 11, no model.** `search`, `find` or an `*Item` name gets a generic paginated object
(`current`, `rowCount`, `total`, `rows` of objects); `get` gets a free-form object; `add`, `set`,
`update`, `delete`, `remove`, `del` or `toggle` gets `StatusResponse`; a request body for `add`,
`set` or `update` is a free-form object. Anything else has no response `content`.

## Model fields

Model XML becomes a schema in `_parse_model_nodes`. The type comes from `TYPE_MAP`; OPNsense
serializes numbers and booleans as strings, and so does the spec.

| Field | Type | Notes |
|-------|------|-------|
| `IntegerField` | `string` | Integer value represented as a string |
| `TextField` | `string` | |
| `BooleanField` | `string` | enum `"0"`, `"1"` |
| `NetworkField` | `string` | format `ipv4` |
| `OptionField` | `string` | enum, see below |
| `AuthGroupField` | `string` | behaves like `OptionField` |
| `CharonLogLevelField` | `string` | behaves like `OptionField` |
| `ModelRelationField` | `string` | UUID reference |
| `CSVListField` | `string` | comma-separated values |
| `CertificateField` | `string` | |
| `EmailField` | `string` | format `email` |
| `ArrayField` | `array` | items are the child nodes as an object |
| `InterfaceField` | `object` | map of interface ids to `{value, selected}` |

A type not in the table is `string`. A node with no `type` attribute and children is an object.

**Options.** For `OptionField`, `AuthGroupField` and `CharonLogLevelField` the enum is the inline
`OptionValues` tags plus the values of an external `Source`
(`OPNsense.Firewall.ProtocolTypes` is read from
`models/OPNsense/Firewall/FieldTypes/ProtocolTypes.xml`, else
`models/OPNsense/Firewall/ProtocolTypes.xml`). With values the property is a `oneOf` of the
`OptionFieldObject` map (what a read returns), the string enum (what a write sends) and an empty
list; with none it is the map alone. A field with `AsList` or `Multiple` set to `Y` is the same
`oneOf` with a comma-separated string.

## Adding a rule

1. Read the PHP of the endpoints the rule is for, in the source under `tmp/opnsense_source/`.
2. Decide the precedence. A name rule goes into `_add_path_to_spec` as one more `elif has(...)`
   branch; it shadows every rule below it, so put it above only the rules it must beat. Add the
   keyword to the table above.
3. Prefer a fact from the PHP (a new field on `ApiEndpoint`, read in the parser) over a new name
   keyword.
4. Pin the rule in `tests/test_openapi_generator_golden.py`. A name keyword gets an endpoint in the
   `_controllers` helper; a fact read from the PHP gets an action in the controllers under
   `tests/fixtures/generator_golden/source/`. Rewrite the golden files with
   `OPNSENSE_UPDATE_GOLDEN=1 uv run pytest tests/test_openapi_generator_golden.py` (the tests skip
   after rewriting, and fail in CI), and review the diff of `expected.json` and
   `expected_parsed.json` against the code and the PHP.
5. Regenerate every committed spec
   ([ADR-0005](../decisions/0005-every-generated-spec-is-committed-and-shipped-and-regenerated-after-every-generator-fix.md)):
   `uv run doit code_specs_regenerate`.

To see why an action got a response, generate one version into `tmp/` and read its operation, or
call `ControllerParser.parse_directory` and print the `ApiEndpoint` fields named above.

## Further reading

- [Architecture](architecture.md)
- [OPNsense MVC documentation](https://docs.opnsense.org/development/backend.html)
