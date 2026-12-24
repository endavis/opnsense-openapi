---
title: opnsense-openapi Documentation
description: What opnsense-openapi is and where to find each part of its documentation
audience:
  - users
  - contributors
tags:
  - overview
  - getting-started
---

# opnsense-openapi Documentation

## Overview

opnsense-openapi is a Python client and OpenAPI toolkit for the OPNsense firewall API. It
bundles an OpenAPI spec for each OPNsense release. The spec for a release is generated from that
release's PHP controller source. You can use the specs to call the API, to list and describe
endpoints, to check that an endpoint exists on a given version, to browse the API in Swagger UI,
and to build a typed client.

The source is on [GitHub](https://github.com/endavis/opnsense-openapi) and the package is on
[PyPI](https://pypi.org/project/opnsense-openapi/).

## Quick Start

```bash
pip install opnsense-openapi
```

```python
import os

from opnsense_openapi import OPNsenseClient

client = OPNsenseClient(
    base_url=os.environ["OPNSENSE_URL"],
    api_key=os.environ["OPNSENSE_API_KEY"],
    api_secret=os.environ["OPNSENSE_API_SECRET"],
)
print(client.get("core", "firmware", "info"))
```

## Documentation Sections

### For Users

- **[Installation](getting-started/installation.md)**: install from PyPI or from source
- **[Usage Guide](usage/basics.md)**: create a client, call and describe endpoints, handle errors
- **[CLI Guide](usage/cli.md)**: every `opnsense-openapi` command with its options
- **[Client Usage](usage/generated-client.md)**: proxies, TLS and the optional typed client
- **[Endpoint Lookup](usage/endpoint-lookup.md)**: offline endpoint checks and spec diffs
- **[Examples](examples/README.md)**: runnable scripts, with a mock firewall for trying them
- **[API Reference](reference/api.md)**: the Python API

### For Contributors

- **[Contributing Guide](https://github.com/endavis/opnsense-openapi/blob/main/.github/CONTRIBUTING.md)**: development workflow, coding standards and best practices
- **[Code of Conduct](https://github.com/endavis/opnsense-openapi/blob/main/.github/CODE_OF_CONDUCT.md)**: community guidelines
- **[Architecture](development/architecture.md)**: how the downloader, parser and generator fit together
- **[Decisions](decisions/README.md)**: the architecture decision records
- **[AI First 5 Minutes](development/ai/first-5-minutes.md)**: walkthrough of the AI agent workflow (primary agent: Claude Code)
- **[AI Agent Setup](development/AI_SETUP.md)**: setup guide for AI coding assistants

### Tooling roles

The project layers a small runtime package, a heavier set of development tools, and `doit` as the dev task runner. Knowing which tool belongs to which audience prevents the most common architectural mistake: treating `doit` as if it were the application's user-facing CLI. See [Tooling Roles and Architectural Boundaries](development/tooling-roles.md) for the full breakdown.

## Support

- **Issues:** [GitHub Issues](https://github.com/endavis/opnsense-openapi/issues)
- **Security:** See [SECURITY.md](https://github.com/endavis/opnsense-openapi/blob/main/.github/SECURITY.md)

## License

This project is licensed under the MIT License - see the [LICENSE](https://github.com/endavis/opnsense-openapi/blob/main/LICENSE) file for details.
