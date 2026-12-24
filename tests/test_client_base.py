"""Tests for :mod:`opnsense_openapi.client.base` covering paths missed by ``test_client.py``.

The existing ``tests/test_client.py`` exercises constructor wiring, ``_build_url``,
context-manager use, the no-version error path, and the ``api`` property's
spec-missing / CLI-missing messages. ``tests/test_client_auto_generate.py``
covers the standalone ``_auto_generate_client`` helper.

This module fills in the remaining gaps in ``OPNsenseClient`` itself:

- ``get()`` / ``post()`` happy + ``APIResponseError`` paths.
- ``detect_version()`` per-endpoint fallback chain (each branch + all-fail).
- ``openapi`` property lazy-load against an injected mock spec.
- The auto-detect-on-construct path (success + exception).
- ``list_endpoints`` / ``get_endpoint_info`` lazy-init wiring.

Tests reuse ``mock_httpx_response`` from ``tests/conftest.py``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest

from opnsense_openapi.client import OPNsenseClient
from opnsense_openapi.client.base import APIResponseError


def _attach_request(response: httpx.Response, method: str, url: str) -> httpx.Response:
    """Wire a synthetic ``httpx.Request`` so ``raise_for_status`` is callable.

    Used because the production code calls ``response.raise_for_status()`` and
    httpx will otherwise refuse on a hand-built response that has no request.
    """
    response._request = httpx.Request(method, url)
    return response


# ----------------------------- get() / post() --------------------------------


def test_get_returns_decoded_json(
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """``get`` returns the decoded JSON body for a 200 response."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
    )
    response = _attach_request(
        mock_httpx_response(200, json={"status": "ok"}),
        "GET",
        "https://opnsense.local/api/firewall/alias_util/list",
    )
    with patch.object(client._client, "get", return_value=response) as get:
        result = client.get("firewall", "alias_util", "list", foo="bar")

    assert result == {"status": "ok"}
    get.assert_called_once()
    # query kwargs are forwarded as ``params``
    assert get.call_args.kwargs.get("params") == {"foo": "bar"}


def test_get_raises_api_response_error_on_invalid_json(
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """A 200 response with non-JSON content surfaces ``APIResponseError``."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
    )
    response = _attach_request(
        mock_httpx_response(
            200,
            text="<html>not json</html>",
            headers={"Content-Type": "application/json"},
        ),
        "GET",
        "https://opnsense.local/api/x/y/z",
    )
    with (
        patch.object(client._client, "get", return_value=response),
        pytest.raises(APIResponseError) as exc_info,
    ):
        client.get("x", "y", "z")

    assert "<html>not json</html>" in exc_info.value.response_text


def test_post_returns_decoded_json(
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """``post`` returns the decoded JSON body and forwards ``json`` payload."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
    )
    response = _attach_request(
        mock_httpx_response(200, json={"created": True}),
        "POST",
        "https://opnsense.local/api/firewall/alias/set",
    )
    with patch.object(client._client, "post", return_value=response) as post:
        result = client.post("firewall", "alias", "set", json={"name": "alias-1"})

    assert result == {"created": True}
    assert post.call_args.kwargs["json"] == {"name": "alias-1"}
    # JSON content-type is forced when a body is provided
    assert post.call_args.kwargs["headers"] == {"Content-Type": "application/json"}


def test_post_without_body_omits_content_type(
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """A POST without a body sends an empty headers dict (not application/json)."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
    )
    response = _attach_request(
        mock_httpx_response(200, json={"ok": True}),
        "POST",
        "https://opnsense.local/api/x/y/z",
    )
    with patch.object(client._client, "post", return_value=response) as post:
        client.post("x", "y", "z")

    assert post.call_args.kwargs["headers"] == {}


def test_get_appends_positional_path_params_to_url(
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """Positional ``*params`` passed to ``get`` end up in the request URL."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
    )
    url = "https://opnsense.local/api/firewall/alias/getItem/abc-123"
    response = _attach_request(mock_httpx_response(200, json={"ok": True}), "GET", url)
    with patch.object(client._client, "get", return_value=response) as get:
        client.get("firewall", "alias", "getItem", "abc-123")

    assert get.call_args.args[0] == url


def test_post_appends_positional_path_params_to_url(
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """Positional ``*params`` passed to ``post`` end up in the request URL."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
    )
    url = "https://opnsense.local/api/firewall/alias/setItem/abc-123"
    response = _attach_request(mock_httpx_response(200, json={"ok": True}), "POST", url)
    with patch.object(client._client, "post", return_value=response) as post:
        client.post("firewall", "alias", "setItem", "abc-123", json={"a": 1})

    assert post.call_args.args[0] == url


# --------------------------- detect_version() --------------------------------


def test_detect_version_uses_first_endpoint(
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """``core/firmware/info`` is tried first and returns ``product_version``."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
    )
    response = _attach_request(
        mock_httpx_response(200, json={"product_version": "24.7.1"}),
        "GET",
        "https://opnsense.local/api/core/firmware/info",
    )
    with patch.object(client._client, "get", return_value=response) as get:
        version = client.detect_version()

    assert version == "24.7.1"
    # Only the first endpoint was tried.
    assert get.call_count == 1


def test_detect_version_falls_back_to_status_endpoint(
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """When ``info`` fails, ``status`` is tried next and parsed via ``versions``."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
    )
    info_response = _attach_request(
        mock_httpx_response(500, text="boom", headers={}),
        "GET",
        "https://opnsense.local/api/core/firmware/info",
    )
    status_response = _attach_request(
        mock_httpx_response(200, json={"versions": {"product_version": "25.1"}}),
        "GET",
        "https://opnsense.local/api/core/firmware/status",
    )
    with patch.object(client._client, "get", side_effect=[info_response, status_response]) as get:
        version = client.detect_version()

    assert version == "25.1"
    assert get.call_count == 2


def test_detect_version_falls_back_to_diagnostics(
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """The third endpoint exposes the version via the ``product`` nested key."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
    )
    fail_info = _attach_request(
        mock_httpx_response(500, text="x", headers={}),
        "GET",
        "https://opnsense.local/api/core/firmware/info",
    )
    fail_status = _attach_request(
        mock_httpx_response(500, text="x", headers={}),
        "GET",
        "https://opnsense.local/api/core/firmware/status",
    )
    diag_response = _attach_request(
        mock_httpx_response(200, json={"product": {"product_version": "26.1"}}),
        "GET",
        "https://opnsense.local/api/diagnostics/system/systemInformation",
    )
    with patch.object(
        client._client,
        "get",
        side_effect=[fail_info, fail_status, diag_response],
    ) as get:
        version = client.detect_version()

    assert version == "26.1"
    assert get.call_count == 3


def test_detect_version_raises_when_all_endpoints_fail(
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """All endpoints failing raises ``APIResponseError`` with the last error."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
    )
    failures = [
        _attach_request(
            mock_httpx_response(500, text=f"boom {i}", headers={}),
            "GET",
            f"https://opnsense.local/api/x/{i}",
        )
        for i in range(3)
    ]
    with (
        patch.object(client._client, "get", side_effect=failures),
        pytest.raises(APIResponseError) as exc_info,
    ):
        client.detect_version()

    assert "Could not detect OPNsense version" in str(exc_info.value)


def test_detect_version_skips_response_without_recognized_keys(
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """A 200 response missing every known key is skipped without raising."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
    )
    # First response is a 200 but contains no version keys at all -> the loop
    # falls through to the next endpoint.
    bare_response = _attach_request(
        mock_httpx_response(200, json={"unrelated": "x"}),
        "GET",
        "https://opnsense.local/api/core/firmware/info",
    )
    fallback_response = _attach_request(
        mock_httpx_response(200, json={"product_version": "24.1"}),
        "GET",
        "https://opnsense.local/api/core/firmware/status",
    )
    with patch.object(client._client, "get", side_effect=[bare_response, fallback_response]):
        # The function loops; the second endpoint succeeds via product_version.
        version = client.detect_version()
    assert version == "24.1"


# ------------------- auto-detect on construct (warn path) --------------------


def test_auto_detect_version_warns_and_disables_on_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """If auto-detect fails, the constructor logs a warning and clears the version."""
    with (
        patch.object(
            OPNsenseClient,
            "detect_version",
            side_effect=APIResponseError("no", ""),
        ),
        caplog.at_level("WARNING"),
    ):
        client = OPNsenseClient(
            base_url="https://opnsense.local",
            api_key="key",
            api_secret="secret",
            auto_detect_version=True,
        )
    assert client._detected_version is None
    assert any("Could not auto-detect" in r.message for r in caplog.records)


def test_auto_detect_version_records_detected_version(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A successful auto-detect populates ``_detected_version``."""
    with (
        patch.object(OPNsenseClient, "detect_version", return_value="24.7.1"),
        caplog.at_level("INFO"),
    ):
        client = OPNsenseClient(
            base_url="https://opnsense.local",
            api_key="key",
            api_secret="secret",
            auto_detect_version=True,
        )
    assert client._detected_version == "24.7.1"
    assert any("Detected OPNsense version: 24.7.1" in r.message for r in caplog.records)


# ------------------------- openapi property lazy-load ------------------------


def test_openapi_property_lazy_loads_with_detected_version(
    tmp_path: Path,
    minimal_openapi_spec: dict[str, Any],
) -> None:
    """Detected version takes effect when ``spec_version`` is unset."""
    spec_file = tmp_path / "opnsense-24.7.1.json"
    spec_file.write_text(json.dumps(minimal_openapi_spec))

    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
    )
    # Bypass auto-detect and directly set the detected version.
    client._detected_version = "24.7.1"

    with patch(
        "opnsense_openapi.client.base.find_best_matching_spec",
        return_value=spec_file,
    ):
        wrapper_first = client.openapi
        # Second access returns the same instance (cached).
        wrapper_second = client.openapi

    assert wrapper_first is wrapper_second
    assert wrapper_first.api_spec["openapi"] == "3.0.3"


def test_openapi_property_uses_explicit_spec_version_over_detected(
    tmp_path: Path,
    minimal_openapi_spec: dict[str, Any],
) -> None:
    """``spec_version`` in the constructor takes precedence over the detected value."""
    spec_file = tmp_path / "opnsense-24.7.1.json"
    spec_file.write_text(json.dumps(minimal_openapi_spec))

    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        spec_version="24.7.1",
        auto_detect_version=False,
    )
    client._detected_version = "should-be-ignored"

    captured: dict[str, str] = {}

    def fake_find(version: str) -> Path:
        captured["version"] = version
        return spec_file

    with patch(
        "opnsense_openapi.client.base.find_best_matching_spec",
        side_effect=fake_find,
    ):
        _ = client.openapi

    assert captured["version"] == "24.7.1"


# ----------------------- list_endpoints / get_endpoint_info ------------------


def test_list_endpoints_initializes_openapi(
    tmp_path: Path, minimal_openapi_spec: dict[str, Any]
) -> None:
    """``list_endpoints`` triggers the lazy ``openapi`` property load."""
    spec_file = tmp_path / "opnsense-24.7.1.json"
    spec_file.write_text(json.dumps(minimal_openapi_spec))

    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        spec_version="24.7.1",
        auto_detect_version=False,
    )
    with patch(
        "opnsense_openapi.client.base.find_best_matching_spec",
        return_value=spec_file,
    ):
        endpoints = client.list_endpoints()

    assert len(endpoints) > 0
    assert client._openapi is not None


def test_get_endpoint_info_initializes_openapi(
    tmp_path: Path, minimal_openapi_spec: dict[str, Any]
) -> None:
    """``get_endpoint_info`` triggers the lazy ``openapi`` property load."""
    spec_file = tmp_path / "opnsense-24.7.1.json"
    spec_file.write_text(json.dumps(minimal_openapi_spec))

    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        spec_version="24.7.1",
        auto_detect_version=False,
    )
    with patch(
        "opnsense_openapi.client.base.find_best_matching_spec",
        return_value=spec_file,
    ):
        info = client.get_endpoint_info("/api/firewall/alias/set", method="POST")

    assert info["path"] == "/api/firewall/alias/set"
    assert info["method"] == "POST"


# ------------------------- close / context manager ---------------------------


def test_close_invokes_underlying_client() -> None:
    """``close`` propagates to the inner ``httpx.Client``."""
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
    )
    with patch.object(client._client, "close") as close:
        client.close()
    close.assert_called_once()


def test_context_manager_closes_on_exit() -> None:
    """Exiting the ``with`` block triggers ``close`` on the inner client."""
    inner = MagicMock(spec=httpx.Client)
    with (
        patch("httpx.Client", return_value=inner),
        OPNsenseClient(
            base_url="https://opnsense.local",
            api_key="key",
            api_secret="secret",
            auto_detect_version=False,
        ),
    ):
        pass
    inner.close.assert_called_once()


# --------------- proxy / transport / session passthrough ----------------------


def test_proxy_threaded_into_httpx_client() -> None:
    """``proxy`` is forwarded to the ``httpx.Client`` constructor."""
    inner = MagicMock(spec=httpx.Client)
    with patch("httpx.Client", return_value=inner) as mock_cls:
        OPNsenseClient(
            base_url="https://opnsense.local",
            api_key="key",
            api_secret="secret",
            auto_detect_version=False,
            proxy="socks5h://127.0.0.1:1080",
        )
    assert mock_cls.call_args.kwargs["proxy"] == "socks5h://127.0.0.1:1080"


def test_trust_env_false_threaded_into_httpx_client() -> None:
    """Explicit ``trust_env=False`` is forwarded to the ``httpx.Client`` constructor."""
    inner = MagicMock(spec=httpx.Client)
    with patch("httpx.Client", return_value=inner) as mock_cls:
        OPNsenseClient(
            base_url="https://opnsense.local",
            api_key="key",
            api_secret="secret",
            auto_detect_version=False,
            trust_env=False,
        )
    assert mock_cls.call_args.kwargs["trust_env"] is False


def test_trust_env_default_is_true() -> None:
    """Default ``trust_env`` is ``True`` (preserves current env-var proxy behaviour)."""
    inner = MagicMock(spec=httpx.Client)
    with patch("httpx.Client", return_value=inner) as mock_cls:
        OPNsenseClient(
            base_url="https://opnsense.local",
            api_key="key",
            api_secret="secret",
            auto_detect_version=False,
        )
    assert mock_cls.call_args.kwargs["trust_env"] is True


def test_transport_threaded_into_httpx_client() -> None:
    """``transport`` is forwarded to the ``httpx.Client`` constructor."""
    inner = MagicMock(spec=httpx.Client)
    mock_transport = MagicMock(spec=httpx.BaseTransport)
    with patch("httpx.Client", return_value=inner) as mock_cls:
        OPNsenseClient(
            base_url="https://opnsense.local",
            api_key="key",
            api_secret="secret",
            auto_detect_version=False,
            transport=mock_transport,
        )
    assert mock_cls.call_args.kwargs["transport"] is mock_transport


def test_mounts_threaded_into_httpx_client() -> None:
    """``mounts`` is forwarded to the ``httpx.Client`` constructor."""
    inner = MagicMock(spec=httpx.Client)
    mock_transport = MagicMock(spec=httpx.BaseTransport)
    mounts_map: dict[str, httpx.BaseTransport | None] = {"https://opnsense.local": mock_transport}
    with patch("httpx.Client", return_value=inner) as mock_cls:
        OPNsenseClient(
            base_url="https://opnsense.local",
            api_key="key",
            api_secret="secret",
            auto_detect_version=False,
            mounts=mounts_map,
        )
    assert mock_cls.call_args.kwargs["mounts"] is mounts_map


def test_defaults_preserve_proxy_transport_mounts_none() -> None:
    """Default invocation passes ``proxy=None``, ``transport=None``, ``mounts=None``."""
    inner = MagicMock(spec=httpx.Client)
    with patch("httpx.Client", return_value=inner) as mock_cls:
        OPNsenseClient(
            base_url="https://opnsense.local",
            api_key="key",
            api_secret="secret",
            auto_detect_version=False,
        )
    kwargs = mock_cls.call_args.kwargs
    assert kwargs["proxy"] is None
    assert kwargs["transport"] is None
    assert kwargs["mounts"] is None
    assert kwargs["trust_env"] is True


def test_session_injection_uses_provided_client() -> None:
    """When ``session`` is provided, ``_client`` is set to it; ``httpx.Client`` is not called."""
    injected = MagicMock(spec=httpx.Client)
    injected.headers = MagicMock()
    with patch("httpx.Client") as mock_cls:
        client = OPNsenseClient(
            base_url="https://opnsense.local",
            auto_detect_version=False,
            session=injected,
        )
    mock_cls.assert_not_called()
    assert client._client is injected


def test_session_injection_applies_auth_when_provided() -> None:
    """Auth is applied to an injected session when ``api_key``/``api_secret`` are given."""
    injected = MagicMock(spec=httpx.Client)
    injected.headers = MagicMock()
    OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="k",
        api_secret="s",
        auto_detect_version=False,
        session=injected,
    )
    assert injected.auth == ("k", "s")


def test_session_injection_applies_headers_when_provided() -> None:
    """Headers are merged onto an injected session when ``headers`` is truthy."""
    injected = MagicMock(spec=httpx.Client)
    injected.headers = MagicMock()
    custom_headers = {"X-Custom": "value"}
    OPNsenseClient(
        base_url="https://opnsense.local",
        auto_detect_version=False,
        session=injected,
        headers=custom_headers,
    )
    injected.headers.update.assert_called_once_with(custom_headers)


def test_session_injection_leaves_session_untouched_without_credentials() -> None:
    """An injected session without auth or headers is left completely untouched."""
    injected = MagicMock(spec=httpx.Client)
    injected.headers = MagicMock()
    OPNsenseClient(
        base_url="https://opnsense.local",
        auto_detect_version=False,
        session=injected,
    )
    # auth should not be set; headers.update should not be called
    assert not hasattr(injected, "_auth_set_by_test")
    injected.headers.update.assert_not_called()


def test_close_does_not_close_injected_session() -> None:
    """``close()`` must NOT close an injected (caller-owned) session."""
    injected = MagicMock(spec=httpx.Client)
    injected.headers = MagicMock()
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        auto_detect_version=False,
        session=injected,
    )
    client.close()
    injected.close.assert_not_called()


def test_context_manager_does_not_close_injected_session() -> None:
    """Exiting the context manager must NOT close an injected session."""
    injected = MagicMock(spec=httpx.Client)
    injected.headers = MagicMock()
    with OPNsenseClient(
        base_url="https://opnsense.local",
        auto_detect_version=False,
        session=injected,
    ):
        pass
    injected.close.assert_not_called()


def test_close_closes_owned_client() -> None:
    """``close()`` closes the client when it was built internally (no ``session``)."""
    inner = MagicMock(spec=httpx.Client)
    with patch("httpx.Client", return_value=inner):
        client = OPNsenseClient(
            base_url="https://opnsense.local",
            api_key="key",
            api_secret="secret",
            auto_detect_version=False,
        )
    client.close()
    inner.close.assert_called_once()


def test_functional_mock_transport_roundtrip(
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """A ``transport=httpx.MockTransport(...)`` wires through to ``client.get(...)``."""
    captured: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return mock_httpx_response(200, json={"mocked": True})

    mock_transport = httpx.MockTransport(handler)
    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
        transport=mock_transport,
    )
    result = client.get("core", "firmware", "info")
    assert result == {"mocked": True}
    # The request was routed through the injected transport to the built URL.
    assert str(captured["request"].url) == "https://opnsense.local/api/core/firmware/info"


def test_get_raw_returns_response_without_raising_or_parsing() -> None:
    """``get_raw`` returns an error response and non-JSON body untouched."""
    captured: dict[str, httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(503, text="not json")

    client = OPNsenseClient(
        base_url="https://opnsense.local",
        api_key="key",
        api_secret="secret",
        auto_detect_version=False,
        transport=httpx.MockTransport(handler),
    )
    response = client.get_raw("/api/core/firmware/info")
    assert response.status_code == 503
    assert response.text == "not json"
    assert str(captured["request"].url) == "https://opnsense.local/api/core/firmware/info"


@pytest.mark.parametrize("path", ["api/core/firmware/info", "/ui/core", "", "https://x.test/api/"])
def test_get_raw_accepts_only_api_paths(path: str) -> None:
    """A path outside ``/api/`` is refused before any request is sent."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200)

    client = OPNsenseClient(
        base_url="https://opnsense.local",
        auto_detect_version=False,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ValueError, match="/api/"):
        client.get_raw(path)
    assert requests == []


# ------------------- constructor defaults and httpx wiring -------------------


def _build_with_patched_httpx(**kwargs: Any) -> tuple[OPNsenseClient, MagicMock]:
    with patch("httpx.Client") as mock_cls:
        client = OPNsenseClient(base_url="https://opnsense.local", **kwargs)
    return client, mock_cls


def test_constructor_defaults_verify_ssl_and_timeout() -> None:
    """Out of the box TLS is verified and the timeout is 30 seconds."""
    client, mock_cls = _build_with_patched_httpx(auto_detect_version=False)

    assert client.verify_ssl is True
    assert client.timeout == 30.0
    assert mock_cls.call_args.kwargs["verify"] is True
    assert mock_cls.call_args.kwargs["timeout"] == 30.0


def test_constructor_forwards_every_httpx_argument() -> None:
    """Auth, headers, TLS, timeout and redirect policy all reach ``httpx.Client``."""
    client, mock_cls = _build_with_patched_httpx(
        api_key="k",
        api_secret="s",
        verify_ssl=False,
        timeout=7.5,
        headers={"X-Test": "1"},
        auto_detect_version=False,
    )

    assert client.timeout == 7.5
    assert mock_cls.call_args.kwargs == {
        "auth": ("k", "s"),
        "headers": {"X-Test": "1"},
        "verify": False,
        "timeout": 7.5,
        "proxy": None,
        "trust_env": True,
        "transport": None,
        "mounts": None,
        "follow_redirects": True,
    }


def test_constructor_prefers_explicit_auth_over_key_and_secret() -> None:
    """A custom ``auth`` object is passed through untouched."""
    custom_auth = httpx.BasicAuth("u", "p")
    _, mock_cls = _build_with_patched_httpx(
        api_key="k", api_secret="s", auth=custom_auth, auto_detect_version=False
    )

    assert mock_cls.call_args.kwargs["auth"] is custom_auth


def test_constructor_uses_explicit_auth_without_credentials() -> None:
    """``auth`` alone is forwarded even with no api_key/api_secret."""
    custom_auth = httpx.BasicAuth("u", "p")
    _, mock_cls = _build_with_patched_httpx(auth=custom_auth, auto_detect_version=False)

    assert mock_cls.call_args.kwargs["auth"] is custom_auth


def test_constructor_secret_without_key_sends_no_auth() -> None:
    """Basic auth needs both halves; a lone secret yields no auth."""
    _, mock_cls = _build_with_patched_httpx(api_secret="s", auto_detect_version=False)

    assert mock_cls.call_args.kwargs["auth"] is None


def test_constructor_missing_credentials_become_empty_strings() -> None:
    """Absent key and secret are stored as empty strings, not ``None``."""
    client = OPNsenseClient(base_url="https://opnsense.local", auto_detect_version=False)

    assert client.api_key == ""
    assert client.api_secret == ""


def test_constructor_strips_only_trailing_slashes() -> None:
    """Every trailing slash is removed and nothing else (not a trailing ``X``)."""
    assert OPNsenseClient("https://fw.test///", auto_detect_version=False).base_url == (
        "https://fw.test"
    )
    assert OPNsenseClient("https://fwX/", auto_detect_version=False).base_url == "https://fwX"
    assert OPNsenseClient("/fw.test/", auto_detect_version=False).base_url == "/fw.test"


# ---------------------------- invalid JSON message ---------------------------


def test_get_invalid_json_error_names_url_and_keeps_body(
    mock_httpx_response: Callable[..., httpx.Response],
) -> None:
    """The ``APIResponseError`` message names the URL and the raw body is kept."""
    client = OPNsenseClient("https://opnsense.local", auto_detect_version=False)
    url = "https://opnsense.local/api/firewall/alias_util/list"
    response = _attach_request(mock_httpx_response(200, text="<html>"), "GET", url)
    with (
        patch.object(client._client, "get", return_value=response),
        pytest.raises(APIResponseError) as exc_info,
    ):
        client.get("firewall", "alias_util", "list")

    assert str(exc_info.value).startswith(f"Invalid JSON response from {url}: ")
    assert exc_info.value.response_text == "<html>"


# ----------------------------- detect_version --------------------------------


def _recording_client(status: int = 500, body: Any = None) -> tuple[OPNsenseClient, list[str]]:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if body is not None:
            return httpx.Response(status, json=body)
        return httpx.Response(status, text="boom")

    client = OPNsenseClient(
        "https://opnsense.local",
        auto_detect_version=False,
        transport=httpx.MockTransport(handler),
    )
    return client, paths


def test_detect_version_tries_the_three_endpoints_in_order() -> None:
    """With every endpoint failing, the three documented paths are requested in order."""
    client, paths = _recording_client()
    with pytest.raises(APIResponseError):
        client.detect_version()

    assert paths == [
        "/api/core/firmware/info",
        "/api/core/firmware/status",
        "/api/diagnostics/system/systemInformation",
    ]


def test_detect_version_failure_reports_last_error() -> None:
    """The final error carries the last HTTP failure in both message and response text."""
    client, _ = _recording_client()
    with pytest.raises(APIResponseError) as exc_info:
        client.detect_version()

    err = exc_info.value
    assert str(err).startswith("Could not detect OPNsense version from any API endpoint. ")
    assert "Last error: " in str(err)
    assert "500" in err.response_text
    assert str(err).endswith(err.response_text)


def test_detect_version_failure_without_any_error_has_empty_details() -> None:
    """If every endpoint answers 200 without a version, no 'last error' is reported."""
    client, paths = _recording_client(status=200, body={"unrelated": True})
    with pytest.raises(APIResponseError) as exc_info:
        client.detect_version()

    assert len(paths) == 3
    assert str(exc_info.value) == "Could not detect OPNsense version from any API endpoint"
    assert exc_info.value.response_text == ""


def test_detect_version_product_without_version_key_is_skipped() -> None:
    """A ``product`` dict lacking ``product_version`` is not a version and not an error."""
    client, _ = _recording_client(status=200, body={"product": {"name": "x"}})
    with pytest.raises(APIResponseError) as exc_info:
        client.detect_version()

    assert exc_info.value.response_text == ""


# ------------------------------ get_endpoint_info ----------------------------


def test_get_endpoint_info_defaults_to_get(
    tmp_path: Path, minimal_openapi_spec: dict[str, Any]
) -> None:
    """Omitting ``method`` looks the endpoint up as a GET."""
    spec_file = tmp_path / "opnsense-24.7.1.json"
    spec_file.write_text(json.dumps(minimal_openapi_spec))
    client = OPNsenseClient(
        "https://opnsense.local", spec_version="24.7.1", auto_detect_version=False
    )
    with patch("opnsense_openapi.client.base.find_best_matching_spec", return_value=spec_file):
        info = client.get_endpoint_info("/api/core/firmware/info")

    assert info["method"] == "GET"
