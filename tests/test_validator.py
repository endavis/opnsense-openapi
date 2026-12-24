import json
import warnings
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest

from opnsense_openapi.client import OPNsenseClient
from opnsense_openapi.validator import SpecValidator


@pytest.fixture
def mock_spec_path(tmp_path: Path) -> Path:
    """Fixture to create a dummy spec.json file."""
    spec_content = {
        "openapi": "3.0.3",
        "info": {"title": "Test API", "version": "1.0"},
        "paths": {
            "/api/valid/endpoint": {
                "get": {
                    "responses": {
                        "200": {
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"status": {"type": "string"}},
                                    }
                                }
                            }
                        }
                    }
                }
            },
            "/api/invalid/schema": {
                "get": {
                    "responses": {
                        "200": {
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"count": {"type": "integer"}},
                                    }
                                }
                            }
                        }
                    }
                }
            },
            "/api/invalid/json": {
                "get": {
                    "responses": {
                        "200": {"content": {"application/json": {"schema": {"type": "object"}}}}
                    }
                }
            },
            "/api/non/json/export": {
                "get": {
                    "responses": {
                        "200": {
                            # Schema does not explicitly expect JSON
                            "description": "CSV Export"
                        }
                    }
                }
            },
            "/api/json/but/bad/content_type": {
                "get": {
                    "responses": {
                        "200": {
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {"data": {"type": "string"}},
                                    }
                                }
                            }
                        }
                    }
                }
            },
            "/api/no/schema": {
                "get": {
                    "responses": {
                        "200": {
                            # Missing content field
                            "description": "OK"
                        }
                    }
                }
            },
            "/api/error/endpoint": {
                "get": {
                    "responses": {
                        "200": {
                            "content": {
                                "application/json": {"schema": {"type": "object"}}
                                # No schema for 200 OK
                            }
                        }
                    }
                }
            },
            "/api/post/only": {"post": {"responses": {"200": {"description": "OK"}}}},
            "/api/with/{param}": {"get": {"responses": {"200": {"description": "OK"}}}},
            "/api/dangerous/delete": {  # Should be skipped
                "get": {"responses": {"200": {"description": "OK"}}}
            },
        },
        "components": {"schemas": {}},
    }
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(spec_content))
    return spec_file


@pytest.fixture
def mock_client() -> MagicMock:
    """Fixture to mock OPNsenseClient."""
    client = MagicMock(spec=OPNsenseClient)
    client.base_url = "http://localhost"
    return client


def test_validator_initialization(mock_client: MagicMock, mock_spec_path: Path) -> None:
    """Test SpecValidator initializes correctly."""
    validator = SpecValidator(mock_client, mock_spec_path)
    assert validator.spec_path == mock_spec_path
    assert "paths" in validator.spec


def test_validate_endpoints_valid(mock_client: MagicMock, mock_spec_path: Path) -> None:
    """Test successful endpoint validation."""
    mock_client.get_raw.return_value = httpx.Response(
        200, json={"status": "active"}, headers={"Content-Type": "application/json"}
    )
    validator = SpecValidator(mock_client, mock_spec_path)

    results = list(validator.validate_endpoints(max_endpoints=1))

    assert len(results) == 1
    assert results[0]["path"] == "/api/valid/endpoint"
    assert results[0]["valid"] is True
    assert results[0]["error"] is None
    assert results[0]["status"] == 200


def test_validate_endpoints_schema_mismatch(mock_client: MagicMock, mock_spec_path: Path) -> None:
    """Test schema mismatch failure."""
    mock_client.get_raw.return_value = httpx.Response(
        200, json={"count": "ten"}, headers={"Content-Type": "application/json"}
    )  # Expects int, gets string
    validator = SpecValidator(mock_client, mock_spec_path)

    results = list(validator.validate_endpoints(max_endpoints=10))
    mismatch_result = next(r for r in results if r["path"] == "/api/invalid/schema")

    assert mismatch_result["valid"] is False
    assert mismatch_result["error"].startswith("Schema mismatch:")
    assert "is not of type 'integer'" in mismatch_result["error"]
    assert mismatch_result["status"] == 200


def test_validate_endpoints_invalid_json(mock_client: MagicMock, mock_spec_path: Path) -> None:
    """Test invalid JSON response when schema expects JSON."""
    mock_client.get_raw.return_value = httpx.Response(
        200, content="this is not json", headers={"Content-Type": "application/json"}
    )
    validator = SpecValidator(mock_client, mock_spec_path)

    results = list(validator.validate_endpoints(max_endpoints=10))
    invalid_json_result = next(r for r in results if r["path"] == "/api/invalid/json")

    assert invalid_json_result["valid"] is False
    assert (
        invalid_json_result["error"]
        == "Invalid JSON response (server returned malformed JSON despite Content-Type)"
    )
    assert invalid_json_result["status"] == 200


def test_validate_endpoints_non_200_status(mock_client: MagicMock, mock_spec_path: Path) -> None:
    """Test non-200 HTTP status code."""
    mock_client.get_raw.return_value = httpx.Response(404)
    validator = SpecValidator(mock_client, mock_spec_path)

    results = list(validator.validate_endpoints(max_endpoints=10))
    error_result = next(r for r in results if r["path"] == "/api/error/endpoint")

    assert error_result["valid"] is False
    assert error_result["error"] == "HTTP 404"
    assert error_result["status"] == 404


def test_validate_endpoints_non_json_content_type_in_response_when_schema_expects_json(
    mock_client: MagicMock, mock_spec_path: Path
) -> None:
    """Test that if schema expects JSON but response has non-JSON content-type, it fails."""
    mock_client.get_raw.return_value = httpx.Response(
        200, content="csv,data", headers={"Content-Type": "text/csv"}
    )
    validator = SpecValidator(mock_client, mock_spec_path)

    results = list(validator.validate_endpoints(max_endpoints=10))
    # This endpoint's spec expects application/json
    json_but_bad_content_type_result = next(
        r for r in results if r["path"] == "/api/json/but/bad/content_type"
    )

    assert json_but_bad_content_type_result["valid"] is False
    assert json_but_bad_content_type_result["error"].startswith("Content-Type mismatch:")
    assert json_but_bad_content_type_result["status"] == 200


def test_validate_endpoints_missing_schema_definition(
    mock_client: MagicMock, mock_spec_path: Path
) -> None:
    """Test missing schema definition for 200 OK."""
    mock_client.get_raw.return_value = httpx.Response(200, json={})  # Mock valid JSON
    validator = SpecValidator(mock_client, mock_spec_path)

    results = list(validator.validate_endpoints(max_endpoints=10))
    no_schema_result = next(r for r in results if r["path"] == "/api/no/schema")

    assert (
        no_schema_result["valid"] is True
    )  # Now correctly asserts valid as schema does not expect JSON
    assert no_schema_result["error"].startswith(
        "Schema does not explicitly expect JSON for 200 OK."
    )
    assert no_schema_result["status"] == 200


def test_validate_endpoints_skips_param_paths(mock_client: MagicMock, mock_spec_path: Path) -> None:
    """Test that endpoints with path parameters are skipped."""
    validator = SpecValidator(mock_client, mock_spec_path)
    results = list(validator.validate_endpoints(max_endpoints=100))  # Ensure all are processed

    param_path_result = next((r for r in results if r["path"] == "/api/with/{param}"), None)
    assert param_path_result is None  # Should be skipped


def test_validate_endpoints_skips_dangerous_paths(
    mock_client: MagicMock, mock_spec_path: Path
) -> None:
    """Test that dangerous paths are skipped."""
    validator = SpecValidator(mock_client, mock_spec_path)
    results = list(validator.validate_endpoints(max_endpoints=100))  # Ensure all are processed

    dangerous_path_result = next((r for r in results if r["path"] == "/api/dangerous/delete"), None)
    assert dangerous_path_result is None  # Should be skipped


def test_validate_endpoints_max_endpoints_limit(
    mock_client: MagicMock, mock_spec_path: Path
) -> None:
    """Test max_endpoints limit."""
    # This test assumes mock_spec_path has enough endpoints to hit the limit
    mock_client.get_raw.return_value = httpx.Response(
        200, json={"status": "active"}, headers={"Content-Type": "application/json"}
    )
    validator = SpecValidator(mock_client, mock_spec_path)

    results = list(validator.validate_endpoints(max_endpoints=2))
    assert len(results) == 2  # Only 2 endpoints should be processed


# ------------------- Mutation-triage behavior tests (#235) -------------------


def _validator_for(tmp_path: Path, client: MagicMock, spec: dict[str, Any]) -> SpecValidator:
    """Write ``spec`` under ``tmp_path`` and build a ``SpecValidator`` over it."""
    spec_file = tmp_path / "triage_spec.json"
    spec_file.write_text(json.dumps(spec))
    return SpecValidator(client, spec_file)


def _json_get(schema: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return a GET operation whose 200 response expects JSON with ``schema``."""
    block: dict[str, Any] = {} if schema is None else {"schema": schema}
    return {"get": {"responses": {"200": {"content": {"application/json": block}}}}}


def _ref_spec() -> dict[str, Any]:
    """A spec whose only response schema is a ``$ref`` into ``components``."""
    return {
        "paths": {"/api/ref/endpoint": _json_get({"$ref": "#/components/schemas/Thing"})},
        "components": {
            "schemas": {
                "Thing": {
                    "type": "object",
                    "required": ["count"],
                    "properties": {"count": {"type": "integer"}},
                }
            }
        },
    }


def test_validate_endpoints_enforces_component_refs(tmp_path: Path, mock_client: MagicMock) -> None:
    """A ``$ref`` into ``components`` is resolved and enforced, without warnings."""
    mock_client.get_raw.return_value = httpx.Response(
        200, json={"count": 3}, headers={"Content-Type": "application/json"}
    )
    validator = _validator_for(tmp_path, mock_client, _ref_spec())
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        (result,) = validator.validate_endpoints()
    assert result["valid"] is True

    mock_client.get_raw.return_value = httpx.Response(
        200, json={"count": "x"}, headers={"Content-Type": "application/json"}
    )
    (result,) = validator.validate_endpoints()
    assert result["valid"] is False
    assert "Schema mismatch" in result["error"]


def test_validate_endpoints_requests_go_through_public_client_method(
    tmp_path: Path, mock_client: MagicMock
) -> None:
    """The validator sends each request with ``get_raw`` and the spec path."""
    mock_client.get_raw.return_value = httpx.Response(404)
    list(_validator_for(tmp_path, mock_client, _ref_spec()).validate_endpoints())
    mock_client.get_raw.assert_called_once_with("/api/ref/endpoint")


def test_validate_endpoints_default_limit_is_fifty(tmp_path: Path, mock_client: MagicMock) -> None:
    """Without ``max_endpoints`` at most 50 endpoints are checked."""
    mock_client.get_raw.return_value = httpx.Response(200, json={})
    spec = {"paths": {f"/api/e{i}": _json_get({"type": "object"}) for i in range(51)}}
    results = list(_validator_for(tmp_path, mock_client, spec).validate_endpoints())
    assert len(results) == 50


def test_validate_endpoints_spec_without_paths_yields_nothing(
    tmp_path: Path, mock_client: MagicMock
) -> None:
    """A spec with no ``paths`` produces no results and no requests."""
    validator = _validator_for(tmp_path, mock_client, {"openapi": "3.0.3"})
    assert list(validator.validate_endpoints()) == []
    mock_client.get_raw.assert_not_called()


def test_validate_endpoints_skipped_paths_do_not_stop_the_crawl(
    tmp_path: Path, mock_client: MagicMock
) -> None:
    """Non-GET, parameterised and dangerous paths are skipped, later paths still run."""
    mock_client.get_raw.return_value = httpx.Response(200, json={})
    spec = {
        "paths": {
            "/api/post/only": {"post": {}},
            "/api/with/{id}": _json_get({"type": "object"}),
            "/api/core/reboot": _json_get({"type": "object"}),
            "/api/safe": _json_get({"type": "object"}),
        }
    }
    results = list(_validator_for(tmp_path, mock_client, spec).validate_endpoints())
    assert [r["path"] for r in results] == ["/api/safe"]
    mock_client.get_raw.assert_called_once_with("/api/safe")


@pytest.mark.parametrize("word", ["reboot", "poweroff", "halt", "delete", "destroy"])
def test_validate_endpoints_skips_each_dangerous_word(
    tmp_path: Path, mock_client: MagicMock, word: str
) -> None:
    """Each dangerous keyword excludes a path from the crawl, whatever its case."""
    mock_client.get_raw.return_value = httpx.Response(200, json={})
    spec = {
        "paths": {
            f"/api/a/{word}": _json_get({"type": "object"}),
            f"/api/b/{word.upper()}": _json_get({"type": "object"}),
            "/api/ok": _json_get({"type": "object"}),
        }
    }
    results = list(_validator_for(tmp_path, mock_client, spec).validate_endpoints())
    assert [r["path"] for r in results] == ["/api/ok"]


def test_validate_endpoints_result_shape_and_url(tmp_path: Path, mock_client: MagicMock) -> None:
    """A valid endpoint is requested by its spec path and reported in full."""
    mock_client.get_raw.return_value = httpx.Response(
        200, json={"a": 1}, headers={"Content-Type": "application/json"}
    )
    spec = {"paths": {"/api/x": _json_get({"type": "object"})}}
    results = list(_validator_for(tmp_path, mock_client, spec).validate_endpoints())
    assert results == [
        {"path": "/api/x", "method": "GET", "valid": True, "error": None, "status": 200}
    ]
    mock_client.get_raw.assert_called_once_with("/api/x")


def test_validate_endpoints_request_failure_reports_error_with_zero_status(
    tmp_path: Path, mock_client: MagicMock
) -> None:
    """A request that raises is reported with its message and status 0."""
    mock_client.get_raw.side_effect = RuntimeError("boom")
    spec = {"paths": {"/api/x": _json_get({"type": "object"})}}
    results = list(_validator_for(tmp_path, mock_client, spec).validate_endpoints())
    assert results == [
        {"path": "/api/x", "method": "GET", "valid": False, "error": "boom", "status": 0}
    ]


def test_validate_endpoints_missing_content_type_header(
    tmp_path: Path, mock_client: MagicMock
) -> None:
    """A 200 without Content-Type is a mismatch reported with an empty type."""
    mock_client.get_raw.return_value = httpx.Response(200, content=b"x")
    spec = {"paths": {"/api/x": _json_get({"type": "object"})}}
    result = next(_validator_for(tmp_path, mock_client, spec).validate_endpoints())
    assert result["valid"] is False
    assert result["error"] == (
        "Content-Type mismatch: Server returned '' but schema expected 'application/json'."
    )


def test_validate_endpoints_content_type_mismatch_message(
    tmp_path: Path, mock_client: MagicMock
) -> None:
    """The mismatch message names the lower-cased server content type."""
    mock_client.get_raw.return_value = httpx.Response(
        200, content=b"x", headers={"Content-Type": "Text/CSV"}
    )
    spec = {"paths": {"/api/x": _json_get({"type": "object"})}}
    result = next(_validator_for(tmp_path, mock_client, spec).validate_endpoints())
    assert result["error"] == (
        "Content-Type mismatch: Server returned 'text/csv' but schema expected 'application/json'."
    )


def test_validate_endpoints_skipped_validation_message(
    tmp_path: Path, mock_client: MagicMock
) -> None:
    """A 200 whose spec does not expect JSON is valid, with a note naming the content type."""
    mock_client.get_raw.return_value = httpx.Response(
        200, content=b"a,b", headers={"Content-Type": "text/csv"}
    )
    spec = {"paths": {"/api/x": {"get": {"responses": {"200": {"description": "csv"}}}}}}
    result = next(_validator_for(tmp_path, mock_client, spec).validate_endpoints())
    assert result["valid"] is True
    assert result["error"] == (
        "Schema does not explicitly expect JSON for 200 OK. "
        "Server returned 'text/csv'. Skipped content validation."
    )


def test_validate_endpoints_schema_mismatch_reports_dotted_path(
    tmp_path: Path, mock_client: MagicMock
) -> None:
    """A nested mismatch names the failing field with a dotted path."""
    mock_client.get_raw.return_value = httpx.Response(
        200, json={"a": {"b": "no"}}, headers={"Content-Type": "application/json"}
    )
    schema = {
        "type": "object",
        "properties": {"a": {"type": "object", "properties": {"b": {"type": "integer"}}}},
    }
    result = next(
        _validator_for(
            tmp_path, mock_client, {"paths": {"/api/x": _json_get(schema)}}
        ).validate_endpoints()
    )
    assert result["valid"] is False
    assert result["error"] == "Schema mismatch: 'no' is not of type 'integer' (at a.b)"


def test_validate_endpoints_missing_schema_key_reports_definition_missing(
    tmp_path: Path, mock_client: MagicMock
) -> None:
    """``application/json`` content with no ``schema`` is reported, not raised."""
    mock_client.get_raw.return_value = httpx.Response(
        200, json={}, headers={"Content-Type": "application/json"}
    )
    result = next(
        _validator_for(
            tmp_path, mock_client, {"paths": {"/api/x": _json_get(None)}}
        ).validate_endpoints()
    )
    assert result["valid"] is False
    assert result["error"] == "Schema definition missing for application/json"


def test_validate_endpoints_resolves_component_refs(tmp_path: Path, mock_client: MagicMock) -> None:
    """``$ref`` response schemas resolve against the spec's components."""
    mock_client.get_raw.return_value = httpx.Response(
        200, json={"n": 1}, headers={"Content-Type": "application/json"}
    )
    spec = {
        "paths": {"/api/x": _json_get({"$ref": "#/components/schemas/Thing"})},
        "components": {
            "schemas": {"Thing": {"type": "object", "properties": {"n": {"type": "integer"}}}}
        },
    }
    result = next(_validator_for(tmp_path, mock_client, spec).validate_endpoints())
    assert result["valid"] is True
    assert result["error"] is None
