"""Base client for OPNsense API communication."""

from __future__ import annotations

import contextlib
import json
import logging
import shutil
import subprocess  # nosec B404  # invoked only via shutil.which-validated entry point
from json import JSONDecodeError
from pathlib import Path
from typing import Any, cast

import httpx

from opnsense_openapi.endpoints import (
    _lookup,
    resolve_validation_spec,
    suggest_endpoints,
)
from opnsense_openapi.openapi import APIWrapper, SuggestedParameters
from opnsense_openapi.specs import (
    find_best_matching_spec,
    is_version_covered,
    list_available_specs,
    version_from_spec_path,
)
from opnsense_openapi.utils import encode_endpoint_segments

logger = logging.getLogger(__name__)


class APIResponseError(Exception):
    """Raised when API response cannot be parsed as JSON."""

    def __init__(self, message: str, response_text: str) -> None:
        super().__init__(message)
        self.response_text = response_text


class UnknownEndpointError(APIResponseError):
    """Raised in strict mode when an endpoint is not in the box's spec.

    Attributes:
        method: HTTP method of the rejected call.
        path: Endpoint path without the ``/api/`` prefix.
        version: The box's OPNsense version.
        spec_path: Spec file the call was checked against.
        suggestions: Closest known paths in the same module.
    """

    def __init__(
        self,
        message: str,
        *,
        method: str,
        path: str,
        version: str,
        spec_path: Path,
        suggestions: list[str],
    ) -> None:
        super().__init__(message, "")
        self.method = method
        self.path = path
        self.version = version
        self.spec_path = spec_path
        self.suggestions = suggestions


def _resolved_module_dir(version: str) -> tuple[Path, str, Path]:
    """Resolve the spec for ``version`` and return its canonical client paths.

    Both ``_auto_generate_client`` and the :pyattr:`OPNsenseClient.api`
    property need the *same* derivation: resolve the spec, then key the
    generated-client directory off the spec's version (not the raw user
    input). Centralizing here keeps them in lock-step and ensures that a
    raw input like ``26.1.6_2`` lands in ``generated/v26_1_6/`` whenever the
    resolver maps it to ``opnsense-26.1.6.json``.

    Args:
        version: Raw OPNsense version string (may include a ``_N`` suffix).

    Returns:
        Tuple of ``(spec_path, resolved_version, client_dir)`` where
        ``resolved_version`` is the version segment of ``spec_path`` (e.g.
        ``"26.1.6"``) and ``client_dir`` is
        ``src/opnsense_openapi/generated/v{resolved_with_underscores}/``.

    Raises:
        FileNotFoundError: If no spec can be resolved for ``version`` (the
            error originates in :func:`find_best_matching_spec`).
    """
    spec_path: Path = find_best_matching_spec(version)
    resolved_version: str = version_from_spec_path(spec_path)
    version_module: str = resolved_version.replace(".", "_")
    client_dir: Path = Path(__file__).parent.parent / "generated" / f"v{version_module}"
    return spec_path, resolved_version, client_dir


def _auto_generate_client(version: str) -> str:
    """Automatically generate Python client if spec exists but client doesn't.

    The generated-client directory is keyed off the *resolved* spec version,
    not the raw input. This means ``26.1.6_2`` and ``26.1.6_3`` both land in
    ``generated/v26_1_6/`` whenever the resolver maps them to
    ``opnsense-26.1.6.json``, and the second invocation finds an existing
    client without re-running codegen.

    Args:
        version: OPNsense version string (e.g., '24.7.1' or '26.1.6_2')

    Returns:
        The resolved spec version (e.g. ``"26.1.6"`` for an input of
        ``"26.1.6_2"``). Callers can use this to derive the canonical
        generated-client module path without re-resolving the spec.

    Raises:
        RuntimeError: With a cause-tagged message identifying which of three
            distinct failure modes occurred:

            - **Spec missing** — no committed spec resolves for ``version``.
              The message lists currently available versions and suggests
              ``opnsense-openapi generate {version}``.
            - **CLI missing** — ``openapi-python-client`` is not on
              ``PATH``. The message includes the resolved spec path and the
              correct install command (``uv tool install
              openapi-python-client``).
            - **Codegen failed** — ``openapi-python-client`` ran but exited
              non-zero. The message includes the version, spec path, return
              code, and captured stderr.
    """
    # Check if spec file exists and derive the canonical client dir.
    try:
        spec_path, resolved_version, client_dir = _resolved_module_dir(version)
    except FileNotFoundError as exc:
        available = list_available_specs()
        available_str = ", ".join(available) if available else "<none>"
        raise RuntimeError(
            f"No OpenAPI spec for version {version}; available=[{available_str}]. "
            f"Generate with: opnsense-openapi generate {version}"
        ) from exc

    if client_dir.exists():
        logger.debug(f"Generated client already exists at {client_dir}")
        return resolved_version

    # Check if openapi-python-client is available
    if not shutil.which("openapi-python-client"):
        raise RuntimeError(
            f"openapi-python-client is not on PATH; cannot generate the typed "
            f"client for version {version} (spec found at {spec_path}). "
            f"Install with `uv tool install openapi-python-client` and retry, "
            f"or run `opnsense-openapi generate {version}` manually."
        )

    # Generate the client
    logger.info(f"Auto-generating Python client for version {version}...")
    logger.info(f"Using spec: {spec_path}")
    logger.info(f"Output directory: {client_dir}")

    # Create a temporary config file to override the package name
    import os
    import tempfile

    config_data = {"package_name_override": "opnsense_openapi_client"}

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", delete=False, encoding="utf-8"
    ) as config_file:
        json.dump(config_data, config_file)
        config_path = config_file.name

    try:
        cmd = [
            "openapi-python-client",
            "generate",
            "--path",
            str(spec_path),
            "--output-path",
            str(client_dir),
            "--meta",
            "setup",  # Use setup to create the package structure
            "--config",
            config_path,
        ]

        try:
            subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        except subprocess.CalledProcessError as exc:
            stderr_bytes = exc.stderr if isinstance(exc.stderr, bytes | bytearray) else b""
            stderr_text = (
                stderr_bytes.decode("utf-8", errors="replace").strip()
                if stderr_bytes
                else "<empty>"
            )
            raise RuntimeError(
                f"openapi-python-client failed for version {version} "
                f"(spec={spec_path}, returncode={exc.returncode}). "
                f"Re-run interactively for full output: "
                f"opnsense-openapi generate {version}. "
                f"Captured stderr: {stderr_text}"
            ) from exc

        logger.info(f"Successfully generated client for version {version}")
        return resolved_version
    finally:
        # Clean up temp config file
        with contextlib.suppress(Exception):
            os.unlink(config_path)


class OPNsenseClient:
    """Base HTTP client for OPNsense API with key/secret authentication.

    The OPNsense API uses API key and secret for authentication via HTTP Basic Auth.
    All requests return JSON and most operations use GET (retrieve) or POST (modify).
    """

    def __init__(
        self,
        base_url: str,
        api_key: str | None = None,
        api_secret: str | None = None,
        verify_ssl: bool = True,
        timeout: float = 30.0,
        spec_version: str | None = None,
        auto_detect_version: bool = True,
        auth: Any = None,
        headers: dict[str, str] | None = None,
        proxy: str | httpx.Proxy | None = None,
        trust_env: bool = True,
        transport: httpx.BaseTransport | None = None,
        mounts: dict[str, httpx.BaseTransport | None] | None = None,
        session: httpx.Client | None = None,
        validate_endpoints: bool = False,
    ) -> None:
        """Initialize OPNsense API client.

        Args:
            base_url: Base URL of OPNsense instance (e.g., "https://opnsense.local")
            api_key: API key for authentication (Basic Auth)
            api_secret: API secret for authentication (Basic Auth)
            verify_ssl: Whether to verify SSL certificates
            timeout: Request timeout in seconds
            spec_version: Specific OpenAPI spec version to use (e.g., '24.7.1').
                         If None, will auto-detect from server.
            auto_detect_version: If True and spec_version is None, automatically
                                detect version from server
            auth: Custom httpx auth object (overrides api_key/api_secret)
            headers: Custom headers to include in requests
            proxy: Proxy URL or ``httpx.Proxy`` object for all requests.  A plain
                string such as ``"http://proxy:8080"`` or a SOCKS URL such as
                ``"socks5h://127.0.0.1:1080"`` are both accepted.  SOCKS support
                requires the ``opnsense-openapi[socks]`` extra (``pip install
                opnsense-openapi[socks]``); httpx raises a clear ``ImportError``
                if ``socksio`` is absent.
                Ignored when ``session`` is provided (cannot be retrofitted onto
                an existing ``httpx.Client``).
            trust_env: Whether to honour proxy settings from environment variables
                (``HTTP_PROXY``, ``HTTPS_PROXY``, ``ALL_PROXY``, ``NO_PROXY``).
                Defaults to ``True`` (current behaviour).  Set to ``False`` to
                disable env-var proxies.
                Ignored when ``session`` is provided.
            transport: Custom ``httpx.BaseTransport`` for all requests.  Takes
                precedence over ``proxy``, ``mounts``, and ``verify`` — httpx
                applies its own resolution order.
                ``httpx.MockTransport`` is useful in tests.
                Ignored when ``session`` is provided.
            mounts: Per-URL-pattern transport map passed directly to
                ``httpx.Client``.  ``proxy`` is shorthand for an ``all://`` mount;
                if both are given httpx merges them (explicit mount entries win for
                their patterns).
                Ignored when ``session`` is provided.
            session: Pre-built ``httpx.Client`` to use instead of creating a new
                one.  When provided, ``verify_ssl``, ``timeout``, ``proxy``,
                ``trust_env``, ``transport``, and ``mounts`` are all **ignored**
                (they cannot be retrofitted onto an existing client).  Auth and
                headers are applied onto the injected session only when they carry
                non-empty values.  The caller retains ownership: ``close()`` and
                the context-manager exit do **not** close an injected session.
            validate_endpoints: Strict mode. When ``True``, ``get()`` and ``post()``
                check the endpoint and HTTP method against the box's spec before
                sending and raise :class:`UnknownEndpointError` on a miss. The
                spec comes from ``spec_version`` or the detected version; a
                version newer than every bundled spec logs one warning and
                validates against the floor spec. Defaults to ``False``.

        httpx precedence rules (when building a new client):
            1. A custom ``transport`` overrides ``proxy``, ``mounts``, and
               ``verify`` — httpx routes every request through it directly.
            2. ``proxy`` is shorthand for mounting a single transport on the
               ``all://`` pattern.
            3. If both ``proxy`` and ``mounts`` are given, httpx merges them;
               explicit ``mounts`` entries win for their URL patterns.
        """
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or ""
        self.api_secret = api_secret or ""
        self.verify_ssl = verify_ssl
        self.timeout = timeout

        # Determine authentication method
        client_auth: Any = auth
        if client_auth is None and api_key and api_secret:
            client_auth = (api_key, api_secret)

        if session is not None:
            # Caller-owned session: apply credentials/headers only when provided.
            self._client = session
            self._owns_client = False
            if client_auth is not None:
                self._client.auth = client_auth
            if headers:
                self._client.headers.update(headers)
        else:
            self._client = httpx.Client(
                auth=client_auth,
                headers=headers,
                verify=verify_ssl,
                timeout=timeout,
                proxy=proxy,
                trust_env=trust_env,
                transport=transport,
                mounts=mounts,
                follow_redirects=True,
            )
            self._owns_client = True

        # OpenAPI wrapper (lazily initialized)
        self._openapi: APIWrapper | None = None
        self._detected_version: str | None = None
        self._spec_version = spec_version
        self.validate_endpoints = validate_endpoints
        self._validation_spec: Path | None = None
        self._verified_endpoints: set[tuple[str, str]] = set()

        # Auto-detect version if requested
        if auto_detect_version and spec_version is None:
            try:
                self._detected_version = self.detect_version()
                logger.info(f"Detected OPNsense version: {self._detected_version}")
            except Exception as e:
                logger.warning(f"Could not auto-detect version: {e}. OpenAPI features disabled.")
                self._detected_version = None

    def _build_url(self, module: str, controller: str, command: str, *params: str) -> str:
        """Build API endpoint URL.

        Args:
            module: API module name (e.g., "firewall")
            controller: Controller name (e.g., "alias_util")
            command: Command/action name (e.g., "findAlias")
            *params: Additional URL parameters; each is sent as one encoded path segment

        Returns:
            Complete API endpoint URL

        Raises:
            ValueError: If a segment is empty, ``.`` or ``..``, or module, controller or
                command contains ``/``.
        """
        segments: list[str] = encode_endpoint_segments(module, controller, command, params)
        return f"{self.base_url}/api/{'/'.join(segments)}"

    def get(
        self, module: str, controller: str, command: str, *params: str, **query: Any
    ) -> dict[str, Any]:
        """Execute GET request to API endpoint.

        Args:
            module: API module name
            controller: Controller name
            command: Command/action name
            *params: URL path parameters
            **query: Query string parameters

        Returns:
            JSON response as dictionary

        Raises:
            httpx.HTTPError: On HTTP errors
            APIResponseError: If response is not valid JSON
            UnknownEndpointError: In strict mode, if the endpoint or method is
                not in the box's spec (raised before any request is sent)
            RuntimeError: In strict mode, if no spec can be resolved
        """
        self._check_endpoint("GET", module, controller, command, params)
        return self._send_get(module, controller, command, *params, **query)

    def _send_get(
        self, module: str, controller: str, command: str, *params: str, **query: Any
    ) -> dict[str, Any]:
        """Send a GET request without endpoint validation."""
        url: str = self._build_url(module, controller, command, *params)
        response: httpx.Response = self._client.get(url, params=query)
        response.raise_for_status()
        try:
            return cast(dict[str, Any], response.json())
        except JSONDecodeError as e:
            raise APIResponseError(f"Invalid JSON response from {url}: {e}", response.text) from e

    def get_raw(self, path: str) -> httpx.Response:
        """Send a GET request to an API path and return the response as received.

        Unlike :meth:`get`, this does not check the endpoint against the spec, raise on
        an HTTP error status, or parse the body. Callers inspect the response themselves.

        Args:
            path: Absolute API path including the ``/api`` prefix, e.g. ``/api/core/firmware/info``

        Returns:
            The raw :class:`httpx.Response`

        Raises:
            ValueError: If ``path`` does not start with ``/api/``
            httpx.HTTPError: On transport errors
        """
        if not path.startswith("/api/"):
            raise ValueError(f"Expected a path starting with /api/, got {path!r}")
        return self._client.get(f"{self.base_url}{path}")

    def post(
        self,
        module: str,
        controller: str,
        command: str,
        *params: str,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute POST request to API endpoint.

        Args:
            module: API module name
            controller: Controller name
            command: Command/action name
            *params: URL path parameters
            json: JSON request body

        Returns:
            JSON response as dictionary

        Raises:
            httpx.HTTPError: On HTTP errors
            APIResponseError: If response is not valid JSON
            UnknownEndpointError: In strict mode, if the endpoint or method is
                not in the box's spec (raised before any request is sent)
            RuntimeError: In strict mode, if no spec can be resolved
        """
        self._check_endpoint("POST", module, controller, command, params)
        return self._send_post(module, controller, command, *params, json=json)

    def _send_post(
        self,
        module: str,
        controller: str,
        command: str,
        *params: str,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Send a POST request without endpoint validation."""
        url: str = self._build_url(module, controller, command, *params)
        # Set Content-Type header for POST requests with JSON body
        headers: dict[str, str] = {"Content-Type": "application/json"} if json else {}
        response: httpx.Response = self._client.post(url, json=json, headers=headers)
        response.raise_for_status()
        try:
            return cast(dict[str, Any], response.json())
        except JSONDecodeError as e:
            raise APIResponseError(f"Invalid JSON response from {url}: {e}", response.text) from e

    def _validation_spec_path(self) -> Path:
        """Resolve (once) the spec used for strict-mode validation.

        Returns:
            Path to the spec file.

        Raises:
            RuntimeError: If no version is known or no spec can be resolved.
        """
        if self._validation_spec is not None:
            return self._validation_spec
        version: str | None = self._spec_version or self._detected_version
        if version is None:
            raise RuntimeError(
                "No OPNsense version available for endpoint validation. Either specify "
                "spec_version or enable auto_detect_version."
            )
        spec_path = resolve_validation_spec(version)
        if not is_version_covered(version):
            logger.warning(
                f"No bundled spec for OPNsense {version}; validating endpoints against "
                f"{spec_path.name}"
            )
        self._validation_spec = spec_path
        return spec_path

    def _check_endpoint(
        self, method: str, module: str, controller: str, command: str, params: tuple[str, ...]
    ) -> None:
        """Reject a call whose endpoint or method is not in the box's spec.

        Does nothing unless ``validate_endpoints`` is on.

        Raises:
            UnknownEndpointError: If the endpoint or method is not in the spec.
            RuntimeError: If no spec can be resolved.
        """
        if not self.validate_endpoints:
            return
        spec_path = self._validation_spec_path()
        path = "/".join(encode_endpoint_segments(module, controller, command, params))
        found = _lookup(path, spec_path)
        if found is not None and (found[0], method) in self._verified_endpoints:
            return
        version = self._spec_version or self._detected_version or ""
        if found is not None and method in found[1]:
            self._verified_endpoints.add((found[0], method))
            return
        if found is not None:
            allowed = ", ".join(sorted(found[1]))
            message = (
                f"{method} {path} is in the OPNsense {version} spec ({spec_path.name}) "
                f"but does not accept {method} (allowed: {allowed})"
            )
            suggestions: list[str] = []
        else:
            suggestions = suggest_endpoints(path, spec_path)
            message = f"{method} {path} is not in the OPNsense {version} spec ({spec_path.name})"
            if suggestions:
                message += f"; did you mean: {', '.join(suggestions)}"
        raise UnknownEndpointError(
            message,
            method=method,
            path=path,
            version=version,
            spec_path=spec_path,
            suggestions=suggestions,
        )

    def close(self) -> None:
        """Close the HTTP client.

        Only closes the underlying ``httpx.Client`` when this instance owns it
        (i.e. no pre-built ``session`` was injected).  A caller-owned session is
        left open so the caller can reuse or close it on their own schedule.
        """
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> OPNsenseClient:
        """Context manager entry."""
        return self

    def __exit__(self, *args: Any) -> None:
        """Context manager exit."""
        self.close()

    def detect_version(self) -> str:
        """Detect OPNsense version from the server.

        Tries multiple API endpoints to determine the version.

        Returns:
            Version string (e.g., '24.7.1')

        Raises:
            APIResponseError: If version cannot be retrieved from any endpoint
        """
        # List of endpoints to try for version detection
        version_endpoints: list[tuple[str, str, str]] = [
            # Try core/firmware/info first (more permissive)
            ("core", "firmware", "info"),
            # Fallback to status
            ("core", "firmware", "status"),
            # Try diagnostics endpoints
            ("diagnostics", "system", "systemInformation"),
        ]

        # Equivalent mutant: only truth-tested.
        last_error: Exception | None = None  # pragma: no mutate
        for module, controller, command in version_endpoints:
            try:
                response: dict[str, Any] = self._send_get(module, controller, command)

                # Check for product_version at root level
                if "product_version" in response:
                    version: str = response["product_version"]
                    logger.debug(f"Got version from {module}/{controller}/{command}: {version}")
                    return version

                # Check for version in nested structure
                if "versions" in response and "product_version" in response["versions"]:
                    version = response["versions"]["product_version"]
                    logger.debug(f"Got version from {module}/{controller}/{command}: {version}")
                    return version

                # Check for product.product_version
                if "product" in response and "product_version" in response["product"]:
                    version = response["product"]["product_version"]
                    logger.debug(f"Got version from {module}/{controller}/{command}: {version}")
                    return version

            except Exception as e:
                logger.debug(f"Failed to get version from {module}/{controller}/{command}: {e}")
                last_error = e
                continue

        # If we get here, none of the endpoints worked
        error_msg: str = "Could not detect OPNsense version from any API endpoint"
        if last_error:
            error_msg += f". Last error: {last_error}"
        logger.error(error_msg)
        raise APIResponseError(error_msg, str(last_error) if last_error else "")

    @property
    def openapi(self) -> APIWrapper:
        """Get the OpenAPI wrapper instance (legacy).

        Lazily initializes the wrapper with the appropriate spec file.

        Returns:
            APIWrapper instance

        Raises:
            RuntimeError: If no version is available (neither specified nor detected)
            FileNotFoundError: If spec file for the version doesn't exist

        Note:
            This is the legacy dynamic wrapper. Consider using the `api` property
            for the generated client with full type hints instead.
        """
        if self._openapi is None:
            # Determine which version to use
            version: str | None = self._spec_version or self._detected_version

            if version is None:
                raise RuntimeError(
                    "No OPNsense version available. Either specify spec_version "
                    "or enable auto_detect_version."
                )

            # Find the best matching spec file
            spec_path: Path = find_best_matching_spec(version)
            logger.info(f"Loading OpenAPI spec from: {spec_path}")

            # Initialize APIWrapper
            self._openapi = APIWrapper(
                api_json_file=str(spec_path),
                base_url=self.base_url,
                api_key=self.api_key,
                api_secret=self.api_secret,
                timeout=self.timeout,
                session=None,  # Let APIWrapper create its own client
                verify_ssl=self.verify_ssl,
            )

        return self._openapi

    @property
    def api(self) -> Any:
        """Get the generated API client with version-agnostic access.

        Auto-detects the OPNsense version and returns a dynamic API wrapper
        that doesn't require version-specific imports.

        Returns:
            GeneratedAPI wrapper for version-agnostic access

        Raises:
            RuntimeError: If no version is available, the spec is missing,
                ``openapi-python-client`` is not on ``PATH``, or codegen
                failed. The message identifies which of those occurred (see
                :func:`_auto_generate_client`).

        Example (No version-specific imports needed!):
            >>> client = OPNsenseClient(..., auto_detect_version=True)
            >>> api = client.api
            >>>
            >>> # Call any API function without knowing the version
            >>> info = api.core.firmware_info()  # Auto-calls sync()
            >>> aliases = api.firewall.alias_search_item()
            >>>
            >>> # Or use explicit methods
            >>> info = api.core.firmware_info.sync()
            >>> response = api.core.firmware_info.sync_detailed()
        """
        # Determine which version to use
        version: str | None = self._spec_version or self._detected_version

        if version is None:
            raise RuntimeError(
                "No OPNsense version available. Either specify spec_version "
                "or enable auto_detect_version."
            )

        # Auto-generate (or confirm) the typed client. The helper raises
        # ``RuntimeError`` with a cause-tagged message on any failure mode
        # (spec missing, CLI missing, codegen failed) and returns the
        # *resolved* spec version on success — which is what we need below
        # to build the importlib path.
        resolved_version: str = _auto_generate_client(version)

        # Import the generated client for the *resolved* version, so that
        # ``26.1.6`` and ``26.1.6_2`` share a single generated client.
        version_module: str = resolved_version.replace(".", "_")
        module_path: str = f"opnsense_openapi.generated.v{version_module}.opnsense_openapi_client"

        try:
            import importlib

            from .generated_api import GeneratedAPI

            generated: Any = importlib.import_module(module_path)

            # Create a Client instance and inject our authenticated httpx client
            api_client: Any = generated.Client(base_url=self.base_url)
            api_client.set_httpx_client(self._client)

            # Wrap in GeneratedAPI for version-agnostic access. Pass the
            # resolved version so ``GeneratedAPI`` builds importlib paths
            # against the directory ``_auto_generate_client`` populated.
            return GeneratedAPI(api_client, resolved_version)

        except ImportError as e:
            # This should rarely happen now that we auto-generate, but keep as fallback
            raise RuntimeError(
                f"Failed to import generated client for version {version}. "
                f"Try running: opnsense-openapi build-client --version {version}"
            ) from e

    def list_endpoints(self) -> list[tuple[str, str, str]]:
        """List all available API endpoints from the OpenAPI spec.

        Returns:
            List of (path, METHOD, summary) tuples

        Raises:
            RuntimeError: If OpenAPI wrapper is not available
        """
        # Equivalent mutant: self.openapi below initializes lazily.
        if self._openapi is None:  # pragma: no mutate
            # force initialization of _openapi property
            # Equivalent mutant: self.openapi below initializes lazily.
            _ = self.openapi  # pragma: no mutate
        return self.openapi.list_endpoints()

    def get_endpoint_info(self, path_template: str, method: str = "GET") -> SuggestedParameters:
        """Get detailed information about an API endpoint.

        Args:
            path_template: API path template (e.g., '/firewall/alias/{uuid}')
            method: HTTP method (default: 'GET')

        Returns:
            Dictionary with path_params, query_params, headers, body_sample, and summary

        Raises:
            RuntimeError: If OpenAPI wrapper is not available
            KeyError: If endpoint not found in spec
        """
        # Equivalent mutant: self.openapi below initializes lazily.
        if self._openapi is None:  # pragma: no mutate
            # force initialization of _openapi property
            # Equivalent mutant: self.openapi below initializes lazily.
            _ = self.openapi  # pragma: no mutate
        return self.openapi.suggest_parameters(path_template, method)
