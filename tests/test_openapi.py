"""Tests for :mod:`opnsense_openapi.openapi`.

Covers ``APIWrapper`` construction, endpoint discovery, schema introspection,
parameter suggestion, body validation, and ``call_endpoint`` request flow.
Tests reuse the shared fixtures from ``tests/conftest.py`` (``minimal_openapi_spec``,
``minimal_openapi_spec_file``, ``mock_httpx_response``) — no per-module spec
duplicates.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast
from unittest.mock import MagicMock, patch

import httpx
import pytest

from opnsense_openapi.openapi import APIWrapper

# --------------------------- Construction / config --------------------------


def test_apiwrapper_loads_spec_from_file(minimal_openapi_spec_file: Path) -> None:
    """Constructor parses the spec file and exposes ``api_spec`` as a dict."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://opnsense.local",
    )
    assert wrapper.api_spec["openapi"] == "3.0.3"
    assert "/api/firewall/alias/set" in wrapper.api_spec["paths"]


def test_apiwrapper_strips_trailing_slash_from_base_url(
    minimal_openapi_spec_file: Path,
) -> None:
    """``base_url`` keeps no trailing slash so URL formatting stays predictable."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://opnsense.local/",
    )
    assert wrapper.base_url == "https://opnsense.local"


def test_apiwrapper_uses_base_path_from_spec(tmp_path: Path) -> None:
    """OpenAPI 2.0 ``basePath`` overrides empty ``base_api_path``."""
    spec = {"swagger": "2.0", "basePath": "/api/v2", "paths": {}}
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(spec))

    wrapper = APIWrapper(api_json_file=str(spec_file), base_url="https://x")
    assert wrapper.base_api_path == "/api/v2"


def test_apiwrapper_uses_servers_url_from_spec(tmp_path: Path) -> None:
    """OpenAPI 3.0 ``servers[0].url`` populates ``base_api_path``."""
    spec = {
        "openapi": "3.0.3",
        "servers": [{"url": "https://{host}/api"}],
        "paths": {},
    }
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(spec))

    wrapper = APIWrapper(api_json_file=str(spec_file), base_url="https://x")
    assert wrapper.base_api_path == "/api"


def test_apiwrapper_does_not_warn_when_no_base_path(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """No ``basePath``/``servers`` and no override -> empty value, no warning."""
    spec = {"openapi": "3.0.3", "paths": {}}
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(spec))

    with caplog.at_level("WARNING"):
        wrapper = APIWrapper(api_json_file=str(spec_file), base_url="https://x")

    assert wrapper.base_api_path == ""
    assert not any("No base api path" in rec.message for rec in caplog.records)


def test_apiwrapper_basic_auth_credentials(minimal_openapi_spec_file: Path) -> None:
    """``api_key`` + ``api_secret`` populate the session's basic auth."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
        api_key="key",
        api_secret="secret",
    )
    # httpx wraps the (user, secret) tuple into a BasicAuth instance.
    assert isinstance(wrapper.session.auth, httpx.BasicAuth)


def test_apiwrapper_api_key_alone_does_not_set_basic_auth(
    minimal_openapi_spec_file: Path,
) -> None:
    """An ``api_key`` without ``api_secret`` falls through to ``auth_header``."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://opnsense.local",
        api_key="key",
        auth_header={"X-Token": "abc"},
    )
    assert wrapper.session.auth is None
    assert wrapper.session.headers["X-Token"] == "abc"


def test_apiwrapper_api_secret_alone_does_not_set_basic_auth(
    minimal_openapi_spec_file: Path,
) -> None:
    """An ``api_secret`` without ``api_key`` falls through to ``auth_header``."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://opnsense.local",
        api_secret="secret",
        auth_header={"X-Token": "abc"},
    )
    assert wrapper.session.auth is None
    assert wrapper.session.headers["X-Token"] == "abc"


def test_apiwrapper_auth_header_takes_effect(minimal_openapi_spec_file: Path) -> None:
    """``auth_header`` adds custom headers when api_key/secret are absent."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
        auth_header={"X-Token": "abc"},
    )
    assert wrapper.session.headers["X-Token"] == "abc"


def test_apiwrapper_accepts_injected_session(minimal_openapi_spec_file: Path) -> None:
    """Caller-provided ``httpx.Client`` is reused, not replaced."""
    session = httpx.Client()
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
        session=session,
    )
    assert wrapper.session is session


# ----------------------------- Endpoint discovery ----------------------------


def test_list_endpoints_returns_path_method_summary(
    minimal_openapi_spec_file: Path,
) -> None:
    """Each entry is ``(path, METHOD, summary)`` with method uppercased."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    endpoints = wrapper.list_endpoints()

    assert len(endpoints) == 2
    methods = {e[1] for e in endpoints}
    assert methods == {"GET", "POST"}


def test_list_endpoints_falls_back_to_description(tmp_path: Path) -> None:
    """When ``summary`` is missing, the first sentence of ``description`` is used."""
    spec = {
        "openapi": "3.0.3",
        "paths": {
            "/api/x": {
                "get": {
                    "description": "Returns the current X. Ignored second sentence.",
                    "responses": {"200": {"description": "ok"}},
                }
            }
        },
    }
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(spec))

    wrapper = APIWrapper(api_json_file=str(spec_file), base_url="https://x")
    [(_, _, summary)] = wrapper.list_endpoints()

    assert summary == "Returns the current X"


# ------------------------------- Schema lookup -------------------------------


def test_get_request_schema_resolves_ref(minimal_openapi_spec_file: Path) -> None:
    """``$ref`` in request body is resolved into the underlying schema."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    schema = cast(
        "dict[str, Any]",
        wrapper.get_request_schema_for_endpoint(
            "/api/firewall/alias/set", method="POST", human_readable=False
        ),
    )
    assert schema["type"] == "object"
    assert "name" in schema["properties"]


def test_get_request_schema_human_readable_returns_description(
    minimal_openapi_spec_file: Path,
) -> None:
    """Human-readable form returns a ``SchemaDescription`` mapping."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    description = wrapper.get_request_schema_for_endpoint("/api/firewall/alias/set", method="POST")
    assert isinstance(description, dict)
    assert "fields" in description
    assert "sample" in description
    assert description["fields"]["name"]["required"] is True


def test_get_request_schema_returns_none_for_endpoint_without_body(
    minimal_openapi_spec_file: Path,
) -> None:
    """GET endpoints without a request body return ``None``."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    assert wrapper.get_request_schema_for_endpoint("/api/core/firmware/info", method="GET") is None


def test_get_request_schema_unknown_path_raises(
    minimal_openapi_spec_file: Path,
) -> None:
    """A bogus path raises ``KeyError`` listing the available paths."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    with pytest.raises(KeyError, match="Path not found"):
        wrapper.get_request_schema_for_endpoint("/api/does/not/exist", method="GET")


def test_get_request_schema_unknown_method_raises(
    minimal_openapi_spec_file: Path,
) -> None:
    """A path that exists but no such method raises ``KeyError``."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    with pytest.raises(KeyError, match="Method 'DELETE' not found"):
        wrapper.get_request_schema_for_endpoint("/api/core/firmware/info", method="DELETE")


def test_get_response_schema_human_readable(
    minimal_openapi_spec_file: Path,
) -> None:
    """Response schema returns a ``SchemaDescription`` for documented status codes."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    description = wrapper.get_response_schema_for_endpoint("/api/core/firmware/info", method="GET")
    assert isinstance(description, dict)
    assert "product_version" in description["fields"]


def test_get_response_schema_returns_none_for_undocumented_status(
    minimal_openapi_spec_file: Path,
) -> None:
    """A status code without a documented body returns ``None``."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    assert (
        wrapper.get_response_schema_for_endpoint(
            "/api/core/firmware/info", method="GET", status_code="404"
        )
        is None
    )


def test_get_request_schema_caches_operation_lookups(
    minimal_openapi_spec_file: Path,
) -> None:
    """The second lookup hits the operation cache (functional regression check)."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )

    # Trigger lookup, then mutate the spec underneath. The cached operation
    # should remain authoritative.
    wrapper.get_request_schema_for_endpoint(
        "/api/firewall/alias/set", method="POST", human_readable=False
    )
    wrapper.api_spec["paths"]["/api/firewall/alias/set"] = {}

    # The cached operation is reused; a fresh dict would now raise KeyError
    # on method lookup.
    cached = wrapper.get_request_schema_for_endpoint(
        "/api/firewall/alias/set", method="POST", human_readable=False
    )
    assert isinstance(cached, dict)


# ------------------------------ Sample builder -------------------------------


def test_build_sample_object_with_typed_properties(
    minimal_openapi_spec_file: Path,
) -> None:
    """Sample generation walks ``properties`` and uses sensible defaults."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "count": {"type": "integer"},
            "ratio": {"type": "number"},
            "active": {"type": "boolean"},
            "tags": {"type": "array", "items": {"type": "string"}},
            "kind": {"type": "string", "enum": ["a", "b"]},
            "blob": {"type": "binary"},
            "nested": {"type": "object", "properties": {"inner": {"type": "string"}}},
        },
    }
    sample = wrapper._build_sample_from_schema(schema)
    assert sample == {
        "name": "<name>",
        "count": 0,
        "ratio": 0.0,
        "active": False,
        "tags": ["<string>"],
        "kind": "a",
        "blob": None,
        "nested": {"inner": "<inner>"},
    }


def test_build_sample_array_returns_single_sample_item(
    minimal_openapi_spec_file: Path,
) -> None:
    """Top-level ``array`` schemas yield a single-element list."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    sample = wrapper._build_sample_from_schema({"type": "array", "items": {"type": "integer"}})
    assert sample == [0]


def test_build_sample_one_of_picks_first(minimal_openapi_spec_file: Path) -> None:
    """When ``type`` is missing but ``oneOf`` is present, the first variant is used."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    schema: dict[str, Any] = {
        "oneOf": [
            {"type": "integer"},
            {"type": "string"},
        ]
    }
    assert wrapper._build_sample_from_schema(schema) == 0


def test_build_sample_scalar_types(minimal_openapi_spec_file: Path) -> None:
    """Top-level scalar schemas produce literal placeholder values."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    assert wrapper._build_sample_from_schema({"type": "string"}) == "<string>"
    assert wrapper._build_sample_from_schema({"type": "integer"}) == 0
    assert wrapper._build_sample_from_schema({"type": "number"}) == 0.0
    assert wrapper._build_sample_from_schema({"type": "boolean"}) is False
    # Unknown / null types fall through to the empty-dict default.
    assert wrapper._build_sample_from_schema({"type": "null"}) == {}


# ------------------------------ Ref resolution -------------------------------


def test_resolve_refs_walks_nested_structures(
    minimal_openapi_spec_file: Path,
) -> None:
    """Refs are resolved recursively through dicts and lists."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    schema = {
        "type": "array",
        "items": {"$ref": "#/components/schemas/Alias"},
    }
    resolved = wrapper._resolve_refs(schema)
    assert resolved["items"]["type"] == "object"
    assert resolved["items"]["properties"]["name"]["type"] == "string"


def test_resolve_ref_returns_empty_for_external_uri(
    minimal_openapi_spec_file: Path,
) -> None:
    """External (non-``#``-prefixed) refs short-circuit to ``{}``."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    assert wrapper._resolve_ref("http://example.com/x.json#/Foo") == {}


# ----------------------------- Parameter suggest -----------------------------


def test_suggest_parameters_returns_typed_dict_shape(tmp_path: Path) -> None:
    """``suggest_parameters`` returns the ``SuggestedParameters`` shape."""
    spec = {
        "openapi": "3.0.3",
        "paths": {
            "/api/x/{uuid}": {
                "get": {
                    "summary": "Fetch X",
                    "parameters": [
                        {
                            "name": "uuid",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"},
                            "description": "Resource UUID",
                        },
                        {
                            "name": "verbose",
                            "in": "query",
                            "required": False,
                            "schema": {"type": "boolean"},
                        },
                    ],
                    "responses": {"200": {"description": "ok"}},
                }
            }
        },
    }
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(spec))

    wrapper = APIWrapper(api_json_file=str(spec_file), base_url="https://x")
    suggestion = wrapper.suggest_parameters("/api/x/{uuid}", method="GET")

    assert suggestion["path"] == "/api/x/{uuid}"
    assert suggestion["method"] == "GET"
    assert suggestion["summary"] == "Fetch X"
    assert {p.get("name") for p in suggestion["path_params"]} == {"uuid"}
    assert {p.get("name") for p in suggestion["query_params"]} == {"verbose"}
    # GET has no requestBody -> body_sample is None.
    assert suggestion["body_sample"] is None


def test_suggest_parameters_with_body_sample(
    minimal_openapi_spec_file: Path,
) -> None:
    """POST endpoints get a non-None ``body_sample`` derived from the schema."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    suggestion = wrapper.suggest_parameters("/api/firewall/alias/set", method="POST")
    assert suggestion["body_sample"] is not None
    assert suggestion["body_sample"]["name"] == "<name>"


# ------------------------------- Body validation -----------------------------


def test_validate_body_returns_true_when_no_body(
    minimal_openapi_spec_file: Path,
) -> None:
    """``body=None`` short-circuits to ``True`` regardless of schema."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    assert wrapper.validate_body("/api/firewall/alias/set", method="POST", body=None) is True


def test_validate_body_returns_true_when_no_schema(
    minimal_openapi_spec_file: Path,
) -> None:
    """Endpoints without a schema treat any body as valid."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    # GET has no requestBody -> validate_body returns True.
    assert wrapper.validate_body("/api/core/firmware/info", method="GET", body={"x": "y"}) is True


def test_validate_body_passes_for_valid_payload(
    minimal_openapi_spec_file: Path,
) -> None:
    """A payload satisfying the schema validates successfully."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    assert (
        wrapper.validate_body(
            "/api/firewall/alias/set",
            method="POST",
            body={"name": "alias", "type": "host"},
        )
        is True
    )


def test_validate_body_fails_with_logged_error(
    minimal_openapi_spec_file: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Schema mismatches return ``False`` and emit a structured error log."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
    )
    with caplog.at_level("ERROR"):
        ok = wrapper.validate_body(
            "/api/firewall/alias/set",
            method="POST",
            body={"type": "host"},  # missing required 'name'
        )
    assert ok is False
    assert any("Request body validation error" in r.message for r in caplog.records)


# ------------------------------- call_endpoint -------------------------------


def _attach_request(response: httpx.Response, method: str, url: str) -> httpx.Response:
    """Attach a synthetic ``httpx.Request`` so ``raise_for_status`` works.

    ``httpx.Response.raise_for_status`` requires a non-None ``_request``; when
    we hand-build responses through the ``mock_httpx_response`` factory we
    have to wire one up ourselves.
    """
    response._request = httpx.Request(method, url)
    return response


def test_call_endpoint_returns_json_for_200(
    minimal_openapi_spec_file: Path,
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """A 200 JSON response is decoded into a Python dict."""
    session = MagicMock(spec=httpx.Client)
    session.headers = {}
    session.request.return_value = _attach_request(
        mock_httpx_response(200, json={"product_version": "24.7.1"}),
        "GET",
        "https://x/api/core/firmware/info",
    )
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
        session=session,
    )
    result = wrapper.call_endpoint("/api/core/firmware/info", method="GET")
    assert result == {"product_version": "24.7.1"}
    session.request.assert_called_once()


def test_call_endpoint_returns_text_when_not_json(
    minimal_openapi_spec_file: Path,
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """Non-JSON 200 responses fall back to returning the response text."""
    session = MagicMock(spec=httpx.Client)
    session.headers = {}
    session.request.return_value = _attach_request(
        mock_httpx_response(200, text="not really json", headers={"Content-Type": "text/plain"}),
        "GET",
        "https://x/api/core/firmware/info",
    )
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
        session=session,
    )
    result = wrapper.call_endpoint("/api/core/firmware/info", method="GET")
    assert result == "not really json"


def test_call_endpoint_raises_on_invalid_body(
    minimal_openapi_spec_file: Path,
) -> None:
    """A body that fails validation raises ``ValueError`` before HTTP dispatch."""
    session = MagicMock(spec=httpx.Client)
    session.headers = {}
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
        session=session,
    )
    with pytest.raises(ValueError, match="validation failed"):
        wrapper.call_endpoint(
            "/api/firewall/alias/set",
            method="POST",
            body={"type": "host"},  # missing 'name'
        )
    session.request.assert_not_called()


def test_call_endpoint_propagates_http_errors(
    minimal_openapi_spec_file: Path,
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """``raise_for_status`` propagates upstream HTTP errors."""
    session = MagicMock(spec=httpx.Client)
    session.headers = {}
    response = _attach_request(
        mock_httpx_response(500, text="boom", headers={}),
        "GET",
        "https://x/api/core/firmware/info",
    )
    session.request.return_value = response
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
        session=session,
    )
    with pytest.raises(httpx.HTTPStatusError):
        wrapper.call_endpoint("/api/core/firmware/info", method="GET")


def test_call_endpoint_appends_query_params(
    minimal_openapi_spec_file: Path,
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """Query parameters are URL-encoded onto the final request URL."""
    session = MagicMock(spec=httpx.Client)
    session.headers = {}
    session.request.return_value = _attach_request(
        mock_httpx_response(200, json={"ok": True}),
        "GET",
        "https://x/api/core/firmware/info",
    )
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file),
        base_url="https://x",
        session=session,
    )
    wrapper.call_endpoint(
        "/api/core/firmware/info",
        method="GET",
        query_params={"foo": "bar", "baz": [1, 2]},
    )
    called_url = session.request.call_args.args[1]
    assert called_url.startswith("https://x/api/core/firmware/info?")
    assert "foo=bar" in called_url
    assert "baz=1" in called_url and "baz=2" in called_url


def test_call_endpoint_substitutes_path_params(
    tmp_path: Path,
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """Path placeholders like ``{uuid}`` are replaced with provided values."""
    spec = {
        "openapi": "3.0.3",
        "paths": {"/api/x/{uuid}": {"get": {"responses": {"200": {"description": "ok"}}}}},
    }
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(spec))

    session = MagicMock(spec=httpx.Client)
    session.headers = {}
    session.request.return_value = _attach_request(
        mock_httpx_response(200, json={"ok": True}),
        "GET",
        "https://x/api/x/abc-123",
    )

    wrapper = APIWrapper(
        api_json_file=str(spec_file),
        base_url="https://x",
        session=session,
    )
    wrapper.call_endpoint(
        "/api/x/{uuid}",
        method="GET",
        path_params={"uuid": "abc-123"},
    )
    called_url = session.request.call_args.args[1]
    assert called_url == "https://x/api/x/abc-123"


# ------------------- Mutation-triage behavior tests (#235) -------------------


def _wrapper_for(
    tmp_path: Path, spec: dict[str, Any], session: MagicMock | None = None, **kwargs: Any
) -> APIWrapper:
    """Write ``spec`` under ``tmp_path`` and build an ``APIWrapper`` over it."""
    spec_file = tmp_path / "triage_spec.json"
    spec_file.write_text(json.dumps(spec))
    return APIWrapper(api_json_file=str(spec_file), base_url="https://x", session=session, **kwargs)


def _mock_session(headers: dict[str, str] | None = None) -> MagicMock:
    """Return a ``MagicMock`` session with a plain-dict ``headers``."""
    session = MagicMock(spec=httpx.Client)
    session.headers = headers if headers is not None else {}
    return session


def test_apiwrapper_default_networking_settings(tmp_path: Path) -> None:
    """Defaults: 30s timeout, SSL verification off, and the client is built from them."""
    with patch("opnsense_openapi.openapi.httpx.Client") as client_cls:
        wrapper = _wrapper_for(tmp_path, {"paths": {}})
    assert wrapper.timeout == 30.0
    assert wrapper.verify_ssl is False
    client_cls.assert_called_once_with(verify=False)


def test_apiwrapper_passes_verify_ssl_to_client(tmp_path: Path) -> None:
    """An explicit ``verify_ssl`` and ``timeout`` reach the wrapper and the client."""
    with patch("opnsense_openapi.openapi.httpx.Client") as client_cls:
        wrapper = _wrapper_for(tmp_path, {"paths": {}}, verify_ssl=True, timeout=5.5)
    assert wrapper.verify_ssl is True
    assert wrapper.timeout == 5.5
    client_cls.assert_called_once_with(verify=True)


def test_apiwrapper_base_url_strips_only_slashes(tmp_path: Path) -> None:
    """Only trailing slashes are stripped, not other trailing characters."""
    spec_file = tmp_path / "s.json"
    spec_file.write_text(json.dumps({"paths": {}}))
    wrapper = APIWrapper(api_json_file=str(spec_file), base_url="https://hostX//")
    assert wrapper.base_url == "https://hostX"


def test_apiwrapper_sets_json_content_type_header(tmp_path: Path) -> None:
    """The session sends ``Content-Type: application/json`` by default."""
    wrapper = _wrapper_for(tmp_path, {"paths": {}})
    assert wrapper.session.headers["Content-Type"] == "application/json"


def test_apiwrapper_servers_entry_without_url(tmp_path: Path) -> None:
    """A ``servers`` entry lacking ``url`` leaves the base path empty instead of failing."""
    wrapper = _wrapper_for(tmp_path, {"servers": [{}], "paths": {}})
    assert wrapper.base_api_path == ""


def test_get_operation_error_lists_first_five_paths_and_remainder(tmp_path: Path) -> None:
    """Unknown path error names the first five paths and counts the rest."""
    paths: dict[str, Any] = {f"/p{i}": {"get": {}} for i in range(1, 8)}
    wrapper = _wrapper_for(tmp_path, {"paths": paths})
    with pytest.raises(KeyError) as exc:
        wrapper._get_operation("/missing", "GET")
    assert exc.value.args[0] == (
        "Path not found in API spec: /missing. "
        "Available paths: /p1, /p2, /p3, /p4, /p5 ... (2 more)"
    )


def test_get_operation_error_without_remainder_for_five_or_fewer_paths(tmp_path: Path) -> None:
    """With exactly five paths there is no ``more`` suffix; with six there is."""
    five: dict[str, Any] = {f"/p{i}": {"get": {}} for i in range(1, 6)}
    wrapper = _wrapper_for(tmp_path, {"paths": five})
    with pytest.raises(KeyError) as exc:
        wrapper._get_operation("/missing", "GET")
    assert exc.value.args[0] == (
        "Path not found in API spec: /missing. Available paths: /p1, /p2, /p3, /p4, /p5"
    )

    six: dict[str, Any] = {f"/p{i}": {"get": {}} for i in range(1, 7)}
    wrapper = _wrapper_for(tmp_path, {"paths": six})
    with pytest.raises(KeyError) as exc:
        wrapper._get_operation("/missing", "GET")
    assert exc.value.args[0].endswith("/p1, /p2, /p3, /p4, /p5 ... (1 more)")


def test_get_operation_unknown_method_lists_upper_case_methods(tmp_path: Path) -> None:
    """Unknown method error lists the path's methods upper-cased, comma separated."""
    spec = {"paths": {"/x": {"get": {"summary": "a"}, "post": {"summary": "b"}}}}
    wrapper = _wrapper_for(tmp_path, spec)
    with pytest.raises(KeyError) as exc:
        wrapper._get_operation("/x", "delete")
    assert exc.value.args[0] == (
        "Method 'DELETE' not found for path: /x. Available methods: GET, POST"
    )


def test_get_operation_caches_per_path_and_method(tmp_path: Path) -> None:
    """Different (path, method) pairs resolve to their own operations."""
    spec = {"paths": {"/a": {"get": {"summary": "A"}}, "/b": {"get": {"summary": "B"}}}}
    wrapper = _wrapper_for(tmp_path, spec)
    assert wrapper._get_operation("/a", "get")["summary"] == "A"
    assert wrapper._get_operation("/b", "get")["summary"] == "B"
    assert wrapper._get_operation("/a", "GET")["summary"] == "A"


def test_list_endpoints_prefers_summary_over_description(tmp_path: Path) -> None:
    """A present summary wins over the description."""
    spec = {"paths": {"/x": {"get": {"summary": "Short", "description": "Long. Text"}}}}
    wrapper = _wrapper_for(tmp_path, spec)
    assert wrapper.list_endpoints() == [("/x", "GET", "Short")]


def test_default_method_is_get_for_schema_lookups_and_body_validation(
    minimal_openapi_spec_file: Path,
) -> None:
    """Omitting ``method`` targets GET for the schema lookups and body validation."""
    wrapper = APIWrapper(api_json_file=str(minimal_openapi_spec_file), base_url="https://x")
    assert wrapper.get_request_schema_for_endpoint("/api/core/firmware/info") is None
    assert wrapper.get_response_schema_for_endpoint("/api/core/firmware/info") == {
        "type": "object",
        "fields": {
            "product_version": {
                "type": "string",
                "required": False,
                "description": None,
                "enum": None,
            }
        },
        "sample": {"product_version": "<product_version>"},
    }
    assert wrapper.validate_body("/api/core/firmware/info", body={"x": "y"}) is True
    assert wrapper.suggest_parameters("/api/core/firmware/info")["method"] == "GET"


def test_get_response_schema_without_responses_returns_none(tmp_path: Path) -> None:
    """An operation with no ``responses`` block has no response schema."""
    wrapper = _wrapper_for(tmp_path, {"paths": {"/x": {"get": {"summary": "s"}}}})
    assert wrapper.get_response_schema_for_endpoint("/x", "GET") is None


def test_build_sample_without_type_or_one_of_is_empty_object(tmp_path: Path) -> None:
    """A schema with no ``type`` and no ``oneOf`` falls back to ``{}``."""
    wrapper = _wrapper_for(tmp_path, {"paths": {}})
    assert wrapper._build_sample_from_schema({}) == {}


def test_build_sample_typed_schema_ignores_one_of(tmp_path: Path) -> None:
    """An explicit ``type`` wins over a sibling ``oneOf``."""
    wrapper = _wrapper_for(tmp_path, {"paths": {}})
    schema = {"type": "string", "oneOf": [{"type": "integer"}]}
    assert wrapper._build_sample_from_schema(schema) == "<string>"


def test_build_sample_properties_without_type_is_object(tmp_path: Path) -> None:
    """``properties`` alone is enough to treat a schema as an object."""
    wrapper = _wrapper_for(tmp_path, {"paths": {}})
    schema = {"properties": {"count": {"type": "integer"}}}
    assert wrapper._build_sample_from_schema(schema) == {"count": 0}


def test_build_sample_object_without_properties_is_empty(tmp_path: Path) -> None:
    """``type: object`` with no ``properties`` yields ``{}``."""
    wrapper = _wrapper_for(tmp_path, {"paths": {}})
    assert wrapper._build_sample_from_schema({"type": "object"}) == {}


def test_build_sample_array_without_items(tmp_path: Path) -> None:
    """Arrays with no ``items`` (top level or as a property) sample as ``[{}]``."""
    wrapper = _wrapper_for(tmp_path, {"paths": {}})
    assert wrapper._build_sample_from_schema({"type": "array"}) == [{}]
    schema = {"properties": {"tags": {"type": "array"}}}
    assert wrapper._build_sample_from_schema(schema) == {"tags": [{}]}


def test_describe_schema_describes_each_field(tmp_path: Path) -> None:
    """Every field reports its type, required flag, description and enum."""
    wrapper = _wrapper_for(tmp_path, {"paths": {}})
    schema = {
        "type": "object",
        "required": ["name"],
        "properties": {
            "name": {"type": "string", "description": "The name", "enum": ["a", "b"]},
            "nested": {"properties": {"x": {"type": "string"}}},
            "loose": {},
        },
    }
    assert wrapper._describe_schema(schema) == {
        "type": "object",
        "fields": {
            "name": {
                "type": "string",
                "required": True,
                "description": "The name",
                "enum": ["a", "b"],
            },
            "nested": {"type": "object", "required": False, "description": None, "enum": None},
            "loose": {"type": "unknown", "required": False, "description": None, "enum": None},
        },
        "sample": {"name": "a", "nested": "<nested>", "loose": "<loose>"},
    }


def test_describe_schema_top_level_type_defaults_and_empty_fields(tmp_path: Path) -> None:
    """Missing top-level ``type`` reads as object; no ``properties`` means no fields."""
    wrapper = _wrapper_for(tmp_path, {"paths": {}})
    assert wrapper._describe_schema({"properties": {"a": {"type": "integer"}}})["type"] == "object"
    assert wrapper._describe_schema({"type": "array", "items": {"type": "string"}}) == {
        "type": "array",
        "fields": {},
        "sample": ["<string>"],
    }


def test_validate_body_logs_root_path_for_top_level_error(
    minimal_openapi_spec_file: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A top-level failure is logged at ``root`` with its schema path."""
    wrapper = APIWrapper(api_json_file=str(minimal_openapi_spec_file), base_url="https://x")
    with caplog.at_level("ERROR"):
        wrapper.validate_body("/api/firewall/alias/set", "POST", {"type": "host"})
    assert [r.message for r in caplog.records if r.levelname == "ERROR"] == [
        "Request body validation error at 'root': 'name' is a required property. "
        "Schema path: required"
    ]


def test_validate_body_logs_dotted_field_and_schema_paths(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A nested failure logs dotted field and schema paths."""
    spec = {
        "paths": {
            "/x": {
                "post": {
                    "requestBody": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "a": {
                                            "type": "object",
                                            "properties": {"b": {"type": "integer"}},
                                        }
                                    },
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    wrapper = _wrapper_for(tmp_path, spec)
    with caplog.at_level("ERROR"):
        assert wrapper.validate_body("/x", "POST", {"a": {"b": "no"}}) is False
    assert [r.message for r in caplog.records if r.levelname == "ERROR"] == [
        "Request body validation error at 'a.b': 'no' is not of type 'integer'. "
        "Schema path: properties.a.properties.b.type"
    ]


def test_suggest_parameters_reports_every_parameter_field(tmp_path: Path) -> None:
    """Full ``suggest_parameters`` result, including optional-field defaults and headers."""
    spec = {
        "paths": {
            "/x/{id}": {
                "get": {
                    "summary": "S",
                    "parameters": [
                        {
                            "name": "id",
                            "in": "path",
                            "required": True,
                            "description": "Ident",
                            "schema": {"type": "string", "enum": ["a", "b"], "format": "uuid"},
                        },
                        {"name": "bare", "in": "query"},
                    ],
                }
            }
        }
    }
    wrapper = _wrapper_for(tmp_path, spec, session=_mock_session({"X-Auth": "t"}))
    assert wrapper.suggest_parameters("/x/{id}", "get") == {
        "path": "/x/{id}",
        "method": "GET",
        "summary": "S",
        "path_params": [
            {
                "name": "id",
                "in_field": "path",
                "type": "string",
                "required": True,
                "description": "Ident",
                "enum": ["a", "b"],
                "format": "uuid",
            }
        ],
        "query_params": [
            {
                "name": "bare",
                "in_field": "query",
                "type": None,
                "required": False,
                "description": None,
                "enum": None,
                "format": None,
            }
        ],
        "headers": {"X-Auth": "t", "Content-Type": "application/json"},
        "body_sample": None,
    }


def _call_wrapper(
    tmp_path: Path,
    mock_httpx_response: Callable[..., httpx.Response],
    spec: dict[str, Any],
    **kwargs: Any,
) -> tuple[APIWrapper, MagicMock]:
    """Build a wrapper over a mock session that answers every request with JSON."""
    session = _mock_session({"X-Base": "1"})
    session.request.return_value = _attach_request(
        mock_httpx_response(200, json={"ok": True}), "GET", "https://x/"
    )
    return _wrapper_for(tmp_path, spec, session=session, **kwargs), session


def test_call_endpoint_sends_method_body_headers_and_timeout(
    tmp_path: Path, mock_httpx_response: Callable[..., httpx.Response]
) -> None:
    """The request carries the upper-cased method, body, merged headers and timeout."""
    spec = {"paths": {"/x": {"post": {"summary": "s"}}}}
    wrapper, session = _call_wrapper(tmp_path, mock_httpx_response, spec, timeout=7.0)
    wrapper.call_endpoint("/x", method="post", body={"k": "v"}, additional_headers={"X-Extra": "y"})
    session.request.assert_called_once_with(
        "POST",
        "https://x/x",
        json={"k": "v"},
        headers={"X-Base": "1", "Content-Type": "application/json", "X-Extra": "y"},
        timeout=7.0,
    )


def test_call_endpoint_defaults_to_get_without_body_or_extra_headers(
    tmp_path: Path, mock_httpx_response: Callable[..., httpx.Response]
) -> None:
    """With no method, body or extra headers: GET, ``json=None``, session headers, 30s."""
    spec = {"paths": {"/x": {"get": {"summary": "s"}}}}
    wrapper, session = _call_wrapper(tmp_path, mock_httpx_response, spec)
    wrapper.call_endpoint("/x")
    session.request.assert_called_once_with(
        "GET",
        "https://x/x",
        json=None,
        headers={"X-Base": "1", "Content-Type": "application/json"},
        timeout=30.0,
    )


def test_call_endpoint_invalid_body_error_message(minimal_openapi_spec_file: Path) -> None:
    """The validation failure error carries the exact user-facing message."""
    wrapper = APIWrapper(
        api_json_file=str(minimal_openapi_spec_file), base_url="https://x", session=_mock_session()
    )
    with pytest.raises(ValueError) as exc:
        wrapper.call_endpoint("/api/firewall/alias/set", "POST", body={"type": "host"})
    assert str(exc.value) == "Request body validation failed."


def test_get_operation_empty_operation_is_returned_and_cached(tmp_path: Path) -> None:
    """An existing method whose operation is ``{}`` is not 'missing' (#251)."""
    wrapper = _wrapper_for(tmp_path, {"paths": {"/x": {"post": {}}}})
    assert wrapper._get_operation("/x", "post") == {}
    # Remove the path from the spec: only the cache can answer now.
    del wrapper.api_spec["paths"]["/x"]
    assert wrapper._get_operation("/x", "POST") == {}


def test_get_operation_empty_path_item_raises_method_error(tmp_path: Path) -> None:
    """An existing path whose item is ``{}`` raises the method error, not the path one."""
    wrapper = _wrapper_for(tmp_path, {"paths": {"/x": {}}})
    with pytest.raises(KeyError) as exc:
        wrapper._get_operation("/x", "get")
    assert exc.value.args[0] == "Method 'GET' not found for path: /x. Available methods: "


def test_get_operation_missing_method_on_non_empty_path_lists_methods(tmp_path: Path) -> None:
    """A missing method on a populated path still lists the available methods."""
    wrapper = _wrapper_for(tmp_path, {"paths": {"/x": {"get": {}, "post": {"summary": "b"}}}})
    with pytest.raises(KeyError) as exc:
        wrapper._get_operation("/x", "put")
    assert exc.value.args[0] == "Method 'PUT' not found for path: /x. Available methods: GET, POST"


def test_get_operation_missing_path_still_raises_path_error(tmp_path: Path) -> None:
    """A path absent from the spec still raises the path error."""
    wrapper = _wrapper_for(tmp_path, {"paths": {"/x": {"get": {}}}})
    with pytest.raises(KeyError) as exc:
        wrapper._get_operation("/y", "get")
    assert exc.value.args[0] == "Path not found in API spec: /y. Available paths: /x"
