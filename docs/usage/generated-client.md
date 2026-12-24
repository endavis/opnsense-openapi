---
title: Client Usage
description: Use OPNsenseClient with the bundled specs, and build an optional typed client
audience:
  - users
tags:
  - usage
  - client
  - auto-detection
---

# Using the Client

`OPNsenseClient` is the only object that sends requests. It reads the bundled OpenAPI spec for
your firewall's version (detected, or set with `spec_version`) and can list, describe and call
any endpoint in it, on its own `httpx` session. A typed client with models is an optional
extra that you generate into a directory of your own.

## Calling endpoints

```python
import os
from opnsense_openapi import OPNsenseClient

client = OPNsenseClient(
    base_url=os.environ["OPNSENSE_URL"],
    api_key=os.environ["OPNSENSE_API_KEY"],
    api_secret=os.environ["OPNSENSE_API_SECRET"],
    auto_detect_version=True,
)

# By module, controller and command
info = client.get("core", "firmware", "info")
client.post("firewall", "alias", "addItem", json={"alias": {"name": "web", "type": "host"}})
# Extra positional values are path parameters
client.get("firewall", "alias", "getItem", "0123-uuid")
```

### Spec-driven methods

The path is the spec's path, with `{name}` placeholders. It may be written in any form that
`endpoint_exists` accepts (with or without `/api/`, router spellings such as `aliasUtil`).

```python
client.list_endpoints()
# [("/api/core/firmware/info", "GET", "info"), ...]

description = client.describe_endpoint("/api/firewall/alias/getItem/{uuid}", "GET")
description.path_parameters      # (ParameterDescription(name="uuid", ...),)
description.query_parameters
description.request_schema       # dict, or None when the operation takes no body
description.response_schema      # dict, or None

client.call_endpoint(
    "/api/firewall/alias/getItem/{uuid}",
    "GET",
    path_params={"uuid": "0123-uuid"},
    params={"q": "x"},
)
client.call_endpoint(
    "/api/firewall/alias/addItem",
    "POST",
    body={"alias": {"name": "web", "type": "host"}},
    validate_body=True,
)
```

- The spec comes from `spec_version` or the detected version, with the shared floor resolver
  (see [Spec Version Resolution](../development/spec-version-resolution.md)). Without a
  version, these methods raise `RuntimeError`.
- `describe_endpoint` resolves `$ref` pointers. A reference back into the schema being
  resolved (a recursive schema), an external one and a dangling one stay as `{"$ref": ...}`.
  Nothing is fetched.
- `call_endpoint` raises `UnknownEndpointError` (before anything is sent) when the endpoint or
  method is not in the spec, whether or not `validate_endpoints` is on.
- `path_params` must name exactly the placeholders of the path. Each value is sent as one
  percent-encoded path segment (see [Path parameters](#path-parameters)).
- `Content-Type: application/json` is sent only when `body` is given.
- `validate_body=True` checks the body against the request schema with `jsonschema` and raises
  `ValueError` naming the location and failed keyword, never the body's values. The schemas
  are JSON Schema as emitted by the generator; OpenAPI-only keywords are not interpreted.
- The response must be JSON: otherwise `APIResponseError`. An HTTP error status raises
  `httpx.HTTPStatusError`.
- `get_raw(path)` returns the unparsed response and refuses a path with a `.` or `..` segment.

## Migrating from `client.api` and `client.openapi`

`client.api`, `client.openapi`, `APIWrapper`, `GeneratedAPI` and `client.get_endpoint_info`
are removed. Nothing is generated at run time any more.

| Old call | New call |
|----------|----------|
| `client.api.core.firmware_info()` | `client.get("core", "firmware", "info")` or `client.call_endpoint("/api/core/firmware/info")` |
| `client.api.firewall.alias_search_item()` | `client.call_endpoint("/api/firewall/alias/searchItem")` |
| `client.api.x.y(body=...)` | `client.call_endpoint(path, "POST", body=...)` |
| `client.openapi.list_endpoints()` | `client.list_endpoints()` |
| `client.openapi.call_endpoint(path, method, path_params=, query_params=, body=)` | `client.call_endpoint(path, method, path_params=, params=, body=)` |
| `client.openapi.get_request_schema_for_endpoint(path, method, human_readable=False)` | `client.describe_endpoint(path, method).request_schema` |
| `client.openapi.get_response_schema_for_endpoint(path, method, human_readable=False)` | `client.describe_endpoint(path, method).response_schema` |
| `client.openapi.suggest_parameters(path, method)` / `client.get_endpoint_info(path, method)` | `client.describe_endpoint(path, method)` (`path_parameters`, `query_parameters`) |
| `client.openapi.validate_body(path, method, body)` (returned a bool) | `client.call_endpoint(..., validate_body=True)` (raises `ValueError`) |
| `APIWrapper(spec_file, base_url, ...)` | `OPNsenseClient(base_url, spec_version=..., ...)` |
| `from opnsense_openapi.openapi import ...` | `from opnsense_openapi import EndpointDescription, ParameterDescription` |
| `opnsense-openapi build-client` (wrote into the package) | `opnsense-openapi build-client --output DIR` |

Differences to expect:

- `call_endpoint` reads the spec's path (`/api/...`), with the same router matching as strict
  mode, and a non-JSON response is an error instead of returned text.
- `describe_endpoint` returns a frozen dataclass, with no human-readable `fields` or `sample`
  and no copy of the session headers.
- `build-client` needs `--output`, defaults to `--meta none`, and never writes into the
  package. `setup` writes its spec and client under its `--output` too.

## Typed client (optional)

`build-client` and `setup` write a typed package with models using the external
[openapi-python-client](https://github.com/openapi-generators/openapi-python-client). It is not a
dependency of this package. This package was tested with `>=0.28,<0.31` and refuses other
versions unless you pass `--allow-untested-generator`.

```bash
# Install the generator once ...
uv tool install "openapi-python-client>=0.28,<0.31"
# ... or run it without installing, for a single use
uvx "openapi-python-client>=0.28,<0.31" --version

opnsense-openapi build-client --version 26.7.11 --output ./opnsense-client
```

The command looks for `openapi-python-client` on `PATH`, so `uv tool install` is the form that
works with `build-client`; `uvx` is useful to run the generator by hand on a spec file:

```bash
uvx "openapi-python-client>=0.28,<0.31" generate --path spec.json --output-path out --meta none
```

The package is always named `opnsense_openapi_client`, built from the spec that the version
resolves to. With the default `--meta none` the package is `./opnsense-client/opnsense_openapi_client`:

```python
import sys
sys.path.insert(0, "opnsense-client")

from opnsense_openapi_client import Client
from opnsense_openapi_client.api.core import core_firmware_info

client = Client(
    base_url="https://opnsense.local",
    httpx_args={"auth": ("key", "secret")},
)
info = core_firmware_info.sync(client=client)
```

The generated code needs `attrs` and `python-dateutil`, and the HTTP library its generator
version imports (`httpx` up to generator 0.29, `httpx2` from 0.30). OPNsense authenticates with
the API key and secret as HTTP Basic credentials: pass them to the generated client with
`httpx_args={"auth": (key, secret)}`. Other `--meta` values (`poetry`, `setup`, `pdm`, `uv`)
write a project directory `opnsense-openapi-client/` holding the package and its metadata.

If the generator fails, its error output is shown. A run that takes longer than ten minutes is
stopped.

## TLS Certificates

`OPNsenseClient` verifies the firewall's certificate by default (`verify_ssl=True`), and so do
the commands that contact a firewall (`validate`, `serve-docs`, and `build-client` when it detects
the version). The setting is read in this order:

1. The `--insecure` option of the command: verification is off.
2. The `OPNSENSE_VERIFY_SSL` environment variable. `1`, `true`, `yes` and `on` verify; `0`,
   `false`, `no` and `off` do not (case-insensitive). Any other value is an error that names the
   variable and exits with status 1.
3. The default: verification is on.

A command prints a warning to stderr when verification is off. Library callers read the same
setting with `opnsense_openapi.tls.resolve_verify_ssl()`.

**Trust the certificate instead of turning verification off.** A firewall with a self-signed or
private-CA certificate is reached with verification on by telling Python which certificate to
trust:

```bash
# Save the firewall's certificate (or its CA certificate) as a PEM file, then:
export SSL_CERT_FILE=/path/to/opnsense-ca.pem
opnsense-openapi validate --version 26.7.11
```

httpx reads `SSL_CERT_FILE` when it builds a client, so this applies to the commands and to
`OPNsenseClient`. In a program, pass an SSL context through a session:

```python
import ssl

import httpx
from opnsense_openapi import OPNsenseClient

context = ssl.create_default_context(cafile="/path/to/opnsense-ca.pem")
client = OPNsenseClient(
    base_url="https://opnsense.local",
    api_key="your-key",
    api_secret="your-secret",
    session=httpx.Client(verify=context),
)
```

Both forms were checked against a local TLS server on `127.0.0.1` with a generated
self-signed certificate (`SSL_CERT_FILE` and an SSL context accepted it with httpx 0.29.0;
the default settings refused it with `CERTIFICATE_VERIFY_FAILED`). The certificate must name the
host in `base_url` (a `subjectAltName` entry).

**When `--insecure` or `verify_ssl=False` is appropriate.** Only when you cannot trust the
certificate and the path to the firewall is one you control: for example, a test firewall on an
isolated network, or an `ssh -L` port-forward, where `base_url` is `https://localhost:8443` and the
certificate names the firewall rather than `localhost`. Anyone who can answer at the address
receives the API key and secret when verification is off.

## Proxy / Transport Configuration

`OPNsenseClient` exposes httpx networking options. Every method of the client, including
`describe_endpoint` and `call_endpoint`, sends through the one session these options build.

### Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `proxy` | `str \| httpx.Proxy \| None` | `None` | Proxy URL for all requests |
| `trust_env` | `bool` | `True` | Honour proxy env vars (`HTTP_PROXY`, etc.) |
| `transport` | `httpx.BaseTransport \| None` | `None` | Custom transport (overrides proxy/mounts/verify) |
| `mounts` | `dict[str, httpx.BaseTransport \| None] \| None` | `None` | Per-URL-pattern transport map |
| `session` | `httpx.Client \| None` | `None` | Pre-built httpx client (caller retains ownership) |

### httpx Precedence Rules

1. A custom `transport` overrides `proxy`, `mounts`, and `verify_ssl`.
2. `proxy` is shorthand for mounting a transport on the `all://` pattern.
3. If both `proxy` and `mounts` are given, httpx merges them; explicit `mounts`
   entries win for their URL patterns.

### SSH Tunnel — SOCKS Proxy (`ssh -D`)

Use `socks5h://` when the OPNsense hostname only resolves inside the remote
network (the `h` suffix delegates DNS resolution to the SOCKS server):

```bash
# Install SOCKS support (pulls in socksio via httpx):
pip install "opnsense-openapi[socks]"

# Open the SOCKS proxy in a separate terminal:
ssh -D 1080 -N user@bastion
```

```python
from opnsense_openapi import OPNsenseClient

client = OPNsenseClient(
    base_url="https://opnsense.internal",
    api_key="your-key",
    api_secret="your-secret",
    proxy="socks5h://127.0.0.1:1080",  # remote DNS through the tunnel
    # Omit verify_ssl when the firewall's certificate is trusted (see "TLS Certificates").
    # False is only for a certificate you cannot trust, on a path you control.
    verify_ssl=False,
)
```

Use `socks5://` (no `h`) when the OPNsense hostname resolves locally, so DNS
lookup happens on the client side before the connection is forwarded.

If `socksio` is not installed, httpx raises a clear `ImportError` explaining the
missing dependency.

### SSH Tunnel — Local Port-Forward (`ssh -L`)

No proxy is needed; point `base_url` at the forwarded port directly:

```bash
ssh -L 8443:opnsense.internal:443 -N user@bastion
```

```python
from opnsense_openapi import OPNsenseClient

client = OPNsenseClient(
    base_url="https://localhost:8443",
    api_key="your-key",
    api_secret="your-secret",
    # The certificate names the firewall, not localhost, so verification would fail through the
    # tunnel. False is acceptable here because the tunnel is yours; see "TLS Certificates".
    verify_ssl=False,
)
```

### Custom Transport (e.g. for Testing)

```python
import httpx
from opnsense_openapi import OPNsenseClient

def handler(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"product_version": "25.1"})

client = OPNsenseClient(
    base_url="https://opnsense.local",
    api_key="key",
    api_secret="secret",
    transport=httpx.MockTransport(handler),
    auto_detect_version=False,
)
result = client.get("core", "firmware", "info")
# result == {"product_version": "25.1"}
```

### Injected Session

Inject a pre-configured `httpx.Client` when you need to share a session across
multiple clients or manage its lifecycle yourself:

```python
import httpx
from opnsense_openapi import OPNsenseClient

# verify=True is httpx's default; pass an ssl.SSLContext to trust a private CA
shared_session = httpx.Client(timeout=60)

client = OPNsenseClient(
    base_url="https://opnsense.local",
    api_key="key",
    api_secret="secret",
    session=shared_session,
    auto_detect_version=False,
)

# OPNsenseClient applies auth/headers onto shared_session but does NOT close it.
# The caller is responsible for closing shared_session when done.
client.close()          # no-op for the session
shared_session.close()  # caller closes explicitly
```

**Important:** When `session` is provided, `verify_ssl`, `timeout`, `proxy`,
`trust_env`, `transport`, and `mounts` are all **ignored** — they cannot be
retrofitted onto an existing `httpx.Client`.

## Path parameters

Each extra positional value of `client.get` and `client.post`, and each `path_params` value of
`call_endpoint`, is sent as exactly one percent-encoded path segment. Every
character outside letters, digits and `-._~` is encoded, including `/`, `?`, `#`, spaces and
`%`, so pass the plain value and do not encode it yourself: `"a%20b"` is sent as `a%2520b`.

- A value that is empty, `.` or `..` raises `ValueError` before any request is sent.
- `module`, `controller` and `command` are single names: each raises `ValueError` when it
  contains `/` or is empty, `.` or `..`.
- A value containing `/` is encoded as `%2F` and is no longer split into several segments.
  To send several segments, pass several values.
- With `validate_endpoints=True` the encoded segments are the ones checked against the spec.

## Handling endpoints the spec gets wrong

The spec is generated from the PHP source, and an endpoint's HTTP method or parameters can be
wrong. `call_endpoint` refuses a method the spec does not list. In that case use `client.get`
and `client.post`, which only check the endpoint in strict mode:

```python
response = client.post("diagnostics", "interface", "CarpStatus", json={"status": "enable"})
```
