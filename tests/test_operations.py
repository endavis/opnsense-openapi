"""Tests for :mod:`opnsense_openapi.operations`, the reader behind the client's spec methods."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from opnsense_openapi.operations import (
    EndpointDescription,
    ParameterDescription,
    check_body,
    describe_operation,
    list_operations,
)
from opnsense_openapi.specs import get_spec_path


def write_spec(tmp_path: Path, spec: dict[str, Any], name: str = "spec.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(spec))
    return path


@pytest.fixture
def spec_file(tmp_path: Path, minimal_openapi_spec: dict[str, Any]) -> Path:
    return write_spec(tmp_path, minimal_openapi_spec)


# ------------------------------- list_operations -----------------------------


def test_list_operations_returns_path_method_summary(spec_file: Path) -> None:
    items = list_operations(spec_file)
    assert ("/api/core/firmware/info", "GET", "") in items
    assert ("/api/firewall/alias/set", "POST", "") in items


def test_list_operations_falls_back_to_first_sentence_of_description(tmp_path: Path) -> None:
    spec = {"paths": {"/api/a/b/c": {"get": {"description": "Does a thing. More text."}}}}
    assert list_operations(write_spec(tmp_path, spec)) == [("/api/a/b/c", "GET", "Does a thing")]


def test_list_operations_prefers_summary_over_description(tmp_path: Path) -> None:
    op = {"summary": "short", "description": "long. text"}
    spec = {"paths": {"/api/a/b/c": {"get": op}}}
    assert list_operations(write_spec(tmp_path, spec)) == [("/api/a/b/c", "GET", "short")]


# ------------------------------ describe_operation ---------------------------


def test_describe_resolves_request_and_response_schemas(spec_file: Path) -> None:
    info = describe_operation(spec_file, "/api/firewall/alias/set", "post")
    assert isinstance(info, EndpointDescription)
    assert info.method == "POST"
    assert info.path == "/api/firewall/alias/set"
    assert info.request_schema is not None
    assert info.request_schema["required"] == ["name"]
    assert info.request_schema["properties"]["type"]["enum"] == ["host", "network"]
    assert info.response_schema == {"type": "object"}


def test_describe_returns_none_for_missing_body(spec_file: Path) -> None:
    info = describe_operation(spec_file, "/api/core/firmware/info", "GET")
    assert info.request_schema is None
    assert info.response_schema is not None


def test_describe_accepts_null_request_body(tmp_path: Path) -> None:
    op = {"requestBody": None, "responses": {"200": {"description": "ok"}}}
    path = write_spec(tmp_path, {"paths": {"/api/a/b/c": {"post": op}}})
    info = describe_operation(path, "/api/a/b/c", "POST")
    assert info.request_schema is None
    assert info.response_schema is None


def test_describe_accepts_ref_directly_under_the_media_type(tmp_path: Path) -> None:
    media = {"application/json": {"$ref": "#/components/schemas/Out"}}
    op = {"responses": {"200": {"content": media}}}
    spec = {
        "paths": {"/api/a/b/c": {"get": op}},
        "components": {"schemas": {"Out": {"type": "object", "properties": {"x": {}}}}},
    }
    info = describe_operation(write_spec(tmp_path, spec), "/api/a/b/c", "GET")
    assert info.response_schema == {"type": "object", "properties": {"x": {}}}


def test_describe_resolves_refs_in_nested_structures(tmp_path: Path) -> None:
    spec = {
        "paths": {
            "/api/a/b/c": {
                "post": {
                    "requestBody": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "array",
                                    "items": {"$ref": "#/components/schemas/Item"},
                                }
                            }
                        }
                    }
                }
            }
        },
        "components": {"schemas": {"Item": {"type": "string"}}},
    }
    info = describe_operation(write_spec(tmp_path, spec), "/api/a/b/c", "POST")
    assert info.request_schema == {"type": "array", "items": {"type": "string"}}


def test_describe_keeps_recursive_references_as_refs(tmp_path: Path) -> None:
    node = {
        "type": "object",
        "properties": {
            "children": {"type": "array", "items": {"$ref": "#/components/schemas/Node"}}
        },
    }
    body = {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Node"}}}}
    spec = {
        "paths": {"/api/a/b/c": {"post": {"requestBody": body}}},
        "components": {"schemas": {"Node": node}},
    }
    info = describe_operation(write_spec(tmp_path, spec), "/api/a/b/c", "POST")
    assert info.request_schema is not None
    items = info.request_schema["properties"]["children"]["items"]
    assert items == {"$ref": "#/components/schemas/Node"}


def test_describe_keeps_mutually_recursive_references_as_refs(tmp_path: Path) -> None:
    schemas = {
        "A": {"type": "object", "properties": {"b": {"$ref": "#/components/schemas/B"}}},
        "B": {"type": "object", "properties": {"a": {"$ref": "#/components/schemas/A"}}},
    }
    body = {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/A"}}}}
    spec = {
        "paths": {"/api/a/b/c": {"post": {"requestBody": body}}},
        "components": {"schemas": schemas},
    }
    info = describe_operation(write_spec(tmp_path, spec), "/api/a/b/c", "POST")
    assert info.request_schema is not None
    inner = info.request_schema["properties"]["b"]["properties"]["a"]
    assert inner == {"$ref": "#/components/schemas/A"}


@pytest.mark.parametrize("ref", ["https://example.invalid/x.json#/A", "#/components/schemas/Gone"])
def test_describe_leaves_external_and_dangling_refs_alone(tmp_path: Path, ref: str) -> None:
    body = {"content": {"application/json": {"schema": {"$ref": ref}}}}
    spec = {"paths": {"/api/a/b/c": {"post": {"requestBody": body}}}}
    info = describe_operation(write_spec(tmp_path, spec), "/api/a/b/c", "POST")
    assert info.request_schema == {"$ref": ref}


def test_describe_result_does_not_share_containers_with_the_cached_spec(spec_file: Path) -> None:
    first = describe_operation(spec_file, "/api/firewall/alias/set", "POST")
    assert first.request_schema is not None
    first.request_schema["required"].append("changed")
    second = describe_operation(spec_file, "/api/firewall/alias/set", "POST")
    assert second.request_schema is not None
    assert second.request_schema["required"] == ["name"]


def test_describe_lists_path_and_query_parameters(tmp_path: Path) -> None:
    params = [
        {"name": "uuid", "in": "path", "schema": {"type": "string"}, "description": "id"},
        {"name": "limit", "in": "query", "required": True, "schema": {"type": "integer"}},
        {"name": "X-Other", "in": "header"},
    ]
    spec = {"paths": {"/api/a/b/{uuid}": {"get": {"parameters": params}}}}
    info = describe_operation(write_spec(tmp_path, spec), "/api/a/b/{uuid}", "GET")
    assert info.path_parameters == (
        ParameterDescription("uuid", "path", True, {"type": "string"}, "id"),
    )
    assert info.query_parameters == (
        ParameterDescription("limit", "query", True, {"type": "integer"}, None),
    )


def test_describe_unknown_operation_raises_key_error(spec_file: Path) -> None:
    with pytest.raises(KeyError):
        describe_operation(spec_file, "/api/nope/x/y", "GET")
    with pytest.raises(KeyError):
        describe_operation(spec_file, "/api/core/firmware/info", "DELETE")


# --------------------------------- check_body --------------------------------


def test_check_body_accepts_a_valid_body(spec_file: Path) -> None:
    check_body(spec_file, "/api/firewall/alias/set", "POST", {"name": "x", "type": "host"})


def test_check_body_rejects_an_invalid_body_without_repeating_values(spec_file: Path) -> None:
    with pytest.raises(ValueError, match="failed the 'required' check") as caught:
        check_body(spec_file, "/api/firewall/alias/set", "POST", {"secret-value-1": 1})
    assert "secret-value-1" not in str(caught.value)


def test_check_body_names_the_location_of_the_error(spec_file: Path) -> None:
    with pytest.raises(ValueError, match="at type: failed the 'enum' check"):
        check_body(spec_file, "/api/firewall/alias/set", "POST", {"name": "x", "type": "bad"})


def test_check_body_does_nothing_without_a_body_schema(spec_file: Path) -> None:
    check_body(spec_file, "/api/core/firmware/info", "GET", {"anything": True})


def test_check_body_handles_recursive_schemas(tmp_path: Path) -> None:
    node = {
        "type": "object",
        "properties": {"kids": {"type": "array", "items": {"$ref": "#/components/schemas/Node"}}},
    }
    body = {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Node"}}}}
    spec = {
        "paths": {"/api/a/b/c": {"post": {"requestBody": body}}},
        "components": {"schemas": {"Node": node}},
    }
    path = write_spec(tmp_path, spec)
    check_body(path, "/api/a/b/c", "POST", {"kids": [{"kids": []}]})
    with pytest.raises(ValueError, match="kids"):
        check_body(path, "/api/a/b/c", "POST", {"kids": [{"kids": 5}]})


# ----------------------------- the bundled specs ------------------------------


def test_every_operation_of_a_bundled_spec_can_be_described() -> None:
    spec_path = get_spec_path("26.7.11")
    operations = list_operations(spec_path)
    assert len(operations) > 1000
    for path, method, _summary in operations:
        info = describe_operation(spec_path, path, method)
        assert info.path == path
        assert info.method == method
