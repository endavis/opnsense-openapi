"""A pretend firewall for running the examples without one.

Run an example with ``--mock`` and it talks to this handler instead of a real OPNsense box.
The handler answers a few endpoints with fixed JSON and returns 404 for the rest.
"""

import httpx

MOCK_VERSION = "26.7.11"

_RESPONSES: dict[tuple[str, str], dict[str, object]] = {
    ("GET", "/api/core/firmware/info"): {
        "product_version": MOCK_VERSION,
        "product": {"product_name": "opnsense"},
    },
    ("GET", "/api/core/firmware/status"): {"status": "none", "product_version": MOCK_VERSION},
    ("GET", "/api/diagnostics/interface/getInterfaceNames"): {"lan": "em1", "wan": "em0"},
    ("GET", "/api/firewall/alias/searchItem"): {
        "rows": [{"name": "web_servers", "description": "Web hosts"}],
        "rowCount": 1,
    },
    ("POST", "/api/firewall/alias/searchItem"): {
        "rows": [{"name": "web_servers", "description": "Web hosts"}],
        "rowCount": 1,
    },
}


def handler(request: httpx.Request) -> httpx.Response:
    """Answer a request with the fixed response for its method and path, or 404."""
    body = _RESPONSES.get((request.method, request.url.path))
    if body is None:
        return httpx.Response(404, json={"errorMessage": "not found"})
    return httpx.Response(200, json=body)


def mock_transport() -> httpx.MockTransport:
    """Return a transport that serves the fixed responses."""
    return httpx.MockTransport(handler)
