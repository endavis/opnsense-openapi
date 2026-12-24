---
title: CLI Guide
description: The opnsense-openapi command-line tool, its commands, options and examples
audience:
  - users
tags:
  - cli
  - usage
---

# CLI Guide

## Purpose

This page documents the `opnsense-openapi` command that the package installs. It lists every
command with its options and one example.

This page does not cover `doit`, which is a contributor-only development task runner. For
`doit` tasks, see the [Doit Tasks Reference](../development/doit-tasks-reference.md). For the
reason the CLI is built with Typer, see
[ADR-0003](../decisions/0003-the-cli-uses-typer-replacing-the-templates-click-choice-for-this-project.md).

## Quick reference

After you [install the package](../getting-started/installation.md), the `opnsense-openapi`
command is on your `PATH`. Run `opnsense-openapi --help` for the command list and
`opnsense-openapi COMMAND --help` for the options of one command.

| Command | What it does | Needs a firewall |
| --- | --- | --- |
| [`download`](#download) | Fetch the OPNsense controller source for a release. | No (needs `git` and network access to GitHub) |
| [`generate`](#generate) | Build an OpenAPI spec from that source. | No (same as `download`) |
| [`validate`](#validate) | Check a bundled spec against a running firewall. | Yes |
| [`build-client`](#build-client) | Write a typed client package from a bundled spec. | Only to detect the version |
| [`setup`](#setup) | Run `download`, `generate` and `build-client` in one step. | No |
| [`serve-docs`](#browsing-the-api-with-serve-docs) | Serve Swagger UI for a bundled spec. | Optional, for "Try it out" |
| [`diff`](#diff) | Compare two bundled specs. | No |

During development, prefix a command with `uv run` to use the project's virtual environment:

```bash
uv run opnsense-openapi --help
```

Commands that contact a firewall read these environment variables:

| Variable | Meaning |
| --- | --- |
| `OPNSENSE_URL` | Base URL of the firewall, for example `https://opnsense.local`. |
| `OPNSENSE_API_KEY` | API key. |
| `OPNSENSE_API_SECRET` | API secret. |
| `OPNSENSE_VERIFY_SSL` | Set to `false`, `0`, `no` or `off` to skip certificate checks. See [TLS certificates](#tls-certificates-for-commands-that-contact-a-firewall). |

## Global options

These go before the command name, for example `opnsense-openapi --log-level DEBUG diff 26.7.8 26.7.11`.

| Option | Meaning |
| --- | --- |
| `--version` | Print the installed version and exit. |
| `--log-level` | `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL`. Default `INFO`, or `DEBUG` when the `DEBUG` environment variable is `1`, `true`, `yes` or `on`. |
| `--log-file PATH` | Also write structured JSON logs to this file. |
| `--install-completion`, `--show-completion` | Install or print shell completion for the current shell. |

## download

```text
opnsense-openapi download [OPTIONS] VERSION
```

Fetches the controller files of an OPNsense release from `https://github.com/opnsense/core`
into a cache directory. It needs `git` and network access. A file already in the cache is not
fetched again.

| Option | Default | Meaning |
| --- | --- | --- |
| `VERSION` | required | Release tag, for example `24.7`. |
| `--dest`, `-d PATH` | `tmp/opnsense_source` | Cache directory. |
| `--force` / `--no-force` | `--no-force` | Fetch again even when cached. |

```bash
opnsense-openapi download 26.7.11 --dest ./opnsense-source
```

The last line printed is `Stored controller files for 26.7.11 under <path>`. An invalid version
or a failed download prints an error and exits with status 1.

## generate

```text
opnsense-openapi generate [OPTIONS] VERSION
```

Downloads the source if it is not cached, parses the controllers and writes
`opnsense-VERSION.json`, an OpenAPI 3.0 spec.

| Option | Default | Meaning |
| --- | --- | --- |
| `VERSION` | required | Release tag, for example `24.7`. |
| `--output`, `-o PATH` | the package's own `specs` directory | Directory for the spec. |
| `--cache`, `-c PATH` | `tmp/opnsense_source` | Cache directory for the source. |
| `--force` / `--no-force` | `--no-force` | Fetch the source again even when cached. |

The default output directory is inside the installed package. Pass `--output` to write the spec
somewhere of your own:

```bash
opnsense-openapi generate 26.7.11 --output ./specs
```

The command prints how many controllers it found and then `Generated ./specs/opnsense-26.7.11.json`.
The client reads only the specs bundled with the package, so a spec you generate is for
reading, for `build-client` through `setup`, or for other tools.

## validate

```text
opnsense-openapi validate [OPTIONS]
```

Sends GET requests to a running firewall for endpoints in a bundled spec and compares each
response with the spec. It needs `OPNSENSE_URL`, `OPNSENSE_API_KEY` and `OPNSENSE_API_SECRET`, and
verifies the firewall's certificate (see [TLS certificates](#tls-certificates-for-commands-that-contact-a-firewall)).

| Option | Default | Meaning |
| --- | --- | --- |
| `--version`, `-v TEXT` | detected from the firewall | OPNsense version, for example `26.7.11`. |
| `--max-endpoints`, `-n INTEGER` | `50` | How many endpoints to check. |
| `--no-auto-detect` | off | Do not ask the firewall for its version. Needs `--version`. |
| `--insecure` | off | Do not verify the TLS certificate. |

```bash
export OPNSENSE_URL=https://opnsense.local
export OPNSENSE_API_KEY=your-key
export OPNSENSE_API_SECRET=your-secret
opnsense-openapi validate --version 26.7.11 --max-endpoints 20
```

It prints one line per endpoint with `VALID`, `INVALID` or `SKIPPED`, then a summary line. It
exits with status 1 when any endpoint is `INVALID`, or when credentials are missing.

## build-client

```text
opnsense-openapi build-client --output PATH [OPTIONS]
```

Runs the external `openapi-python-client` on a bundled spec and writes a typed client package
named `opnsense_openapi_client`. The generator is not a dependency of this package. See
[Client Usage](generated-client.md#typed-client-optional) for installing it and for using the
result.

| Option | Default | Meaning |
| --- | --- | --- |
| `--output`, `-o PATH` | required | Directory to write the client into. It must not be inside this package. |
| `--version`, `-v TEXT` | detected from the firewall | OPNsense version. Without it the command needs the three `OPNSENSE_*` variables. |
| `--meta`, `-m TEXT` | `none` | Packaging metadata: `none`, `poetry`, `setup`, `pdm` or `uv`. |
| `--overwrite` | off | Replace an existing client in the output directory. |
| `--no-auto-detect` | off | Do not ask the firewall for its version. Needs `--version`. |
| `--allow-untested-generator` | off | Only warn when the generator's version is outside the tested range. |
| `--insecure` | off | Do not verify the TLS certificate when detecting the version. |

```bash
uv tool install "openapi-python-client>=0.28,<0.31"
opnsense-openapi build-client --version 26.7.11 --output ./opnsense-client
```

If `openapi-python-client` is not on `PATH`, the command prints how to install it and exits
with status 1.

## setup

```text
opnsense-openapi setup [OPTIONS] VERSION
```

Runs `download`, `generate` and `build-client` in order. The spec is written to
`OUTPUT/spec/` and the client next to it. Nothing is written into the installed package. The
command checks for the generator before it downloads anything.

| Option | Default | Meaning |
| --- | --- | --- |
| `VERSION` | required | Release tag, for example `26.7.11`. |
| `--output`, `-o PATH` | `opnsense-client` | Directory for the spec and the client. |
| `--cache`, `-c PATH` | `tmp/opnsense_source` | Cache directory for the source. |
| `--force` / `--no-force` | `--no-force` | Fetch the source again even when cached. |
| `--meta`, `-m TEXT` | `none` | Packaging metadata, as for `build-client`. |
| `--overwrite` | off | Replace an existing client in the output directory. |
| `--allow-untested-generator` | off | Only warn when the generator's version is outside the tested range. |

```bash
opnsense-openapi setup 26.7.11 --output ./opnsense-client
```

## Browsing the API with `serve-docs`

`opnsense-openapi serve-docs` serves Swagger UI for a bundled spec (needs the `ui` extra:
`uv pip install opnsense-openapi[ui]`) and prints the address to open, by default
`http://127.0.0.1:8080/api/docs`.

| Option | Default | Meaning |
| --- | --- | --- |
| `--version`, `-v` | detected, else latest bundled | Spec version to serve. |
| `--no-auto-detect` | off | Do not ask the firewall for its version (needs `--version`). |
| `--list`, `-l` | off | Print the bundled spec versions and exit. |
| `--port`, `-p` | `8080` | Port to listen on. |
| `--host`, `-h` | `127.0.0.1` | Address to listen on. Anything other than `localhost` or a loopback IP needs `--allow-remote`; without it the command exits with status 1. |
| `--allow-remote` | off | Accept a non-loopback `--host`. Every client that can open the page can then use the proxy with the configured API key. |
| `--allowed-host` | none | An extra host name clients use to reach the server (repeatable). Needed with a wildcard `--host` such as `0.0.0.0`, where the server cannot know its own names. |
| `--insecure` | off | Do not verify the firewall's TLS certificate. See [TLS certificates](#tls-certificates-for-commands-that-contact-a-firewall). |

When `OPNSENSE_URL`, `OPNSENSE_API_KEY` and `OPNSENSE_API_SECRET` are set, "Try it out" sends
requests to the firewall through the server at `/proxy/api/...`. The proxy accepts a request
only from the page it serves:

- `Host` is one the server was started for (`localhost`, `127.0.0.1`, `[::1]` and the `--host`
  value, each with the port, plus any `--allowed-host`), and `Origin`, when present, is the
  server's own.
- The page sends a random per-run token in the `X-Docs-Token` header. The token is in the page
  markup only: it is not in a URL, a log line or the command output.
- The path is under `/api/` after decoding and has no `.` or `..` segment, also when
  percent-encoded. Other paths get 404 (or 403 for a dot segment).
- Only `GET`, `POST`, `PUT`, `DELETE` and `PATCH` are proxied.
- No `Access-Control-*` header is sent, so pages from other origins cannot read responses. The
  page and the spec are not framable and not readable cross-origin.

A refused request gets 403 and never reaches the firewall. The proxy passes the upstream status,
content type and body (JSON, form or empty) through, keeps repeated query parameters, and leaves
cookies and hop-by-hop headers out in both directions. A connection error becomes 502.

## TLS certificates for commands that contact a firewall

`validate`, `serve-docs` and `build-client` (when it detects the version from `OPNSENSE_URL`)
verify the firewall's certificate. The setting is read in one order: the `--insecure` option
(verification off), then `OPNSENSE_VERIFY_SSL` (`1`, `true`, `yes`, `on` verify; `0`, `false`,
`no`, `off` do not; case-insensitive; any other value exits with status 1 and names the variable),
then the default, which is to verify. A warning goes to stderr when verification is off.

To use a self-signed or private-CA certificate, trust it: `export SSL_CERT_FILE=/path/to/ca.pem`.
Use `--insecure` only for a certificate you cannot trust on a path you control. See
[Client Usage](generated-client.md#tls-certificates). `build-client` without `--version` needs
`OPNSENSE_URL` (and the credentials); there is no built-in firewall address, and `setup` contacts
no firewall.

## diff

```text
opnsense-openapi diff [OPTIONS] FROM_VERSION TO_VERSION
```

Lists the endpoints added, removed and renamed between two bundled specs. It reads local files
only. See [Endpoint Lookup](endpoint-lookup.md#compare-two-versions) for the Python form and the
meaning of a rename.

| Option | Default | Meaning |
| --- | --- | --- |
| `FROM_VERSION`, `TO_VERSION` | required | Two versions covered by a bundled spec. |
| `--format`, `-f` | `text` | `text` or `json`. |
| `--module`, `-m TEXT` | all modules | Compare one module only, for example `core`. |

```console
$ opnsense-openapi diff 26.7.8 26.7.11 --module core
Comparing opnsense-26.7.8.json -> opnsense-26.7.11.json (module: core)
core:
  + GET /api/core/dashboard/getDefaults
1 added, 0 removed
```

An unknown version or module exits with status 1. A diff with changes still exits with status 0.

## See also

- [Usage Guide](basics.md): using the package from Python.
- [Client Usage](generated-client.md): proxies, TLS, the typed client and the migration table.
- [API Reference](../reference/api.md): the Python API.
- [Doit Tasks Reference](../development/doit-tasks-reference.md): the contributor-only task
  runner. It is not the same thing as this command.
