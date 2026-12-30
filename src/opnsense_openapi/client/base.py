"""Base client for OPNsense API communication."""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from dataclasses import replace
from json import JSONDecodeError
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote

import httpx

from opnsense_openapi.endpoints import (
    _load_spec_paths,
    _lookup,
    _normalize_path,
    _route_segments,
    accepted_methods,
    is_dynamic_endpoint,
    resolve_validation_spec,
    suggest_endpoints,
)
from opnsense_openapi.operations import (
    EndpointDescription,
    check_body,
    describe_operation,
    list_operations,
)
from opnsense_openapi.specs import is_version_covered
from opnsense_openapi.utils import encode_endpoint_segments, encode_path_segment

_PLACEHOLDER_RE = re.compile(r"\{([^{}/]+)\}")

logger = logging.getLogger(__name__)


def _published_method(spec_path: Path, template: str, method: str) -> str:
    """Return the method the spec lists ``template`` under, for a call made with ``method``.

    That is ``method`` when the spec lists it, otherwise (an inferred operation called with
    the other of GET and POST) the method it does list.
    """
    listed = _load_spec_paths(spec_path).get(template, frozenset())
    if method in listed or not listed:
        return method
    return sorted(listed)[0]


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
            ValueError: If ``path`` does not start with ``/api/`` or has a ``.`` or ``..``
                segment (also when percent-encoded)
            httpx.HTTPError: On transport errors
        """
        if not path.startswith("/api/"):
            raise ValueError(f"Expected a path starting with /api/, got {path!r}")
        location = path.split("#", 1)[0].split("?", 1)[0]
        if any(unquote(segment) in {".", ".."} for segment in location.split("/")):
            raise ValueError(f"Path must not contain '.' or '..' segments, got {path!r}")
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

    def _spec_path_for_version(self) -> Path:
        """Resolve (once) the spec for the configured or detected version.

        Strict mode, :meth:`list_endpoints`, :meth:`describe_endpoint` and
        :meth:`call_endpoint` all use it.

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
        path = "/".join(encode_endpoint_segments(module, controller, command, params))
        self._match_endpoint(method, path)

    def _match_endpoint(self, method: str, path: str) -> tuple[str, str]:
        """Return the spec's path template for ``path`` and its operation, or raise.

        Args:
            method: Uppercase HTTP method.
            path: Endpoint path in any form ``endpoint_exists`` accepts.

        Returns:
            ``(template, published method)``. The template is the spec path with the ``/api``
            prefix. The published method is the method the spec lists the operation under:
            ``method`` itself, or, for an operation marked ``x-opnsense-inferred`` that is
            called with the other of GET and POST, the method the spec does list. For an
            unlisted action of a dynamic controller the template is the normalized path
            and the method is ``method``.

        Raises:
            UnknownEndpointError: If the endpoint or method is not in the spec.
            RuntimeError: If no spec can be resolved.
        """
        spec_path = self._spec_path_for_version()
        found = _lookup(path, spec_path)
        if found is not None:
            found = (found[0], accepted_methods(spec_path, *found))
        if found is not None:
            published = _published_method(spec_path, found[0], method)
            if (found[0], method) in self._verified_endpoints:
                return found[0], published
        version = self._spec_version or self._detected_version or ""
        if found is not None and method in found[1]:
            self._verified_endpoints.add((found[0], method))
            return found[0], published
        if found is not None:
            allowed = ", ".join(sorted(found[1]))
            message = (
                f"{method} {path} is in the OPNsense {version} spec ({spec_path.name}) "
                f"but does not accept {method} (allowed: {allowed})"
            )
            suggestions: list[str] = []
        else:
            if is_dynamic_endpoint(path, spec_path):
                logger.warning(
                    f"{method} {path} is not in the OPNsense {version} spec ({spec_path.name}), "
                    "but its controller answers any action; sending the request"
                )
                segments = _route_segments(_normalize_path(path))
                encoded = encode_endpoint_segments(
                    segments[0], segments[1], segments[2], tuple(segments[3:])
                )
                return f"/api/{'/'.join(encoded)}", method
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
                    nested_version: str = response["versions"]["product_version"]
                    logger.debug(
                        f"Got version from {module}/{controller}/{command}: {nested_version}"
                    )
                    return nested_version

                # Check for product.product_version
                if "product" in response and "product_version" in response["product"]:
                    product_version: str = response["product"]["product_version"]
                    logger.debug(
                        f"Got version from {module}/{controller}/{command}: {product_version}"
                    )
                    return product_version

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

    def list_endpoints(self) -> list[tuple[str, str, str]]:
        """List every endpoint in the spec for the configured or detected version.

        Returns:
            ``(path, METHOD, summary)`` tuples; paths carry the ``/api`` prefix.

        Raises:
            RuntimeError: If no version is known or no spec can be resolved.
        """
        return list_operations(self._spec_path_for_version())

    def describe_endpoint(self, path: str, method: str = "GET") -> EndpointDescription:
        """Describe an endpoint: its parameters and its request and response schemas.

        Nothing is sent to the firewall. The path may be given in any form that
        :func:`opnsense_openapi.endpoint_exists` accepts.

        Args:
            path: Endpoint path, e.g. ``/api/firewall/alias/getItem/{uuid}``.
            method: HTTP method, any case.

        Returns:
            The description, with ``$ref`` pointers resolved. A reference back into the
            schema being resolved (a recursive schema) stays as ``{"$ref": ...}``.

        Raises:
            UnknownEndpointError: If the endpoint or method is not in the spec.
            RuntimeError: If no version is known or no spec can be resolved.
        """
        verb = method.strip().upper()
        template, published = self._match_endpoint(verb, path)
        try:
            description = describe_operation(self._spec_path_for_version(), template, published)
        except KeyError:
            # A call let through for a dynamic controller: the spec lists nothing to describe.
            raise UnknownEndpointError(
                f"{verb} {path} is not listed in the spec, so there is nothing to describe",
                method=verb,
                path=path,
                version=self._spec_version or self._detected_version or "",
                spec_path=self._spec_path_for_version(),
                suggestions=[],
            ) from None
        return replace(description, method=verb)

    def call_endpoint(
        self,
        path: str,
        method: str = "GET",
        *,
        path_params: Mapping[str, object] | None = None,
        params: Mapping[str, Any] | None = None,
        body: Any = None,
        validate_body: bool = False,
    ) -> Any:
        """Call an endpoint named in the spec, on this client's own session.

        Path placeholders such as ``{uuid}`` are filled from ``path_params``; each value is
        sent as one percent-encoded path segment. ``Content-Type: application/json`` is sent
        only when ``body`` is given.

        Args:
            path: Endpoint path as in the spec, e.g. ``/api/firewall/alias/getItem/{uuid}``.
            method: HTTP method, any case.
            path_params: Values for the placeholders; must match them exactly.
            params: Query string parameters.
            body: JSON-serialisable request body, or ``None`` to send none.
            validate_body: Check ``body`` against the spec's schema before sending.

        Returns:
            The decoded JSON response.

        Raises:
            UnknownEndpointError: If the endpoint or method is not in the spec.
            ValueError: If ``path_params`` does not match the placeholders, a value is
                empty, ``.`` or ``..``, or ``validate_body`` is set and the body does not match.
            httpx.HTTPError: On transport errors or an HTTP error status.
            APIResponseError: If the response is not valid JSON.
            RuntimeError: If no version is known or no spec can be resolved.
        """
        verb = method.strip().upper()
        template, published = self._match_endpoint(verb, path)
        given = dict(path_params or {})
        names = _PLACEHOLDER_RE.findall(template)
        if set(given) != set(names):
            raise ValueError(
                f"path_params must supply exactly {sorted(set(names))} for {template}; "
                f"got {sorted(given)}"
            )
        segments = [
            encode_path_segment(given[m.group(1)], f"path parameter {m.group(1)!r}")
            if (m := _PLACEHOLDER_RE.fullmatch(segment))
            else segment
            for segment in template.split("/")
        ]
        listed = template in _load_spec_paths(self._spec_path_for_version())
        if validate_body and body is not None and listed:
            check_body(self._spec_path_for_version(), template, published, body)
        url = f"{self.base_url}{'/'.join(segments)}"
        response = self._client.request(
            verb, url, params=dict(params) if params else None, json=body
        )
        response.raise_for_status()
        try:
            return response.json()
        except JSONDecodeError as e:
            raise APIResponseError(f"Invalid JSON response from {url}: {e}", response.text) from e
