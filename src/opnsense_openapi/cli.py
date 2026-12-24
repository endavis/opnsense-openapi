"""Command-line interface for the OPNsense API wrapper toolkit."""

from __future__ import annotations

import contextlib
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Annotated, Literal

import typer

from . import __version__
from .downloader import SourceDownloader

# ENFORCE: Ensure your generator file is named 'generator.py'
# or update this import to 'from .openapi_generator import OpenApiGenerator'
from .endpoints import _endpoint_module, diff_specs
from .generator import OpenApiGenerator
from .logging import LogLevel, setup_logging
from .parser import ControllerParser
from .specs import InvalidVersionError, find_best_matching_spec, list_available_specs
from .utils import normalize_release_version
from .validator import SpecValidator

app = typer.Typer(help="Generate and inspect OPNsense API wrappers.")


def _version_callback(show_version: bool) -> None:
    if show_version:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def main(
    _: Annotated[
        bool,
        typer.Option(
            "--version",
            is_eager=True,
            help="Print the current opnsense-api version and exit.",
            callback=_version_callback,
        ),
    ] = False,
    log_level: Annotated[
        LogLevel | None,
        typer.Option(
            "--log-level",
            help=(
                "Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL). "
                "Defaults to INFO, or DEBUG if the DEBUG env var is set."
            ),
        ),
    ] = None,
    log_file: Annotated[
        Path | None,
        typer.Option(
            "--log-file",
            help="Optional path for structured JSON log output.",
        ),
    ] = None,
) -> None:
    """Global CLI options."""
    setup_logging(level=log_level, log_file=log_file)


def _release_version_or_exit(version: str) -> str:
    """Return ``version`` without a ``v`` prefix, or exit 1 if it is not ``XX.X[.X]``."""
    try:
        return normalize_release_version(version)
    except ValueError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc


@app.command()
def download(
    version: Annotated[str, typer.Argument(help="OPNsense release tag, e.g. 24.7")],
    dest: Annotated[
        Path | None,
        typer.Option(
            "--dest",
            "-d",
            help="Directory for cached controller sources (defaults to tmp/opnsense_source).",
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force/--no-force", help="Re-download files even when cached."),
    ] = False,
) -> None:
    """Download controller files for the specified firmware release."""

    version = _release_version_or_exit(version)
    downloader = SourceDownloader(cache_dir=dest)
    try:
        controllers_path = downloader.download(version, force=force)
    except RuntimeError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    typer.secho(
        f"Stored controller files for {version} under {controllers_path}",
        fg=typer.colors.GREEN,
    )


@app.command()
def generate(
    version: Annotated[str, typer.Argument(help="OPNsense release tag, e.g. 24.7")],
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Output directory for generated OpenAPI spec (defaults to specs/).",
        ),
    ] = None,
    cache: Annotated[
        Path | None,
        typer.Option(
            "--cache",
            "-c",
            help="Directory for cached source files (defaults to tmp/opnsense_source).",
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force/--no-force", help="Re-download source even when cached."),
    ] = False,
) -> None:
    """Generate OpenAPI spec for the specified OPNsense version."""
    version = _release_version_or_exit(version)
    # Default to specs/ directory in package
    if output is None:
        output_dir = Path(__file__).parent / "specs"
    else:
        output_dir = output
    output_dir.mkdir(parents=True, exist_ok=True)
    downloader = SourceDownloader(cache_dir=cache)

    # Download source
    try:
        typer.echo(f"Downloading OPNsense {version} source...")
        controllers_path = downloader.download(version, force=force)
    except RuntimeError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    # --- FIX START ---
    # Derive models path. The generator appends the Vendor (OPNsense),
    # so we must point to the root 'models' directory.
    # Structure: .../src/opnsense/mvc/app/models
    models_path = controllers_path.parent.parent / "models"
    # --- FIX END ---

    # Parse controllers
    typer.echo("Parsing controllers...")
    parser = ControllerParser()
    controllers = parser.parse_directory(controllers_path)
    typer.echo(f"  Found {len(controllers)} controllers")

    # Generate OpenAPI spec
    typer.echo("Generating OpenAPI specification...")
    generator = OpenApiGenerator(output_dir)

    # Validate models_path exists before passing
    valid_models_path = models_path if models_path.exists() else None
    if valid_models_path:
        typer.echo(f"  Using models directory: {valid_models_path}")
    else:
        typer.secho(
            "  Warning: Models directory not found. Schema generation will be skipped.",
            fg=typer.colors.YELLOW,
        )

    output_file = generator.generate(
        controllers,
        version,
        models_dir=valid_models_path,
    )

    typer.secho(f"Generated {output_file}", fg=typer.colors.GREEN)


@app.command()
def validate(
    version: Annotated[
        str | None,
        typer.Option(
            "--version",
            "-v",
            help="OPNsense version (e.g., '25.7.6'). Auto-detects if not specified.",
        ),
    ] = None,
    max_endpoints: Annotated[
        int,
        typer.Option(
            "--max-endpoints",
            "-n",
            help="Maximum number of endpoints to check.",
        ),
    ] = 50,
    no_auto_detect: Annotated[
        bool,
        typer.Option("--no-auto-detect", help="Disable auto-detection (requires --version)"),
    ] = False,
) -> None:
    """Validate the generated OpenAPI spec against a live OPNsense instance."""

    # 1. Setup Client
    opnsense_url = os.getenv("OPNSENSE_URL")
    api_key = os.getenv("OPNSENSE_API_KEY")
    api_secret = os.getenv("OPNSENSE_API_SECRET")

    if not all([opnsense_url, api_key, api_secret]):
        typer.secho(
            "Error: Live validation requires credentials.",
            fg=typer.colors.RED,
            err=True,
        )
        typer.echo(
            "Please set OPNSENSE_URL, OPNSENSE_API_KEY, and OPNSENSE_API_SECRET "
            "environment variables."
        )
        raise typer.Exit(code=1)

    try:
        from .client import OPNsenseClient

        client = OPNsenseClient(
            base_url=opnsense_url,  # type: ignore
            api_key=api_key,
            api_secret=api_secret,
            verify_ssl=os.getenv("OPNSENSE_VERIFY_SSL", "false").lower() == "true",
            auto_detect_version=not no_auto_detect,
            spec_version=version,
        )
    except Exception as e:
        typer.secho(f"Failed to initialize client: {e}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    # 2. Determine Version and Spec Path
    if not version and client._detected_version:
        version = client._detected_version
        typer.secho(f"✓ Detected version: {version}", fg=typer.colors.GREEN)
    elif not version:
        typer.secho(
            "Error: Could not determine version. Use --version.", fg=typer.colors.RED, err=True
        )
        raise typer.Exit(code=1)

    try:
        spec_path = find_best_matching_spec(version)
        typer.echo(f"Using spec file: {spec_path}")
    except InvalidVersionError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    except FileNotFoundError:
        typer.secho(
            f"Error: No spec found for {version}. Run 'opnsense-openapi generate {version}' first.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)

    # 3. Run Validation
    typer.echo(f"\nCrawling up to {max_endpoints} safe GET endpoints...")
    typer.echo("-" * 80)
    typer.echo(f"{'Method':<7} {'Status':<7} {'Result':<10} {'Path'}")
    typer.echo("-" * 80)

    validator = SpecValidator(client, spec_path)

    passed = 0
    failed = 0
    skipped = 0

    for result in validator.validate_endpoints(max_endpoints=max_endpoints):
        status = str(result["status"]) if result["status"] else "ERR"

        if result["valid"]:
            res_color = typer.colors.GREEN
            res_text = "VALID"
            passed += 1
        elif result["error"]:
            res_color = typer.colors.RED
            res_text = "INVALID"
            failed += 1
        else:
            res_color = typer.colors.YELLOW
            res_text = "SKIPPED"
            skipped += 1

        path_short = result["path"]
        if len(path_short) > 50:
            path_short = path_short[:47] + "..."

        typer.echo(
            f"{result['method']:<7} "
            f"{status:<7} "
            f"{typer.style(res_text, fg=res_color):<10} "
            f"{path_short}"
        )

        if not result["valid"] and result["error"]:
            typer.secho(f"  ↳ {result['error']}", fg=typer.colors.BRIGHT_BLACK)

    typer.echo("-" * 80)
    typer.echo(f"Summary: {passed} passed, {failed} failed, {skipped} skipped")

    if failed > 0:
        raise typer.Exit(code=1)


@app.command(name="build-client")
def build_client(
    version: Annotated[
        str | None,
        typer.Option(
            "--version",
            "-v",
            help="OPNsense version (e.g., '25.7.6'). Auto-detects if not specified.",
        ),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Output directory for the generated client package.",
        ),
    ] = None,
    meta: Annotated[
        str,
        typer.Option(
            "--meta",
            "-m",
            help="Meta type for the generated client (none, poetry, hatch, setuptools).",
        ),
    ] = "hatch",
    overwrite: Annotated[
        bool,
        typer.Option("--overwrite", help="Overwrite existing client directory."),
    ] = False,
    no_auto_detect: Annotated[
        bool,
        typer.Option("--no-auto-detect", help="Disable auto-detection (requires --version)"),
    ] = False,
) -> None:
    """Generate a Python client library from the OpenAPI spec using openapi-python-client."""
    import shutil
    import subprocess  # nosec B404  # invoked only via shutil.which-validated entry point

    # Check if openapi-python-client is installed
    if not shutil.which("openapi-python-client"):
        typer.secho(
            "Error: 'openapi-python-client' not found in PATH.", fg=typer.colors.RED, err=True
        )
        typer.echo("Install it with: uv tool install openapi-python-client")
        raise typer.Exit(code=1)

    # Determine version
    version_to_use = version
    if not version and not no_auto_detect:
        # Best-effort auto-detect; fall through to manual-input requirement on any failure.
        with contextlib.suppress(Exception):
            from .client import OPNsenseClient

            client = OPNsenseClient(
                base_url=os.getenv("OPNSENSE_URL", "https://opnsense.local"),
                api_key=os.getenv("OPNSENSE_API_KEY", ""),
                api_secret=os.getenv("OPNSENSE_API_SECRET", ""),
                verify_ssl=False,
                auto_detect_version=True,
            )
            version_to_use = client._detected_version

    if not version_to_use:
        typer.secho(
            "Error: Please specify --version (e.g. '25.7.6').", fg=typer.colors.RED, err=True
        )
        raise typer.Exit(code=1)

    # Find spec
    try:
        spec_path = find_best_matching_spec(version_to_use)
        typer.echo(f"Using spec file: {spec_path}")
    except InvalidVersionError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    except FileNotFoundError:
        typer.secho(
            f"Error: No spec found for {version_to_use}. Run 'generate' first.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)

    # Determine output path
    if output:
        output_path = output
    else:
        # Default: src/opnsense_openapi/generated/v{version_clean}
        version_clean = version_to_use.replace(".", "_")
        output_path = Path(__file__).parent / "generated" / f"v{version_clean}"

    typer.echo(f"Generating client in: {output_path}")

    # Construct command
    cmd = [
        "openapi-python-client",
        "generate",
        "--path",
        str(spec_path),
        "--output-path",
        str(output_path),
        "--meta",
        meta,
    ]

    if overwrite:
        cmd.append("--overwrite")

    # Execute
    try:
        subprocess.check_call(cmd)
        typer.secho(
            f"✓ Client generated successfully for OPNsense {version_to_use}", fg=typer.colors.GREEN
        )
    except subprocess.CalledProcessError as e:
        typer.secho(f"Error generating client: {e}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)


@app.command()
def setup(
    version: Annotated[str, typer.Argument(help="OPNsense release tag, e.g. 24.7")],
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help=(
                "Output directory for generated client "
                "(defaults to src/opnsense_openapi/generated/v{version})."
            ),
        ),
    ] = None,
    cache: Annotated[
        Path | None,
        typer.Option(
            "--cache",
            "-c",
            help="Directory for cached source files (defaults to tmp/opnsense_source).",
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option("--force/--no-force", help="Re-download source even when cached."),
    ] = False,
    meta: Annotated[
        str,
        typer.Option(
            "--meta",
            "-m",
            help="Meta type for the generated client (none, poetry, setup, pdm, uv).",
        ),
    ] = "setup",
    overwrite: Annotated[
        bool,
        typer.Option("--overwrite", help="Overwrite existing client directory."),
    ] = False,
) -> None:
    """Complete setup: download source, generate spec, and build Python client.

    This is a convenience command that runs all three steps:
    1. opnsense-openapi download {version}
    2. opnsense-openapi generate {version}
    3. opnsense-openapi build-client --version {version}

    Use this when setting up a new OPNsense version for the first time.
    """
    import shutil
    import subprocess  # nosec B404  # invoked only via shutil.which-validated entry point

    version = _release_version_or_exit(version)
    typer.echo("=" * 70)
    typer.echo(f"Setting up OPNsense {version}")
    typer.echo("=" * 70)
    typer.echo()

    # Check if openapi-python-client is installed
    if not shutil.which("openapi-python-client"):
        typer.secho(
            "Error: 'openapi-python-client' not found in PATH.", fg=typer.colors.RED, err=True
        )
        typer.echo("Install it with: uv tool install openapi-python-client")
        raise typer.Exit(code=1)

    # Step 1: Download source
    typer.echo(f"[1/3] Downloading OPNsense {version} source...")
    downloader = SourceDownloader(cache_dir=cache)
    try:
        controllers_path = downloader.download(version, force=force)
        typer.secho(f"  ✓ Downloaded to {controllers_path}", fg=typer.colors.GREEN)
    except RuntimeError as exc:
        typer.secho(f"  ✗ {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    typer.echo()

    # Step 2: Generate OpenAPI spec
    typer.echo("[2/3] Generating OpenAPI specification...")
    output_dir = Path(__file__).parent / "specs"
    output_dir.mkdir(parents=True, exist_ok=True)

    models_path = controllers_path.parent.parent / "models"
    parser = ControllerParser()
    controllers = parser.parse_directory(controllers_path)
    typer.echo(f"  Found {len(controllers)} controllers")

    generator = OpenApiGenerator(output_dir)
    valid_models_path = models_path if models_path.exists() else None

    if valid_models_path:
        typer.echo(f"  Using models directory: {valid_models_path}")
    else:
        typer.secho(
            "  Warning: Models directory not found. Schema generation will be skipped.",
            fg=typer.colors.YELLOW,
        )

    output_file = generator.generate(controllers, version, models_dir=valid_models_path)
    typer.secho(f"  ✓ Generated {output_file}", fg=typer.colors.GREEN)
    typer.echo()

    # Step 3: Build Python client
    typer.echo("[3/3] Building Python client...")

    # Determine output path
    if output:
        output_path = output
    else:
        version_clean = version.replace(".", "_")
        output_path = Path(__file__).parent / "generated" / f"v{version_clean}"

    typer.echo(f"  Output: {output_path}")

    # Construct command
    cmd = [
        "openapi-python-client",
        "generate",
        "--path",
        str(output_file),
        "--output-path",
        str(output_path),
        "--meta",
        meta,
    ]

    if overwrite:
        cmd.append("--overwrite")

    # Execute
    try:
        subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        typer.secho("  ✓ Client generated successfully", fg=typer.colors.GREEN)
    except subprocess.CalledProcessError as e:
        typer.secho(f"  ✗ Error generating client: {e}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    typer.echo()
    typer.echo("=" * 70)
    typer.secho(f"✓ Setup complete for OPNsense {version}!", fg=typer.colors.GREEN, bold=True)
    typer.echo("=" * 70)
    typer.echo()
    typer.echo("You can now use the client:")
    typer.echo()
    typer.echo("  from opnsense_openapi import OPNsenseClient")
    typer.echo("  client = OPNsenseClient(...)")
    typer.echo("  api = client.api")


@app.command(name="serve-docs")
def serve_docs(
    version: Annotated[
        str | None,
        typer.Option(
            "--version",
            "-v",
            help="OPNsense version (e.g., '25.7.6'). Auto-detects if not specified.",
        ),
    ] = None,
    port: Annotated[
        int,
        typer.Option("--port", "-p", help="Port to run server on"),
    ] = 8080,
    host: Annotated[
        str,
        typer.Option("--host", "-h", help="Host to bind to"),
    ] = "127.0.0.1",
    list_versions: Annotated[
        bool,
        typer.Option("--list", "-l", help="List available spec versions and exit"),
    ] = False,
    no_auto_detect: Annotated[
        bool,
        typer.Option("--no-auto-detect", help="Disable auto-detection (requires --version)"),
    ] = False,
) -> None:
    """Launch Swagger UI server for browsing OPNsense API documentation."""
    # List versions and exit
    if list_versions:
        typer.echo("Available OPNsense API spec versions:")
        for spec_version in list_available_specs():
            typer.echo(f"  - {spec_version}")
        return

    # Validate arguments
    if no_auto_detect and not version:
        typer.secho(
            "Error: --no-auto-detect requires --version to be specified",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)

    # Import Flask dependencies (only when needed)
    try:
        from flask import (
            Flask,
            Response,
            jsonify,
            make_response,
            redirect,
            request,
        )
        from flask_swagger_ui import get_swaggerui_blueprint
    except ImportError:
        typer.secho(
            "Error: Flask dependencies not installed.",
            fg=typer.colors.RED,
            err=True,
        )
        typer.echo("Install with: uv pip install opnsense-openapi[ui]")
        raise typer.Exit(code=1)

    # Determine which version to use
    version_to_use = version

    if not no_auto_detect and version is None:
        typer.echo("Attempting to auto-detect OPNsense version...")
        try:
            from .client import OPNsenseClient

            client = OPNsenseClient(
                base_url=os.getenv("OPNSENSE_URL", "https://opnsense.local"),
                api_key=os.getenv("OPNSENSE_API_KEY", ""),
                api_secret=os.getenv("OPNSENSE_API_SECRET", ""),
                verify_ssl=os.getenv("OPNSENSE_VERIFY_SSL", "false").lower() == "true",
                auto_detect_version=True,
            )
            if client._detected_version:
                version_to_use = client._detected_version
                typer.secho(f"✓ Detected version: {version_to_use}", fg=typer.colors.GREEN)
            else:
                typer.secho("⚠ Could not auto-detect version", fg=typer.colors.YELLOW)
        except Exception as e:
            typer.secho(f"⚠ Auto-detection failed: {e}", fg=typer.colors.YELLOW)

    # Find the spec file to use
    if version_to_use:
        try:
            spec_path = find_best_matching_spec(version_to_use)
            typer.echo(f"Using spec file: {spec_path}")
        except InvalidVersionError as exc:
            typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1) from exc
        except FileNotFoundError:
            typer.secho(
                f"Error: No spec file found for version {version_to_use}",
                fg=typer.colors.RED,
                err=True,
            )
            typer.echo(f"Available versions: {', '.join(list_available_specs())}")
            raise typer.Exit(code=1)
    else:
        # No version specified and auto-detect failed, use latest available
        available = list_available_specs()
        if not available:
            typer.secho(
                "Error: No spec files found in specs directory",
                fg=typer.colors.RED,
                err=True,
            )
            raise typer.Exit(code=1)
        version_to_use = available[-1]  # Use latest version
        spec_path = find_best_matching_spec(version_to_use)
        typer.echo(f"Using latest available spec: {version_to_use}")

    # Create Flask app
    flask_app = Flask(__name__)

    # Initialize OPNsense client for proxy if credentials are available
    opnsense_client = None
    opnsense_url = os.getenv("OPNSENSE_URL")
    api_key = os.getenv("OPNSENSE_API_KEY")
    api_secret = os.getenv("OPNSENSE_API_SECRET")

    if opnsense_url and api_key and api_secret:
        try:
            from .client import OPNsenseClient

            opnsense_client = OPNsenseClient(
                base_url=opnsense_url,
                api_key=api_key,
                api_secret=api_secret,
                verify_ssl=os.getenv("OPNSENSE_VERIFY_SSL", "false").lower() == "true",
            )
            typer.echo(f"✓ Proxy enabled for {opnsense_url}")
        except Exception as e:
            typer.secho(f"⚠ Could not initialize proxy client: {e}", fg=typer.colors.YELLOW)

    # Configure Swagger UI
    swagger_url = "/api/docs"
    api_url = "/api/spec"

    swaggerui_blueprint = get_swaggerui_blueprint(
        swagger_url,
        api_url,
        config={
            "app_name": f"OPNsense API Documentation - v{version_to_use}",
            "defaultModelsExpandDepth": -1,
            "docExpansion": "list",
            "displayRequestDuration": True,
            "filter": True,
        },
    )

    flask_app.register_blueprint(swaggerui_blueprint, url_prefix=swagger_url)

    # Serve the OpenAPI spec file
    @flask_app.route("/api/spec")
    def api_spec() -> Response:  # pragma: no cover - interactive Flask handler
        """Serve the OpenAPI specification file."""
        import json

        with open(spec_path, encoding="utf-8") as f:
            spec = json.load(f)

        # If proxy is enabled, update server URL to use the proxy
        if opnsense_client:
            spec["servers"] = [
                {
                    "url": f"http://{host}:{port}/proxy",
                    "description": "Local proxy to OPNsense instance",
                }
            ]

        return jsonify(spec)

    # Proxy endpoint to forward requests to OPNsense instance
    @flask_app.route("/proxy/<path:api_path>", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
    def proxy(  # pragma: no cover - interactive Flask handler
        api_path: str,
    ) -> tuple[Response, Literal[503]] | Response | tuple[Response, Literal[500]]:
        """Proxy requests to the actual OPNsense instance."""
        if not opnsense_client:
            return (
                jsonify(
                    {
                        "error": "Proxy not configured",
                        "message": (
                            "Set OPNSENSE_URL, OPNSENSE_API_KEY, and OPNSENSE_API_SECRET "
                            "environment variables"
                        ),
                    }
                ),
                503,
            )

        try:
            # Build full URL to OPNsense instance
            # api_path includes 'api/' prefix from the Swagger spec paths
            url = f"{opnsense_client.base_url}/{api_path}"

            # Get request data
            json_data = request.get_json(silent=True) if request.is_json else None
            params = dict(request.args)

            # Forward the request using the underlying httpx client
            httpx_response = opnsense_client._client.request(
                method=request.method,
                url=url,
                params=params,
                json=json_data,
            )
            httpx_response.raise_for_status()

            # Parse response as JSON
            response_data = httpx_response.json()

            # Create response with CORS headers
            response = make_response(jsonify(response_data))
            response.headers["Access-Control-Allow-Origin"] = "*"
            response.headers["Access-Control-Allow-Methods"] = (
                "GET, POST, PUT, DELETE, PATCH, OPTIONS"
            )
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"

            return response

        except Exception as e:
            error_response = jsonify({"error": "Proxy request failed", "message": str(e)})
            error_response.headers["Access-Control-Allow-Origin"] = "*"
            return error_response, 500

    # Handle OPTIONS requests for CORS preflight
    @flask_app.route("/proxy/<path:api_path>", methods=["OPTIONS"])
    def proxy_options(api_path: str) -> Response:  # pragma: no cover - interactive Flask handler
        """Handle CORS preflight requests."""
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, PATCH, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        return response

    # Root redirect
    @flask_app.route("/")
    def index() -> Response:  # pragma: no cover - interactive Flask handler
        """Redirect to Swagger UI."""
        return redirect(swagger_url)  # type: ignore

    # Start server
    typer.echo("=" * 70)
    typer.secho("🚀 OPNsense API Documentation Server", fg=typer.colors.CYAN, bold=True)
    typer.echo("=" * 70)
    typer.echo(f"\n📖 Open your browser to: http://{host}:{port}/api/docs")
    typer.echo(f"📄 Serving spec for version: {version_to_use}")
    typer.echo("\n💡 Tip: Use Ctrl+C to stop the server\n")

    flask_app.run(host=host, port=port, debug=False)  # pragma: no cover - blocking server


@app.command()
def diff(
    from_version: Annotated[str, typer.Argument(help="Baseline OPNsense version.")],
    to_version: Annotated[str, typer.Argument(help="Target OPNsense version.")],
    output_format: Annotated[
        Literal["text", "json"],
        typer.Option("--format", "-f", help="Output format: text or json."),
    ] = "text",
    module: Annotated[
        str | None,
        typer.Option("--module", "-m", help="Only compare one module (e.g., 'core')."),
    ] = None,
) -> None:
    """Show endpoints added, removed and renamed between two bundled spec versions."""
    try:
        result = diff_specs(from_version, to_version, module=module)
    except FileNotFoundError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        typer.echo(f"Available versions: {', '.join(list_available_specs())}", err=True)
        raise typer.Exit(1) from exc
    except ValueError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from exc

    if output_format == "json":
        payload = {
            "from": {"version": from_version, "spec": result.from_spec.name},
            "to": {"version": to_version, "spec": result.to_spec.name},
            "module": module,
            "added": [{"method": m, "path": p} for p, m in result.added],
            "removed": [{"method": m, "path": p} for p, m in result.removed],
            "renamed": [{"method": m, "from": a, "to": b} for a, b, m in result.renamed],
        }
        typer.echo(json.dumps(payload, indent=2))
        return

    header = f"Comparing {result.from_spec.name} -> {result.to_spec.name}"
    if module is not None:
        header += f" (module: {module})"
    typer.echo(header)
    if result.is_empty:
        typer.echo("No endpoint changes.")
        return
    by_module: dict[str, list[str]] = defaultdict(list)
    for sign, entries in (("+", result.added), ("-", result.removed)):
        for path, method in entries:
            by_module[_endpoint_module(path)].append(f"  {sign} {method} {path}")
    for old_path, new_path, method in result.renamed:
        by_module[_endpoint_module(new_path)].append(f"  ~ {method} {old_path} -> {new_path}")
    for name in sorted(by_module):
        typer.echo(f"{name}:")
        for line in by_module[name]:
            typer.echo(line)
    summary = f"{len(result.added)} added, {len(result.removed)} removed"
    if result.renamed:
        summary += f", {len(result.renamed)} renamed"
    typer.echo(summary)
