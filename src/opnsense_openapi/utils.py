"""Shared utility functions for opnsense_openapi."""

import re
from urllib.parse import quote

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


def encode_path_segment(value: object, name: str = "path parameter") -> str:
    """Return ``value`` as exactly one percent-encoded URL path segment.

    Every character outside the unreserved set is encoded, including ``/``, ``?``, ``#``,
    ``%`` and spaces, so the result is sent as given. A ``%`` in the input is encoded too:
    pass the plain value, not one that is already percent-encoded.

    Args:
        value: The value to place in the path; non-strings are converted with ``str``.
        name: What the value is, used in the error message.

    Returns:
        The encoded segment.

    Raises:
        ValueError: If the value is empty, ``.`` or ``..``, which cannot be a path segment.
    """
    text = str(value)
    if text in {"", ".", ".."}:
        raise ValueError(f"{name} must not be empty, '.' or '..': got {text!r}")
    return quote(text, safe="")


def encode_endpoint_segments(
    module: str, controller: str, command: str, params: tuple[object, ...] = ()
) -> list[str]:
    """Encode the segments of an API endpoint path, in the order they are sent.

    ``module``, ``controller`` and ``command`` are single names and may not contain ``/``.
    Each extra parameter is one segment and may contain any character.

    Args:
        module: API module name.
        controller: Controller name.
        command: Command name.
        params: Extra path parameters.

    Returns:
        The encoded segments, without the ``api`` prefix.

    Raises:
        ValueError: If a segment is empty, ``.`` or ``..``, or a name contains ``/``.
    """
    names = (("module", module), ("controller", controller), ("command", command))
    segments: list[str] = []
    for label, text in names:
        if "/" in text:
            raise ValueError(f"{label} must be a single path segment: got {text!r}")
        segments.append(encode_path_segment(text, label))
    segments.extend(encode_path_segment(value) for value in params)
    return segments
