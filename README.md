# OPNsense API Python Wrapper Generator

Auto-generate Python client libraries for the OPNsense API by parsing controller source code from specific OPNsense versions.

## Overview

This tool downloads OPNsense source code from GitHub, parses PHP controller files to extract API endpoint definitions, and generates a type-hinted Python client library that mirrors the OPNsense API structure.

## Features

- **One client**: `OPNsenseClient` is the only object that sends requests, on your own session, proxy, transport and auth
- **Spec-driven calls**: list, describe and call any endpoint from the bundled spec of your OPNsense version
- **Version-agnostic**: auto-detects the OPNsense version and picks the matching bundled spec
- **OpenAPI-based**: generates OpenAPI 3.0 specs from OPNsense PHP source code
- **Optional typed client**: `build-client` writes a typed package with the external `openapi-python-client`, into a directory you choose

## Installation

```bash
# Clone the repository
git clone <repo-url>
cd opn-sense

# Install with uv
just install

# Or manually
uv pip install -e ".[dev]"
```

## Quick Start

### Use the Client

```python
import os
from opnsense_openapi import OPNsenseClient

client = OPNsenseClient(
    base_url=os.environ["OPNSENSE_URL"],
    api_key=os.environ["OPNSENSE_API_KEY"],
    api_secret=os.environ["OPNSENSE_API_SECRET"],
    auto_detect_version=True,  # picks the bundled spec for the firewall's version
)

# Call by module, controller and command
info = client.get("core", "firmware", "info")

# Or work from the spec
client.list_endpoints()                         # [(path, METHOD, summary), ...]
description = client.describe_endpoint("/api/firewall/alias/getItem/{uuid}")
print(description.path_parameters, description.response_schema)
client.call_endpoint(
    "/api/firewall/alias/getItem/{uuid}",
    path_params={"uuid": "..."},
)
client.call_endpoint(
    "/api/firewall/alias/addItem",
    "POST",
    body={"alias": {"name": "web", "type": "host", "content": "192.0.2.1"}},
    validate_body=True,
)
```

Every method uses the client's own session, so proxy, transport, auth and headers apply to all of them.
See [Client Usage](docs/usage/generated-client.md) for the details and a migration table from the
removed `client.api` and `client.openapi`.

### Build a Typed Client (Optional)

For a typed package with models, generate one into a directory you choose. The generator is an
external tool, not a dependency:

```bash
uv tool install "openapi-python-client>=0.28,<0.31"
uv run opnsense-openapi build-client --version 26.7.11 --output ./opnsense-client
```

### Complete Setup

`setup` downloads the OPNsense source, generates a fresh spec and builds a typed client from it,
all under the output directory (default `./opnsense-client`, never inside the installed package):

```bash
uv run opnsense-openapi setup 25.7.6 --output ./opnsense-client
```

### Accessing OPNsense Through an SSH Tunnel

When the OPNsense instance is only reachable through a bastion host, use an SSH
SOCKS proxy or a local port-forward.

**Option A — SOCKS proxy (`ssh -D`)**: remote DNS, best when the OPNsense
hostname only resolves inside the remote network:

```bash
# In a separate terminal, open the SOCKS proxy:
ssh -D 1080 -N user@bastion
```

```python
# Install SOCKS support first:
# pip install "opnsense-openapi[socks]"
from opnsense_openapi import OPNsenseClient

client = OPNsenseClient(
    base_url="https://opnsense.internal",
    api_key="your-key",
    api_secret="your-secret",
    proxy="socks5h://127.0.0.1:1080",  # 'socks5h' resolves DNS through the tunnel
    # Omit verify_ssl when the certificate is trusted; False is only for a certificate you
    # cannot trust on a path you control (see "TLS certificates" below).
    verify_ssl=False,
)
```

**Option B — local port-forward (`ssh -L`)**: no proxy needed, point
`base_url` directly at the forwarded port:

```bash
# Forward local port 8443 to opnsense:443 through the bastion:
ssh -L 8443:opnsense.internal:443 -N user@bastion
```

```python
from opnsense_openapi import OPNsenseClient

client = OPNsenseClient(
    base_url="https://localhost:8443",
    api_key="your-key",
    api_secret="your-secret",
    # The certificate names the firewall, not localhost; False is acceptable only because the
    # tunnel is yours (see "TLS certificates" below).
    verify_ssl=False,
)
```

### TLS Certificates

The client and the commands that contact a firewall (`validate`, `serve-docs`, and `build-client`
when it detects the version) verify the firewall's certificate. For a self-signed or private-CA
certificate, trust it rather than turning verification off:

```bash
export SSL_CERT_FILE=/path/to/opnsense-ca.pem   # PEM file with the certificate or its CA
```

To turn verification off for one run, pass `--insecure`; to turn it off for a shell, set
`OPNSENSE_VERIFY_SSL` to `false`, `0`, `no` or `off` (`true`, `1`, `yes` and `on` verify; any other
value is an error). A warning is printed when verification is off. Do this only for a certificate
you cannot trust on a path you control, such as an SSH port-forward or an isolated test firewall.
[Client Usage](docs/usage/generated-client.md#tls-certificates) describes the setting, the
`ssl.SSLContext` form for programs, and when each choice is appropriate.

## CLI Commands

### Complete Setup

```bash
opnsense-openapi setup [VERSION] [OPTIONS]

Options:
  -o, --output PATH            Directory for the new spec and the client (default: ./opnsense-client)
  -c, --cache PATH             Cache directory for source files (default: tmp/opnsense_source)
  --force                      Re-download source even when cached
  -m, --meta TEXT              Packaging metadata: none, poetry, setup, pdm, uv (default: none)
  --overwrite                  Overwrite an existing client in the output directory
  --allow-untested-generator   Only warn when openapi-python-client is outside the tested range
  --insecure                   Do not verify the firewall's TLS certificate (see TLS Certificates)
```

This convenience command runs all three steps:
1. Downloads OPNsense source code
2. Generates an OpenAPI specification into `<output>/spec/`
3. Builds a typed Python client from that spec into `<output>`

It needs the external `openapi-python-client` and checks it before downloading anything.

**Example:**
```bash
opnsense-openapi setup 25.7.6
```

### Download Controller Sources

```bash
opnsense-openapi download [VERSION] [OPTIONS]

Options:
  -d, --dest PATH       Override the cache directory (default: tmp/opnsense_source)
  --force / --no-force  Re-download files even if cached
```

The command clones `https://github.com/opnsense/core` at the requested tag, caches
it locally, and extracts the controller files that downstream parsing and code
generation steps consume.

### Generate OpenAPI Spec

```bash
opnsense-openapi generate [VERSION] [OPTIONS]

Options:
  -o, --output PATH  Output directory for OpenAPI spec (default: specs/)
  -c, --cache PATH   Cache directory for source files (default: tmp/opnsense_source)
  --force            Re-download source even when cached
```

Generates an OpenAPI 3.0 specification from OPNsense controller source code. The spec is saved to the specs directory and can be used for client generation or documentation.

### Build Python Client (Optional)

```bash
opnsense-openapi build-client --output PATH [OPTIONS]

Options:
  -o, --output PATH            Directory to write the client into (required; not inside this package)
  -v, --version TEXT           OPNsense version (e.g., '25.7.6'). Auto-detects if not specified.
  -m, --meta TEXT              Packaging metadata: none, poetry, setup, pdm, uv (default: none)
  --overwrite                  Overwrite an existing client in the output directory
  --no-auto-detect             Disable auto-detection (requires --version)
  --allow-untested-generator   Only warn when openapi-python-client is outside the tested range
```

Runs the external `openapi-python-client` (tested with `>=0.28,<0.31`) on the bundled spec that
matches the version. The package is always named `opnsense_openapi_client`. With `--meta none`
the package is `<output>/opnsense_openapi_client`; put `<output>` on `PYTHONPATH` to import it.
On failure the generator's error output is shown.

### Diff Specs

```bash
opnsense-openapi diff FROM TO [OPTIONS]

Options:
  -f, --format TEXT    Output format: text or json (default: text)
  -m, --module TEXT    Only compare one module (e.g., 'core')
```

Lists the endpoints added, removed and renamed between two bundled specs.

### Serve Documentation

```bash
opnsense-openapi serve-docs [OPTIONS]

Options:
  -v, --version TEXT    OPNsense version (e.g., '25.7.6'). Auto-detects if not specified.
  -p, --port INTEGER    Port to run server on (default: 8080)
  -h, --host TEXT       Host to bind to (default: 127.0.0.1)
  -l, --list            List available spec versions and exit
  --no-auto-detect      Disable auto-detection (requires --version)
  --allow-remote        Allow a --host other than localhost or a loopback address
  --allowed-host TEXT   Extra host name clients use to reach the server (repeatable)
  --insecure            Do not verify the firewall's TLS certificate (see TLS Certificates)
```

Launch a local Swagger UI server to browse the generated OpenAPI documentation.
If credentials are provided via environment variables (`OPNSENSE_URL`, `OPNSENSE_API_KEY`, `OPNSENSE_API_SECRET`), it acts as a proxy to the OPNsense instance, allowing you to test API calls directly from the browser.

### Display Tool Version

```bash
opnsense-openapi --version
```

## Development

### Running Tests

```bash
# Run all tests
just test

# Run with coverage
just coverage
```

### Code Quality

```bash
# Format code
just format

# Lint code
just lint
```

## Architecture

### Components

1. **Downloader** (`src/opnsense_openapi/downloader/`)
   - Clones OPNsense core repository from GitHub
   - Manages version-specific source code cache
   - Supports tag-based version selection

2. **Parser** (`src/opnsense_openapi/parser/`)
   - Parses PHP controller files using regex
   - Extracts namespace, class, and method information
   - Determines HTTP methods and parameters

3. **Generator** (`src/opnsense_openapi/generator/`)
   - Generates OpenAPI 3.0 specifications from PHP source
   - Infers response schemas from controller patterns
   - Creates reusable spec files for each version

4. **Client** (`src/opnsense_openapi/client/`)
   - Base HTTP client with OPNsense authentication
   - Handles API key/secret via Basic Auth
### How It Works

**Quick Setup (Recommended):**
```bash
opnsense-openapi setup 25.7.6
```

**Or step-by-step:**
1. **Download**: Clone OPNsense core repository for specified version
2. **Parse**: Scan `src/opnsense/mvc/app/controllers/OPNsense/*/Api/` for controllers
3. **Extract**: Parse controller classes to find public `*Action()` methods
4. **Generate Spec**: Create OpenAPI 3.0 specification from parsed controllers
5. **Use**: Call `OPNsenseClient` with the bundled spec, or build a typed client with `build-client`

### URL Mapping

OPNsense API URLs follow the pattern:
```
/api/{module}/{controller}/{command}/[params]
```

For example:
- PHP: `OPNsense\Firewall\Api\AliasController::searchItemAction()`
- URL: `/api/firewall/alias/searchItem`
- Python: `client.get("firewall", "alias", "searchItem")` or `client.call_endpoint("/api/firewall/alias/searchItem")`

## Example: Generated Client Structure

`opnsense-openapi build-client --output ./out --version 25.7.6` (default `--meta none`) writes:

```
out/
└── opnsense_openapi_client/
    ├── __init__.py
    ├── client.py           # HTTP client
    ├── models/             # Response models
    └── api/                # API endpoints, one package per OPNsense module tag
```

## Limitations

- Requires git to be installed for downloading OPNsense source
- `build-client` and `setup` need the external `openapi-python-client` (`>=0.28,<0.31` is tested)
- Some complex XML model definitions may not parse perfectly
- Requires access to OPNsense instance for version auto-detection

## Contributing

See `CLAUDE.md` for development guidelines and coding standards.

## License

MIT License. See `LICENSE`.
