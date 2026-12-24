"""Client behaviour for inferred operations, dynamic controllers and query parameters.

A small spec is written per test, so nothing here depends on the bundled specs.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from opnsense_openapi import UnknownEndpointError
from opnsense_openapi.client import OPNsenseClient

FIREWALL = "https://fw.test"

SPEC = {
    "openapi": "3.0.3",
    "info": {"title": "t", "version": "1"},
    "x-opnsense-dynamic-controllers": ["/api/m/dyn"],
    "paths": {
        "/api/m/c/status": {
            "get": {
                "summary": "status",
                "x-opnsense-inferred": True,
                "parameters": [
                    {
                        "name": "filter",
                        "in": "query",
                        "required": False,
                        "schema": {"type": "string"},
                    }
                ],
                "responses": {"200": {"description": "ok"}},
            }
        },
        "/api/m/c/act": {
            "post": {
                "summary": "act",
                "x-opnsense-inferred": True,
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["x"],
                                "properties": {"x": {"type": "string"}},
                            }
                        }
                    }
                },
                "responses": {"200": {"description": "ok"}},
            }
        },
        "/api/m/c/fixed": {
            "post": {"summary": "fixed", "responses": {"200": {"description": "ok"}}}
        },
        "/api/m/dyn/listed": {
            "get": {"summary": "listed", "responses": {"200": {"description": "ok"}}}
        },
    },
}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):  # type: ignore[no-untyped-def]
    spec = tmp_path / "opnsense-1.0.json"
    spec.write_text(json.dumps(SPEC), encoding="utf-8")
    monkeypatch.setattr("opnsense_openapi.client.base.resolve_validation_spec", lambda _v: spec)
    monkeypatch.setattr("opnsense_openapi.client.base.is_version_covered", lambda _v: True)
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"ok": True})

    c = OPNsenseClient(
        FIREWALL,
        spec_version="1.0",
        auto_detect_version=False,
        transport=httpx.MockTransport(handler),
        validate_endpoints=True,
    )
    c.requests = requests  # type: ignore[attr-defined]
    return c


def test_dynamic_controller_call_endpoint_sends_the_request(client: OPNsenseClient) -> None:
    assert client.call_endpoint("/api/m/dyn/other", "POST", body={"a": 1}) == {"ok": True}
    request = client.requests[-1]  # type: ignore[attr-defined]
    assert request.method == "POST"
    assert str(request.url) == f"{FIREWALL}/api/m/dyn/other"


def test_dynamic_controller_path_parameter_is_percent_encoded(
    client: OPNsenseClient,
) -> None:
    client.call_endpoint("/api/m/dyn/other/a b", "GET")
    assert client.requests[-1].url.raw_path == b"/api/m/dyn/other/a%20b"  # type: ignore[attr-defined]


def test_dynamic_controller_path_is_encoded_per_segment(client: OPNsenseClient) -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        client.call_endpoint("/api/m/dyn/..", "GET")


def test_dynamic_controller_unlisted_describe_raises_unknown(client: OPNsenseClient) -> None:
    with pytest.raises(UnknownEndpointError, match="nothing to describe"):
        client.describe_endpoint("/api/m/dyn/other", "GET")


def test_dynamic_controller_listed_action_still_described(client: OPNsenseClient) -> None:
    assert client.describe_endpoint("/api/m/dyn/listed").summary == "listed"


def test_inferred_other_method_describe_uses_published_operation(client: OPNsenseClient) -> None:
    info = client.describe_endpoint("/api/m/c/status", "POST")
    assert info.method == "POST"
    assert info.summary == "status"
    assert [p.name for p in info.query_parameters] == ["filter"]
    assert info.query_parameters[0].location == "query"
    assert info.query_parameters[0].required is False


def test_inferred_other_method_describe_returns_body_schema(client: OPNsenseClient) -> None:
    info = client.describe_endpoint("/api/m/c/act", "GET")
    assert info.request_schema is not None
    assert info.request_schema["required"] == ["x"]


def test_inferred_other_method_call_sends_requested_method(client: OPNsenseClient) -> None:
    client.call_endpoint("/api/m/c/status", "POST", params={"filter": "a"})
    request = client.requests[-1]  # type: ignore[attr-defined]
    assert request.method == "POST"
    assert request.url.params["filter"] == "a"


def test_inferred_other_method_validates_body_against_published_operation(
    client: OPNsenseClient,
) -> None:
    with pytest.raises(ValueError, match="does not match"):
        client.call_endpoint("/api/m/c/act", "GET", body={}, validate_body=True)
    client.call_endpoint("/api/m/c/act", "GET", body={"x": "1"}, validate_body=True)


def test_non_inferred_operation_rejects_the_other_method(client: OPNsenseClient) -> None:
    with pytest.raises(UnknownEndpointError, match="does not accept GET"):
        client.call_endpoint("/api/m/c/fixed", "GET")


def test_repeat_call_uses_the_cache_and_keeps_the_published_method(client: OPNsenseClient) -> None:
    for _ in range(2):
        assert client.describe_endpoint("/api/m/c/status", "POST").summary == "status"


def test_list_endpoints_handles_path_level_parameters(client: OPNsenseClient) -> None:
    listed = client.list_endpoints()
    assert ("/api/m/c/status", "GET", "status") in listed
