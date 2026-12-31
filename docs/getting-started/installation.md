---
title: Installation Guide
description: How to install opnsense-openapi from PyPI or from source
audience:
  - users
  - contributors
tags:
  - getting-started
  - setup
---

# Installation Guide

## Requirements

- Python 3.12 or higher
- pip or uv

## Install from PyPI

### Using pip

```bash
pip install opnsense-openapi
```

### Using uv (recommended)

```bash
uv pip install opnsense-openapi
```

## Install from Source

### Clone the Repository

```bash
git clone https://github.com/endavis/opnsense-openapi.git
cd opnsense-openapi
```

### Install in Development Mode

```bash
# Creates .venv and installs the project, editable, with every extra from uv.lock
uv sync --all-extras --dev
```

The development tools, `doit` included, live in the `dev` and `security` extras, and a plain
`uv sync` uninstalls them. Every sync after this first one is `doit install_dev`, which runs the
same command.

## Optional Dependencies

Install an extra with `pip install "opnsense-openapi[ui]"`.

- `ui` - Flask and Swagger UI, needed by `opnsense-openapi serve-docs`
- `socks` - SOCKS proxy support for the client, for use with `ssh -D`
- `dev` - the test, lint, type-check, docs and release tools, `doit` among them
- `security` - `pip-audit`, `bandit` and the other security tools

The development setup above installs every extra.

Building a typed client with `build-client` or `setup` also needs the external
`openapi-python-client`. See [Client Usage](../usage/generated-client.md#typed-client-optional).

## Verify Installation

Check that the package is installed correctly:

```python
import opnsense_openapi
print(opnsense_openapi.__version__)
```

Or from the command line:

```bash
opnsense-openapi --version
```

## Upgrading

### From PyPI

```bash
pip install --upgrade opnsense-openapi
```

### From Source

```bash
cd opnsense-openapi
git pull
doit install_dev
```

## Uninstallation

```bash
pip uninstall opnsense-openapi
```

## Troubleshooting

### Python Version Issues

Ensure you're using Python 3.12 or higher:

```bash
python --version
```

If you have multiple Python versions:

```bash
python3.12 -m pip install opnsense-openapi
```

### Wrong Python in the Project Environment

The project pins its Python version in `.python-version`, and uv builds `.venv` on that version. `python --version` reports whichever `python` comes first on your `PATH`, which may not be the project's. Setting `UV_PYTHON` overrides `.python-version`, which is how CI makes uv use the Python version it set up.

```bash
# Check the version .venv runs; --no-sync keeps uv from rebuilding it first
uv run --no-sync python --version

# Install the pinned version, if uv doesn't have it yet
uv python install

# Rebuild .venv on the pinned version, with the dev tools
uv sync --all-extras --dev
```

`uv sync` replaces a `.venv` built on a different version. `.python-version` is tracked, so change it only when the project moves to a new Python version.

### Virtual Environment Issues

If you encounter issues, try creating a fresh virtual environment:

```bash
rm -rf .venv
uv venv
source .venv/bin/activate
uv pip install opnsense-openapi
```

### Permission Errors

If you get permission errors, use a virtual environment instead of installing globally:

```bash
uv venv
source .venv/bin/activate
uv pip install opnsense-openapi
```

## Next Steps

- Read the [Usage Guide](../usage/basics.md) to learn how to use the package
- See the [CLI Guide](../usage/cli.md) for the `opnsense-openapi` command
- Check the [API Reference](../reference/api.md) for detailed documentation
- See [Examples](../examples/README.md) for usage examples
