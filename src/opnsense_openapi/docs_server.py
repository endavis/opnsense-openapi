"""Swagger UI server for the bundled specs, with an optional request proxy.

:func:`create_app` builds the Flask app. Flask and ``flask_swagger_ui`` belong to the optional
``ui`` extra, so they are imported inside the factory and :func:`require_flask`.

The proxy sends "Try it out" requests to the firewall with the configured API key. It accepts a
request only from the page the server itself serves:

* ``Host`` is one the server was started for (``localhost``, ``127.0.0.1``, ``[::1]`` and the
  bind host, each with the port, plus any extra allowed host).
* ``Origin``, when present, is the server's own origin.
* The page sends the per-run token in the ``X-Docs-Token`` header.
* The path is under ``/api/`` after decoding and has no ``.`` or ``..`` segment, also when
  percent-encoded.
* The method is one of GET, POST, PUT, DELETE and PATCH.

A request that fails a rule is answered with 403 (404 for a path outside ``/api/``, 405 for another
method) and is not passed to the client. No ``Access-Control-*`` header is sent.
"""

from __future__ import annotations

import hmac
import html
import ipaddress
import json
import logging
import secrets
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import quote, unquote

import httpx

if TYPE_CHECKING:
    from flask import Flask, Response

    from .client import OPNsenseClient

logger = logging.getLogger(__name__)

TOKEN_HEADER = "X-Docs-Token"  # nosec B105  # the name of an HTTP header, not a secret
PROXY_PREFIX = "/proxy"
PAGE_URL = "/api/docs/"
SPEC_URL = "/api/spec"
INIT_SCRIPT = "init.js"

PROXY_METHODS = frozenset({"GET", "POST", "PUT", "DELETE", "PATCH"})
LOOPBACK_NAMES = ("localhost", "127.0.0.1", "[::1]")

# Upstream response headers that are passed to the browser. Everything else is dropped, which
# keeps cookies, hop-by-hop headers and ``Access-Control-*`` out.
_RESPONSE_HEADERS = ("Content-Type", "Content-Disposition")
_MAX_BODY_BYTES = 16 * 1024 * 1024
_MAX_DECODE_PASSES = 4

_PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>{title}</title>
  <link rel="stylesheet" type="text/css" href="{base}swagger-ui.css">
  <link rel="icon" type="image/png" href="{base}favicon-32x32.png" sizes="32x32">
</head>
<body data-docs-token="{token}">
  <div id="swagger-ui"></div>
  <script src="{base}swagger-ui-bundle.js"></script>
  <script src="{base}swagger-ui-standalone-preset.js"></script>
  <script src="{base}{init}"></script>
</body>
</html>
"""

_INIT_SCRIPT_SOURCE = """\
(function () {
  var token = document.body.getAttribute("data-docs-token") || "";
  window.addEventListener("load", function () {
    window.ui = SwaggerUIBundle({
      url: "%(spec_url)s",
      dom_id: "#swagger-ui",
      deepLinking: true,
      presets: [SwaggerUIBundle.presets.apis, SwaggerUIStandalonePreset],
      plugins: [SwaggerUIBundle.plugins.DownloadUrl],
      layout: "StandaloneLayout",
      defaultModelsExpandDepth: -1,
      docExpansion: "list",
      displayRequestDuration: true,
      filter: true,
      requestInterceptor: function (request) {
        var target = new URL(request.url, window.location.href);
        if (target.origin === window.location.origin &&
            target.pathname.indexOf("%(proxy_prefix)s/") === 0) {
          request.headers["%(token_header)s"] = token;
        }
        return request;
      }
    });
  });
})();
"""


class DocsServerUnavailableError(ImportError):
    """Raised when the ``ui`` extra (Flask and flask-swagger-ui) is not installed."""


def require_flask() -> None:
    """Check that the ``ui`` extra is installed.

    Raises:
        DocsServerUnavailableError: If Flask or flask-swagger-ui cannot be imported.
    """
    try:
        import flask  # noqa: F401  # imported only to prove it is installed
        import flask_swagger_ui  # noqa: F401  # imported only to prove it is installed
    except ImportError as exc:
        raise DocsServerUnavailableError("Flask dependencies not installed.") from exc


def is_loopback_host(host: str) -> bool:
    """Return whether ``host`` is ``localhost`` or a loopback IP address."""
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def _bracket(host: str) -> str:
    """Return ``host`` as it appears in a ``Host`` header (IPv6 literals in brackets)."""
    stripped = host.strip("[]")
    return f"[{stripped}]" if ":" in stripped else host


def allowed_host_headers(host: str, port: int, extra: tuple[str, ...] = ()) -> frozenset[str]:
    """Return the ``Host`` header values the server was started for.

    Args:
        host: The address the server binds to.
        port: The port the server listens on.
        extra: Additional host names clients may use to reach the server.

    Returns:
        Lower-case ``name:port`` values, plus the bare name when the port is 80. The loopback
        names are always included.
    """
    names = {name.lower() for name in LOOPBACK_NAMES}
    if host:
        names.add(_bracket(host).lower())
    names.update(_bracket(name).lower() for name in extra)
    allowed = {f"{name}:{port}" for name in names}
    if port == 80:
        allowed.update(names)
    return frozenset(allowed)


@dataclass(frozen=True)
class DocsServerSettings:
    """Where the docs server listens and what it accepts.

    Attributes:
        host: Address the server binds to.
        port: Port the server listens on.
        title: Page title.
        extra_hosts: Additional host names clients may use in the ``Host`` header.
        token: Per-run secret the served page sends in the ``X-Docs-Token`` header. A random
            value is generated for each settings object.
    """

    host: str = "127.0.0.1"
    port: int = 8080
    title: str = "OPNsense API Documentation"
    extra_hosts: tuple[str, ...] = ()
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32), repr=False)


def proxied_spec(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Return a copy of ``spec`` whose server makes "Try it out" call ``/proxy/api/...``.

    Bundled specs declare the server ``https://{host}/api`` and paths that start with ``/api/``;
    newly generated specs declare ``https://{host}`` and the same paths. Either way the served
    server URL is ``/proxy`` when every path starts with ``/api/``, so the prefix appears once.
    A spec whose paths have no ``/api`` prefix gets ``/proxy/api``.

    Args:
        spec: The OpenAPI document.

    Returns:
        A shallow copy with ``servers`` replaced.
    """
    paths = spec.get("paths") or {}
    prefixed = all(str(path).startswith("/api/") for path in paths)
    server = PROXY_PREFIX if prefixed else f"{PROXY_PREFIX}/api"
    served = dict(spec)
    served["servers"] = [{"url": server, "description": "Local proxy to the OPNsense firewall"}]
    return served


def has_dot_segment(path: str) -> bool:
    """Return whether ``path`` has a ``.`` or ``..`` segment, also after percent-decoding.

    The path is decoded repeatedly. One that still changes after several passes is treated as
    having a dot segment.
    """
    current = path
    for _ in range(_MAX_DECODE_PASSES):
        if any(segment in {".", ".."} for segment in current.replace("\\", "/").split("/")):
            return True
        decoded = unquote(current)
        if decoded == current:
            return False
        current = decoded
    return True


def upstream_path(api_path: str) -> str | None:
    """Return the encoded upstream path for a decoded request path, or ``None`` if refused.

    Args:
        api_path: The path after ``/proxy/``, already decoded once.

    Returns:
        The path with every segment percent-encoded, or ``None`` when it has a control
        character, an empty segment other than a trailing one, or a dot segment.
    """
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in api_path):
        return None
    if has_dot_segment(api_path):
        return None
    segments = api_path.split("/")
    if "" in segments[:-1]:
        return None
    return "/".join(quote(segment, safe="") for segment in segments)


def create_app(
    spec: Mapping[str, Any],
    client: OPNsenseClient | None,
    settings: DocsServerSettings,
) -> Flask:
    """Build the Flask app that serves Swagger UI, the spec and the request proxy.

    Args:
        spec: The OpenAPI document to serve.
        client: The client the proxy sends requests through, or ``None`` for no proxy. The spec
            keeps its own server list when there is no proxy.
        settings: Address, title and per-run token.

    Returns:
        The configured Flask app. The caller runs it.

    Raises:
        DocsServerUnavailableError: If the ``ui`` extra is not installed.
    """
    require_flask()
    from flask import Flask, Response, abort, redirect, request, send_from_directory
    from flask_swagger_ui import __file__ as swagger_ui_init

    dist_dir = Path(swagger_ui_init).resolve().parent / "dist"
    assets = {path.name for path in dist_dir.iterdir() if path.is_file()}
    allowed_hosts = allowed_host_headers(settings.host, settings.port, settings.extra_hosts)
    served_spec = json.dumps(proxied_spec(spec) if client is not None else dict(spec)).encode()
    init_script = _INIT_SCRIPT_SOURCE % {
        "spec_url": SPEC_URL,
        "proxy_prefix": PROXY_PREFIX,
        "token_header": TOKEN_HEADER,
    }
    page = _PAGE_TEMPLATE.format(
        title=html.escape(settings.title),
        base=PAGE_URL,
        token=html.escape(settings.token, quote=True),
        init=INIT_SCRIPT,
    )

    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = _MAX_BODY_BYTES

    def refuse(reason: str, status: int = 403) -> Response:
        logger.warning("Docs server refused a request: %s", reason)
        return Response(f"{reason}\n", status=status, mimetype="text/plain")

    @app.before_request
    def check_origin() -> Response | None:
        host = request.headers.get("Host", "").lower()
        if host not in allowed_hosts:
            return refuse("Host not allowed")
        origin = request.headers.get("Origin")
        if origin is not None and origin.lower() != f"http://{host}":
            return refuse("Origin not allowed")
        return None

    @app.after_request
    def add_headers(response: Response) -> Response:
        for name in [
            name for name, _ in list(response.headers) if name.lower().startswith("access-")
        ]:
            del response.headers[name]
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        if request.path.startswith(f"{PROXY_PREFIX}/"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'; sandbox"
            )
        else:
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; font-src 'self' data:; connect-src 'self'; "
                "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
            )
        return response

    @app.route("/")
    def index() -> Response:
        """Redirect to Swagger UI."""
        return cast(Response, redirect(PAGE_URL))

    @app.route(PAGE_URL.rstrip("/"))
    @app.route(PAGE_URL)
    def docs_page() -> Response:
        """Serve the Swagger UI page carrying the per-run token."""
        return Response(page, mimetype="text/html")

    @app.route(f"{PAGE_URL}<path:name>")
    def docs_asset(name: str) -> Response:
        """Serve the Swagger UI assets and the init script."""
        if name == INIT_SCRIPT:
            return Response(init_script, mimetype="text/javascript")
        if name not in assets:
            abort(404)
        return send_from_directory(dist_dir, name)

    @app.route(SPEC_URL)
    def api_spec() -> Response:
        """Serve the OpenAPI specification."""
        return Response(served_spec, mimetype="application/json")

    @app.route(
        f"{PROXY_PREFIX}/<path:api_path>",
        methods=sorted(PROXY_METHODS),
        provide_automatic_options=False,
    )
    def proxy(api_path: str) -> Response:
        """Send the request to the firewall and return its answer."""
        if request.method not in PROXY_METHODS:
            return refuse("Method not allowed", 405)
        if api_path.split("/", 1)[0] != "api" or "/" not in api_path:
            return refuse("Only /api/ paths are proxied", 404)
        target = upstream_path(api_path)
        if target is None:
            return refuse("Path not allowed")
        token = request.headers.get(TOKEN_HEADER, "")
        if not hmac.compare_digest(token.encode(), settings.token.encode()):
            return refuse("Missing or wrong token")
        if client is None:
            return Response(
                json.dumps(
                    {
                        "error": "Proxy not configured",
                        "message": (
                            "Set OPNSENSE_URL, OPNSENSE_API_KEY, and OPNSENSE_API_SECRET "
                            "environment variables"
                        ),
                    }
                ),
                status=503,
                mimetype="application/json",
            )

        body = request.get_data()
        headers = {}
        if body and request.content_type:
            headers["Content-Type"] = request.content_type
        if request.headers.get("Accept"):
            headers["Accept"] = request.headers["Accept"]
        url = httpx.URL(f"{client.base_url}/{target}").copy_with(query=request.query_string or None)
        try:
            upstream = client._client.request(
                request.method, url, content=body or None, headers=headers
            )
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            logger.warning("Proxy request failed: %s", type(exc).__name__)
            return Response(
                json.dumps(
                    {
                        "error": "Proxy request failed",
                        "message": f"The firewall could not be reached ({type(exc).__name__}).",
                    }
                ),
                status=502,
                mimetype="application/json",
            )

        response = Response(upstream.content, status=upstream.status_code)
        for name in _RESPONSE_HEADERS:
            value = upstream.headers.get(name)
            if value is not None:
                response.headers[name] = value
        return response

    return app
