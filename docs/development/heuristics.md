---
title: Heuristic Schema Generation
description: How the generator infers response schemas when none are declared
audience:
  - contributors
tags:
  - heuristics
  - internals
  - generator
---

# Heuristic Schema Generation Guide

## Quick Reference

This document provides a quick reference for understanding and extending the heuristic-based response schema generation system.

## Pattern Matching Rules

### Priority Order (First Match Wins)

```
1. Service Actions      → {"response": string} or {"status": enum}
2. Boolean Queries      → {"enabled": boolean}
3. Statistics          → {additionalProperties: true}
4. Special Operations  → StatusResponse
5. Export/Query        → {additionalProperties: true}
6. List Operations     → Paginated or dynamic object
7. Model-Based         → Model schemas (search/get/add/set/del)
8. Fallback           → Generic schemas
```

### How Names Are Matched

A trigger below matches a **word** of the action name, not a stretch of letters inside one. The
name is split into camel-case and snake-case words (`toggleRuleset` is `toggle` and `ruleset`),
and a keyword matches when a word starts with it, or two neighbouring words together do
(`rawDump` for `rawdump`, `isEnabled` for `isenabled`). So `reset` is not a `set`, `toggleRuleset`
takes no request body, `saveWidgets` is not a `get` and `updateBlocklist` is not a `list`. An
all-lowercase name cannot be split, so a keyword that starts it counts (`setconfig`), and for the
noun keywords (`status`, `log`, `info`, ...) one at its end does too (`upgradestatus`). The same
rule decides the method guess ([HTTP Method](#http-method)). The helper is
`opnsense_openapi.utils.name_has_word`.

## Pattern Catalog

### 1. Service Control Actions

**Triggers**: `start`, `stop`, `restart`, `reconfigure`, `status`

**From**: `ApiMutableServiceControllerBase` inherited methods, which the parser merges into each
subclass by resolving the `extends` chain (see
[Architecture](architecture.md))

| Action | Response | Required Fields |
|--------|----------|----------------|
| `start`, `stop`, `restart` | `{"response": "string"}` | `response` |
| `reconfigure` | `{"status": "ok"\|"failed"}` | `status` |
| `status` | `{"status": enum, "widget": object}` | `status` |

**Examples**:
- `/api/openvpn/service/startService` → `{"response": "..."}`
- `/api/unbound/service/reconfigure` → `{"status": "ok"}`
- `/api/nginx/service/status` → `{"status": "running"}`

**Code Location**: Line 261-300 in `openapi_generator.py`

### 2. Boolean Query Patterns

**Triggers**: `isenabled` (case-insensitive, ignores underscores)

**Response**:
```json
{
  "type": "object",
  "properties": {
    "enabled": {"type": "boolean"}
  }
}
```

**Examples**:
- `/api/firewall/filter/isEnabled`
- `/api/dhcpv4/service/is_enabled`

**Code Location**: Line 301-313

### 3. Statistics & Information

**Triggers**: `stats`, `info`, `overview`, `summary`

**Response**:
```json
{
  "type": "object",
  "additionalProperties": true,
  "description": "Statistics or information object"
}
```

**Examples**:
- `/api/diagnostics/interface/getInterfaceStatistics`
- `/api/system/info/overview`

**Code Location**: Line 314-325

### 4. Special Operations

**Triggers**: `apply`, `flush`, `revert`, `savepoint`, `rollback`, `upload`, `generate`, `kill`, `disconnect`, `connect`

**Response**: `StatusResponse` reference, under `schema` of the `application/json` media type

```json
{
  "schema": {"$ref": "#/components/schemas/StatusResponse"}
}
```

**StatusResponse Definition**:
```json
{
  "type": "object",
  "properties": {
    "result": {"type": "string", "example": "saved"},
    "validations": {"type": "object"}
  }
}
```

**Examples**:
- `/api/firewall/filter/apply`
- `/api/captiveportal/session/killSession/{uuid}`
- `/api/openvpn/instances/genKey`

**Code Location**: Line 326-331

### 5. Export & Query Operations

**Triggers**: `export`, `download`, `rawdump`, `dump`, `providers`, `accounts`, `templates`

**Response**:
```json
{
  "type": "object",
  "additionalProperties": true,
  "description": "Export data or file content"
}
```

**Examples**:
- `/api/firewall/alias/export`
- `/api/openvpn/export/providers`
- `/api/diagnostics/log/download`

**Code Location**: Line 332-343

### 6. List Operations

**Triggers**: `list`, `aliases`, `countries`, `groups`, `users`, `categories`

**With Model**:
```json
{
  "schema": {"$ref": "#/components/schemas/{ModelName}Search"}
}
```

**Without Model**:
```json
{
  "type": "object",
  "additionalProperties": true,
  "description": "Object with dynamic keys or array of items"
}
```

**Examples**:
- `/api/firewall/alias_util/aliases` → Dynamic object
- `/api/system/users/list` (with model) → Paginated
- `/api/diagnostics/interface/listCountries` → Dynamic object

**Code Location**: Line 344-363

### 7. Model-Based Patterns

**Requires**: an XML model file. It is the file of the model class the controller declares
with `$internalModelClass` (`OPNsense\IPsec\Swanctl` is `models/OPNsense/IPsec/Swanctl.xml`),
and only a controller that declares none uses `models/OPNsense/{Module}/{Controller}.xml`. The
module's own file (`{Module}.xml`) is used only by a controller that extends a model base class.
A declared class with no file gets no model, and the name is not tried
([Body key, model and item](#body-key-model-and-item)). Controllers that declare the same class
share one schema, named after the class (`OPNsenseIPsecSwanctl`).

#### Search & Find

**Triggers**: the action calls `searchBase`, or its name has the word `search` or `find`, or ends with the word `item` (e.g., `searchItem`), except `get`, `add`, `set`, `del`, `toggle`, `update` and `remove` actions such as `getItem` and `addItem`

**Response**:
```json
{
  "schema": {"$ref": "#/components/schemas/{ModelName}Search"}
}
```

**Search Schema Structure**:
```json
{
  "type": "object",
  "properties": {
    "current": {"type": "integer", "example": 1},
    "rowCount": {"type": "integer", "example": 10},
    "total": {"type": "integer", "example": 50},
    "rows": {
      "type": "array",
      "items": {"$ref": "#/components/schemas/{ItemSchema}"}
    }
  }
}
```

`{ItemSchema}` is the item `searchBase` names (`OPNsenseCronCronJobsJob` for
`searchBase("jobs.job", ...)`), and the response is `{ItemSchema}Search`. A path that does not
resolve in the model falls back to the whole model (`{ModelName}` and `{ModelName}Search`).

**Examples**:
- `/api/firewall/alias/search`
- `/api/firewall/filter/searchItem`
- `/api/ids/settings/findRule`

**Code Location**: Line 364-374

#### Get Operations

**Triggers**: the action calls `getBase`, or `get` is a word of the action name

**Response**:
```json
{
  "type": "object",
  "properties": {
    "{response_key}": {
      "$ref": "#/components/schemas/{ItemSchema}"
    }
  }
}
```

`{response_key}` is the first argument of `getBase` (`job` for
`getBase("job", "jobs.job", $uuid)`), else `$internalModelName`, else the lower-case controller
name. `{ItemSchema}` is the item the second argument names, else the whole model. A `getItem`
action returns one item; it is not a search.

**Example**:
```
Action: /api/firewall/alias/get/{uuid}
Response: {
  "alias": {
    "name": "...",
    "type": "...",
    "enabled": "..."
  }
}
```

**Code Location**: Line 375-388

#### Mutation Operations

**Triggers**: `add`, `set`, `del`, `toggle`, `update`

**Response**: `StatusResponse`

**Request Body** (for add/set/update):
```json
{
  "type": "object",
  "properties": {
    "{body_key}": {
      "$ref": "#/components/schemas/{ItemSchema}"
    }
  }
}
```

`{body_key}` is the first argument of `addBase`/`setBase`, or `$internalModelName` for an action
that reads the whole model (the inherited `set`). Only when the PHP states neither is it the
lower-case controller name. `{ItemSchema}` is the item named by the second argument of
`addBase`/`setBase`, else the whole model.

**Examples**:
- `/api/firewall/alias/addItem` → POST with alias data, returns StatusResponse
- `/api/firewall/alias/setItem/{uuid}` → POST with alias data, returns StatusResponse
- `/api/firewall/alias/delItem/{uuid}` → POST, returns StatusResponse

**Code Location**: Line 389-407

### 8. Fallback Patterns (No Model)

When no model exists but action matches common patterns:

| Pattern | Response | Request Body |
|---------|----------|--------------|
| `search`, `find`, `*item` | Generic paginated | None |
| `get` | Generic object | None |
| `add`, `set`, `update`, `delete`, `remove`, `toggle` | StatusResponse | Generic object |

**Generic Paginated Response**:
```json
{
  "type": "object",
  "properties": {
    "current": {"type": "integer"},
    "rowCount": {"type": "integer"},
    "total": {"type": "integer"},
    "rows": {"type": "array", "items": {"type": "object"}}
  }
}
```

**Code Location**: Line 408-455

## Body key, model and item

Three more facts come from the PHP first and from a name only as a fallback
([ADR-0002](../decisions/0002-what-the-php-declares-comes-first-the-name-is-a-fallback.md)).

**Body key.** The parser follows an action's body, and the helpers and parent actions it calls,
for the first `addBase`/`setBase` call whose first argument is a string literal. That literal
is the key the firewall reads the body under (`addBase("job", "jobs.job")` reads `job`). An
action that reads `getPost(static::$internalModelName)`, such as the inherited `set`, reads the
controller's `$internalModelName`. Other `getPost("field")` reads are flat form fields and
state nothing. The parsed endpoint records the key in `body_key` and whether the PHP stated it
in `body_key_from_php`; false means the generator used the lower-case controller name.

**Model file.** `$internalModelClass` names the file. A declared class whose file does not
exist yields no model, and so does a class name that is not a plain namespace path.

**Item.** The second argument of `addBase`/`setBase`/`getBase`, and the first of `searchBase`,
is the dotted path of the item inside the model. The generator moves the node at that path
(the `items` of an `ArrayField`, or a container) into a schema of its own named after the model
and the path (`OPNsenseCronCronJobsJob`), and the model refers to it, so nothing is repeated.
Two paths that spell one name get `_2`, `_3`, in generation order. Paths are not resolved
through a node that is itself an item schema.

Some bodies look unusual and are still stated: `setGeoIP` of the firewall alias reads
`getPost('alias')['geoip']`, the `Priv` controller's `setItem` calls `parent::setAction()`, and the
cron `setJob` reads `getPost("job")`; all three are recorded (`alias`, `priv`, `job`), because the
literal is the model's own key or the parent reads `$internalModelName`.

What stays undetermined, and uses the controller-name fallback, is an action that passes a
variable as the key, or reads flat fields or `$_POST` (for example the IDS `setRule`), or reads a
key other than its model's (`setRulesetproperties`).

## Actions Served Through the Call Hook

The dispatcher gives a controller's `__call($name, $arguments)` hook every action the class does not
declare (`Mvc/Dispatcher.php`, `resolve()`), so declared methods alone do not list what a controller
serves. The parser reads the hook of a concrete API controller (its own or the nearest ancestor's)
with regular expressions, in three ways:

- **Alias hook.** `preg_replace('/Dot/', 'Forward', $method)` (Unbound `SettingsController`) answers
  each `...Dot...` action with the `...Forward...` action. The parser makes one action per declared
  `Forward` action (`searchDot` for `searchForward`), generated from the PHP mapping and not from a
  list, with the same parameters, methods and schemas. A name that does not map back to the declared
  one, or that a declared action already uses, gets none.
- **Name-parameter hook.** `$module = substr($name, 0, strlen($name) - 6)` plus
  `$scope = count($arguments) > 0 ? $arguments[0] : ""` (`Diagnostics/Api/LogController`) makes the
  action segment a value and each following URL segment an argument. The parser makes one action
  whose name is a path parameter: `/api/diagnostics/log/{module}/{scope}` and
  `.../{scope}/{action}`. An argument the code compares with literals (`$action == "clear"`) selects a
  sub-action: it and the ones after it are optional and the literals are named in its description.
  The methods come from the hook's request-method checks (both for the log API).
- **Anything else** (older versions, other shapes) is not listed. The controller is marked in the
  spec with the top-level extension `x-opnsense-dynamic-controllers`, a sorted list of
  `/api/<module>/<controller>` prefixes (absent when empty).

Strict mode sends a call to an action that is not in the spec when its controller is marked, with a
warning, instead of refusing it. A listed action called with an unaccepted method is still refused,
and `endpoint_exists` still answers only for listed endpoints. In 26.7.11 and 26.7.7 both hooks are
read and no controller is marked.

Actions are also found when declared without a visibility keyword (`function getOcspInfoDataAction`,
public by default). `private`, `protected` and `static` methods are skipped, as is a
declaration inside a comment or a string.

## Query Parameters and Form Fields

An action also reads named values from the request. The parser records every name passed as a
string literal first argument to `$this->request->get(...)` or `getQuery(...)` (query parameters) and
to `getPost(...)` (form fields), with the literal filter when there is one (`'int'` gives
`integer`, anything else `string`). It follows the helpers and parent actions the body calls, as
it does for the body key, so the names `searchRecordsetBase` reads (`current`, `rowCount`,
`searchPhrase`, `sort`) belong to every action that calls it. A name that is not a string literal,
and the wrapper key of a modelled body, is not recorded. `ApiEndpoint.query_parameters` and
`body_parameters` hold them.

The generator publishes them as optional values:

- `get`/`getQuery` names are query parameters (`"in": "query"`, `"required": false`) on every method
  and path of the action, after its path parameters. A name a path parameter already carries is not
  repeated.
- `getPost` names are properties of the request body of every non-GET operation, none of them
  required. An action with no body gets an object with them, and a free-form body keeps its
  `additionalProperties` and gains them. **A body modelled on the model (one wrapper key holding the
  item) is not changed.** A GET operation has no body.
- A search that goes through `searchBase` hands the request to `UIModelGrid::fetchBindRequest`, a
  library class. When `app/library/OPNsense/Base/UIModelGrid.php` sits next to the controllers
  directory, the names it reads with `$request->get` (`rowCount`, `current`, `sort`,
  `searchPhrase`) are added as query parameters of those actions; without the file nothing is added.
- The hook of a controller served through `__call` is read the same way (the log API's `severity`,
  `validFrom`, `offset`, `rowCount`, `current`).

Only JSON is published as the body media type, as for modelled bodies; the firewall reads the same
fields from a form.

## HTTP Method

The method of each action is decided before any response heuristic runs, and the PHP comes
first ([ADR-0002](../decisions/0002-what-the-php-declares-comes-first-the-name-is-a-fallback.md)).

1. **The PHP body.** The parser reads the request-method checks of the action:
    - `if ($this->request->isPost() ...) { work }` restricts the action to POST, and
      `isGet()` to GET. Statements that only prepare (a lock, `new Backend()`, a literal
      `$result = [...]`) or reject (`$this->response->setStatusCode(400)`) are not work.
    - An early `if (!$this->request->isPost()) { return [...]; }` restricts what follows it.
    - `isGet() || isPost()` accepts both.
    - Work outside any check makes the action accept both (`core/firmware/status`: POST adds
      a probe, GET does the rest).
    - A call to a helper (`$this->downloadRulesBase()`) or a parent action
      (`parent::setAction()`) whose own body is gated is gated the same way, even when the
      helper lives in a parent class.
2. **The action name,** when the body checks neither method. The name is GET if it starts
   with, or has a camel-case or snake-case word starting with, `get`, `list`, `export`,
   `show`, `fetch`, `info`, `overview` or `status`; an all-lowercase name also counts when it
   ends with one. Everything else is POST, so `saveWidgets` and `updateBlocklist` are POST.
   `search*` and `find*` actions with no check accept GET and POST.

`ApiEndpoint.method_from_php` records which of the two decided.

### Marking a guess

An action whose PHP checks no request method is served over GET and POST. The generator still
publishes one method, chosen from the name, and says so: each operation of such an action carries
`x-opnsense-inferred: true`. The marker is absent when the PHP stated the method, and absent when the
operation list already names both methods (`search*` and `find*` with no check, or a body that
accepts both).

`endpoint_exists` and strict mode accept either of GET and POST on a marked operation, and still
refuse the wrong method on an unmarked one (and any method other than GET and POST). A spec without
markers behaves as before. Strict-mode errors for a marked operation list `GET, POST` as allowed.

A request body wrapped under the controller's name because the PHP names no key (the fallback of
[Body key, model and item](#body-key-model-and-item)) carries a separate
`x-opnsense-inferred-body-key: true`, so a reader can tell it from a stated key. Strict mode ignores
it.

## Path Parameters

Path parameters are not inferred from the action name. They come from the parsed PHP
signature of each `*Action` method.

**Rules**:
- Each PHP parameter becomes one `/{name}` segment, in signature order.
- Trailing parameters with a PHP default are optional (`Mvc/Dispatcher.php` only rejects a
  request with fewer segments than non-optional parameters). One path is emitted per valid
  prefix length, always including the required-only path (the bare path when every
  parameter has a default).
- Operation IDs: the full-signature path keeps `{module}_{controller}_{action}`; each
  shorter variant gets `_p{k}`, where `k` is the number of path parameters in that variant
  (for example `Routing_Settings_getGateway_p0` for the bare path).
- Schema: a parameter named `uuid` is `{"type": "string", "format": "uuid"}`; every other
  parameter is `{"type": "string"}`. All path parameters are `required: true`.

**Examples**:

| PHP signature | Paths |
|---------------|-------|
| `installAction($pkg_name)` | `/api/core/firmware/install/{pkg_name}` |
| `getGatewayAction($uuid = null)` | `/api/routing/settings/getGateway`, `/api/routing/settings/getGateway/{uuid}` |
| `toggleAction($uuid, $enabled = null)` | `.../toggle/{uuid}`, `.../toggle/{uuid}/{enabled}` |
| `searchItemAction()` | `.../searchItem` |

**Code Location**: `OpenApiGenerator._add_path_to_spec` and `ControllerParser._parse_signature`

## Adding New Heuristics

### Step-by-Step Guide

#### 1. Identify the Pattern

Analyze OPNsense controllers to find common patterns:

```bash
# Find all actions with a specific pattern
grep -r "public function.*Action" tmp/opnsense_source/25.7.6/src/opnsense/mvc/app/controllers/ \
  | grep -i "validate" \
  | head -10
```

#### 2. Examine Response Structure

Look at actual PHP implementations:

```bash
# View a specific controller
cat tmp/opnsense_source/25.7.6/src/opnsense/mvc/app/controllers/OPNsense/Firewall/Api/AliasController.php
```

#### 3. Determine Priority

Choose where in the hierarchy:
- **Before Model-Based**: For generic patterns that override model behavior
- **After Model-Based**: For fallback patterns

#### 4. Add Pattern Detection

**File**: `src/opnsense_openapi/generator/openapi_generator.py`

**Location**: In `_add_path_to_spec` method

```python
# Add after line 343 (after DOWNLOAD/DUMP PATTERNS)
# Add before line 344 (before LIST PATTERNS)

# === VALIDATION PATTERNS ===
elif 'validate' in act_lower or 'check' in act_lower:
    # Validation endpoints return validation results
    response_schema["content"] = {
        "application/json": {
            "schema": {
                "type": "object",
                "properties": {
                    "valid": {"type": "boolean", "description": "Validation result"},
                    "errors": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Validation error messages"
                    }
                },
                "required": ["valid"]
            }
        }
    }
```

#### 5. Test the Pattern

```bash
# Regenerate spec
uv run opnsense-openapi generate 25.7.6

# Check if pattern is matched
python3 << 'EOF'
import json
with open('src/opnsense_openapi/specs/opnsense-25.7.6.json') as f:
    spec = json.load(f)

# Find validate endpoints
for path, methods in spec['paths'].items():
    if 'validate' in path.lower():
        has_schema = methods['post']['responses']['200'].get('content') is not None
        print(f"{'✅' if has_schema else '❌'} {path}")
EOF
```

#### 6. Update Tests

Any change to a heuristic changes the golden file `tests/fixtures/generator_golden/expected.json`,
which `tests/test_openapi_generator_golden.py` compares with the generator output byte for byte.
Regenerate it with `OPNSENSE_UPDATE_GOLDEN=1 uv run pytest tests/test_openapi_generator_golden.py`
(the test skips after rewriting), then review the `git diff` of `expected.json` against the code.
Add an endpoint to `_controllers()` in that test module for each new keyword.

Add test case to `tests/test_openapi_generator.py`:

```python
def test_validation_pattern() -> None:
    """Test validation pattern detection."""
    controller = ApiController(
        module="Test",
        controller="Validator",
        base_class="ApiControllerBase",
        endpoints=[
            ApiEndpoint(
                name="validateConfig",
                method="POST",
                description="Validate configuration",
                parameters=[]
            )
        ],
    )

    with TemporaryDirectory() as tmpdir:
        generator = OpenApiGenerator(Path(tmpdir))
        spec_path = generator.generate([controller], "24.7")

        with spec_path.open() as f:
            spec = json.load(f)

        path_op = spec["paths"]["/api/test/validator/validateConfig"]["post"]
        schema = path_op["responses"]["200"]["content"]["application/json"]["schema"]

        assert "valid" in schema["properties"]
        assert "errors" in schema["properties"]
```

#### 7. Document the Pattern

Add to this document's Pattern Catalog section.

### Example: Adding Stream/SSE Pattern

**1. Identify Pattern**:
```bash
grep -r "streamAction\|sseAction" tmp/opnsense_source/25.7.6/
```

**2. Examine Response**:
```php
public function streamAction()
{
    // SSE endpoint - returns text/event-stream
    return $this->streamResponse();
}
```

**3. Add Detection**:
```python
# === STREAM/SSE PATTERNS ===
elif 'stream' in act_lower or 'sse' in act_lower:
    # Streaming endpoints return event-stream
    response_schema["content"] = {
        "text/event-stream": {
            "schema": {
                "type": "string",
                "description": "Server-Sent Events stream"
            }
        }
    }
```

## Pattern Testing Checklist

When adding a new pattern, verify:

- [ ] Pattern matches intended endpoints
- [ ] Pattern doesn't override higher-priority patterns unintentionally
- [ ] Response schema matches actual API responses
- [ ] Request body schema (if applicable) is correct
- [ ] Path parameters match the PHP signature
- [ ] Test case added
- [ ] Documentation updated
- [ ] Coverage improvement verified

## Common Pitfalls

### 1. Pattern Too Broad

**Problem**: Pattern matches unintended endpoints

**Example**:
```python
# BAD: Matches everything with "get"
if 'get' in act_lower:
    # ...
```

**Solution**: Be more specific
```python
# GOOD: More restrictive
if act_lower.startswith('get') or act_lower == 'get':
    # ...
```

### 2. Wrong Priority Order

**Problem**: Lower priority pattern never matches

**Example**: Adding list pattern AFTER model-based patterns means `listUsers` with a model will match model pattern first.

**Solution**: Place specific patterns before generic ones.

### 3. Missing Edge Cases

**Problem**: Pattern works for singular but not plural

**Example**: `item` but not `items`

**Solution**: Test variations
```python
if act_lower.endswith('item') or act_lower.endswith('items'):
    # ...
```

### 4. Conflicting Patterns

**Problem**: Two patterns match the same endpoint

**Example**: `downloadStats` matches both "download" and "stats"

**Solution**: Order matters - first match wins. Place more specific pattern first.

## Debugging Heuristics

### Check Pattern Matching

```python
# Add debug logging in openapi_generator.py
import logging
logger = logging.getLogger(__name__)

# In _add_path_to_spec method
logger.debug(f"Processing {module}/{controller}/{action}")
logger.debug(f"Action (lower): {act_lower}")
logger.debug(f"Has model: {schema_name is not None}")
logger.debug(f"Path parameters: {path_parameters}")
```

Run with debug logging:
```bash
PYTHONLOG=DEBUG uv run opnsense-openapi generate 25.7.6 2>&1 | grep "Processing"
```

### Analyze Coverage Gaps

```python
# Find endpoints without schemas
import json

with open('src/opnsense_openapi/specs/opnsense-25.7.6.json') as f:
    spec = json.load(f)

missing = []
for path, methods in spec['paths'].items():
    if not methods['post']['responses']['200'].get('content'):
        action = path.split('/')[-1]
        missing.append((path, action))

# Group by action pattern
from collections import Counter
patterns = Counter(action for _, action in missing)
print("Top 10 unmatched patterns:")
for pattern, count in patterns.most_common(10):
    print(f"  {pattern}: {count}")
    # Show example paths
    examples = [path for path, act in missing if act == pattern][:2]
    for ex in examples:
        print(f"    {ex}")
```

### Verify Generated Schema

```bash
# Use swagger validator
npm install -g @apidevtools/swagger-cli

# Validate spec
swagger-cli validate src/opnsense_openapi/specs/opnsense-25.7.6.json
```

## Performance Considerations

### Pattern Matching Efficiency

Current implementation uses string matching which is O(n) for each pattern check.

**Optimization opportunity** (if needed):
```python
# Instead of multiple if/elif checks
if 'start' in act_lower or 'stop' in act_lower:
    # ...

# Use set lookup (O(1))
SERVICE_ACTIONS = {'start', 'stop', 'restart', 'status'}
if any(action in act_lower for action in SERVICE_ACTIONS):
    # ...
```

### Memory Usage

Each endpoint creates schema dictionaries. For large specs (>1000 endpoints), consider:

1. **Schema Reuse**: Use `$ref` to common schemas
2. **Lazy Loading**: Generate schemas on-demand
3. **Compression**: Minify JSON output

## Statistics & Metrics

### Coverage by Pattern (v25.7.6)

```python
# Calculate pattern distribution
import json
from collections import Counter

with open('src/opnsense_openapi/specs/opnsense-25.7.6.json') as f:
    spec = json.load(f)

patterns = []
for path, methods in spec['paths'].items():
    action = path.split('/')[-1].lower()

    # Categorize
    if any(x in action for x in ['start', 'stop', 'restart', 'status']):
        patterns.append('service')
    elif 'search' in action or 'find' in action:
        patterns.append('search')
    elif 'get' in action:
        patterns.append('get')
    elif any(x in action for x in ['add', 'set', 'update']):
        patterns.append('mutation')
    elif any(x in action for x in ['list', 'export']):
        patterns.append('list/export')
    else:
        patterns.append('other')

dist = Counter(patterns)
print("Pattern Distribution:")
for pattern, count in dist.most_common():
    print(f"  {pattern}: {count} ({count/len(patterns)*100:.1f}%)")
```

### Coverage Trends

Track coverage improvements over time:

```bash
# v24.7.12: 42.3% (295/697)
# v25.1.12: 67.8% (473/697)
# v25.7.6:  88.2% (615/697)
```

## Further Reading

- [Full Architecture Documentation](./architecture.md)
- [OPNsense MVC Documentation](https://docs.opnsense.org/development/backend.html)
- [OpenAPI Specification](https://swagger.io/specification/)
