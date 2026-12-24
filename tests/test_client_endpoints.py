"""Tests for the spec-driven methods of :class:`OPNsenseClient`.

They run against the bundled 26.7.11 spec with ``httpx.MockTransport``, so no firewall is
contacted.
"""

from __future__ import annotations

import httpx
import pytest

from opnsense_openapi import EndpointDescription
from opnsense_openapi.client import APIResponseError, OPNsenseClient, UnknownEndpointError

FIREWALL = "https://fw.test"


def make_client(
    response: httpx.Response | None = None, **kwargs: object
) -> tuple[OPNsenseClient, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return response or httpx.Response(200, json={"ok": True})

    client = OPNsenseClient(
        FIREWALL,
        spec_version="26.7.11",
        auto_detect_version=False,
        transport=httpx.MockTransport(handler),
        **kwargs,  # type: ignore[arg-type]
    )
    return client, requests


# ------------------------------- list_endpoints ------------------------------


def test_list_endpoints_covers_the_whole_spec() -> None:
    client, requests = make_client()
    endpoints = client.list_endpoints()
    assert ("/api/core/firmware/info", "GET", "info") in endpoints
    assert len(endpoints) > 1000
    assert requests == []


# ------------------------------ describe_endpoint ----------------------------


def test_describe_endpoint_with_path_parameter() -> None:
    client, requests = make_client()
    info = client.describe_endpoint("/api/firewall/alias/getItem/{uuid}")
    assert isinstance(info, EndpointDescription)
    assert info.method == "GET"
    assert [p.name for p in info.path_parameters] == ["uuid"]
    assert info.path_parameters[0].required is True
    assert requests == []


def test_describe_endpoint_with_null_request_body() -> None:
    client, _ = make_client()
    info = client.describe_endpoint("/api/core/firmware/info", "get")
    assert info.request_schema is None
    assert info.response_schema is not None


def test_describe_endpoint_resolves_a_request_body_reference() -> None:
    client, _ = make_client()
    info = client.describe_endpoint("/api/firewall/alias/addItem", "POST")
    assert info.request_schema is not None
    alias = info.request_schema["properties"]["alias"]
    assert "$ref" not in alias
    assert alias["type"] == "object"


def test_describe_endpoint_with_a_reference_under_the_media_type() -> None:
    client, _ = make_client()
    info = client.describe_endpoint("/api/auth/group/search", "POST")
    assert info.response_schema is not None
    assert "$ref" not in info.response_schema


def test_describe_endpoint_accepts_router_spelling() -> None:
    client, _ = make_client()
    info = client.describe_endpoint("firewall/aliasUtil/aliases", "POST")
    assert info.path == "/api/firewall/alias_util/aliases"


def test_describe_endpoint_unknown_path_suggests_neighbours() -> None:
    client, _ = make_client()
    with pytest.raises(UnknownEndpointError) as caught:
        client.describe_endpoint("/api/core/firmware/infoo")
    assert "/api/core/firmware/infoo" in str(caught.value)
    assert "core/firmware/info" in caught.value.suggestions


def test_describe_endpoint_wrong_method() -> None:
    client, _ = make_client()
    with pytest.raises(UnknownEndpointError, match="does not accept DELETE"):
        client.describe_endpoint("/api/core/firmware/info", "DELETE")


def test_describe_endpoint_without_a_version() -> None:
    client = OPNsenseClient(FIREWALL, auto_detect_version=False)
    with pytest.raises(RuntimeError, match="No OPNsense version available"):
        client.describe_endpoint("/api/core/firmware/info")


def test_describe_endpoint_uses_the_detected_version() -> None:
    client = OPNsenseClient(FIREWALL, auto_detect_version=False)
    client._detected_version = "26.7.11"
    assert client.describe_endpoint("/api/core/firmware/info").method == "GET"


# -------------------------------- call_endpoint ------------------------------


def test_call_endpoint_get_sends_no_content_type_and_no_body() -> None:
    client, requests = make_client()
    assert client.call_endpoint("/api/core/firmware/info") == {"ok": True}
    request = requests[0]
    assert request.method == "GET"
    assert str(request.url) == f"{FIREWALL}/api/core/firmware/info"
    assert "content-type" not in request.headers
    assert request.content == b""


def test_call_endpoint_post_without_body_sends_no_content_type() -> None:
    client, requests = make_client()
    client.call_endpoint("/api/core/firmware/reboot", "POST")
    assert requests[0].method == "POST"
    assert "content-type" not in requests[0].headers


def test_call_endpoint_post_with_body_sends_json() -> None:
    client, requests = make_client()
    client.call_endpoint("/api/firewall/alias/searchItem", "POST", body={"current": 1})
    assert requests[0].headers["content-type"] == "application/json"
    assert requests[0].content == b'{"current":1}'


def test_call_endpoint_with_an_empty_body_still_sends_json() -> None:
    client, requests = make_client()
    client.call_endpoint("/api/firewall/alias/searchItem", "POST", body={})
    assert requests[0].headers["content-type"] == "application/json"


def test_call_endpoint_fills_path_parameters_and_query() -> None:
    client, requests = make_client()
    client.call_endpoint(
        "/api/firewall/alias/getItem/{uuid}",
        path_params={"uuid": "a/b c"},
        params={"x": ["1", "2"]},
    )
    assert requests[0].url.raw_path == b"/api/firewall/alias/getItem/a%2Fb%20c?x=1&x=2"


def test_call_endpoint_path_params_must_match_the_placeholders() -> None:
    client, requests = make_client()
    with pytest.raises(ValueError, match="path_params must supply exactly"):
        client.call_endpoint("/api/firewall/alias/getItem/{uuid}")
    with pytest.raises(ValueError, match="path_params must supply exactly"):
        client.call_endpoint(
            "/api/firewall/alias/getItem/{uuid}", path_params={"uuid": "x", "extra": "y"}
        )
    with pytest.raises(ValueError, match="path_params must supply exactly"):
        client.call_endpoint("/api/core/firmware/info", path_params={"uuid": "x"})
    assert requests == []


@pytest.mark.parametrize("value", ["", ".", ".."])
def test_call_endpoint_refuses_unusable_path_parameter_values(value: str) -> None:
    client, requests = make_client()
    with pytest.raises(ValueError, match="path parameter 'uuid'"):
        client.call_endpoint("/api/firewall/alias/getItem/{uuid}", path_params={"uuid": value})
    assert requests == []


def test_call_endpoint_unknown_endpoint_sends_nothing() -> None:
    client, requests = make_client()
    with pytest.raises(UnknownEndpointError):
        client.call_endpoint("/api/core/firmware/nope")
    with pytest.raises(UnknownEndpointError):
        client.call_endpoint("/api/core/firmware/reboot", "GET")
    assert requests == []


def test_call_endpoint_validates_the_body_when_asked() -> None:
    client, requests = make_client()
    with pytest.raises(ValueError, match="does not match the schema"):
        client.call_endpoint(
            "/api/firewall/alias/addItem", "POST", body={"alias": 5}, validate_body=True
        )
    assert requests == []


def test_call_endpoint_accepts_a_valid_body_when_validating() -> None:
    client, requests = make_client()
    client.call_endpoint(
        "/api/firewall/alias/addItem", "POST", body={"alias": {}}, validate_body=True
    )
    assert len(requests) == 1


def test_call_endpoint_does_not_validate_by_default() -> None:
    client, requests = make_client()
    client.call_endpoint("/api/firewall/alias/addItem", "POST", body={"alias": 5})
    assert len(requests) == 1


def test_call_endpoint_http_error_status_raises() -> None:
    client, _ = make_client(httpx.Response(500, json={"message": "x"}))
    with pytest.raises(httpx.HTTPStatusError):
        client.call_endpoint("/api/core/firmware/info")


def test_call_endpoint_non_json_response_raises_api_response_error() -> None:
    client, _ = make_client(httpx.Response(200, text="<html>"))
    with pytest.raises(APIResponseError) as caught:
        client.call_endpoint("/api/core/firmware/info")
    assert caught.value.response_text == "<html>"


def test_call_endpoint_uses_the_callers_session_auth_and_headers() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={})

    session = httpx.Client(transport=httpx.MockTransport(handler))
    client = OPNsenseClient(
        FIREWALL,
        api_key="k",
        api_secret="s",
        headers={"X-Trace": "1"},
        spec_version="26.7.11",
        auto_detect_version=False,
        session=session,
    )
    client.call_endpoint("/api/core/firmware/info")
    assert seen[0].headers["authorization"].startswith("Basic ")
    assert seen[0].headers["x-trace"] == "1"


def test_call_endpoint_goes_through_the_transport_of_the_client() -> None:
    client, requests = make_client()
    client.call_endpoint("/api/core/firmware/info")
    assert len(requests) == 1


def test_call_endpoint_in_strict_mode_shares_the_endpoint_check() -> None:
    client, requests = make_client(validate_endpoints=True)
    client.call_endpoint("/api/core/firmware/info")
    client.get("core", "firmware", "info")
    assert len(requests) == 2


def test_call_endpoint_does_not_log_headers_or_bodies(caplog: pytest.LogCaptureFixture) -> None:
    client, _ = make_client(httpx.Response(200, json={"password": "response-secret"}))
    with caplog.at_level("DEBUG"):
        client.call_endpoint(
            "/api/firewall/alias/searchItem", "POST", body={"token": "body-secret"}
        )
    logged = " ".join(record.getMessage() for record in caplog.records)
    assert "body-secret" not in logged
    assert "response-secret" not in logged


# ----------------------------------- get_raw ---------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "/api/core/../firmware/info",
        "/api/core/firmware/..",
        "/api/./core/firmware/info",
        "/api/core/%2e%2e/info",
        "/api/core/%2E/info",
        "/api/core/..?x=1",
    ],
)
def test_get_raw_refuses_dot_segments(path: str) -> None:
    client, requests = make_client()
    with pytest.raises(ValueError, match=r"'\.' or '\.\.'"):
        client.get_raw(path)
    assert requests == []


@pytest.mark.parametrize(
    "path", ["/api/core/firmware/info", "/api/a/b/c.d", "/api/a/b/c?x=../y", "/api/a/b/..c"]
)
def test_get_raw_allows_dots_inside_a_segment_or_the_query(path: str) -> None:
    client, requests = make_client()
    assert client.get_raw(path).status_code == 200
    assert len(requests) == 1
