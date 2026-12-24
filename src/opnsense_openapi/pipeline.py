"""The steps behind the CLI: download the source, parse it, generate a spec, detect a version.

Nothing here prints or exits. The commands in :mod:`opnsense_openapi.cli` call these functions
and report the results, so each sequence is written once.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .downloader import SourceDownloader
from .generator import OpenApiGenerator
from .parser import ControllerParser


@dataclass(frozen=True)
class GeneratedSpec:
    """The result of :func:`generate_spec`.

    Attributes:
        output_file: The spec file that was written.
        controller_count: How many controllers were parsed.
        models_dir: The models directory used for schemas, or ``None`` when it was not found.
    """

    output_file: Path
    controller_count: int
    models_dir: Path | None


def download_source(version: str, cache: Path | None = None, *, force: bool = False) -> Path:
    """Download the controller source for ``version`` and return the controllers directory.

    Args:
        version: OPNsense release tag, e.g. ``24.7``.
        cache: Directory for cached sources; ``None`` uses the downloader's default.
        force: Download again even when the files are cached.

    Returns:
        The directory holding the controller files.

    Raises:
        RuntimeError: If the download fails.
    """
    return SourceDownloader(cache_dir=cache).download(version, force=force)


def models_dir_for(controllers_path: Path) -> Path | None:
    """Return the models directory that belongs to a controllers directory, if it exists.

    The generator appends the vendor (``OPNsense``) itself, so this is the root ``models``
    directory: ``.../src/opnsense/mvc/app/models``.
    """
    models_path = controllers_path.parent.parent / "models"
    return models_path if models_path.exists() else None


def generate_spec(
    controllers_path: Path,
    version: str,
    output_dir: Path,
    *,
    on_parsed: Callable[[int], None] | None = None,
    on_models_dir: Callable[[Path | None], None] | None = None,
) -> GeneratedSpec:
    """Parse the controllers in ``controllers_path`` and write the spec for ``version``.

    Args:
        controllers_path: Directory returned by :func:`download_source`.
        version: OPNsense release tag, e.g. ``24.7``.
        output_dir: Directory the spec is written to.
        on_parsed: Called with the number of controllers once they are parsed.
        on_models_dir: Called with the models directory, or ``None`` when it is missing, just
            before the spec is generated.

    Returns:
        What was written and what it was built from.
    """
    controllers = ControllerParser().parse_directory(controllers_path)
    if on_parsed is not None:
        on_parsed(len(controllers))

    models_dir = models_dir_for(controllers_path)
    if on_models_dir is not None:
        on_models_dir(models_dir)

    output_file = OpenApiGenerator(output_dir).generate(controllers, version, models_dir=models_dir)
    return GeneratedSpec(output_file, len(controllers), models_dir)


def detect_firewall_version(
    base_url: str, api_key: str, api_secret: str, *, verify_ssl: bool
) -> str | None:
    """Ask a firewall for its OPNsense version.

    Args:
        base_url: Address of the firewall.
        api_key: API key.
        api_secret: API secret.
        verify_ssl: Whether to verify the firewall's TLS certificate.

    Returns:
        The detected version, or ``None`` when the firewall did not report one.
    """
    from .client import OPNsenseClient

    client = OPNsenseClient(
        base_url=base_url,
        api_key=api_key,
        api_secret=api_secret,
        verify_ssl=verify_ssl,
        auto_detect_version=True,
    )
    try:
        return client._detected_version
    finally:
        client.close()
