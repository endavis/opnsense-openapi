"""Actions served through ``__call`` and actions declared without ``public`` (#271)."""

from __future__ import annotations

import json
import logging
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
from opnsense_openapi.parser import ApiController, ControllerParser
from opnsense_openapi.parser.call_hook import CallHook, alias_of, find_hook, name_shape_of
from opnsense_openapi.parser.method_gate import blank_literals

SCHEMA_FILE = Path(__file__).parent / "fixtures" / "openapi" / "openapi-3.0-schema.yaml"

LOG_HOOK = """
    public function __call($name, $arguments)
    {
        $module = substr($name, 0, strlen($name) - 6);
        $scope = count($arguments) > 0 ? $arguments[0] : "";
        $action = count($arguments) > 1 ? $arguments[1] : "";
        if ($this->request->isPost() && substr($name, -6) == 'Action') {
            if ($action == "clear") {
                return ["status" => "ok"];
            }
            return $this->backend->run($module, $scope);
        } elseif ($this->request->isGet() && substr($name, -6) == 'Action') {
            if ($action == "export") {
                return $this->stream($module);
            } elseif ($action === 'live') {
                return $this->stream($scope);
            }
        }
        return [];
    }
"""

ALIAS_HOOK = """
    public function __call($method, $args)
    {
        if (substr($method, -6) == 'Action') {
            $fn = preg_replace('/Dot/', 'Forward', $method);
            if (method_exists(get_class($this), $fn) && preg_match("/.*dot/i", $method)) {
                return $this->$fn(...$args);
            }
        }
    }
"""


def _write(root: Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def _controller(root: Path, name: str, body: str, extends: str = "ApiControllerBase") -> None:
    _write(
        root,
        f"OPNsense/Demo/Api/{name}.php",
        "<?php\nnamespace OPNsense\\Demo\\Api;\n\n"
        f"class {name} extends {extends}\n{{\n{body}\n}}\n",
    )


def _parse(root: Path) -> dict[str, ApiController]:
    return {c.controller: c for c in ControllerParser().parse_directory(root)}


def _names(controller: ApiController) -> list[str]:
    return [e.name for e in controller.endpoints]


# --- actions declared without ``public`` --------------------------------------------------


def test_an_action_without_visibility_is_public(tmp_path: Path) -> None:
    """PHP methods are public unless written otherwise."""
    _controller(
        tmp_path,
        "ThingController",
        "    /** Look it up */\n"
        "    function getInfoAction($id)\n    {\n        return [];\n    }\n",
    )
    (endpoint,) = _parse(tmp_path)["Thing"].endpoints
    assert (endpoint.name, endpoint.parameters, endpoint.description) == (
        "getInfo",
        ["id"],
        "Look it up",
    )


@pytest.mark.parametrize(
    "declaration",
    [
        "private function hiddenAction() { return []; }",
        "protected function hiddenAction() { return []; }",
        "public static function hiddenAction() { return []; }",
        "static public function hiddenAction() { return []; }",
        "abstract protected function hiddenAction();",
        "protected static function hiddenAction() { return []; }",
    ],
)
def test_private_protected_and_static_actions_are_skipped(tmp_path: Path, declaration: str) -> None:
    """The dispatcher cannot reach them."""
    _controller(
        tmp_path,
        "ThingController",
        f"    {declaration}\n    public function shownAction() {{ return []; }}\n",
    )
    assert _names(_parse(tmp_path)["Thing"]) == ["shown"]


@pytest.mark.parametrize("modifiers", ["public", "final public", "public final", "final"])
def test_final_does_not_hide_an_action(tmp_path: Path, modifiers: str) -> None:
    _controller(tmp_path, "ThingController", f"    {modifiers} function shownAction() {{}}\n")
    assert _names(_parse(tmp_path)["Thing"]) == ["shown"]


def test_a_declaration_in_a_comment_or_string_is_not_an_action(tmp_path: Path) -> None:
    """Only code declares an action."""
    _controller(
        tmp_path,
        "ThingController",
        "    // function oldAction() {}\n"
        "    /* public function olderAction() {} */\n"
        '    public $text = "function strAction() {}";\n'
        "    public function realAction() { return []; }\n",
    )
    assert _names(_parse(tmp_path)["Thing"]) == ["real"]


def test_a_method_that_only_starts_with_an_action_name_is_no_action(tmp_path: Path) -> None:
    _controller(
        tmp_path,
        "ThingController",
        "    protected function setActionHook() {}\n    function setAction() { return []; }\n",
    )
    assert _names(_parse(tmp_path)["Thing"]) == ["set"]


def test_description_is_read_for_a_keywordless_action_from_its_own_declaration() -> None:
    parser = ControllerParser()
    content = (
        "/** Docs */\nfunction fooAction() {}\n"
        "/** Other */\nfunction fooActionHook() {}\n"
        "/** Last */\nstatic function barAction() {}\n"
    )
    assert parser._extract_description(content, "fooAction") == "Docs"
    assert parser._extract_description(content, "barAction") == "Last"


# --- the hook reader ---------------------------------------------------------------------


def _hook(body: str) -> CallHook:
    php = f"<?php\nclass A\n{{\n{body}\n}}\n"
    found = find_hook(php, blank_literals(php), ControllerParser._extract_method_body)
    assert found is not None
    return found


def test_find_hook_reads_the_parameters_and_the_body() -> None:
    hook = _hook(ALIAS_HOOK)
    assert hook.parameters == ("method", "args")
    assert hook.raw.startswith("{") and hook.raw.endswith("}")
    assert len(hook.raw) == len(hook.blank)


def test_find_hook_ignores_a_class_without_one_and_a_call_static() -> None:
    php = "<?php\nclass A { public static function __callStatic($a, $b) { return 1; } }\n"
    assert find_hook(php, blank_literals(php), ControllerParser._extract_method_body) is None
    php = "<?php\n// function __call($a, $b) {}\nclass A {}\n"
    assert find_hook(php, blank_literals(php), ControllerParser._extract_method_body) is None


def test_alias_of_reads_the_two_words() -> None:
    assert alias_of(_hook(ALIAS_HOOK)) == ("Dot", "Forward")


@pytest.mark.parametrize(
    "call",
    [
        "preg_replace('/Do+t/', 'Forward', $method)",  # not one plain word
        "preg_replace('/Dot/', $other, $method)",  # replacement is not a literal
        "preg_replace('/Dot/', 'Forward', $other)",  # not the method name
        "preg_replace('/Dot/', 'For ward', $method)",  # not one word
    ],
)
def test_alias_of_refuses_what_it_cannot_enumerate(call: str) -> None:
    body = f"    public function __call($method, $args)\n    {{\n        $fn = {call};\n    }}\n"
    assert alias_of(_hook(body)) is None


def test_name_shape_of_reads_the_log_hook() -> None:
    shape = name_shape_of(_hook(LOG_HOOK))
    assert shape is not None
    assert shape.parameters == ("module", "scope", "action")
    assert shape.selectors == {"action": ("clear", "export", "live")}


def test_name_shape_of_without_arguments_and_without_selectors() -> None:
    body = (
        "    public function __call($name, $arguments)\n    {\n"
        "        $page = substr($name, 0, strlen($name) - 6);\n        return [$page];\n    }\n"
    )
    shape = name_shape_of(_hook(body))
    assert shape is not None
    assert (shape.parameters, shape.selectors) == (("page",), {})


@pytest.mark.parametrize(
    "arguments",
    [
        # index 1 without index 0
        "$b = count($arguments) > 1 ? $arguments[1] : '';",
        # the limit and the index differ
        "$a = count($arguments) > 0 ? $arguments[1] : '';",
        # the same variable twice
        "$a = count($arguments) > 0 ? $arguments[0] : ''; "
        "$module = count($arguments) > 1 ? $arguments[1] : '';",
    ],
)
def test_name_shape_of_refuses_gaps_and_repeats(arguments: str) -> None:
    body = (
        "    public function __call($name, $arguments)\n    {\n"
        f"        $module = substr($name, 0, strlen($name) - 6);\n        {arguments}\n    }}\n"
    )
    assert name_shape_of(_hook(body)) is None


def test_name_shape_of_needs_the_stripped_name_and_two_parameters() -> None:
    assert name_shape_of(_hook(ALIAS_HOOK)) is None
    assert name_shape_of(_hook("    public function __call($name) { return []; }")) is None


# --- the parser ---------------------------------------------------------------------------


def test_alias_hook_adds_an_action_for_each_answered_one(tmp_path: Path) -> None:
    _controller(
        tmp_path,
        "ThingController",
        ALIAS_HOOK
        + "    public function searchForwardAction() { return []; }\n"
        + "    public function getForwardAction($uuid = null) { return []; }\n"
        + "    public function setForwardAction($uuid) { return []; }\n"
        + "    public function setDotAction($uuid) { return []; }\n"
        + "    public function getNameserversAction() { return []; }\n",
    )
    controller = _parse(tmp_path)["Thing"]
    assert not controller.dynamic
    by_name = {e.name: e for e in controller.endpoints}
    assert sorted(by_name) == sorted(
        [
            "searchForward",
            "getForward",
            "setForward",
            "setDot",  # declared, so the hook never serves it and it is not replaced
            "getNameservers",
            "searchDot",
            "getDot",
        ]
    )
    assert by_name["setDot"].from_call is False
    alias = by_name["getDot"]
    assert alias.from_call is True
    assert (alias.parameters, alias.optional_parameters) == (["uuid"], ["uuid"])
    assert alias.method == by_name["getForward"].method
    assert alias.methods == by_name["getForward"].methods
    assert alias.methods is not by_name["getForward"].methods
    assert alias.description == "Alias of getForward, kept for backwards compatibility"


def test_alias_hook_answers_actions_of_a_parent_class(tmp_path: Path) -> None:
    _controller(
        tmp_path,
        "BaseThingController",
        "    public function searchForwardAction() { return []; }\n",
    )
    _controller(tmp_path, "ThingController", ALIAS_HOOK, extends="BaseThingController")
    assert _names(_parse(tmp_path)["Thing"]) == ["searchForward", "searchDot"]


def test_a_name_that_does_not_map_back_gets_no_alias(tmp_path: Path) -> None:
    """The hook turns every ``Dot`` into ``Forward``, so ``DotForward`` is not answered."""
    _controller(
        tmp_path,
        "ThingController",
        ALIAS_HOOK + "    public function getDotForwardAction() { return []; }\n",
    )
    assert _names(_parse(tmp_path)["Thing"]) == ["getDotForward"]


def test_name_hook_makes_one_action_with_path_parameters(tmp_path: Path) -> None:
    _controller(tmp_path, "LogController", LOG_HOOK)
    controller = _parse(tmp_path)["Log"]
    assert not controller.dynamic
    (endpoint,) = controller.endpoints
    assert endpoint.name == "{module}"
    assert endpoint.parameters == ["scope", "action"]
    assert endpoint.optional_parameters == ["action"]
    assert (endpoint.method, endpoint.methods) == ("POST", ["POST", "GET"])
    assert endpoint.method_from_php and endpoint.from_call
    assert "clear, export, live" in endpoint.parameter_notes["action"]


def test_name_hook_without_a_request_method_check_accepts_both(tmp_path: Path) -> None:
    _controller(
        tmp_path,
        "PageController",
        "    public function __call($name, $arguments)\n    {\n"
        "        $page = substr($name, 0, strlen($name) - 6);\n        return [$page];\n    }\n",
    )
    (endpoint,) = _parse(tmp_path)["Page"].endpoints
    assert (endpoint.name, endpoint.parameters, endpoint.methods) == (
        "{page}",
        [],
        ["POST", "GET"],
    )
    assert endpoint.method_from_php is False


def test_a_hook_that_cannot_be_read_marks_the_controller_dynamic(tmp_path: Path) -> None:
    """Older versions, or a hook of another shape: the actions are not listed, the marker is."""
    _controller(
        tmp_path,
        "ThingController",
        "    public function __call($method, $args)\n    {\n"
        "        return $this->{$this->map[$method]}(...$args);\n    }\n"
        "    public function realAction() { return []; }\n",
    )
    controller = _parse(tmp_path)["Thing"]
    assert controller.dynamic is True
    assert _names(controller) == ["real"]


def test_a_controller_without_a_hook_is_not_dynamic(tmp_path: Path) -> None:
    _controller(tmp_path, "ThingController", "    public function realAction() { return []; }\n")
    assert _parse(tmp_path)["Thing"].dynamic is False


def test_the_hook_of_an_abstract_parent_applies(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ParentController.php",
        "<?php\nnamespace OPNsense\\Demo\\Api;\n\nabstract class ParentController "
        "extends ApiControllerBase\n{\n    public function __call($m, $a) { return $a; }\n}\n",
    )
    _controller(tmp_path, "ThingController", "", extends="ParentController")
    assert _parse(tmp_path)["Thing"].dynamic is True


def test_single_file_parse_applies_the_hook(tmp_path: Path) -> None:
    _controller(tmp_path, "LogController", LOG_HOOK)
    controller = ControllerParser().parse_controller_file(
        tmp_path / "OPNsense/Demo/Api/LogController.php"
    )
    assert controller is not None
    assert _names(controller) == ["{module}"]


# --- the generator ------------------------------------------------------------------------


def _generate(tmp_path: Path, controllers: list[ApiController]) -> dict[str, Any]:
    out = OpenApiGenerator(tmp_path / "out").generate(controllers, "0.0", models_dir=None)
    return json.loads(out.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def test_the_name_hook_publishes_parameterised_paths(tmp_path: Path) -> None:
    _controller(tmp_path, "LogController", LOG_HOOK)
    spec = _generate(tmp_path, list(_parse(tmp_path).values()))
    assert sorted(spec["paths"]) == [
        "/api/demo/log/{module}/{scope}",
        "/api/demo/log/{module}/{scope}/{action}",
    ]
    for path, item in spec["paths"].items():
        assert sorted(item) == ["get", "post"], path
    operation = spec["paths"]["/api/demo/log/{module}/{scope}/{action}"]["post"]
    assert operation["operationId"] == "Demo_Log_module"
    assert [p["name"] for p in operation["parameters"]] == ["module", "scope", "action"]
    assert all(p["in"] == "path" and p["required"] for p in operation["parameters"])
    # Every ``{x}`` of the path is declared, on both paths.
    short = spec["paths"]["/api/demo/log/{module}/{scope}"]["get"]
    assert [p["name"] for p in short["parameters"]] == ["module", "scope"]
    assert "x-opnsense-dynamic-controllers" not in spec


def test_the_spec_names_the_dynamic_controllers(tmp_path: Path) -> None:
    _controller(
        tmp_path,
        "AliasUtilController",
        "    public function __call($m, $a) { return $a; }\n"
        "    public function realAction() { return []; }\n",
    )
    _controller(tmp_path, "PlainController", "    public function realAction() { return []; }\n")
    spec = _generate(tmp_path, list(_parse(tmp_path).values()))
    assert spec["x-opnsense-dynamic-controllers"] == ["/api/demo/alias_util"]


def test_a_spec_with_hook_paths_is_valid_openapi(tmp_path: Path) -> None:
    _controller(tmp_path, "LogController", LOG_HOOK)
    _controller(
        tmp_path,
        "OtherController",
        ALIAS_HOOK + "    public function getForwardAction($uuid = null) { return []; }\n",
    )
    _controller(tmp_path, "DynController", "    public function __call($m, $a) { return $a; }\n")
    spec = _generate(tmp_path, list(_parse(tmp_path).values()))
    schema = yaml.safe_load(SCHEMA_FILE.read_text(encoding="utf-8"))
    errors = list(Draft4Validator(schema).iter_errors(spec))
    assert [f"{list(e.absolute_path)}: {e.message}" for e in errors[:5]] == []
    ids = [op["operationId"] for item in spec["paths"].values() for op in item.values()]
    assert len(ids) == len(set(ids))


# --- the lookup and strict mode -----------------------------------------------------------


def _specs_dir(tmp_path: Path, dynamic: object) -> Path:
    spec: dict[str, Any] = {
        "paths": {
            "/api/demo/thing/real": {"post": {}},
            "/api/demo/log/{module}/{scope}": {"post": {}, "get": {}},
        }
    }
    if dynamic is not None:
        spec["x-opnsense-dynamic-controllers"] = dynamic
    (tmp_path / "opnsense-30.1.json").write_text(json.dumps(spec), encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("demo/thing/anything", True),
        ("/api/Demo/thing/anything/with/segments", True),
        ("demo/thing", False),
        ("demo/other/anything", False),
        ("other/thing/anything", False),
    ],
)
def test_is_dynamic_endpoint(tmp_path: Path, path: str, expected: bool) -> None:
    specs = _specs_dir(tmp_path, ["/api/demo/thing"])
    spec = specs / "opnsense-30.1.json"
    assert endpoints_mod.is_dynamic_endpoint(path, spec) is expected


@pytest.mark.parametrize("bad", [None, "/api/demo/thing", 3, ["/api/demo"], [None, 4], []])
def test_a_malformed_or_missing_marker_marks_nothing(tmp_path: Path, bad: object) -> None:
    spec = _specs_dir(tmp_path, bad) / "opnsense-30.1.json"
    assert endpoints_mod.is_dynamic_endpoint("demo/thing/anything", spec) is False


def test_endpoint_exists_does_not_guess_for_a_dynamic_controller(tmp_path: Path) -> None:
    """Only listed endpoints exist; the marker lets strict mode through, not this answer."""
    specs = _specs_dir(tmp_path, ["/api/demo/thing"])
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs):
        assert endpoint_exists("demo/thing/real", "POST", version="30.1.0")
        assert not endpoint_exists("demo/thing/anything", "POST", version="30.1.0")
        assert endpoint_exists("demo/log/core/system", "GET", version="30.1.0")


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


def test_strict_mode_warns_for_an_unknown_action_of_a_dynamic_controller(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    specs = _specs_dir(tmp_path, ["/api/demo/thing"])
    requests: list[httpx.Request] = []
    with (
        patch("opnsense_openapi.specs.get_specs_dir", return_value=specs),
        caplog.at_level(logging.WARNING, logger="opnsense_openapi.client.base"),
    ):
        client = _client(requests)
        assert client.post("demo", "thing", "anything", "x") == {"ok": True}
        assert client.post("demo", "thing", "real") == {"ok": True}
    assert len(requests) == 2
    warned = [r.getMessage() for r in caplog.records if "answers any action" in r.getMessage()]
    assert len(warned) == 1
    assert "POST demo/thing/anything/x is not in the OPNsense 30.1.0 spec" in warned[0]


def test_strict_mode_still_refuses_elsewhere(tmp_path: Path) -> None:
    """Another controller, and another method of a listed action, are refused as before."""
    specs = _specs_dir(tmp_path, ["/api/demo/thing"])
    requests: list[httpx.Request] = []
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs):
        client = _client(requests)
        with pytest.raises(UnknownEndpointError):
            client.post("demo", "other", "anything")
        with pytest.raises(UnknownEndpointError, match="does not accept GET"):
            client.get("demo", "thing", "real")
    assert requests == []


def test_strict_mode_without_a_marker_refuses_as_before(tmp_path: Path) -> None:
    specs = _specs_dir(tmp_path, None)
    requests: list[httpx.Request] = []
    with (
        patch("opnsense_openapi.specs.get_specs_dir", return_value=specs),
        pytest.raises(UnknownEndpointError),
    ):
        _client(requests).post("demo", "thing", "anything")
    assert requests == []


def test_strict_mode_matches_the_parameterised_log_paths(tmp_path: Path) -> None:
    specs = _specs_dir(tmp_path, None)
    requests: list[httpx.Request] = []
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs):
        client = _client(requests)
        client.get("demo", "log", "core", "system")
        client.post("demo", "log", "core", "system")
        with pytest.raises(UnknownEndpointError):
            client.post("demo", "log", "core")
    assert len(requests) == 2


# --- the real source ----------------------------------------------------------------------


@pytest.mark.requires_opnsense_source
def test_every_concrete_api_controller_with_a_hook_contributes_paths(
    tmp_path: Path, opnsense_source: Path
) -> None:
    """Fails when a controller that answers through ``__call`` is missing from the spec.

    The spec is generated from the latest committed version's source. A controller whose hook
    the parser reads must have paths; one it cannot read must be marked dynamic.
    """
    root = opnsense_source
    controllers = ControllerParser().parse_directory(root)
    hooked = {
        (c.module, c.controller)
        for c in controllers
        if any(
            "function __call" in path.read_text(encoding="utf-8")
            for path in (root / c.module / "Api").glob(f"{c.controller}Controller.php")
        )
    }
    assert {name for _, name in hooked} >= {"Log", "Settings"}
    spec = _generate(tmp_path, controllers)
    marked = set(spec.get("x-opnsense-dynamic-controllers", []))
    for module, name in sorted(hooked):
        base = f"/api/{module.lower()}/{name.lower()}"
        listed = any(path.startswith(base + "/") for path in spec["paths"])
        assert listed or base in marked, f"{base} is neither listed nor marked dynamic"

    # The log API: parameterised paths with the methods the hook acts on.
    log = "/api/diagnostics/log/{module}/{scope}"
    for path in (log, log + "/{action}"):
        assert sorted(spec["paths"][path]) == ["get", "post"], path
    # Every *Dot alias comes from a *Forward action, and every *Forward action has one.
    unbound = {p for p in spec["paths"] if p.startswith("/api/unbound/settings/")}
    forward = {p.replace("Forward", "Dot") for p in unbound if "Forward" in p}
    assert forward
    assert forward == {p for p in unbound if "Dot" in p}
    # The action declared without ``public``.
    assert "/api/trust/crl/getOcspInfoData/{caref}" in spec["paths"]
