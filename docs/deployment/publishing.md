---
title: Publishing to PyPI
description: Release-time procedure for publishing the package to PyPI
audience:
  - contributors
tags:
  - release
  - pypi
  - deployment
---

# Publishing to PyPI

## One-Time Setup

### 1. Create PyPI Account

1. Go to https://pypi.org/account/register/
2. Create an account and verify your email
3. Enable 2FA (required for new projects)

### 2. Create API Token

1. Go to https://pypi.org/manage/account/token/
2. Click "Add API token"
3. Token name: `opnsense-openapi` (or any name)
4. Scope: "Entire account" (for first upload), then you can create project-scoped tokens
5. Copy the token (starts with `pypi-`)

### 3. Store Token Securely

Option A - Environment variable:
```bash
export PYPI_TOKEN="pypi-your-token-here"
```

Option B - Add to shell profile (~/.bashrc or ~/.zshrc):
```bash
export PYPI_TOKEN="pypi-your-token-here"
```

Option C - Use a .env file (don't commit this!):
```bash
echo 'PYPI_TOKEN=pypi-your-token-here' >> .env
source .env
```

### 4. (Optional) Setup TestPyPI

For testing uploads before going to production:

1. Create account at https://test.pypi.org/account/register/
2. Create token at https://test.pypi.org/manage/account/token/
3. Store as `TEST_PYPI_TOKEN`

## Publishing Workflow

Releases go through a release PR and a tag; the publish workflow runs when the tag is pushed.
See [Release Automation](../development/release-and-automation.md#release-management) for the
full flow. The steps are:

```bash
# 1. Open the release PR (bumps the version and writes the changelog)
uv run doit release_create

# 2. After the PR is merged, tag main; this starts the publish workflow
uv run doit release_tag
```

### Publishing by hand

`doit package_publish` builds the package and uploads it with `uv publish`. It reads the token
from `PYPI_TOKEN`:

```bash
uv run doit code_check        # run every check first
uv run doit package_publish
```

### Testing with TestPyPI

Pre-releases go to TestPyPI; see
[Pre-releases (TestPyPI)](../development/release-and-automation.md#pre-releases-testpypi).
To install one and verify it:

```bash
pip install --index-url https://test.pypi.org/simple/ opnsense-openapi
```

## Available Commands

| Command | Description |
|---------|-------------|
| `uv run doit package_build` | Build wheel and sdist |
| `uv run doit package_publish` | Build and upload to PyPI |
| `uv run doit release_create` | Open the release PR |
| `uv run doit release_tag` | Tag main after the release PR merges |

## Troubleshooting

### "Project not found" error
First upload requires "Entire account" scoped token. After first upload, you can create a project-scoped token.

### "Invalid token" error
Make sure `PYPI_TOKEN` environment variable is set and starts with `pypi-`.

### Package already exists
Version numbers can't be reused. Bump the version and try again.
