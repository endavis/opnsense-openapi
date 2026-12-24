---
title: "ADR-0005: Every generated spec is committed and shipped, and regenerated after every generator fix"
description: Every generated spec is committed and shipped in the wheel, and every generator or parser fix is followed by a full regeneration.
date: 2026-12-24
audience:
  - contributors
tags:
  - adr
  - specs
  - generator
---

# ADR-0005: Every generated spec is committed and shipped, and regenerated after every generator fix

## Status

Accepted

## Decision

1. The OpenAPI spec generated for each supported OPNsense version is committed under
   `src/opnsense_openapi/specs/` and shipped in the wheel (`include =
   ["src/opnsense_openapi/specs/*.json"]` in `pyproject.toml`).
2. **Every change to the generator or the parser that can alter output is followed by a full
   regeneration** of all committed specs with `uv run doit code_specs_regenerate`, and the
   regenerated specs are committed with the change or in a pull request that follows it
   immediately. Regenerating only the version used to test the fix is not enough.
3. **CI fails when a committed spec differs from what the generator writes.**
   `generate-matrix.yml` regenerates the newest spec of every series and fails on
   `git diff --exit-code`; a manual run with `all_versions` regenerates all of them with
   `doit code_specs_regenerate` and fails on any difference. A path filter makes the workflow run
   when the downloader, parser, generator or `utils.py` change. The source distribution is
   checked in the same workflow (`doit package_sdist_check`).
4. **The committed specs are tested as they are shipped.** The newest spec of each series
   is validated as OpenAPI 3.0 and called through the client with a mock transport, and
   the newest of all is compared with the PHP of its own source (methods, body keys, every
   action). Those tests fail instead of skipping when `CI` is set.

## Rationale

Committed specs make endpoint lookup and strict mode work offline and give the same answer on
every machine: no network access, no source download and no firewall are needed to ask whether an
endpoint exists. The cost is a larger repository and wheel. The files are JSON, which compresses
well in git and in the wheel, and a lookup is answered from a cached index.

The risk that comes with committing generated output is that it goes stale: a fix changes what
the generator produces, and the committed specs keep the old answer until someone regenerates
them. A spec is the product, so a fix that is not followed by a regeneration has not reached
users. Regenerating every version, not one, keeps the committed set consistent with a single
generator.

## Consequences

- Reviewers expect a generator or parser change to come with a spec diff, or with a statement
  that the change cannot alter output.
- Pull requests that change specs are large. Review the generator change first and treat the
  spec diff as its result.
- A pull request that changes generator output without regenerating the specs fails
  `generate-matrix` for the series whose newest spec it changes; run `doit
  code_specs_regenerate` and commit the result.
- The matrix only regenerates the newest spec of each series. Run the workflow manually with
  `all_versions` after a change that could differ only in an older version.
- Dropping or adding a supported version changes the set of committed files and the wheel.

## Related Issues

- Issue #304: record the Typer CLI, regex parsing and bundled-spec decisions in ADRs
- Issue #294: regenerate all bundled specs and fail CI when they drift
- Issue #271: facts the generator takes from the PHP, the reason for the full regeneration
- Issue #266: follow-up work from the v0.9.0 code audit

## Related Documentation

- [Architecture: Regenerating All Committed Specs](../development/architecture.md#regenerating-all-committed-specs)
- [Endpoint Lookup](../usage/endpoint-lookup.md)
- [Spec version resolution](../development/spec-version-resolution.md)
- [Checking that the committed specs are current](../development/architecture.md#checking-that-the-committed-specs-are-current)
- [Spec path routing: the source marker](../development/spec-path-routing.md#the-requires_opnsense_source-marker)
- `tools/doit/project.py` (`code_specs_regenerate`)
