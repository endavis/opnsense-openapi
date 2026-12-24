"""Shared utility functions for opnsense_openapi."""

import re

VERSION_PATTERN = re.compile(r"v?\d+\.\d+(\.\d+)?", re.ASCII)


def validate_version(version: str) -> bool:
    """Validate OPNsense version string format.

    Args:
        version: Version string to validate (e.g., "24.7", "24.7.1", "v24.7")

    Returns:
        True if valid, False otherwise
    """
    return VERSION_PATTERN.fullmatch(version) is not None


def normalize_release_version(version: str) -> str:
    """Validate a release version and drop a leading ``v``.

    The result names files and directories, so ``v24.7`` and ``24.7`` give the
    same ones.

    Args:
        version: Version string (e.g., "24.7", "v24.7.1").

    Returns:
        The version without a ``v`` prefix (e.g., "24.7.1").

    Raises:
        ValueError: If ``version`` is not ``XX.X`` or ``XX.X.X``.
    """
    if not validate_version(version):
        raise ValueError(
            f"Invalid version format: {version}. "
            "Expected format: XX.X or XX.X.X (e.g., 24.7, 24.7.1)"
        )
    return version.removeprefix("v")


def to_snake_case(name: str) -> str:
    """Convert PascalCase or camelCase to snake_case.

    Args:
        name: Name to convert

    Returns:
        snake_case name
    """
    result = ""
    for i, char in enumerate(name):
        if char.isupper() and i > 0:
            result += "_"
        result += char.lower()
    return result


def to_class_name(name: str) -> str:
    """Convert snake_case to PascalCase class name.

    Args:
        name: snake_case name to convert

    Returns:
        PascalCase class name
    """
    return "".join(word.capitalize() for word in name.split("_"))
