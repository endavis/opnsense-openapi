---
title: "ADR-0006: OPNsenseClient is the only client; typed clients are built on request"
description: OPNsenseClient is the only object that sends requests and nothing is generated at run time; a typed client is written by an explicit command into a directory the user chooses.
date: 2026-12-24
audience:
  - contributors
  - users
tags:
  - adr
  - client
---

# ADR-0006: OPNsenseClient is the only client; typed clients are built on request

## Status

Accepted. Amends [ADR-0001](0001-spec-matching-floor-over-highest-module-path-keyed-by-resolved-spec-version.md).

## Decision

1. `OPNsenseClient` is the only object that sends requests. Its spec-driven methods
   (`list_endpoints`, `describe_endpoint`, `call_endpoint`) use the client's own `httpx`
   session and the spec resolved for the configured or detected version with the shared
   floor resolver. The spec is read from the bundled JSON and the cached index in
   `endpoints.py`.
2. `client.api`, `client.openapi`, `APIWrapper`, `GeneratedAPI`, `get_endpoint_info`, the runtime
   code generation and the `generated/` directory inside the package are removed, with no
   deprecation period (a breaking change before 1.0, so a minor release).
3. A typed client is built only by the explicit commands `build-client` and `setup`, into a
   directory the user chooses and never inside the installed package. One helper
   (`opnsense_openapi.client_builder`) builds the command for the external
   `openapi-python-client`: a valid `--meta` (default `none`), the fixed package name
   `opnsense_openapi_client`, the resolved spec version as the package version, captured
   output, a timeout, and the generator's error output on failure. The generator is not a
   dependency; its version is read and checked against the tested range (`>=0.28,<0.31`), and
   an untested version is refused unless the user allows it.

## Rationale

The package had three client surfaces, each with its own HTTP setup and spec lookup. Only
`OPNsenseClient.get()` and `post()` worked against the bundled specs: the dynamic wrapper
built a second HTTP client that dropped the caller's proxy, transport and auth, and the
generated client was given an HTTP client without a base URL, was written into the installed
package on first access, was never refreshed and could not report the generator's errors.
One client on one session removes the duplicated spec lookup and HTTP setup, and a request
made through the typed client or the spec-driven methods can no longer behave differently from
`get` and `post`.

Generating code at run time into the installed package cannot be made correct: the package
directory may not be writable, a package upgrade leaves the old output in place, an
interrupted run leaves a partial directory that is then trusted, and two processes race.
Making generation an explicit command with an output directory chosen by the user removes
all four.

## Amendment to ADR-0001

ADR-0001 keyed the generated-client module directory by the resolved spec version. With no
generated directory inside the package there is nothing to key, so that half of ADR-0001 no
longer applies. Floor matching, the cross-series rule and the suffix handling stay. The
resolved spec version is still what `build-client` uses to pick the spec and to set the
package version, so `26.1.6` and `26.1.6_2` build the same client.

## Consequences

- **Breaking change.** Callers of `client.api`, `client.openapi` and `APIWrapper` move to the
  methods listed in the migration table of [Client Usage](../usage/generated-client.md).
- `describe_endpoint` returns a frozen dataclass instead of the wrapper's typed dictionaries.
  A non-JSON response from `call_endpoint` raises `APIResponseError` instead of returning text.
- The typed client no longer comes for free on first use: a user installs the generator once
  (`uv tool install "openapi-python-client>=0.28,<0.31"`) and runs `build-client`.
- The tested generator range is a maintained fact: widening it means running the generator
  on a freshly generated spec and calling the result through a mock transport.

## Related Issues

- Issue #285 — refactor: make OPNsenseClient the only client and stop generating code at runtime

## Related Documentation

- [Client Usage](../usage/generated-client.md) — the methods, the migration table and the typed client.
- `src/opnsense_openapi/operations.py` — spec reading used by the client's methods.
- `src/opnsense_openapi/client_builder.py` — the generator command helper.
