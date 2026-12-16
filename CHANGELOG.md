# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## v0.9.0 (2026-12-16)

### BREAKING CHANGE

- doit task names changed with no aliases (e.g. check ->
code_check, test -> code_test, issue -> issue_create, pr -> pr_create,
generate -> code_generate). See ADR-9033 for the full table.

### Feat

- add specs for OPNsense 26.7.8 through 26.7.11 (merges PR #264, addresses #249)
- generate matrix tests the latest point release of every series (merges PR #179, addresses #178)

### Fix

- keep the request body on the extra POST of a GET-primary endpoint (merges PR #263, addresses #250)
- treat an empty OpenAPI operation as present in _get_operation (merges PR #262, addresses #251)

### Refactor

- remove the no-op post_patterns block from _guess_http_method (merges PR #260, addresses #252)

## v0.8.1 (2026-11-05)

### Fix

- list ungated search and find actions for GET as well as POST (merges PR #175, addresses #172)
- resolve controller inheritance so specs include inherited actions (merges PR #174, addresses #171)

## v0.8.0 (2026-11-04)

### BREAKING CHANGE

- generated-client function names follow the new
operationIds. The full-signature path keeps the existing operationId and
each shorter variant gets a _p<k> suffix. A no-argument call to an action
that used to be bare but has a defaulted parameter, for example
routing_settings_get_gateway(), is now routing_settings_get_gateway_p0().
Regenerate clients from the new specs and rename such calls.

### Fix

- derive spec path parameters from controller action signatures (merges PR #169, addresses #168)

## v0.7.0 (2026-11-04)

### Feat

- add opt-in strict endpoint validation to OPNsenseClient (merges PR #166, addresses #161)
- add spec diff command between opnsense versions (merges PR #165, addresses #160)
- add connection-free endpoint lookup and spec coverage helpers (merges PR #162, addresses #159)

## v0.6.0 (2026-11-04)

### Feat

- add specs for OPNsense 26.7 through 26.7.7 (merges PR #141, addresses #137)
- add specs for OPNsense 26.1.7 through 26.1.11 (merges PR #140, addresses #136)

### Fix

- bump msgpack to 1.2.4 to resolve CVE-2026-114613 (merges PR #143, addresses #142)
- make spec generator output deterministic (merges PR #139, addresses #138)

## v0.5.0 (2026-06-04)

### Feat

- expose proxy/transport configuration on OPNsenseClient (merges PR #69, addresses #63)

## v0.4.0 (2026-05-01)

### BREAKING CHANGE

- find_best_matching_spec(version) now defaults to
mode="floor" instead of returning the highest committed
major.minor.x. Callers that need the prior behavior must pass
mode="highest" explicitly. Floor mode also raises FileNotFoundError
when no committed spec is at or below the request, instead of
silently returning a spec above the box.

### Fix

- raise APIResponseError on non-JSON responses in post() (merges PR #45, addresses #44)
- distinguish codegen failure modes in OPNsenseClient.api (merges PR #43, addresses #33)
- emit snake_case controller segments in generated URL paths (merges PR #36, addresses #32)

### Refactor

- stabilize generated-client module path; add floor spec matching (merges PR #42, addresses #34)

## v0.3.0 (2026-04-23)

### Feat

- add specs for OPNsense 26.1.2-26.1.6 (merges PR #11, addresses #10)

## v0.2.0 (2026-02-11)

### Feat

- add specs for OPNsense 25.7.8–25.7.11 and 26.1–26.1.1

### Fix

- add mypy type ignore for optional flask import
- make flask import lazy in CLI to avoid ImportError without ui extras

## v0.1.0 (2025-11-25)

### Feat

- Comprehensive OpenAPI spec generation and validation improvements (#1)
- add truly version-agnostic API access with GeneratedAPI wrapper
- add .api property for generated client with auto-detection
- add CORS proxy support to Swagger UI server
- add serve-docs CLI command and declare dependencies
- add Swagger UI server for browsing API docs
- improve diagnostic script to test GET and POST methods
- add API diagnostics script for troubleshooting
- integrate OpenAPI wrapper with OPNsense client
- add TypedDict definitions for structured return types
- enhance error messages with contextual information
- make SSL verification configurable
- add version string validation
- add OpenAPI specs for OPNSense versions 24.1-25.7
- add PyPI publishing workflow
- add bundled specs directory with helper functions
- **cli**: add generate command for OpenAPI spec creation
- **generator**: add path parameters to OpenAPI URLs
- **openapi**: suppress SSL warnings for self-signed certs
- **openapi**: add get_response_schema_for_endpoint method
- **openapi**: add basic auth helper with api_key/api_secret params
- initial commit - OPNsense API wrapper generator

### Fix

- correct generated package name from op_nsense to opnsense
- convert boolean/enum defaults to proper JSON types in OpenAPI spec
- resolve ruff linting errors
- handle missing endpoints gracefully in basic_usage example
- remove default Content-Type header causing 400 errors
- improve version detection robustness and error handling
- improve JSON parsing error handling
- add XML parsing error logging in model parser
- clear model cache between generate() calls
- add JSON decode error handling in HTTP client
- merge OpenAPI paths instead of overwriting
- add UTF-8 encoding to file write operations
- parser regex to match ApiControllerBase

### Perf

- **openapi**: add caching for _get_operation lookups

### Refactor

- update basic_usage.py with OpenAPI integration
- use slicing instead of del for list manipulation
- extract magic strings to class constants
- extract duplicate describe() into _describe_schema()
- migrate from requests to httpx
- replace print() with logging in downloader
- extract shared string conversion to utils.py
- remove unused openapi.py module
- **openapi**: improve error handling with exceptions
- **openapi**: remove __desc__ and __required__ noise from samples
- **openapi**: modernize type hints and move imports
