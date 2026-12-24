"""The TLS verification setting shared by every command that contacts a firewall.

The setting is read in one order: the ``--insecure`` option, then the ``OPNSENSE_VERIFY_SSL``
environment variable, then the default, which is to verify certificates.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

VERIFY_SSL_ENV = "OPNSENSE_VERIFY_SSL"
TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
FALSE_VALUES = frozenset({"0", "false", "no", "off"})


class InvalidVerifySettingError(ValueError):
    """Raised when ``OPNSENSE_VERIFY_SSL`` holds a value that is not recognised.

    The message names the variable and the accepted values but not the value it held.
    """


def parse_verify_setting(raw: str | None) -> bool | None:
    """Parse the value of ``OPNSENSE_VERIFY_SSL``.

    Args:
        raw: The variable's value, or ``None`` when it is not set.

    Returns:
        ``True`` for ``1``, ``true``, ``yes`` and ``on``; ``False`` for ``0``, ``false``,
        ``no`` and ``off`` (case-insensitive, surrounding blanks ignored); ``None`` when the
        variable is unset or empty.

    Raises:
        InvalidVerifySettingError: If the value is none of those.
    """
    if raw is None or not raw.strip():
        return None
    value = raw.strip().lower()
    if value in TRUE_VALUES:
        return True
    if value in FALSE_VALUES:
        return False
    accepted = ", ".join(sorted(TRUE_VALUES | FALSE_VALUES))
    raise InvalidVerifySettingError(
        f"{VERIFY_SSL_ENV} is not a recognised value. Use one of: {accepted}."
    )


def resolve_verify_ssl(*, insecure: bool = False, environ: Mapping[str, str] | None = None) -> bool:
    """Return whether TLS certificates are verified.

    Args:
        insecure: ``True`` when the ``--insecure`` option was given; it turns verification off.
        environ: The environment to read; defaults to ``os.environ``.

    Returns:
        ``False`` for ``insecure``, otherwise the value of ``OPNSENSE_VERIFY_SSL`` when set,
        otherwise ``True``.

    Raises:
        InvalidVerifySettingError: If ``OPNSENSE_VERIFY_SSL`` holds an unrecognised value.
    """
    if insecure:
        return False
    env = os.environ if environ is None else environ
    parsed = parse_verify_setting(env.get(VERIFY_SSL_ENV))
    return True if parsed is None else parsed
