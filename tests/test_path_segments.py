"""Tests for path parameter encoding in the client.

Each path parameter is sent as exactly one percent-encoded path segment.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from opnsense_openapi.client import OPNsenseClient, UnknownEndpointError
from opnsense_openapi.utils import encode_endpoint_segments, encode_path_segment

PREFIX = "/api/firewall/alias/getAliasUUID/"

ENCODING_CASES = [
    ("my alias#1", "my%20alias%231"),
    ("a/b", "a%2Fb"),
    ("a?b=c", "a%3Fb%3Dc"),
    ("a#b", "a%23b"),
    ("50%", "50%25"),
    ("%2e%2e", "%252e%252e"),
    ("na\u00efve", "na%C3%AFve"),
    ("a..b", "a..b"),
    ("a.b", "a.b"),
    ("uuid-123_x~y", "uuid-123_x~y"),
]


def make_client(*, validate: bool = False) -> tuple[OPNsenseClient, list[httpx.Request]]:
    """Build a client on a mock transport that records every request."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"ok": True})

    client = OPNsenseClient(
        "https://fw.test",
        spec_version="26.1.6" if validate else None,
        auto_detect_version=False,
        validate_endpoints=validate,
        transport=httpx.MockTransport(handler),
    )
    return client, requests


@pytest.mark.parametrize(("value", "encoded"), ENCODING_CASES)
def test_get_sends_value_as_one_encoded_segment(value: str, encoded: str) -> None:
    client, requests = make_client()
    client.get("firewall", "alias", "getAliasUUID", value)
    assert requests[0].url.raw_path == f"{PREFIX}{encoded}".encode()
    assert requests[0].url.query == b""
    assert requests[0].url.fragment == ""


@pytest.mark.parametrize(("value", "encoded"), ENCODING_CASES)
def test_post_sends_value_as_one_encoded_segment(value: str, encoded: str) -> None:
    client, requests = make_client()
    client.post("firewall", "alias", "getAliasUUID", value, json={})
    assert requests[0].url.raw_path == f"{PREFIX}{encoded}".encode()


def test_value_and_query_are_kept_apart() -> None:
    client, requests = make_client()
    client.get("firewall", "alias", "getAliasUUID", "a?b", searchPhrase="x")
    assert requests[0].url.raw_path == f"{PREFIX}a%3Fb?searchPhrase=x".encode()


def test_several_values_are_separate_segments() -> None:
    client, requests = make_client()
    client.get("firewall", "alias", "getAliasUUID", "a/b", "c d")
    assert requests[0].url.raw_path == f"{PREFIX}a%2Fb/c%20d".encode()


@pytest.mark.parametrize("value", ["", ".", ".."])
def test_unusable_values_raise_before_any_request(value: str) -> None:
    client, requests = make_client()
    with pytest.raises(ValueError, match="must not be empty"):
        client.get("firewall", "alias", "getAliasUUID", value)
    with pytest.raises(ValueError, match="must not be empty"):
        client.post("firewall", "alias", "getAliasUUID", "ok", value)
    assert requests == []


@pytest.mark.parametrize(
    ("args", "label"),
    [
        (("a/b", "alias", "get"), "module"),
        (("firewall", "a/b", "get"), "controller"),
        (("firewall", "alias", "a/b"), "command"),
        (("..", "alias", "get"), "module"),
        (("firewall", ".", "get"), "controller"),
        (("firewall", "alias", ""), "command"),
    ],
)
def test_module_controller_and_command_are_single_segments(
    args: tuple[str, str, str], label: str
) -> None:
    client, requests = make_client()
    with pytest.raises(ValueError, match=label):
        client.get(*args)
    assert requests == []


def test_names_with_plain_characters_are_unchanged() -> None:
    client, _ = make_client()
    assert (
        client._build_url("firewall", "alias_util", "findAlias")
        == "https://fw.test/api/firewall/alias_util/findAlias"
    )


def test_base_url_with_path_prefix_is_kept() -> None:
    client = OPNsenseClient("https://fw.test/prefix/", auto_detect_version=False)
    assert client._build_url("a", "b", "c", "d e") == "https://fw.test/prefix/api/a/b/c/d%20e"


def test_percent_escapes_in_values_are_encoded_once_more() -> None:
    """A value that already holds ``%XX`` is treated as plain text and its ``%`` is encoded."""
    assert encode_path_segment("a%20b") == "a%2520b"


def test_strict_mode_checks_the_segments_that_are_sent() -> None:
    client, requests = make_client(validate=True)
    client.post("core", "tunables", "setItem", "a b#1")  # templated: any one segment
    assert requests[0].url.raw_path == b"/api/core/tunables/setItem/a%20b%231"


def test_strict_mode_does_not_cut_the_checked_path_at_special_characters() -> None:
    client, requests = make_client(validate=True)
    # An unencoded "?" or "#" would end the checked path early and match the shorter
    # endpoint; encoded, the value stays a segment, so this has one more segment than
    # any spec path for this command and is not found.
    with pytest.raises(UnknownEndpointError):
        client.get("core", "firmware", "info", "x?y")
    assert requests == []


@pytest.mark.parametrize("value", ["", ".", ".."])
def test_strict_mode_rejects_unusable_values_before_any_request(value: str) -> None:
    client, requests = make_client(validate=True)
    with pytest.raises(ValueError, match="must not be empty"):
        client.post("core", "tunables", "delItem", value)
    assert requests == []


def test_encode_endpoint_segments_orders_and_encodes() -> None:
    assert encode_endpoint_segments("m", "c", "x", ("a/b", 5)) == ["m", "c", "x", "a%2Fb", "5"]


# ----------------------------- call_endpoint -------------------------------


def _spec_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[OPNsenseClient, list[httpx.Request]]:
    spec: dict[str, Any] = {
        "openapi": "3.0.3",
        "paths": {"/api/x/y/{uuid}": {"get": {"responses": {"200": {"description": "ok"}}}}},
    }
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(spec))
    monkeypatch.setattr(
        "opnsense_openapi.client.base.resolve_validation_spec", lambda _version: spec_file
    )
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"ok": True})

    client = OPNsenseClient(
        "https://x",
        spec_version="26.1.6",
        auto_detect_version=False,
        transport=httpx.MockTransport(handler),
    )
    return client, requests


@pytest.mark.parametrize(("value", "encoded"), ENCODING_CASES)
def test_call_endpoint_encodes_path_params(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: str, encoded: str
) -> None:
    client, requests = _spec_client(tmp_path, monkeypatch)
    client.call_endpoint("/api/x/y/{uuid}", "GET", path_params={"uuid": value})
    assert requests[0].url.raw_path == f"/api/x/y/{encoded}".encode()


@pytest.mark.parametrize("value", ["", ".", ".."])
def test_call_endpoint_rejects_unusable_path_params(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    client, requests = _spec_client(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="path parameter 'uuid'"):
        client.call_endpoint("/api/x/y/{uuid}", "GET", path_params={"uuid": value})
    assert requests == []
