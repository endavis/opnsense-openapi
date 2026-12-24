# OPNsense API Python Wrapper Generator

A Python client and OpenAPI toolkit for the OPNsense API. It bundles an OpenAPI spec for each OPNsense release, generated from that release's controller source code.

## Overview

The generator downloads OPNsense source code from GitHub, parses the PHP controller files to find API endpoints, and writes an OpenAPI 3.0 spec for the release. `OPNsenseClient` reads the bundled spec that matches your firewall, so you can list, describe and call any endpoint. A typed client with models is available on request.

## Features

- **One client**: `OPNsenseClient` is the only object that sends requests, on your own session, proxy, transport and auth
- **Spec-driven calls**: list, describe and call any endpoint from the bundled spec of your OPNsense version
- **Version-agnostic**: auto-detects the OPNsense version and picks the matching bundled spec
- **OpenAPI-based**: generates OpenAPI 3.0 specs from OPNsense PHP source code
- **Offline lookups**: check that an endpoint exists on a version, or diff two versions, without a firewall
- **Optional typed client**: `build-client` writes a typed package with the external `openapi-python-client`, into a directory you choose

## Installation

```bash
pip install opnsense-openapi
# or
uv pip install opnsense-openapi
```

The package needs Python 3.12 or newer. Extras: `ui` for `serve-docs` (`pip install "opnsense-openapi[ui]"`)
and `socks` for SOCKS proxies. To work on the project itself, see [Development](#development).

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
opnsense-openapi build-client --version 26.7.11 --output ./opnsense-client
```

### Complete Setup

`setup` downloads the OPNsense source, generates a fresh spec and builds a typed client from it,
all under the output directory (default `./opnsense-client`, never inside the installed package):

```bash
opnsense-openapi setup 26.7.11 --output ./opnsense-client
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

Run `opnsense-openapi --help` for the list and `opnsense-openapi COMMAND --help` for the options
of one command. The [CLI Guide](docs/usage/cli.md) describes every command and option.

| Command | What it does |
| --- | --- |
| `download VERSION` | Fetch the OPNsense controller source for a release into a cache directory. |
| `generate VERSION` | Build an OpenAPI spec from that source. |
| `validate` | Check a bundled spec against a running firewall. |
| `build-client --output DIR` | Write a typed client package from a bundled spec. |
| `setup VERSION` | Run `download`, `generate` and `build-client` in one step. |
| `serve-docs` | Serve Swagger UI for a bundled spec. |
| `diff FROM TO` | List the endpoints added, removed and renamed between two bundled specs. |

Examples:

```bash
opnsense-openapi --version
opnsense-openapi diff 26.7.8 26.7.11 --module core
opnsense-openapi generate 26.7.11 --output ./specs
opnsense-openapi serve-docs --list
```

`generate` writes into the package's own `specs` directory unless you pass `--output`.
`validate`, `serve-docs` and `build-client` read `OPNSENSE_URL`, `OPNSENSE_API_KEY` and
`OPNSENSE_API_SECRET` when they contact a firewall.

## Development

Clone the repository and install it with every extra:

```bash
git clone https://github.com/endavis/opnsense-openapi.git
cd opnsense-openapi
uv sync --all-extras --dev
```

Tasks run through `doit`. Run `uv run doit list` to see them all.

```bash
uv run doit code_test       # run the tests
uv run doit code_coverage   # run the tests with coverage
uv run doit code_format     # format the code
uv run doit code_lint       # lint the code
uv run doit code_check      # every check CI runs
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
opnsense-openapi setup 26.7.11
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

`opnsense-openapi build-client --output ./out --version 26.7.11` (default `--meta none`) writes:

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

See [CONTRIBUTING.md](.github/CONTRIBUTING.md) for the workflow and [CLAUDE.md](CLAUDE.md) for development guidelines and coding standards.

## License

MIT License. See `LICENSE`.
