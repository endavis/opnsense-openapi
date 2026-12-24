"""Tests for the docs server app: page, spec and request proxy."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from flask import Flask
from flask.testing import FlaskClient

from opnsense_openapi.client import OPNsenseClient
from opnsense_openapi.docs_server import (
    TOKEN_HEADER,
    DocsServerSettings,
    allowed_host_headers,
    create_app,
    has_dot_segment,
    is_loopback_host,
    proxied_spec,
    upstream_path,
)

BASE = "http://127.0.0.1:8080"
SPEC: dict[str, Any] = {
    "openapi": "3.0.3",
    "servers": [{"url": "https://{host}/api"}],
    "paths": {"/api/core/system/status": {"get": {}}},
}


class Upstream:
    """A mock firewall that records every request it receives."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.response = httpx.Response(200, json={"ok": True})
        self.error: Exception | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return self.response


@pytest.fixture
def upstream() -> Upstream:
    return Upstream()


@pytest.fixture
def settings() -> DocsServerSettings:
    return DocsServerSettings(host="127.0.0.1", port=8080, token="test-token")


@pytest.fixture
def app(upstream: Upstream, settings: DocsServerSettings) -> Flask:
    client = OPNsenseClient(
        base_url="https://fw.invalid",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
        transport=httpx.MockTransport(upstream),
    )
    return create_app(SPEC, client, settings)


@pytest.fixture
def web(app: Flask) -> FlaskClient:
    return app.test_client()


def cors_headers(response: Any) -> list[str]:
    return [name for name, _ in response.headers if name.lower().startswith("access-")]


def auth(**extra: str) -> dict[str, str]:
    return {TOKEN_HEADER: "test-token", **extra}


# === Accepted requests ===


def test_proxy_forwards_get_with_credentials(web: FlaskClient, upstream: Upstream) -> None:
    response = web.get("/proxy/api/core/system/status", base_url=BASE, headers=auth())

    assert response.status_code == 200
    assert response.get_json() == {"ok": True}
    sent = upstream.requests[0]
    assert (sent.method, str(sent.url)) == ("GET", "https://fw.invalid/api/core/system/status")
    assert sent.headers["Authorization"].startswith("Basic ")


@pytest.mark.parametrize(
    "base_url",
    [
        "http://localhost:8080",
        "http://127.0.0.1:8080",
        "http://[::1]:8080",
        "http://LOCALHOST:8080",
    ],
)
def test_proxy_accepts_each_loopback_form(web: FlaskClient, base_url: str) -> None:
    response = web.get("/proxy/api/x/y/z", base_url=base_url, headers=auth())

    assert response.status_code == 200


def test_proxy_accepts_own_origin(web: FlaskClient) -> None:
    response = web.get("/proxy/api/x/y/z", base_url=BASE, headers=auth(Origin=BASE))

    assert response.status_code == 200


def test_proxy_passes_status_and_non_json_body(web: FlaskClient, upstream: Upstream) -> None:
    upstream.response = httpx.Response(404, text="gone", headers={"Content-Type": "text/plain"})

    response = web.get("/proxy/api/x/y/z", base_url=BASE, headers=auth())

    assert response.status_code == 404
    assert response.data == b"gone"
    assert response.mimetype == "text/plain"


def test_proxy_passes_server_error_status(web: FlaskClient, upstream: Upstream) -> None:
    upstream.response = httpx.Response(500, json={"message": "boom"})

    response = web.get("/proxy/api/x/y/z", base_url=BASE, headers=auth())

    assert response.status_code == 500
    assert response.get_json() == {"message": "boom"}


def test_proxy_keeps_repeated_query_parameters(web: FlaskClient, upstream: Upstream) -> None:
    web.get("/proxy/api/x/y/z?a=1&a=2&b=x%20y", base_url=BASE, headers=auth())

    assert upstream.requests[0].url.query == b"a=1&a=2&b=x%20y"


def test_proxy_forwards_json_body_unchanged(web: FlaskClient, upstream: Upstream) -> None:
    web.post(
        "/proxy/api/x/y/z",
        data=b'{"a": 1,  "b": [2]}',
        content_type="application/json",
        base_url=BASE,
        headers=auth(),
    )

    sent = upstream.requests[0]
    assert sent.content == b'{"a": 1,  "b": [2]}'
    assert sent.headers["Content-Type"] == "application/json"


def test_proxy_forwards_form_body(web: FlaskClient, upstream: Upstream) -> None:
    web.post(
        "/proxy/api/x/y/z",
        data={"a": "1", "b": "2"},
        base_url=BASE,
        headers=auth(),
    )

    sent = upstream.requests[0]
    assert sent.content == b"a=1&b=2"
    assert sent.headers["Content-Type"] == "application/x-www-form-urlencoded"


def test_proxy_sends_empty_post_without_content_type(web: FlaskClient, upstream: Upstream) -> None:
    web.post("/proxy/api/x/y/z", base_url=BASE, headers=auth())

    sent = upstream.requests[0]
    assert sent.content == b""
    assert "Content-Type" not in sent.headers


@pytest.mark.parametrize("method", ["put", "delete", "patch"])
def test_proxy_forwards_other_allowed_methods(
    web: FlaskClient, upstream: Upstream, method: str
) -> None:
    getattr(web, method)("/proxy/api/x/y/z", base_url=BASE, headers=auth())

    assert upstream.requests[0].method == method.upper()


def test_proxy_keeps_cookies_and_browser_headers_out(web: FlaskClient, upstream: Upstream) -> None:
    web.get(
        "/proxy/api/x/y/z",
        base_url=BASE,
        headers=auth(Cookie="session=abc", Authorization="Bearer other", Referer="http://x"),
    )

    sent = upstream.requests[0]
    for name in ("Cookie", "Referer", TOKEN_HEADER):
        assert name not in sent.headers
    assert sent.headers["Authorization"].startswith("Basic ")


def test_proxy_drops_upstream_cookies_and_hop_by_hop_headers(
    web: FlaskClient, upstream: Upstream
) -> None:
    upstream.response = httpx.Response(
        200,
        json={},
        headers={
            "Set-Cookie": "sid=1",
            "Connection": "close",
            "Keep-Alive": "timeout=5",
            "Transfer-Encoding": "chunked",
            "Access-Control-Allow-Origin": "*",
        },
    )

    response = web.get("/proxy/api/x/y/z", base_url=BASE, headers=auth())

    for name in ("Set-Cookie", "Keep-Alive", "Transfer-Encoding", "Connection"):
        assert name not in response.headers
    assert not cors_headers(response)


def test_upstream_connection_error_is_502_without_credentials(
    web: FlaskClient, upstream: Upstream
) -> None:
    upstream.error = httpx.ConnectError("https://key:secret@fw.invalid refused")

    response = web.get("/proxy/api/x/y/z", base_url=BASE, headers=auth())

    assert response.status_code == 502
    text = response.get_data(as_text=True)
    assert "ConnectError" in text
    assert "secret" not in text
    assert "key:" not in text


def test_proxy_without_client_answers_503(settings: DocsServerSettings) -> None:
    web = create_app(SPEC, None, settings).test_client()

    response = web.get("/proxy/api/x/y/z", base_url=BASE, headers=auth())

    assert response.status_code == 503


# === Refused requests ===


@pytest.mark.parametrize(
    "base_url",
    ["http://evil.example:8080", "http://127.0.0.1:9999", "http://127.0.0.1", "http://[::2]:8080"],
)
def test_proxy_refuses_other_host(web: FlaskClient, upstream: Upstream, base_url: str) -> None:
    response = web.get("/proxy/api/x/y/z", base_url=base_url, headers=auth())

    assert response.status_code == 403
    assert upstream.requests == []


@pytest.mark.parametrize(
    "origin",
    ["http://evil.example", "null", "https://127.0.0.1:8080", "http://localhost:8080"],
)
def test_proxy_refuses_foreign_origin(web: FlaskClient, upstream: Upstream, origin: str) -> None:
    response = web.post("/proxy/api/x/y/z", base_url=BASE, headers=auth(Origin=origin))

    assert response.status_code == 403
    assert upstream.requests == []


@pytest.mark.parametrize("headers", [{}, {TOKEN_HEADER: "wrong"}, {TOKEN_HEADER: ""}])
def test_proxy_refuses_missing_or_wrong_token(
    web: FlaskClient, upstream: Upstream, headers: dict[str, str]
) -> None:
    response = web.get("/proxy/api/x/y/z", base_url=BASE, headers=headers)

    assert response.status_code == 403
    assert upstream.requests == []


@pytest.mark.parametrize("path", ["/proxy/ui/index.php", "/proxy/apix/y", "/proxy/api", "/proxy/x"])
def test_proxy_answers_404_outside_api(web: FlaskClient, upstream: Upstream, path: str) -> None:
    response = web.get(path, base_url=BASE, headers=auth())

    assert response.status_code == 404
    assert upstream.requests == []


@pytest.mark.parametrize(
    "path",
    [
        "/proxy/api/../ui/index.php",
        "/proxy/api/./core",
        "/proxy/api/%2e%2e/ui",
        "/proxy/api/%2E%2E/ui",
        "/proxy/api/%2e/core",
        "/proxy/api/..%2fui",
        "/proxy/api/%252e%252e/ui",
        "/proxy/api/a//b",
        "/proxy/api/a%00b",
        "/proxy/api/a\\..\\ui",
    ],
)
def test_proxy_refuses_dot_segments_and_odd_paths(
    web: FlaskClient, upstream: Upstream, path: str
) -> None:
    response = web.get(path, base_url=BASE, headers=auth())

    assert response.status_code in {403, 308}
    assert upstream.requests == []


@pytest.mark.parametrize("method", ["options", "head", "trace"])
def test_proxy_refuses_other_methods(web: FlaskClient, upstream: Upstream, method: str) -> None:
    response = getattr(web, method)("/proxy/api/x/y/z", base_url=BASE, headers=auth())

    assert response.status_code == 405
    assert upstream.requests == []


def test_preflight_gets_no_cors_headers(web: FlaskClient) -> None:
    response = web.options(
        "/proxy/api/x/y/z",
        base_url=BASE,
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
    )

    assert not cors_headers(response)


# === Page and spec ===


def test_page_carries_token_and_is_not_framable(web: FlaskClient) -> None:
    response = web.get("/api/docs/", base_url=BASE)

    assert response.status_code == 200
    assert 'data-docs-token="test-token"' in response.get_data(as_text=True)
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["Cross-Origin-Resource-Policy"] == "same-origin"
    assert response.headers["Cache-Control"] == "no-store"
    assert "Access-Control-Allow-Origin" not in response.headers


def test_token_is_not_in_any_url(web: FlaskClient) -> None:
    page = web.get("/api/docs/", base_url=BASE).get_data(as_text=True)
    init = web.get("/api/docs/init.js", base_url=BASE).get_data(as_text=True)

    assert "test-token" not in init
    assert page.count("test-token") == 1
    assert "?" not in "".join(
        line for line in page.splitlines() if "src=" in line or "href=" in line
    )


def test_init_script_sends_token_header_only_to_proxy(web: FlaskClient) -> None:
    init = web.get("/api/docs/init.js", base_url=BASE).get_data(as_text=True)

    assert TOKEN_HEADER in init
    assert '"/proxy/"' in init
    assert 'url: "/api/spec"' in init


def test_docs_redirects_and_assets(web: FlaskClient) -> None:
    assert web.get("/", base_url=BASE).headers["Location"].endswith("/api/docs/")
    assert web.get("/api/docs/swagger-ui-bundle.js", base_url=BASE).status_code == 200
    assert web.get("/api/docs/not-a-file", base_url=BASE).status_code == 404
    assert web.get("/api/docs/..%2f..%2fsetup.py", base_url=BASE).status_code == 404


@pytest.mark.parametrize("path", ["/api/docs/", "/api/spec", "/api/docs/init.js"])
def test_page_and_spec_refuse_other_host_and_origin(web: FlaskClient, path: str) -> None:
    assert web.get(path, base_url="http://evil.example:8080").status_code == 403
    assert (
        web.get(path, base_url=BASE, headers={"Origin": "http://evil.example"}).status_code == 403
    )


def test_spec_route_has_no_cors_and_is_same_origin_only(web: FlaskClient) -> None:
    response = web.get("/api/spec", base_url=BASE)

    assert response.status_code == 200
    assert response.headers["Cross-Origin-Resource-Policy"] == "same-origin"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert not cors_headers(response)


def test_spec_server_url_calls_proxy_api_once_for_bundled_style_spec(web: FlaskClient) -> None:
    spec = web.get("/api/spec", base_url=BASE).get_json()

    server = spec["servers"][0]["url"]
    path = next(iter(spec["paths"]))
    assert server + path == "/proxy/api/core/system/status"


def test_spec_server_url_calls_proxy_api_once_for_generated_style_spec() -> None:
    generated = {"servers": [{"url": "https://{host}"}], "paths": {"/api/a/b/c": {}}}
    served = proxied_spec(generated)

    assert served["servers"][0]["url"] + "/api/a/b/c" == "/proxy/api/a/b/c"


def test_spec_without_api_prefixed_paths_gets_api_server() -> None:
    served = proxied_spec({"paths": {"/a/b/c": {}}})

    assert served["servers"][0]["url"] + "/a/b/c" == "/proxy/api/a/b/c"


def test_spec_keeps_its_servers_without_proxy(settings: DocsServerSettings) -> None:
    web = create_app(SPEC, None, settings).test_client()

    assert web.get("/api/spec", base_url=BASE).get_json()["servers"] == SPEC["servers"]


def test_proxied_spec_does_not_change_the_input() -> None:
    proxied_spec(SPEC)

    assert SPEC["servers"] == [{"url": "https://{host}/api"}]


# === Helpers ===


def test_allowed_hosts_for_loopback_bind() -> None:
    assert allowed_host_headers("127.0.0.1", 8080) == {
        "localhost:8080",
        "127.0.0.1:8080",
        "[::1]:8080",
    }


def test_allowed_hosts_include_bind_host_extra_hosts_and_default_port() -> None:
    allowed = allowed_host_headers("192.0.2.5", 80, ("Docs.Lan",))

    assert {"192.0.2.5:80", "192.0.2.5", "docs.lan", "docs.lan:80", "localhost"} <= allowed


def test_allowed_hosts_for_wildcard_bind_have_no_empty_name() -> None:
    assert ":8080" not in allowed_host_headers("", 8080)


def test_extra_hosts_setting_is_honoured() -> None:
    settings = DocsServerSettings(port=8080, extra_hosts=("docs.lan",), token="t")
    web = create_app(SPEC, None, settings).test_client()

    assert web.get("/api/spec", base_url="http://docs.lan:8080").status_code == 200


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("localhost", True),
        ("127.0.0.1", True),
        ("::1", True),
        ("[::1]", True),
        ("0.0.0.0", False),
        ("192.168.1.1", False),
        ("example.com", False),
    ],
)
def test_is_loopback_host(host: str, expected: bool) -> None:
    assert is_loopback_host(host) is expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [("a/b", False), ("a/../b", True), ("a/%2e%2e", True), ("a/%252e%252e", True), ("a/.b", False)],
)
def test_has_dot_segment(path: str, expected: bool) -> None:
    assert has_dot_segment(path) is expected


def test_has_dot_segment_refuses_endlessly_encoded_paths() -> None:
    path = "%2e%2e"
    for _ in range(8):
        path = path.replace("%", "%25")

    assert has_dot_segment(path) is True


def test_upstream_path_encodes_segments_and_keeps_trailing_slash() -> None:
    assert upstream_path("api/a b/c%41/") == "api/a%20b/c%2541/"


def test_settings_repr_hides_the_token() -> None:
    assert "test-token" not in repr(DocsServerSettings(token="test-token"))


def test_generated_tokens_differ() -> None:
    assert DocsServerSettings().token != DocsServerSettings().token


def test_spec_is_valid_json_document(web: FlaskClient) -> None:
    assert json.loads(web.get("/api/spec", base_url=BASE).data)["openapi"] == "3.0.3"
