---
title: Usage Guide
description: Create a client, call endpoints, describe them, use strict mode, and handle errors
audience:
  - users
tags:
  - usage
  - getting-started
---

# Usage Guide

This page shows how to use `opnsense_openapi` from Python. For the `opnsense-openapi` command,
see the [CLI Guide](cli.md). Every example here also runs against a mock firewall: see
[Examples](../examples/README.md).

## Install

```bash
pip install opnsense-openapi
```

For other ways to install, see the [Installation Guide](../getting-started/installation.md).
The package needs Python 3.12 or newer.

## Create a client

You need the firewall's URL and an API key and secret. In the OPNsense web interface, create
them under System > Access > Users.

```python
import os

from opnsense_openapi import OPNsenseClient

client = OPNsenseClient(
    base_url=os.environ["OPNSENSE_URL"],
    api_key=os.environ["OPNSENSE_API_KEY"],
    api_secret=os.environ["OPNSENSE_API_SECRET"],
)
```

The key and secret are sent as HTTP Basic credentials. The client verifies the firewall's TLS
certificate by default; see [TLS certificates](#tls-certificates).

Use the client as a context manager to close its connection when you are done:

```python
with OPNsenseClient(base_url, api_key, api_secret) as client:
    info = client.get("core", "firmware", "info")
```

The constructor takes these main arguments. The full list is in the
[API Reference](../reference/api.md).

| Argument | Default | Meaning |
| --- | --- | --- |
| `base_url` | required | URL of the firewall, with no `/api` at the end. |
| `api_key`, `api_secret` | none | Credentials. |
| `verify_ssl` | `True` | Verify the firewall's certificate. |
| `timeout` | `30.0` | Seconds to wait for a response. |
| `spec_version` | none | Use the bundled spec for this version. |
| `auto_detect_version` | `True` | Ask the firewall for its version when `spec_version` is not set. |
| `validate_endpoints` | `False` | Strict mode; see [Strict mode](#strict-mode). |
| `proxy`, `transport`, `mounts`, `session`, `trust_env`, `headers`, `auth` | none | Networking options; see [Proxies, transports and sessions](#proxies-transports-and-sessions). |

## Call an endpoint

An OPNsense URL has the form `/api/MODULE/CONTROLLER/COMMAND`. `get` and `post` take those
three parts as separate arguments:

```python
info = client.get("core", "firmware", "info")                    # GET /api/core/firmware/info
client.get("firewall", "alias", "searchItem", searchPhrase="web")  # query string
client.post(
    "firewall", "alias", "addItem",
    json={"alias": {"name": "web", "type": "host", "content": "192.0.2.1"}},
)
```

- Extra positional arguments are path parameters: `client.get("firewall", "alias", "getItem", uuid)`.
  Each one is sent as one path segment, with unsafe characters encoded. Pass the plain value.
- Keyword arguments to `get` become query parameters.
- `json=` on `post` is the request body.
- Both return the decoded JSON as a `dict`.

See [Client Usage](generated-client.md#path-parameters) for the exact rules on path segments.

## Call an endpoint from the spec

`call_endpoint` takes the path as the spec writes it, with `{name}` placeholders, and the
HTTP method:

```python
client.call_endpoint("/api/core/firmware/info")

client.call_endpoint(
    "/api/firewall/alias/getItem/{uuid}",
    path_params={"uuid": "0123-uuid"},
)

client.call_endpoint(
    "/api/firewall/alias/addItem",
    "POST",
    body={"alias": {"name": "web", "type": "host", "content": "192.0.2.1"}},
    validate_body=True,
)
```

It raises `UnknownEndpointError` before sending anything when the endpoint or method is not in
the spec. `path_params` must name exactly the placeholders in the path. `validate_body=True`
checks the body against the spec's schema first and raises `ValueError` when it does not match.
`params=` sets query parameters. See [Client Usage](generated-client.md#spec-driven-methods) for
the full rules.

## Describe an endpoint

`describe_endpoint` reads the bundled spec. It sends nothing to the firewall.

```python
description = client.describe_endpoint("/api/firewall/alias/getItem/{uuid}")
for parameter in description.path_parameters:
    print(parameter.name, parameter.required, parameter.schema)
print(description.request_schema)    # None when the endpoint takes no body
print(description.response_schema)
```

The result is an `EndpointDescription`. It has `path`, `method`, `summary`, `description`,
`path_parameters`, `query_parameters`, `request_schema` and `response_schema`. Each parameter is
a `ParameterDescription` with `name`, `location`, `required`, `schema` and `description`.

`client.list_endpoints()` returns `(path, METHOD, summary)` tuples for every endpoint in the
spec.

## Strict mode

With `validate_endpoints=True`, `get` and `post` check the endpoint and method against the spec
before they send anything. A miss raises `UnknownEndpointError`:

```python
from opnsense_openapi import OPNsenseClient, UnknownEndpointError

client = OPNsenseClient(base_url, api_key, api_secret, validate_endpoints=True)
try:
    client.post("core", "firmware", "frobnicate")
except UnknownEndpointError as exc:
    print(exc)              # POST core/firmware/frobnicate is not in the OPNsense ... spec ...
    print(exc.suggestions)  # the closest known paths in the same module
```

The default is off. See [Endpoint Lookup](endpoint-lookup.md#strict-mode-on-the-client) for the
rules.

## Look up endpoints without a firewall

These functions read only the bundled specs, so they work offline and in CI:

```python
from opnsense_openapi import endpoint_exists, list_available_specs, list_spec_endpoints

list_available_specs()                                     # the versions that have a spec
endpoint_exists("core/firmware/info", "GET", version="26.7.11")  # True
list_spec_endpoints("26.7.11")                             # [(path, METHOD), ...]
```

See [Endpoint Lookup](endpoint-lookup.md) for path matching, comparing two versions and
checking a version is covered.

## Version detection

The client needs to know the firewall's version to pick a spec. It does one of these:

- If you pass `spec_version`, it uses that and asks the firewall nothing.
- Otherwise, with `auto_detect_version=True` (the default), it asks the firewall when you create
  the client. It tries `core/firmware/info`, then `core/firmware/status`, then
  `diagnostics/system/systemInformation`.
- If detection fails, the client logs a warning and carries on without a version. `get`
  and `post` still work. `list_endpoints`, `describe_endpoint`, `call_endpoint` and strict mode
  then raise `RuntimeError`.

`client.detect_version()` asks again and returns the version string. It raises
`APIResponseError` when no endpoint answers.

The spec is the newest bundled one at or below the version. See
[Spec Version Resolution](../development/spec-version-resolution.md) for the rules.

## Errors

| Exception | When |
| --- | --- |
| `httpx.HTTPStatusError` | The firewall answered with an error status such as 401 or 404. |
| `httpx.HTTPError` (other subclasses) | The request could not be sent, for example a timeout. |
| `APIResponseError` | The response is not JSON, or version detection found no answer. It has a `response_text` attribute. |
| `UnknownEndpointError` | The endpoint or method is not in the spec. A subclass of `APIResponseError`. It has `method`, `path`, `version`, `spec_path` and `suggestions`. |
| `ValueError` | A path segment is empty, `.` or `..`, `path_params` do not match the path, or `validate_body` found a mismatch. |
| `RuntimeError` | A spec-driven method or strict mode needs a version and there is none. |

`APIResponseError`, `UnknownEndpointError`, `EndpointDescription` and `ParameterDescription` are
importable from `opnsense_openapi`.

## Proxies, transports and sessions

Pass `proxy`, `transport`, `mounts` or `session` to control how requests are sent. A pre-built
`session` (an `httpx.Client`) makes the client ignore `verify_ssl`, `timeout`, `proxy`,
`trust_env`, `transport` and `mounts`, and the client does not close it. For tunnels, SOCKS
proxies and the rules httpx applies, see
[Proxy / Transport Configuration](generated-client.md#proxy-transport-configuration).

To test your own code without a firewall, give the client an `httpx.MockTransport`:

```python
import httpx

from opnsense_openapi import OPNsenseClient


def handler(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"product_version": "26.7.11"})


client = OPNsenseClient(
    base_url="https://opnsense.local",
    api_key="key",
    api_secret="secret",
    transport=httpx.MockTransport(handler),
)
print(client.get("core", "firmware", "info"))  # {'product_version': '26.7.11'}
```

## TLS certificates

The client verifies the firewall's certificate unless you pass `verify_ssl=False`. To use a
self-signed or private-CA certificate, trust it instead of turning verification off: set
`SSL_CERT_FILE` to a PEM file that holds the certificate or its CA.

```bash
export SSL_CERT_FILE=/path/to/opnsense-ca.pem
```

To read the same `OPNSENSE_VERIFY_SSL` setting the commands use, call
`opnsense_openapi.tls.resolve_verify_ssl()` and pass the result as `verify_ssl`. See
[Client Usage](generated-client.md#tls-certificates) for the order the setting is read in and
when `verify_ssl=False` is acceptable.

## Next steps

- [Client Usage](generated-client.md): proxies, TLS, the typed client, and migrating from the
  removed `client.api` and `client.openapi`.
- [Endpoint Lookup](endpoint-lookup.md): offline endpoint checks and spec diffs.
- [CLI Guide](cli.md): the `opnsense-openapi` command.
- [Examples](../examples/README.md): runnable scripts.
