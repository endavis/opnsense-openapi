"""The bundled specs are valid OpenAPI 3.0, and the client can call every operation in them.

``test_bundled_spec_is_valid_openapi_3_0`` and ``test_every_operation_can_be_called`` run for the
newest spec of each series; the same checks for every other version carry the opt-in marker
``all_bundled_specs`` (``uv run pytest -m all_bundled_specs``), because validating all 73
files takes about a minute.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from jsonschema import Draft4Validator

from opnsense_openapi import get_spec_path, list_available_specs
from opnsense_openapi.client import OPNsenseClient

SCHEMA_FILE = Path(__file__).parent / "fixtures" / "openapi" / "openapi-3.0-schema.yaml"
METHODS = ("get", "post", "put", "delete", "patch")


def _series(version: str) -> str:
    return ".".join(version.split(".")[:2])


def _versions() -> tuple[list[str], list[str]]:
    """Return ``(newest of each series, every other version)``."""
    every = list_available_specs()
    newest: dict[str, str] = {}
    for version in every:  # sorted, so the last of a series wins
        newest[_series(version)] = version
    top = list(newest.values())
    return top, [v for v in every if v not in top]


NEWEST, OTHERS = _versions()
ALL_PARAMS = [
    *NEWEST,
    *(pytest.param(v, marks=pytest.mark.all_bundled_specs) for v in OTHERS),
]


@cache
def _schema_validator() -> Draft4Validator:
    return Draft4Validator(yaml.safe_load(SCHEMA_FILE.read_text(encoding="utf-8")))


def _load(version: str) -> dict[str, Any]:
    return json.loads(get_spec_path(version).read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _refs(node: Any, found: set[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref":
                found.add(value)
            else:
                _refs(value, found)
    elif isinstance(node, list):
        for value in node:
            _refs(value, found)


def _resolves(document: dict[str, Any], ref: str) -> bool:
    if not ref.startswith("#/"):
        return False
    node: Any = document
    for raw in ref[2:].split("/"):
        key = raw.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or key not in node:
            return False
        node = node[key]
    return True


def test_there_are_specs_and_a_newest_of_each_series() -> None:
    assert len(NEWEST) >= 5
    assert len(NEWEST) + len(OTHERS) == len(list_available_specs())
    assert len({_series(v) for v in NEWEST}) == len(NEWEST)


@pytest.mark.parametrize("version", ALL_PARAMS)
def test_bundled_spec_is_valid_openapi_3_0(version: str) -> None:
    """The file passes the official OpenAPI 3.0 schema and every ``$ref`` points at something."""
    document = _load(version)
    errors = sorted(
        _schema_validator().iter_errors(document),
        key=lambda e: [str(p) for p in e.absolute_path],
    )
    assert [f"{list(e.absolute_path)}: {e.message}" for e in errors[:5]] == []
    refs: set[str] = set()
    _refs(document, refs)
    assert sorted(r for r in refs if not _resolves(document, r)) == []


def _client(version: str, seen: list[httpx.Request]) -> OPNsenseClient:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={})

    return OPNsenseClient(
        "https://fw.example",
        spec_version=version,
        auto_detect_version=False,
        transport=httpx.MockTransport(handler),
    )


def _operations(document: dict[str, Any]) -> list[tuple[str, str]]:
    return [
        (path, method)
        for path, item in document["paths"].items()
        for method in item
        if method in METHODS
    ]


def _fill(path: str) -> tuple[str, dict[str, str]]:
    names = [seg[1:-1] for seg in path.split("/") if seg.startswith("{")]
    return path, {name: f"v-{name}" for name in names}


def _call(client: OPNsenseClient, seen: list[httpx.Request], path: str, method: str) -> None:
    template, values = _fill(path)
    seen.clear()
    client.call_endpoint(template, method, path_params=values)
    (request,) = seen
    expected = template
    for name, value in values.items():
        expected = expected.replace("{" + name + "}", value)
    assert (request.method, request.url.path) == (method.upper(), expected)


def test_every_operation_of_the_newest_spec_can_be_called() -> None:
    """One mocked call per operation: the right method and URL, nothing refused."""
    version = NEWEST[-1]
    seen: list[httpx.Request] = []
    client = _client(version, seen)
    operations = _operations(_load(version))
    assert len(operations) > 1000
    for path, method in operations:
        _call(client, seen, path, method)


@pytest.mark.parametrize("version", ALL_PARAMS)
def test_each_method_of_a_spec_can_be_called(version: str) -> None:
    """One mocked call per HTTP method a spec uses."""
    seen: list[httpx.Request] = []
    client = _client(version, seen)
    first: dict[str, str] = {}
    for path, method in _operations(_load(version)):
        first.setdefault(method, path)
    assert {"get", "post"} <= set(first)
    for method, path in first.items():
        _call(client, seen, path, method)
