---
title: "ADR-0001: Spec matching: floor over highest, module path keyed by resolved spec version"
description: "Match a requested OPNsense version to the highest bundled spec at or below it; the generated-client module path half is superseded by ADR-0006"
audience:
  - contributors
tags:
  - adr
---

# ADR-0001: Spec matching: floor over highest, module path keyed by resolved spec version

## Status

Accepted. The generated-client module path half of the decision was superseded by
[ADR-0006](0006-opnsenseclient-is-the-only-client-typed-clients-are-built-on-request.md): the
client no longer generates code into the package, so there is no module path to key. Floor
matching, the cross-series rule and the suffix handling stay in force.

## Decision

`find_best_matching_spec(version)` defaults to **floor** matching: when no
exact spec is committed, return the highest spec at or below the
requested version, not the highest spec sharing `major.minor`. *(Superseded by ADR-0006: the generated-client module
directory, keyed off the resolved spec version, no longer exists. The
resolved spec version is still what `build-client` builds from, so
security-patch revisions of the same release (`26.1.6`, `26.1.6_2`, ...)
share one client.)*

The legacy "highest" behavior remains available via
`find_best_matching_spec(version, mode="highest")` for callers that
want it.

Amended for #283 and #278:

- **Cross-series rule.** When the requested `major.minor` series has no spec
  to pick (a series with no bundled spec, or a pre-release below every spec
  of its series), `find_best_matching_spec` returns the newest older spec of
  any series and logs a warning. It is the only implementation of the rule:
  the clients, the CLI, `endpoint_exists` and strict mode all use it. A
  version older than every bundled spec still raises `FileNotFoundError`.
- **Suffix handling.** `_N` security-patch and `pN` hotfix suffixes (also
  combined) and a leading `v` are ignored. Pre-release tags (`X.Y.a`,
  `X.Y.b`, `X.Y.rN`) order before `X.Y`. A string that is not a version
  raises `InvalidVersionError`, a `FileNotFoundError` subclass.
- `is_version_covered` stays `False` for any version that resolves only by
  floor or fallback.

## Rationale

Two failure modes in InfraFoundry's direct-API spike against a `26.1.6_2`
box drove this decision:

1. **Wrong-direction matching.** With `[25.7.4, 25.7.6, 25.7.7]`
   committed and the box reporting `25.7.5`, the resolver returned
   `25.7.7`. Endpoints introduced between `25.7.5` and `25.7.7` then
   appeared in the generated client and surfaced as 404s at runtime.
   Floor matching picks the closest earlier description of the box rather
   than a later one. It is not a guarantee: a point release can remove or
   reshape endpoints, so the floor spec may list an endpoint the box no
   longer has. Only a spec for the exact version is exact.

2. **Module-path churn across security patches.** *(Historical: the auto-generator
   keyed its output directory off the raw version, so each security-patch boot wrote a fresh
   `generated/v26_1_6_N/`. Keying it off the resolved spec version fixed that. ADR-0006 removed
   runtime generation, so the problem and its fix no longer exist.)*

The default flip is a deliberate breaking change: callers requesting a
non-exact version receive a different spec than before. The PR
description and changelog flag it explicitly.

## Consequences

- **Breaking change.** `find_best_matching_spec("25.7.5")` against
  `[25.7.4, 25.7.6, 25.7.7]` now returns `25.7.4`, not `25.7.7`. Callers
  that need the old behavior must opt in with `mode="highest"`.
- **Stable spec choice across patches.** A `26.1.6_2` box and a `26.1.6_3`
  box use the same spec, and `build-client` builds the same client for both.
- **Floor failure raises.** If no committed spec is at or below the
  requested version in any series, `find_best_matching_spec` raises
  `FileNotFoundError` rather than silently returning a spec above the box.
  A malformed version raises `InvalidVersionError`. The CLI reports both
  with a clear message and no traceback.
- **Unbundled series no longer fail.** A box in a series with no bundled
  spec resolves to the newest older spec with a warning, on every surface.

## Related Issues

- Issue #34 — refactor: stabilize generated-client module path across
  patch revisions; add closest-floor spec matching
- Issue #285 — refactor: make OPNsenseClient the only client (supersedes the module-path half; see ADR-0006)
- Issue #283 — fix: handle release-candidate version strings and unbundled
  series the same way everywhere
- Issue #278 — fix: resolve a pN hotfix version such as 26.7.11p3

## Related Documentation

- [Spec Version Resolution](../development/spec-version-resolution.md) —
  end-user explanation of the matching rule and the `_N` suffix policy.
- `src/opnsense_openapi/specs.py` — `find_best_matching_spec`,
  `_version_key`, `version_from_spec_path`.
- `src/opnsense_openapi/client_builder.py` — `build_client`, which builds from the
  resolved spec.
