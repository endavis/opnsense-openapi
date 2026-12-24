---
title: "ADR-0007: TLS certificates are verified by default in every command"
description: Commands that contact a firewall verify its TLS certificate unless --insecure or OPNSENSE_VERIFY_SSL says otherwise, read in one place.
date: 2026-12-24
audience:
  - contributors
tags:
  - adr
---

# ADR-0007: TLS certificates are verified by default in every command

## Status

Accepted.

## Decision

1. Every command that contacts a firewall verifies its TLS certificate by default, as
   `OPNsenseClient` does. These are `validate`, `serve-docs` and `build-client` when it detects the
   version; `setup` contacts no firewall.
2. One helper, `opnsense_openapi.tls.resolve_verify_ssl`, reads the setting for all of them, in
   this order: the `--insecure` option (verification off), then the `OPNSENSE_VERIFY_SSL`
   environment variable, then the default (verification on). `1`, `true`, `yes` and `on` verify;
   `0`, `false`, `no` and `off` do not; matching is case-insensitive; an unset or empty variable
   means the default; any other value is an error that names the variable and not its value.
3. A command prints a warning to stderr when verification is off.
4. Trusting the firewall's certificate is the documented alternative to turning verification off:
   `SSL_CERT_FILE` for the commands, and an `ssl.SSLContext` on an injected `httpx.Client` in a
   program. Both were checked against a local TLS server with a generated certificate.
5. `build-client` has no built-in firewall address. Without `--version` it needs `OPNSENSE_URL`;
   `serve-docs` skips version detection when `OPNSENSE_URL` is not set.

## Rationale

The commands used a different default from the client (off, unless `OPNSENSE_VERIFY_SSL` was the
exact string `true`), `build-client` ignored the variable, and the examples turned verification off
without saying when that is appropriate. The same program therefore verified certificates or not
depending on which entry point it went through. A command that sends an API key and secret should
verify the server it sends them to unless the user chooses otherwise, and the choice should be
visible (a flag, a warning) and the same everywhere. A self-signed certificate is a trust problem,
and trusting that certificate solves it without giving up verification; `--insecure` remains for
the cases where that is not possible.

## Consequences

- **Breaking change.** A user with a self-signed certificate who relied on the old default must
  trust the certificate (`SSL_CERT_FILE`), pass `--insecure`, or set `OPNSENSE_VERIFY_SSL=false`.
  `OPNSENSE_VERIFY_SSL=1`, `yes` or `on` now verify, where they used to turn verification off.
  A value that is not recognised is an error instead of meaning "off".
- `build-client` without `--version` and without `OPNSENSE_URL` exits with an error asking for
  one of them, instead of probing `https://opnsense.local`.
- The examples and the live test read the setting through the same helper.

## Related Issues

- Issue #288 — feat: verify TLS certificates by default in every command

## Related Documentation

- [Client Usage — TLS Certificates](../usage/generated-client.md#tls-certificates) — the setting, the trust alternatives and when `--insecure` is appropriate.
- [CLI Guide](../usage/cli.md#tls-certificates-for-commands-that-contact-a-firewall) — the option on each command.
- `src/opnsense_openapi/tls.py` — the helper.
