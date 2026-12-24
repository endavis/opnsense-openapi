---
title: Architecture
description: How the OPNsense OpenAPI generator parses and emits clients
audience:
  - contributors
tags:
  - architecture
  - internals
  - parser
  - generator
---

# Architecture Documentation

## Overview

The OPNsense API Generator is a lightweight Python tool that automatically generates OpenAPI specifications and Python client code for OPNsense API endpoints. It uses a two-phase approach:

1. **PHP Controller Parsing** - Discovers API endpoints by analyzing PHP controller files
2. **Heuristic Schema Generation** - Infers response schemas using pattern-based heuristics

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         CLI (cli.py)                             │
│  Commands: generate <version>, download <version>                │
└───────────────────┬─────────────────────────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────────────────────────┐
│              Source Downloader (source_downloader.py)            │
│  - Clones OPNsense core repository                              │
│  - Checks out specific version tag                               │
│  - Caches in tmp/opnsense_source/<version>/ (clone, then rename)│
└───────────────────┬─────────────────────────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────────────────────────┐
│            Controller Parser (controller_parser.py)              │
│  - Scans */Api/*Controller.php files                            │
│  - Extracts endpoint names, methods, descriptions               │
│  - Outputs: List[ApiController]                                 │
└───────────────────┬─────────────────────────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────────────────────────┐
│          OpenAPI Generator (openapi_generator.py)                │
│  ┌────────────────────────────────────────────────────────┐    │
│  │ 1. XML Model Parsing (inline)                          │    │
│  │    - Parses model XML files                            │    │
│  │    - Extracts field types and enums                    │    │
│  └────────────────────────────────────────────────────────┘    │
│  ┌────────────────────────────────────────────────────────┐    │
│  │ 2. Heuristic Schema Inference                          │    │
│  │    - Pattern matching on action names                  │    │
│  │    - Path parameters from PHP signatures               │    │
│  │    - Fallback schemas for common operations            │    │
│  └────────────────────────────────────────────────────────┘    │
│  Output: OpenAPI 3.0.3 JSON specification                       │
└───────────────────┬─────────────────────────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────────────────────────┐
│              Code Generator (openapi_generator.py)              │
│  - Generates Python client code from OpenAPI spec               │
│  - Creates method stubs for each endpoint                       │
└─────────────────────────────────────────────────────────────────┘
```

## Phase 1: Controller Parsing

### Purpose
Discover all API endpoints by parsing PHP controller files in the OPNsense source code.

### Controller Parser (`controller_parser.py`)

**Location**: `src/opnsense_openapi/parser/controller_parser.py`

**What it does:**
1. Scans directories matching pattern: `*/Api/*Controller.php`
2. Extracts endpoint information from PHP action methods
3. Identifies module, controller, and base class
4. Parses PHPDoc comments for descriptions

**Controller Structure:**
```python
@dataclass
class ApiEndpoint:
    name: str           # e.g., "searchAction" -> "search"
    method: str         # HTTP method (POST for most)
    description: str    # From PHPDoc @return or method doc
    parameters: list[str]  # Extracted from method signature, in order
    optional_parameters: list[str]  # Trailing parameters with a PHP default
    methods: list[str]  # all accepted methods; the PHP's isPost()/isGet() checks decide
    method_from_php: bool  # True when the PHP body stated the method, False for a name guess

@dataclass
class ApiController:
    module: str         # e.g., "Firewall"
    controller: str     # e.g., "AliasController" -> "Alias"
    base_class: str     # Parent class name
    endpoints: list[ApiEndpoint]
    model_class: str | None  # Associated model if any
    model_name: str | None   # From $internalModelName, inherited from the nearest declaring class
    is_abstract: bool        # True for abstract bases; `parse_directory` never returns these
    namespace: str           # Full PHP namespace, e.g. "OPNsense\\Firewall\\Api"
```

**Inheritance resolution:** `ControllerParser.parse_directory` works in two passes. Pass 1
indexes every `*.php` class under the controllers root (including `Base/`), recording its
parent, `use` imports, own `*Action` endpoints and model properties. Pass 2 emits each concrete
(non-abstract) `Api/*Controller` with its own actions first, then each ancestor's, nearest
first. A name already present is skipped (case-insensitive), so a subclass override wins. Model
properties come from the nearest class that declares them. Abstract classes and `Base/` classes
are never emitted. A parent that cannot be found logs one warning per missing class and the
walk stops with the actions merged so far (`OPNsense\Mvc\Controller` ends the chain silently).

**Example PHP Controller:**
```php
<?php
namespace OPNsense\Firewall\Api;

class AliasController extends ApiMutableModelControllerBase
{
    /**
     * Search aliases
     * @return array
     */
    public function searchAction()
    {
        return $this->searchBase("alias");
    }

    public function getAction($uuid = null)
    {
        return $this->getBase("alias", $uuid);
    }
}
```

**Parsed Output:**
```python
ApiController(
    module="Firewall",
    controller="Alias",
    base_class="ApiMutableModelControllerBase",
    endpoints=[
        ApiEndpoint(name="search", method="POST", description="Search aliases", parameters=[]),
        ApiEndpoint(name="get", method="POST", description="", parameters=["uuid"],
                    optional_parameters=["uuid"])
    ],
    model_class="Alias"
)
```

## Phase 2: Heuristic Schema Generation

### Purpose
Generate accurate OpenAPI response schemas without analyzing PHP code directly.

### OpenAPI Generator (`openapi_generator.py`)

**Location**: `src/opnsense_openapi/generator/openapi_generator.py`

The generator uses pattern-based heuristics to infer response schemas based on:
- Action name patterns (e.g., "search", "get", "add")
- Base class type (ApiMutableModelControllerBase vs ApiMutableServiceControllerBase)
- Presence of model XML files
- Naming conventions

### Schema Generation Flow

```
For each endpoint:
    1. Parse associated XML model (if exists)
    2. Check action name against pattern hierarchy
    3. Build path(s) from the PHP signature parameters
    4. Select appropriate response schema
    5. Generate request body (if mutation operation)
```

### Heuristic Pattern Hierarchy

The generator checks patterns in this order (first match wins):

#### 1. Service Action Patterns (Highest Priority)
**Pattern**: Action name contains service control keywords
**Base Class**: `ApiMutableServiceControllerBase`

| Pattern | Response Schema | Description |
|---------|----------------|-------------|
| `start`, `stop`, `restart` | `{"response": string}` | Service control commands |
| `reconfigure` | `{"status": "ok"\|"failed"}` | Service reconfiguration |
| `status` | `{"status": enum, "widget": object}` | Service status query |

**Example:**
```
Action: startService
Response: {"response": "string", "description": "Service start response output"}
```

#### 2. Boolean Query Patterns
**Pattern**: `isEnabled` (case-insensitive)

```json
{
  "type": "object",
  "properties": {
    "enabled": {"type": "boolean"}
  }
}
```

#### 3. Statistics/Info Patterns
**Pattern**: `stats`, `info`, `overview`, `summary`

```json
{
  "type": "object",
  "additionalProperties": true,
  "description": "Statistics or information object"
}
```

#### 4. Special Operations
**Pattern**: `apply`, `flush`, `revert`, `savepoint`, `rollback`, `upload`, `generate`, `kill`, `disconnect`, `connect`

```json
{
  "$ref": "#/components/schemas/StatusResponse"
}
```

**StatusResponse Schema:**
```json
{
  "type": "object",
  "properties": {
    "result": {"type": "string", "example": "saved"},
    "validations": {"type": "object"}
  }
}
```

#### 5. Export/Query Patterns
**Pattern**: `export`, `download`, `dump`, `providers`, `accounts`, `templates`

```json
{
  "type": "object",
  "additionalProperties": true,
  "description": "Export data or file content"
}
```

#### 6. List Patterns
**Pattern**: `list`, `aliases`, `countries`, `groups`, `users`, `categories`

**With Model:**
```json
{
  "$ref": "#/components/schemas/{ModelName}Search"
}
```

**Without Model:**
```json
{
  "type": "object",
  "additionalProperties": true,
  "description": "Object with dynamic keys or array of items"
}
```

#### 7. Model-Based Patterns (With XML Model)

| Pattern | Response Schema | Request Body |
|---------|----------------|--------------|
| `search`, `find`, `*Item` | Paginated response with model | None |
| `get` | Single object wrapped in controller name | None |
| `add`, `set`, `update`, `delete`, `toggle` | StatusResponse | Model object |

**Paginated Response:**
```json
{
  "type": "object",
  "properties": {
    "current": {"type": "integer"},
    "rowCount": {"type": "integer"},
    "total": {"type": "integer"},
    "rows": {
      "type": "array",
      "items": {"$ref": "#/components/schemas/{ModelName}"}
    }
  }
}
```

**Get Response:**
```json
{
  "type": "object",
  "properties": {
    "{controller_name}": {"$ref": "#/components/schemas/{ModelName}"}
  }
}
```

#### 8. Fallback Patterns (No Model)

When no model exists, generic schemas are provided:

| Pattern | Response Schema |
|---------|----------------|
| `search`, `find`, `*Item` | Generic paginated response |
| `get` | Generic object with additionalProperties |
| `add`, `set`, `update`, `delete`, `remove`, `toggle` | StatusResponse |

### Path Parameters

Path segments come from the PHP signature, not a name heuristic: each parameter becomes one
`/{name}` segment in order. Trailing defaulted parameters are optional, so one path is
emitted per valid prefix length. A parameter named `uuid` gets `format: uuid`. The
full-signature path keeps the base operation ID; shorter variants add `_p{k}`. See
[Heuristics - Path Parameters](heuristics.md#path-parameters).

**Examples:**
- `getAction($uuid = null)` → `/api/firewall/alias/get` and `/api/firewall/alias/get/{uuid}`
- `installAction($pkg_name)` → `/api/core/firmware/install/{pkg_name}`
- `searchItemAction()` → `/api/firewall/alias/searchItem`

## XML Model Parsing

### Purpose
Extract field definitions and enums from OPNsense model XML files.

### Model Structure

**Location**: `src/opnsense/mvc/app/models/OPNsense/{Module}/{Model}.xml`

**Example Model XML:**
```xml
<?xml version="1.0"?>
<model>
    <mount>//OPNsense/Firewall/Alias</mount>
    <description>Firewall Alias</description>
    <items>
        <aliases>
            <alias type="ArrayField">
                <name type="TextField" required="Y"/>
                <type type="OptionField">
                    <OptionValues>
                        <host>Host</host>
                        <network>Network</network>
                        <port>Port</port>
                    </OptionValues>
                </type>
                <enabled type="BooleanField"/>
                <proto type="OptionField">
                    <Source>OPNsense.Firewall.ProtocolTypes</Source>
                </proto>
            </alias>
        </aliases>
    </items>
</model>
```

**Generated Schema:**
```json
{
  "type": "object",
  "properties": {
    "name": {"type": "string"},
    "type": {
      "type": "string",
      "enum": ["host", "network", "port"]
    },
    "enabled": {"type": "boolean"},
    "proto": {
      "type": "string",
      "enum": ["tcp", "udp", "icmp"]
    }
  }
}
```

### Type Mappings

| OPNsense Type | JSON Schema Type | Notes |
|---------------|------------------|-------|
| `TextField` | `{"type": "string"}` | Basic text field |
| `IntegerField` | `{"type": "integer"}` | Numeric field |
| `BooleanField` | `{"type": "boolean"}` | True/false field |
| `OptionField` | `{"type": "string", "enum": [...]}` | Dropdown with options |
| `NetworkField` | `{"type": "string", "format": "ipv4"}` | IP address |
| `EmailField` | `{"type": "string", "format": "email"}` | Email address |
| `CSVListField` | `{"type": "string"}` | Comma-separated values |
| `ModelRelationField` | `{"type": "string"}` | UUID reference |
| `CertificateField` | `{"type": "string"}` | Certificate data |

### Enum Resolution

**Inline Enums:**
```xml
<type type="OptionField">
    <OptionValues>
        <host>Host</host>
        <network>Network</network>
    </OptionValues>
</type>
```

**External Source:**
```xml
<proto type="OptionField">
    <Source>OPNsense.Firewall.ProtocolTypes</Source>
</proto>
```

Resolution searches:
1. `models/OPNsense/Firewall/FieldTypes/ProtocolTypes.xml`
2. `models/OPNsense/Firewall/ProtocolTypes.xml`

## Coverage Statistics

### Current Coverage (v25.7.6)

**Total Endpoints**: 697
**With Response Schemas**: 615 (88.2%)
**Missing Schemas**: 82 (11.8%)

### Coverage by Pattern Type

| Pattern Type | Endpoints | Coverage |
|--------------|-----------|----------|
| Service Actions | ~50 | 100% |
| Model-based CRUD | ~300 | 95% |
| List/Export | ~80 | 90% |
| Special Operations | ~60 | 100% |
| Boolean Queries | ~10 | 100% |
| Statistics | ~15 | 100% |
| Other | ~182 | 50% |

### Remaining Unmatched Patterns

Common unmatched patterns (82 endpoints):
- `remove` (3) - Delete variation not covered
- `check` (2) - Validation endpoints
- `stream` (2) - Streaming/SSE endpoints
- `log` (2) - Log retrieval endpoints
- `reboot` (2) - System control
- One-off custom actions (~71)

## Usage Examples

### Basic Generation

```bash
# Generate OpenAPI spec for version 25.7.6
uv run opnsense-openapi generate 25.7.6

# Output: src/opnsense_openapi/specs/opnsense-25.7.6.json
```

### Regenerating All Committed Specs

To rebuild every spec under `src/opnsense_openapi/specs/` against the current
generator (e.g. after a generator fix), run the maintainer task:

```bash
uv run doit code_specs_regenerate                      # every bundled version
uv run doit code_specs_regenerate -v 26.7.11 -v 26.7.7  # chosen versions
uv run doit code_specs_regenerate --jobs 2             # versions in parallel (default 3)
```

Each version is generated into a scratch directory and moved over its spec only on
success, so a failed version keeps its committed spec. The other versions still run, a
summary lists the failures, and the task exits non-zero if any failed. A source clone the
task created is deleted after use; source already in `tmp/opnsense_source` is kept.

Every generator or parser change that can alter output is followed by this full
regeneration; see
[ADR-0005](../decisions/0005-every-generated-spec-is-committed-and-shipped-and-regenerated-after-every-generator-fix.md).

### Checking that the Committed Specs Are Current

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

### Programmatic Usage

```python
from pathlib import Path
from opnsense_openapi.parser import ControllerParser
from opnsense_openapi.generator.openapi_generator import OpenApiGenerator

# Parse controllers
parser = ControllerParser()
controllers = parser.parse_controllers_directory(
    Path("tmp/opnsense_source/25.7.6/src/opnsense/mvc/app/controllers")
)

# Generate OpenAPI spec
generator = OpenApiGenerator(Path("output"))
spec_path = generator.generate(
    controllers,
    version="25.7.6",
    models_dir=Path("tmp/opnsense_source/25.7.6/src/opnsense/mvc/app/models")
)

print(f"Generated: {spec_path}")
```

### Understanding Generated Paths

**Example Endpoint**: `Firewall/Alias/getItem` (`getItemAction($uuid = null)`)

**Generated Paths**: `/api/firewall/alias/getItem` (operation ID `..._p0`) and `/api/firewall/alias/getItem/{uuid}` (shown below)

**OpenAPI Operation:**
```json
{
  "post": {
    "tags": ["Firewall"],
    "summary": "getItem",
    "operationId": "Firewall_Alias_getItem",
    "parameters": [
      {
        "name": "uuid",
        "in": "path",
        "required": true,
        "schema": {"type": "string", "format": "uuid"}
      }
    ],
    "responses": {
      "200": {
        "content": {
          "application/json": {
            "schema": {
              "$ref": "#/components/schemas/OPNsenseFirewallAliasSearch"
            }
          }
        }
      }
    }
  }
}
```

## Design Decisions

The parser reads PHP with regular expressions and brace matching, not a PHP parser; see
[ADR-0004](../decisions/0004-the-php-is-parsed-with-regular-expressions-not-a-php-parser.md).

### Why Heuristics Instead of PHP Analysis?

**Previous Approach (Removed):**
- ❌ Parsed PHP method bodies with regex
- ❌ Traced variable assignments
- ❌ Resolved method calls recursively
- ❌ Complex, fragile, slow
- ❌ Limited accuracy (~60%)

**Current Approach (Heuristics):**
- ✅ Pattern matching on action names
- ✅ Leverages OPNsense naming conventions
- ✅ Simple, fast, maintainable
- ✅ High accuracy (88.2%)
- ✅ Easy to extend with new patterns

### Why Mostly POST Methods?

OPNsense API uses POST for most operations, but the method is decided from the PHP first: an action whose body acts only under `isGet()` is GET, one that acts only under `isPost()` is POST, and one that does work either way accepts both (`methods == ["GET", "POST"]`, and the generator emits both operations on the same path). Only when the body checks neither does the action name decide, and then only `get`/`list`/`export`/... as whole words make it GET. `search*` and `find*` with no check accept both. The primary operation keeps its `operationId`; the other gets a `_get` or `_post` suffix (for example `Firewall_Alias_searchItem_get`). See [Heuristic Schema Generation: HTTP Method](heuristics.md#http-method) and ADR-0002 (#172, #269).

### Why Generic Schemas for Unknown Patterns?

When a pattern doesn't match any heuristic and no model exists, we provide:
- `{"type": "object", "additionalProperties": true}` for reads
- `StatusResponse` for mutations

This ensures the API spec is complete and usable, even if not perfectly detailed.

## Extending the Heuristics

### Adding a New Pattern

1. **Identify the pattern** in actual OPNsense controllers
2. **Determine the response structure** by examining PHP code
3. **Add pattern detection** in `openapi_generator.py`

**Example: Adding `validate` pattern**

```python
# In _add_path_to_spec method, after service actions
elif 'validate' in act_lower:
    # validate endpoints return validation results
    response_schema["content"] = {
        "application/json": {
            "schema": {
                "type": "object",
                "properties": {
                    "valid": {"type": "boolean"},
                    "errors": {
                        "type": "array",
                        "items": {"type": "string"}
                    }
                }
            }
        }
    }
```

### Priority Ordering

Add new patterns in the appropriate priority level:
1. **Highest**: Service actions (start/stop/status)
2. **High**: Boolean queries, special operations
3. **Medium**: Export, list, statistics
4. **Low**: Model-based patterns
5. **Lowest**: Fallback patterns

## Testing

### Unit Tests

**Location**: `tests/test_openapi_generator.py`

**Coverage:**
- Basic spec generation
- Security scheme inclusion
- Model directory integration
- Output directory creation
- Controller parsing integration

**Run tests:**
```bash
uv run pytest tests/test_openapi_generator.py -v
```

### Integration Testing

**Manual verification:**
```bash
# Generate spec
uv run opnsense-openapi generate 25.7.6

# Check coverage
python3 << 'EOF'
import json
with open('src/opnsense_openapi/specs/opnsense-25.7.6.json') as f:
    spec = json.load(f)
total = len(spec['paths'])
with_schema = sum(1 for p in spec['paths'].values()
                  if p['post']['responses']['200'].get('content'))
print(f"Coverage: {with_schema}/{total} ({with_schema/total*100:.1f}%)")
EOF
```

### Spec Path Routing Lint

A structural lint in `tests/test_spec_path_routing.py` verifies that every
`/api/{module}/{controller}/{action}` path in the latest committed spec
reverse-maps to a real `*Controller.php` file in the matching OPNsense
source archive. See [Spec Path Routing Lint](spec-path-routing.md#spec-path-routing-lint)
in the CI/CD Testing Guide for details.

## Performance

### Benchmarks

**Generation Time** (25.7.6 with 697 endpoints):
- Controller parsing: ~0.5s
- XML model parsing: ~1.0s
- Schema generation: ~0.3s
- **Total**: ~1.8s

**Cache Benefits**:
- First run (with download): ~30s
- Subsequent runs (cached): ~2s
- 15x speedup with caching

### Memory Usage

- Peak memory: ~50 MB
- Cached source size: ~200 MB per version
- Generated spec size: ~600-900 KB

## Future Improvements

### Potential Enhancements

1. **ML-based Pattern Detection**
   - Train model on existing endpoints
   - Predict schemas for unknown patterns
   - Auto-suggest new heuristic rules

2. **Runtime API Introspection**
   - Query live OPNsense instance
   - Capture actual responses
   - Validate generated schemas

3. **Schema Validation**
   - Compare generated spec against real API
   - Report discrepancies
   - Suggest corrections

4. **Coverage Analysis**
   - Identify common unmatched patterns
   - Prioritize heuristic additions
   - Track coverage over versions

## Troubleshooting

### Common Issues

**Issue**: Schema generation shows low coverage

**Solution**: Check if new patterns emerged in latest OPNsense version
```bash
# Find unmatched patterns
python3 << 'EOF'
import json
with open('src/opnsense_openapi/specs/opnsense-25.7.6.json') as f:
    spec = json.load(f)
missing = {}
for path in spec['paths'].values():
    if not path['post']['responses']['200'].get('content'):
        action = path['post']['operationId'].split('_')[-1]
        missing[action] = missing.get(action, 0) + 1
print("Top unmatched patterns:")
for action, count in sorted(missing.items(), key=lambda x: x[1], reverse=True)[:10]:
    print(f"  {action}: {count}")
EOF
```

**Issue**: XML model not found

**Solution**: Check model naming conventions
- Model file must match controller name
- Located in `models/OPNsense/{Module}/{Controller}.xml`
- Fallback to `models/OPNsense/{Module}/{Module}.xml`

**Issue**: Enum values not resolved

**Solution**: Verify external source path
- Check `Source` tag in OptionField
- Ensure FieldTypes directory exists
- Verify XML file structure

## References

### Key Files

- **CLI**: `src/opnsense_openapi/cli.py`
- **Controller Parser**: `src/opnsense_openapi/parser/controller_parser.py`
- **OpenAPI Generator**: `src/opnsense_openapi/generator/openapi_generator.py`
- **Code Generator**: `src/opnsense_openapi/generator/openapi_generator.py`
- **Source Downloader**: `src/opnsense_openapi/downloader/source_downloader.py`

### External Resources

- [OPNsense API Documentation](https://docs.opnsense.org/development/api.html)
- [OpenAPI 3.0 Specification](https://swagger.io/specification/)
- [OPNsense Source Code](https://github.com/opnsense/core)
