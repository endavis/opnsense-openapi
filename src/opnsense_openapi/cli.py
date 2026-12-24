"""Command-line interface for the OPNsense API wrapper toolkit."""

from __future__ import annotations

import contextlib
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Annotated, Literal

import typer

# ENFORCE: Ensure your generator file is named 'generator.py'
# or update this import to 'from .openapi_generator import OpenApiGenerator'
from . import __version__, client_builder, docs_server
from .client_builder import (
    DEFAULT_META,
    META_TYPES,
    BuildResult,
    ClientBuildError,
    check_generator_version,
    find_generator,
    read_generator_version,
)
from .downloader import SourceDownloader
from .endpoints import _endpoint_module, diff_specs
from .generator import OpenApiGenerator
from .logging import LogLevel, setup_logging
from .parser import ControllerParser
from .specs import InvalidVersionError, find_best_matching_spec, list_available_specs
from .tls import VERIFY_SSL_ENV, InvalidVerifySettingError, resolve_verify_ssl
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


InsecureOption = Annotated[
    bool,
    typer.Option(
        "--insecure",
        help=(
            f"Do not verify the firewall's TLS certificate. Certificates are verified unless this "
            f"option is given or {VERIFY_SSL_ENV} is false, 0, no or off."
        ),
    ),
]


def _verify_ssl_or_exit(insecure: bool) -> bool:
    """Return whether to verify certificates, exiting 1 on an unrecognised setting.

    Prints a warning to stderr when verification is off.
    """
    try:
        verify_ssl = resolve_verify_ssl(insecure=insecure)
    except InvalidVerifySettingError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc
    if not verify_ssl:
        typer.secho(
            "Warning: TLS certificate verification is off; the API key and secret are sent "
            "to whatever answers at the firewall address.",
            fg=typer.colors.YELLOW,
            err=True,
        )
    return verify_ssl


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
    insecure: InsecureOption = False,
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

    verify_ssl = _verify_ssl_or_exit(insecure)
    try:
        from .client import OPNsenseClient

        client = OPNsenseClient(
            base_url=opnsense_url,  # type: ignore
            api_key=api_key,
            api_secret=api_secret,
            verify_ssl=verify_ssl,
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


def _build_or_exit(
    version_or_spec: str | Path,
    output: Path,
    meta: str,
    overwrite: bool,
    allow_untested_generator: bool,
) -> BuildResult:
    """Run :func:`build_client`, printing its error and exiting 1 on failure."""
    try:
        return client_builder.build_client(
            version_or_spec,
            output,
            meta=meta,
            overwrite=overwrite,
            allow_untested_generator=allow_untested_generator,
        )
    except ClientBuildError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc


def _print_client_usage(result: BuildResult) -> None:
    """Tell the user how to import the generated client."""
    typer.echo(f"Client written to {result.project_dir} (spec {result.spec_version}).")
    typer.echo(f"Add {result.import_root} to PYTHONPATH (or install it), then:")
    typer.echo("  import opnsense_openapi_client")


@app.command(name="build-client")
def build_client(
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Directory to write the client into (not inside this package).",
        ),
    ],
    version: Annotated[
        str | None,
        typer.Option(
            "--version",
            "-v",
            help="OPNsense version (e.g., '25.7.6'). Auto-detects if not specified.",
        ),
    ] = None,
    meta: Annotated[
        str,
        typer.Option(
            "--meta",
            "-m",
            help=f"Packaging metadata to generate: {', '.join(META_TYPES)}.",
        ),
    ] = DEFAULT_META,
    overwrite: Annotated[
        bool,
        typer.Option("--overwrite", help="Overwrite an existing client in the output directory."),
    ] = False,
    no_auto_detect: Annotated[
        bool,
        typer.Option("--no-auto-detect", help="Disable auto-detection (requires --version)"),
    ] = False,
    allow_untested_generator: Annotated[
        bool,
        typer.Option(
            "--allow-untested-generator",
            help="Only warn when openapi-python-client is outside the tested version range.",
        ),
    ] = False,
    insecure: InsecureOption = False,
) -> None:
    """Generate a typed client package with the external openapi-python-client."""
    # Determine version
    version_to_use = version
    if not version and not no_auto_detect:
        opnsense_url = os.getenv("OPNSENSE_URL")
        if not opnsense_url:
            typer.secho(
                "Error: Please specify --version (e.g. '25.7.6') or set OPNSENSE_URL, "
                "OPNSENSE_API_KEY and OPNSENSE_API_SECRET to detect it from the firewall.",
                fg=typer.colors.RED,
                err=True,
            )
            raise typer.Exit(code=1)
        verify_ssl = _verify_ssl_or_exit(insecure)
        # Best-effort auto-detect; fall through to manual-input requirement on any failure.
        with contextlib.suppress(Exception):
            from .client import OPNsenseClient

            client = OPNsenseClient(
                base_url=opnsense_url,
                api_key=os.getenv("OPNSENSE_API_KEY", ""),
                api_secret=os.getenv("OPNSENSE_API_SECRET", ""),
                verify_ssl=verify_ssl,
                auto_detect_version=True,
            )
            version_to_use = client._detected_version

    if not version_to_use:
        typer.secho(
            "Error: Please specify --version (e.g. '25.7.6').", fg=typer.colors.RED, err=True
        )
        raise typer.Exit(code=1)

    result = _build_or_exit(version_to_use, output, meta, overwrite, allow_untested_generator)
    typer.secho(
        f"Client generated for OPNsense {version_to_use} with openapi-python-client "
        f"{result.generator_version}",
        fg=typer.colors.GREEN,
    )
    _print_client_usage(result)


@app.command()
def setup(
    version: Annotated[str, typer.Argument(help="OPNsense release tag, e.g. 24.7")],
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help=(
                "Directory for the new spec and the generated client "
                "(not inside this package; default ./opnsense-client)."
            ),
        ),
    ] = Path("opnsense-client"),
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
            help=f"Packaging metadata to generate: {', '.join(META_TYPES)}.",
        ),
    ] = DEFAULT_META,
    overwrite: Annotated[
        bool,
        typer.Option("--overwrite", help="Overwrite an existing client in the output directory."),
    ] = False,
    allow_untested_generator: Annotated[
        bool,
        typer.Option(
            "--allow-untested-generator",
            help="Only warn when openapi-python-client is outside the tested version range.",
        ),
    ] = False,
) -> None:
    """Download the source, generate a spec and build a typed client from it.

    The new spec is written to ``<output>/spec/`` and the client next to it; nothing is
    written into the installed package. Steps:
    1. opnsense-openapi download {version}
    2. opnsense-openapi generate {version} --output <output>/spec
    3. opnsense-openapi build-client --version {version} --output <output>
    """
    version = _release_version_or_exit(version)
    typer.echo("=" * 70)
    typer.echo(f"Setting up OPNsense {version}")
    typer.echo("=" * 70)
    typer.echo()

    # Fail before the download when the generator cannot run.
    try:
        executable = find_generator()
        check_generator_version(
            read_generator_version(executable), allow_untested=allow_untested_generator
        )
    except ClientBuildError as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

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
    spec_dir = output / "spec"
    spec_dir.mkdir(parents=True, exist_ok=True)

    models_path = controllers_path.parent.parent / "models"
    parser = ControllerParser()
    controllers = parser.parse_directory(controllers_path)
    typer.echo(f"  Found {len(controllers)} controllers")

    generator = OpenApiGenerator(spec_dir)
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
    result = _build_or_exit(output_file, output, meta, overwrite, allow_untested_generator)
    typer.secho("  ✓ Client generated successfully", fg=typer.colors.GREEN)
    typer.echo()
    typer.echo("=" * 70)
    typer.secho(f"✓ Setup complete for OPNsense {version}!", fg=typer.colors.GREEN, bold=True)
    typer.echo("=" * 70)
    typer.echo()
    _print_client_usage(result)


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
    allow_remote: Annotated[
        bool,
        typer.Option(
            "--allow-remote",
            help="Allow --host to be an address other than localhost or a loopback IP.",
        ),
    ] = False,
    allowed_host: Annotated[
        list[str] | None,
        typer.Option(
            "--allowed-host",
            help="Extra host name clients use to reach the server (repeatable).",
        ),
    ] = None,
    insecure: InsecureOption = False,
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

    # Check the optional ui extra before doing anything else.
    try:
        docs_server.require_flask()
    except docs_server.DocsServerUnavailableError:
        typer.secho(
            "Error: Flask dependencies not installed.",
            fg=typer.colors.RED,
            err=True,
        )
        typer.echo("Install with: uv pip install opnsense-openapi[ui]")
        raise typer.Exit(code=1)

    if not allow_remote and not docs_server.is_loopback_host(host):
        typer.secho(
            f"Error: --host {host} is not a loopback address. Pass --allow-remote to listen "
            "on it; every client that can reach the port can then use the proxy.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)

    # Only a configured firewall address is contacted, so only then does the setting apply.
    opnsense_url = os.getenv("OPNSENSE_URL")
    verify_ssl = _verify_ssl_or_exit(insecure) if opnsense_url else True

    # Determine which version to use
    version_to_use = version

    if not no_auto_detect and version is None and not opnsense_url:
        typer.echo("OPNSENSE_URL is not set; skipping version auto-detection.")
    elif not no_auto_detect and version is None:
        typer.echo("Attempting to auto-detect OPNsense version...")
        try:
            from .client import OPNsenseClient

            client = OPNsenseClient(
                base_url=str(opnsense_url),
                api_key=os.getenv("OPNSENSE_API_KEY", ""),
                api_secret=os.getenv("OPNSENSE_API_SECRET", ""),
                verify_ssl=verify_ssl,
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

    # Initialize OPNsense client for proxy if credentials are available
    opnsense_client = None
    api_key = os.getenv("OPNSENSE_API_KEY")
    api_secret = os.getenv("OPNSENSE_API_SECRET")

    if opnsense_url and api_key and api_secret:
        try:
            from .client import OPNsenseClient

            opnsense_client = OPNsenseClient(
                base_url=opnsense_url,
                api_key=api_key,
                api_secret=api_secret,
                verify_ssl=verify_ssl,
            )
            typer.echo(f"✓ Proxy enabled for {opnsense_url}")
        except Exception as e:
            typer.secho(f"⚠ Could not initialize proxy client: {e}", fg=typer.colors.YELLOW)

    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        typer.secho(f"Error: Could not read spec {spec_path}: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    settings = docs_server.DocsServerSettings(
        host=host,
        port=port,
        title=f"OPNsense API Documentation - v{version_to_use}",
        extra_hosts=tuple(allowed_host or ()),
    )
    flask_app = docs_server.create_app(spec, opnsense_client, settings)

    if not docs_server.is_loopback_host(host):
        accepted = docs_server.allowed_host_headers(host, port, settings.extra_hosts)
        typer.secho(
            f"⚠ Listening on {host}. Requests are accepted for these Host values: "
            f"{', '.join(sorted(accepted))}. Add more with --allowed-host.",
            fg=typer.colors.YELLOW,
        )

    # Start server
    typer.echo("=" * 70)
    typer.secho("🚀 OPNsense API Documentation Server", fg=typer.colors.CYAN, bold=True)
    typer.echo("=" * 70)
    typer.echo(f"\n📖 Open your browser to: http://{host}:{port}/api/docs")
    typer.echo(f"📄 Serving spec for version: {version_to_use}")
    typer.echo("\n💡 Tip: Use Ctrl+C to stop the server\n")

    flask_app.run(host=host, port=port, debug=False)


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
