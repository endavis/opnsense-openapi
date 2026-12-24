"""Tests for OPNsense API client."""

import pytest

from opnsense_openapi.client import OPNsenseClient


def test_client_initialization() -> None:
    """Test client initialization."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="test_key",
        api_secret="test_secret",
        verify_ssl=False,
        auto_detect_version=False,
    )

    assert client.base_url == "https://opnsense.local"
    assert client.api_key == "test_key"
    assert client.api_secret == "test_secret"
    assert client.verify_ssl is False


def test_build_url() -> None:
    """Test URL building."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="test_key",
        api_secret="test_secret",
        auto_detect_version=False,
    )

    url = client._build_url("firewall", "alias_util", "findAlias")
    assert url == "https://opnsense.local/api/firewall/alias_util/findAlias"

    url = client._build_url("firewall", "alias_util", "get", "uuid-123")
    assert url == "https://opnsense.local/api/firewall/alias_util/get/uuid-123"


def test_build_url_with_trailing_slash() -> None:
    """Test URL building with trailing slash in base_url."""
    client = OPNsenseClient(
        base_url="https://opnsense.local/",
        api_key="test_key",
        api_secret="test_secret",
        auto_detect_version=False,
    )

    url = client._build_url("system", "info", "version")
    assert url == "https://opnsense.local/api/system/info/version"


def test_context_manager() -> None:
    """Test using client as context manager."""
    with OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="test_key",
        api_secret="test_secret",
        auto_detect_version=False,
    ) as client:
        assert client is not None


def test_client_with_spec_version() -> None:
    """Test client initialization with specific spec version."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="test_key",
        api_secret="test_secret",
        spec_version="24.7.1",
        auto_detect_version=False,
    )

    assert client._spec_version == "24.7.1"
    assert client._detected_version is None


def test_list_endpoints_without_version() -> None:
    """Without a spec or detected version, list_endpoints says so."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="test_key",
        api_secret="test_secret",
        auto_detect_version=False,
    )

    with pytest.raises(RuntimeError) as exc_info:
        client.list_endpoints()
    assert "No OPNsense version available" in str(exc_info.value)


def test_list_endpoints() -> None:
    """Test list_endpoints method."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="test_key",
        api_secret="test_secret",
        spec_version="24.7.1",
        auto_detect_version=False,
    )

    endpoints = client.list_endpoints()
    assert isinstance(endpoints, list)
    assert len(endpoints) > 0
    # Each endpoint is a tuple of (path, method, summary)
    for endpoint in endpoints[:5]:  # Check first 5
        assert isinstance(endpoint, tuple)
        assert len(endpoint) == 3
        path, method, summary = endpoint
        assert isinstance(path, str)
        assert isinstance(method, str)
        assert summary is None or isinstance(summary, str)


def test_api_response_error() -> None:
    """Test APIResponseError exception."""
    from opnsense_openapi.client.base import APIResponseError

    error = APIResponseError("Failed to parse JSON", "<html>Error</html>")

    assert str(error) == "Failed to parse JSON"
    assert error.response_text == "<html>Error</html>"


def test_post_non_json_response_raises_api_response_error() -> None:
    """post() must raise APIResponseError (not AttributeError) on non-JSON responses.

    Regression test for #44: the ``json`` parameter of ``post()`` previously
    shadowed the ``json`` module, so the ``except json.JSONDecodeError`` clause
    raised ``AttributeError`` instead of the documented ``APIResponseError``.
    """
    import json as _json
    from unittest.mock import MagicMock

    from opnsense_openapi.client.base import APIResponseError

    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="k",
        api_secret="s",
        auto_detect_version=False,
    )

    fake_response = MagicMock()
    fake_response.text = "<html>not json</html>"
    fake_response.raise_for_status = MagicMock()
    fake_response.json = MagicMock(
        side_effect=_json.JSONDecodeError("Expecting value", "<html>not json</html>", 0)
    )
    client._client.post = MagicMock(return_value=fake_response)  # type: ignore[method-assign]

    with pytest.raises(APIResponseError) as exc_info:
        client.post("module", "controller", "command", json={"k": "v"})

    assert "Invalid JSON response" in str(exc_info.value)
    assert exc_info.value.response_text == "<html>not json</html>"
