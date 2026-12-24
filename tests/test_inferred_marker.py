"""Guessed HTTP methods and body keys are marked, and strict mode accepts either method (#290)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
import pytest
import yaml
from jsonschema import Draft4Validator

from opnsense_openapi import UnknownEndpointError, endpoint_exists
from opnsense_openapi import endpoints as endpoints_mod
from opnsense_openapi.client import OPNsenseClient
from opnsense_openapi.generator.openapi_generator import OpenApiGenerator
from opnsense_openapi.parser import ApiController, ApiEndpoint, ControllerParser
from opnsense_openapi.utils import to_snake_case

METHOD = "x-opnsense-inferred"
BODY_KEY = "x-opnsense-inferred-body-key"


def _spec(tmp_path: Path, endpoints: list[ApiEndpoint], *, model: bool = True) -> dict[str, Any]:
    controller = ApiController(
        module="Demo",
        controller="Thing",
        base_class="ApiMutableModelControllerBase",
        endpoints=endpoints,
    )
    models = tmp_path / "models"
    if model:
        (models / "OPNsense" / "Demo").mkdir(parents=True, exist_ok=True)
        (models / "OPNsense" / "Demo" / "Thing.xml").write_text(
            "<model><items><name type='TextField'/></items></model>", encoding="utf-8"
        )
    out = OpenApiGenerator(tmp_path / "out").generate(
        [controller], "0.0", models_dir=models if model else None
    )
    return json.loads(out.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _endpoint(name: str, method: str, **kwargs: Any) -> ApiEndpoint:
    return ApiEndpoint(name=name, method=method, description="", parameters=[], **kwargs)


# --- the generator ------------------------------------------------------------------------


def test_a_method_guessed_from_the_name_is_marked(tmp_path: Path) -> None:
    spec = _spec(tmp_path, [_endpoint("getInfo", "GET"), _endpoint("run", "POST")])
    assert spec["paths"]["/api/demo/thing/getInfo"]["get"][METHOD] is True
    assert spec["paths"]["/api/demo/thing/run"]["post"][METHOD] is True


def test_a_method_the_php_states_is_not_marked(tmp_path: Path) -> None:
    spec = _spec(
        tmp_path,
        [
            _endpoint("download", "GET", method_from_php=True),
            _endpoint("save", "POST", method_from_php=True),
            _endpoint("both", "POST", methods=["POST", "GET"], method_from_php=True),
        ],
    )
    for path, item in spec["paths"].items():
        assert all(METHOD not in op for op in item.values()), path


def test_an_action_that_already_lists_both_methods_is_not_marked(tmp_path: Path) -> None:
    """``search*`` and ``find*`` with no method check list GET and POST; nothing is a guess."""
    spec = _spec(tmp_path, [_endpoint("searchItem", "GET", methods=["GET", "POST"])])
    item = spec["paths"]["/api/demo/thing/searchItem"]
    assert sorted(item) == ["get", "post"]
    assert all(METHOD not in op for op in item.values())


def test_every_path_of_an_optional_parameter_action_is_marked(tmp_path: Path) -> None:
    row = ApiEndpoint(
        name="getRow",
        method="GET",
        description="",
        parameters=["uuid"],
        optional_parameters=["uuid"],
    )
    spec = _spec(tmp_path, [row])
    assert sorted(spec["paths"]) == ["/api/demo/thing/getRow", "/api/demo/thing/getRow/{uuid}"]
    assert all(item["get"][METHOD] is True for item in spec["paths"].values())


def test_a_guessed_body_key_has_its_own_marker(tmp_path: Path) -> None:
    spec = _spec(
        tmp_path,
        [
            _endpoint("addThing", "POST", method_from_php=True),
            _endpoint(
                "setRow", "POST", method_from_php=True, body_key="row", body_key_from_php=True
            ),
        ],
    )
    guessed = spec["paths"]["/api/demo/thing/addThing"]["post"]
    assert guessed[BODY_KEY] is True
    assert METHOD not in guessed
    stated = spec["paths"]["/api/demo/thing/setRow"]["post"]
    assert BODY_KEY not in stated and METHOD not in stated


def test_both_markers_can_sit_on_one_operation(tmp_path: Path) -> None:
    op = _spec(tmp_path, [_endpoint("addThing", "POST")])["paths"]["/api/demo/thing/addThing"]
    assert (op["post"][METHOD], op["post"][BODY_KEY]) == (True, True)


def test_a_body_without_a_wrapper_key_is_not_marked(tmp_path: Path) -> None:
    """Without a model the body is a free-form object; there is no key to have guessed."""
    op = _spec(tmp_path, [_endpoint("addThing", "POST")], model=False)["paths"][
        "/api/demo/thing/addThing"
    ]["post"]
    assert "requestBody" in op
    assert BODY_KEY not in op


def test_the_markers_keep_the_spec_valid_and_deterministic(tmp_path: Path) -> None:
    from test_openapi_generator_valid import SCHEMA_FILE

    spec = _spec(tmp_path, [_endpoint("addThing", "POST"), _endpoint("getInfo", "GET")])
    schema = yaml.safe_load(SCHEMA_FILE.read_text(encoding="utf-8"))
    assert list(Draft4Validator(schema).iter_errors(spec)) == []
    again = _spec(tmp_path / "again", [_endpoint("addThing", "POST"), _endpoint("getInfo", "GET")])
    assert json.dumps(spec) == json.dumps(again)


# --- lookup and strict mode ---------------------------------------------------------------


def _specs_dir(tmp_path: Path, paths: dict[str, Any]) -> Path:
    (tmp_path / "opnsense-30.1.json").write_text(json.dumps({"paths": paths}), encoding="utf-8")
    return tmp_path


_PATHS: dict[str, Any] = {
    "/api/demo/thing/guessed": {"get": {METHOD: True}},
    "/api/demo/thing/guessedPost/{uuid}": {"post": {METHOD: True}},
    "/api/demo/thing/stated": {"get": {}},
    "/api/demo/thing/bodyKey": {"post": {BODY_KEY: True}},
    "/api/demo/thing/falseMarker": {"get": {METHOD: False}},
}


def test_accepted_methods_adds_the_other_of_get_and_post(tmp_path: Path) -> None:
    spec = _specs_dir(tmp_path, _PATHS) / "opnsense-30.1.json"
    get = frozenset({"GET"})
    assert endpoints_mod.accepted_methods(spec, "/api/demo/thing/guessed", get) == {"GET", "POST"}
    assert endpoints_mod.accepted_methods(spec, "/api/demo/thing/stated", get) == get
    assert endpoints_mod.accepted_methods(spec, "/api/demo/thing/falseMarker", get) == get
    body = frozenset({"POST"})
    assert endpoints_mod.accepted_methods(spec, "/api/demo/thing/bodyKey", body) == body


def test_endpoint_exists_accepts_either_method_on_a_marked_operation(tmp_path: Path) -> None:
    specs = _specs_dir(tmp_path, _PATHS)
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs):
        for method in ("GET", "POST", "post"):
            assert endpoint_exists("demo/thing/guessed", method, version="30.1.0")
        assert endpoint_exists("demo/thing/guessedPost/abc", "GET", version="30.1.0")
        assert not endpoint_exists("demo/thing/guessed", "PUT", version="30.1.0")
        assert endpoint_exists("demo/thing/stated", "GET", version="30.1.0")
        assert not endpoint_exists("demo/thing/stated", "POST", version="30.1.0")
        assert not endpoint_exists("demo/thing/bodyKey", "GET", version="30.1.0")
        assert not endpoint_exists("demo/thing/falseMarker", "POST", version="30.1.0")


def _client(requests: list[httpx.Request]) -> OPNsenseClient:
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"ok": True})

    return OPNsenseClient(
        "https://fw.test",
        spec_version="30.1.0",
        auto_detect_version=False,
        validate_endpoints=True,
        transport=httpx.MockTransport(handler),
    )


def test_strict_mode_accepts_get_and_post_on_a_marked_operation(tmp_path: Path) -> None:
    specs = _specs_dir(tmp_path, _PATHS)
    requests: list[httpx.Request] = []
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs):
        client = _client(requests)
        client.get("demo", "thing", "guessed")
        client.post("demo", "thing", "guessed")
        client.get("demo", "thing", "guessedPost", "abc")
        client.post("demo", "thing", "guessedPost", "abc")
    assert [r.method for r in requests] == ["GET", "POST", "GET", "POST"]


def test_strict_mode_still_refuses_the_wrong_method_on_an_unmarked_operation(
    tmp_path: Path,
) -> None:
    specs = _specs_dir(tmp_path, _PATHS)
    requests: list[httpx.Request] = []
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs):
        client = _client(requests)
        with pytest.raises(UnknownEndpointError, match=r"does not accept POST \(allowed: GET\)"):
            client.post("demo", "thing", "stated")
        # A guessed body key says nothing about the method.
        with pytest.raises(UnknownEndpointError, match=r"does not accept GET \(allowed: POST\)"):
            client.get("demo", "thing", "bodyKey")
    assert requests == []


def test_strict_mode_lists_both_methods_when_a_marked_one_is_refused(tmp_path: Path) -> None:
    specs = _specs_dir(tmp_path, _PATHS)
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs):
        client = _client([])
        with pytest.raises(UnknownEndpointError, match=r"allowed: GET, POST"):
            client._check_endpoint("DELETE", "demo", "thing", "guessed", ())


def test_a_spec_without_markers_behaves_as_before(tmp_path: Path) -> None:
    specs = _specs_dir(tmp_path, {"/api/demo/thing/plain": {"get": {}}})
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs):
        assert endpoint_exists("demo/thing/plain", "GET", version="30.1.0")
        assert not endpoint_exists("demo/thing/plain", "POST", version="30.1.0")


# --- the real source ----------------------------------------------------------------------


@pytest.mark.requires_opnsense_source
def test_markers_follow_the_php_in_the_source(tmp_path: Path, opnsense_source: Path) -> None:
    """An operation is marked exactly when its action's method is a guess that lists one method."""
    root = opnsense_source
    controllers = ControllerParser().parse_directory(root)
    out = OpenApiGenerator(tmp_path).generate(controllers, "0.0", models_dir=None)
    paths = json.loads(out.read_text(encoding="utf-8"))["paths"]

    marked_total = 0
    for controller in controllers:
        for endpoint in controller.endpoints:
            if endpoint.name.startswith("{"):
                continue
            required = endpoint.parameters[
                : len(endpoint.parameters) - len(endpoint.optional_parameters)
            ]
            template = (
                f"/api/{controller.module.lower()}/{to_snake_case(controller.controller)}/"
                f"{endpoint.name}" + "".join(f"/{{{name}}}" for name in required)
            )
            expect = not endpoint.method_from_php and len(endpoint.methods) == 1
            for op in paths[template].values():
                assert op.get(METHOD, False) is expect, template
                marked_total += expect
    assert marked_total > 100
