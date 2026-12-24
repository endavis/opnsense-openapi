"""Generated specs are valid OpenAPI 3.0 and describe the real request URL.

The OpenAPI 3.0 JSON Schema in ``tests/fixtures/openapi`` (source and licence recorded next to
it) is applied with ``jsonschema``. The same generated spec is then loaded into ``APIWrapper``
with a mock transport, and the bundled specs are exercised the same way, because they predate
the server URL change.
"""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from jsonschema import Draft4Validator
from test_openapi_generator_golden import MODELS_DIR, VERSION, _controllers

from opnsense_openapi import list_available_specs
from opnsense_openapi.downloader import SourceDownloader
from opnsense_openapi.generator.openapi_generator import OpenApiGenerator
from opnsense_openapi.openapi import APIWrapper
from opnsense_openapi.parser import ApiController, ControllerParser
from opnsense_openapi.specs import get_spec_path

SCHEMA_FILE = Path(__file__).parent / "fixtures" / "openapi" / "openapi-3.0-schema.yaml"
METHODS = ("get", "post", "put", "delete", "patch")


@pytest.fixture(scope="module")
def generated_spec_file(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Generate the golden controllers once and return the spec path."""
    controllers: list[ApiController] = _controllers()
    out = tmp_path_factory.mktemp("valid-spec")
    return OpenApiGenerator(out).generate(controllers, VERSION, models_dir=MODELS_DIR)


@pytest.fixture(scope="module")
def generated_spec(generated_spec_file: Path) -> dict[str, Any]:
    """The generated spec, parsed."""
    return json.loads(generated_spec_file.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _operations(spec: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (path, method, op)
        for path, item in spec["paths"].items()
        for method, op in item.items()
        if method in METHODS
    ]


def test_generated_spec_is_valid_openapi_3_0(generated_spec: dict[str, Any]) -> None:
    """The generated document passes the official OpenAPI 3.0 schema."""
    schema = yaml.safe_load(SCHEMA_FILE.read_text(encoding="utf-8"))
    errors = sorted(
        Draft4Validator(schema).iter_errors(generated_spec),
        key=lambda e: [str(p) for p in e.absolute_path],
    )
    assert [f"{list(e.absolute_path)}: {e.message}" for e in errors[:5]] == []


@pytest.mark.requires_opnsense_source
def test_spec_generated_from_the_real_source_is_valid_openapi_3_0(tmp_path: Path) -> None:
    """The latest committed version's source, models included, yields a valid document."""
    available = list_available_specs()
    if not available:
        pytest.skip("No committed specs available")
    try:
        root = SourceDownloader().download(available[-1])
    except (RuntimeError, OSError) as exc:
        pytest.skip(f"Unable to materialize OPNsense source for {available[-1]}: {exc}")
    controllers = ControllerParser().parse_directory(root)
    out = OpenApiGenerator(tmp_path).generate(
        controllers, "0.0", models_dir=root.parent.parent / "models"
    )
    spec = json.loads(out.read_text(encoding="utf-8"))
    schema = yaml.safe_load(SCHEMA_FILE.read_text(encoding="utf-8"))
    errors = sorted(
        Draft4Validator(schema).iter_errors(spec),
        key=lambda e: [str(p) for p in e.absolute_path],
    )
    assert [f"{list(e.absolute_path)}: {e.message}" for e in errors[:5]] == []
    assert len(spec["components"]["schemas"]) > 100


def test_server_url_does_not_repeat_api_prefix(generated_spec: dict[str, Any]) -> None:
    """Server URL plus path is the real URL: only the paths carry ``/api``."""
    assert generated_spec["servers"][0]["url"] == "https://{host}"
    assert all(p.startswith("/api/") for p in generated_spec["paths"])


def test_no_null_or_missing_body_keys(generated_spec: dict[str, Any]) -> None:
    """``requestBody`` is omitted when there is none, never null."""
    for _path, _method, op in _operations(generated_spec):
        assert op.get("requestBody", {}) is not None
    get_ops = [op for _p, m, op in _operations(generated_spec) if m == "get"]
    assert get_ops
    assert all("requestBody" not in op for op in get_ops)


def test_response_refs_sit_under_schema(generated_spec: dict[str, Any]) -> None:
    """No media type object carries ``$ref`` directly."""
    for _path, _method, op in _operations(generated_spec):
        for response in op["responses"].values():
            for media in response.get("content", {}).values():
                assert "$ref" not in media
                assert "schema" in media


@pytest.mark.parametrize("action", ["addItem", "setItem", "delItem", "toggleItem"])
def test_item_mutations_return_status_response(generated_spec: dict[str, Any], action: str) -> None:
    """Mutations named ``*Item`` get ``StatusResponse``, not the paginated search schema."""
    seen = 0
    for path, _method, op in _operations(generated_spec):
        if path.split("/")[4:5] != [action]:
            continue
        seen += 1
        schema = op["responses"]["200"]["content"]["application/json"]["schema"]
        assert schema == {"$ref": "#/components/schemas/StatusResponse"}
    assert seen


def test_generated_spec_requests_api_prefix_once(generated_spec_file: Path) -> None:
    """``APIWrapper`` built from a generated spec requests ``/api/...`` exactly once."""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json={})

    session = httpx.Client(transport=httpx.MockTransport(handler))
    wrapper = APIWrapper(
        str(generated_spec_file), "https://fw.example", api_key="k", api_secret="s", session=session
    )
    path = next(p for p in wrapper.api_spec["paths"] if "get" in wrapper.api_spec["paths"][p])
    wrapper.call_endpoint(path, "GET")
    assert seen == [f"https://fw.example{path}"]


@pytest.mark.parametrize("version", ["26.7.11"])
def test_bundled_spec_requests_api_prefix_once(version: str) -> None:
    """The bundled specs still declare ``/api`` in the server URL; it is requested once."""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json={})

    session = httpx.Client(transport=httpx.MockTransport(handler))
    wrapper = APIWrapper(
        str(get_spec_path(version)),
        "https://fw.example",
        api_key="k",
        api_secret="s",
        session=session,
    )
    wrapper.call_endpoint("/api/core/firmware/info", "GET")
    assert seen == ["https://fw.example/api/core/firmware/info"]


def test_every_bundled_operation_has_a_request_schema_lookup() -> None:
    """Null ``requestBody`` entries in bundled specs no longer crash the wrapper."""
    path = get_spec_path("26.7.11")
    wrapper = APIWrapper(str(path), "https://fw.example", session=httpx.Client())
    count = 0
    for p, method, _op in _operations(wrapper.api_spec):
        wrapper.get_request_schema_for_endpoint(p, method.upper(), human_readable=False)
        count += 1
    assert count > 1000
    assert wrapper.suggest_parameters("/api/core/firmware/info", "GET")["path"] == (
        "/api/core/firmware/info"
    )
