---
title: Examples
description: OPNsense-specific example scripts that ship with this project
audience:
  - users
tags:
  - examples
  - getting-started
---

# Examples

The project ships three scripts under `examples/`. Each one shows `OPNsenseClient` talking to an
OPNsense firewall. Each also runs without a firewall: pass `--mock` and it talks to a pretend
firewall that answers a few endpoints with fixed data.

```bash
python examples/basic_usage.py --mock
```

## Prerequisites

Install the package (see the [Installation Guide](../getting-started/installation.md)). To run
against a real firewall, set the credentials each script reads from the environment. With
`--mock` you need none of this.

```bash
pip install opnsense-openapi

export OPNSENSE_URL="https://opnsense.local"
export OPNSENSE_API_KEY="your-api-key"
export OPNSENSE_API_SECRET="your-api-secret"
# Certificates are verified unless you set this to false, 0, no or off. Prefer trusting your
# certificate (export SSL_CERT_FILE=/path/to/ca.pem); see docs/usage/generated-client.md.
# export OPNSENSE_VERIFY_SSL="false"
export OPNSENSE_VERSION="26.7.11"     # optional; use this spec and skip version detection
```

## Available Examples

### `basic_usage.py`

Creates `OPNsenseClient` with version detection (or a pinned `spec_version`) and walks
through `get`, endpoint discovery with `list_endpoints` and `describe_endpoint`, and using the
client as a context manager.

```bash
python examples/basic_usage.py
python examples/basic_usage.py --mock   # no firewall needed
```

### `diagnose_api.py`

Diagnostic script that probes a list of OPNsense API endpoints with both `GET` and `POST`,
reports the status of each, and shows version information from successful responses. It uses
`httpx` directly, so it also works when the client cannot detect a version. Useful for
verifying credentials and finding which endpoints answer on your firewall.

```bash
python examples/diagnose_api.py
python examples/diagnose_api.py --mock   # no firewall needed
```

### `openapi_example.py`

Focused walkthrough of the spec-driven methods: listing endpoints, filtering them by
substring, describing an endpoint's parameters and request schema, and calling an endpoint with
`call_endpoint`.

```bash
python examples/openapi_example.py
python examples/openapi_example.py --mock   # no firewall needed
```

## How the examples are tested

`tests/test_examples.py` runs each script's `main` with a mock transport from
`examples/mock_firewall.py`, so the examples are checked on every test run without a firewall.

## Contributing Examples

Have an interesting use case? Pull requests welcome:

1. Add a new `.py` file in `examples/`.
2. Include a module docstring explaining what it does and any required env vars.
3. Give `main` a `transport` argument, support `--mock`, and add the script to `tests/test_examples.py`.
4. Add an entry to this README under **Available Examples**.
5. Open a PR following the standard workflow.
