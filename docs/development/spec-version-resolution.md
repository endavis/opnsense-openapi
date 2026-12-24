---
title: Spec Version Resolution
description: How a live OPNsense version maps to a committed OpenAPI spec
audience:
  - contributors
  - integrators
tags:
  - specs
  - versioning
  - architecture
---

# Spec Version Resolution

## Overview

When an `OPNsenseClient` connects to a live box, the box reports a version
string (for example `25.7.5` or `26.1.6_2`). That version is rarely the
version of an OpenAPI spec we have committed in
`src/opnsense_openapi/specs/`. The resolver in
[`opnsense_openapi.specs`](../reference/api.md) maps the reported version
to a spec file and a generated-client module directory using two rules.

## Rule 1: Suffixes are normalized and pre-releases order first

OPNsense appends `_1`, `_2`, ... to a release for a security patch
(`26.1.6_2`) and `p1`, `p2`, ... for a hotfix (`26.7.11p3`, or combined
`26.7.11p3_1`). The resolver treats both as equivalent to the underlying
release for spec selection and generated-client identity. This is an
assumption, not something the project verified against tagged source: the
upstream repository carries no `_N` tags, so the claim cannot be checked
there. A leading `v` is ignored.

OPNsense also tags development builds and release candidates as `27.1.a`,
`27.1.b` and `26.7.r2`. They parse, and order `a` < `b` < `r` < `27.1`, so a
pre-release sorts before the release it leads to. A string that is not a
version at all (`26.7.x`, `26`, a trailing newline) raises
`InvalidVersionError`, a `FileNotFoundError` subclass, from every surface.

In code `_version_key()` ignores the suffixes and returns
`(major, minor, patch, stage, stage_number)`:

```python
_version_key("26.1.6")      == (26, 1, 6, 3, 0)
_version_key("26.1.6_2")    == (26, 1, 6, 3, 0)
_version_key("26.7.11p3")   == (26, 7, 11, 3, 0)
_version_key("26.7.r2")     == (26, 7, 0, 2, 2)
```

A direct consequence: the generated-client directory is keyed off the
*resolved* spec version, not the raw input. The first time the client
auto-generates for a `26.1.6_2` box, codegen lands in
`src/opnsense_openapi/generated/v26_1_6/`. A subsequent boot reporting
`26.1.6_3` finds the existing `v26_1_6/` directory and skips codegen.

## Rule 2: Floor matching is the default

When no exact spec exists for the requested version, the resolver collects
all specs sharing the requested `major.minor` and picks one based on the
`mode` argument to `find_best_matching_spec`:

- **`"floor"` (default)** — the highest committed spec **at or below** the
  requested version. This is the conservative choice: it never claims an
  endpoint exists on a box that may not have shipped it yet.
- **`"highest"`** — the highest committed spec sharing `major.minor`. This
  is the legacy behavior, retained for callers that want to bias toward
  newer surfaces (interactive docs browsing where false positives are
  acceptable, for instance).

Concrete example: a box reports `25.7.5`. Committed specs are
`[25.7.4, 25.7.6, 25.7.7]`. The resolver picks:

| Mode | Result | Rationale |
|------|--------|-----------|
| `floor` (default) | `25.7.4` | Highest spec at or below the box's version. |
| `highest` | `25.7.7` | Highest spec sharing `25.7`, ignoring the box's actual version. |

## Rule 3: A series with no usable spec falls back to the newest older spec

Floor matching stays inside the requested `major.minor` series. When that
series has no spec to pick (`27.1` today, or `26.7.r2` when every bundled
`26.7.x` spec is newer), the resolver returns the newest older spec of any
series and logs a warning. One function, `find_best_matching_spec`, implements
this for the typed client, the `APIWrapper` client, the CLI, and
`endpoint_exists` and `list_spec_endpoints`; strict mode uses the same rule
through `resolve_validation_spec`. A version older than every bundled spec
raises `FileNotFoundError`.

The result is a description of an earlier release. It can list endpoints the
box no longer has and miss ones it gained.

## Coverage helpers

Floor matching silently resolves a version that has no spec of its own. These
helpers in `specs.py` let callers detect that and list the bundled series:

- `newest_spec_version(major_minor=None)` returns the newest bundled version,
  optionally restricted to an `X.Y` series. It raises `ValueError` for a
  malformed series and `FileNotFoundError` when nothing matches.
- `is_version_covered(version)` is `True` only when a spec exists for exactly
  that version (`_N` and `pN` suffixes ignored). It stays `False` for a
  version that resolves only through floor matching or the cross-series
  fallback, so a caller can use it to decide whether to warn. It never raises.
- `latest_spec_per_series(specs_dir=None)` returns the highest bundled point
  release of every `YY.M` series, in ascending order (a bare `24.7` counts as
  `24.7.0`; files that do not match the spec filename shape are ignored).
  `tools/generate_matrix_versions.py` prints it as JSON for the
  `generate-matrix` workflow's matrix.

The connection-free lookup in `endpoints.py` (`endpoint_exists`,
`list_spec_endpoints`) resolves versions with floor mode and the Rule 3
fallback, and raises `FileNotFoundError` for a malformed version or one older
than every bundled spec. See the
[endpoint lookup guide](../usage/endpoint-lookup.md).

## Strict mode fallback

`OPNsenseClient(validate_endpoints=True)` resolves its spec with
`resolve_validation_spec(version)` in `endpoints.py`, which applies the rules
above and raises `RuntimeError` for a malformed version or one older than every
bundled spec. It does not log itself; the client logs one warning when
`is_version_covered(version)` is false.

## Why these defaults

In direct-API integrations (the use case that drives this project), an
endpoint that exists in the spec but not on the box returns 404 at
runtime. Floor matching chooses the closest earlier description of the box
rather than a later one, which would add endpoints the box may not have yet.
It does not guarantee that every endpoint in that spec exists on the box:
point releases also remove or reshape endpoints, so only a spec for the exact
version is exact. That is why `is_version_covered` exists.

## Related

- [ADR-0001: Spec matching: floor over highest, module path keyed by resolved spec version](../decisions/0001-spec-matching-floor-over-highest-module-path-keyed-by-resolved-spec-version.md) (Accepted)
- Issue #34 — the bug report and discussion that drove this rule.
- `src/opnsense_openapi/specs.py` — `find_best_matching_spec`,
  `_version_key`, `version_from_spec_path`, `newest_spec_version`,
  `is_version_covered`, `latest_spec_per_series`.
- `src/opnsense_openapi/client/base.py` — `_resolved_module_dir`, the
  helper that ties the generated-client path to the resolved spec
  version.
