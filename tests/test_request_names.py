"""Names the PHP reads with get(), getQuery() and getPost() are published as optional (#292)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft4Validator
from test_openapi_generator_valid import SCHEMA_FILE

from opnsense_openapi.generator.openapi_generator import OpenApiGenerator
from opnsense_openapi.parser import ApiController, ApiEndpoint, ControllerParser
from opnsense_openapi.parser.body_facts import follow, scan_body
from opnsense_openapi.parser.method_gate import blank_literals

REQUEST = "$this->request"


def _scan(body: str) -> Any:
    return scan_body(body, blank_literals(body))


# --- reading the names --------------------------------------------------------------------


def test_scan_body_reads_literal_names_and_filters() -> None:
    facts = _scan(
        f"{{ $a = {REQUEST}->get('searchPhrase', 'string', '');"
        f' $b = {REQUEST}->getQuery("limit", "int");'
        f" $c = {REQUEST}->getPost('rowCount', 'int', 9999);"
        f" $d = {REQUEST}->getPost('name'); }}"
    )
    assert facts.queries == {"searchPhrase": "string", "limit": "int"}
    assert facts.posts == {"rowCount": "int", "name": None}


def test_scan_body_skips_names_that_are_not_string_literals() -> None:
    facts = _scan(
        f"{{ {REQUEST}->get($name); {REQUEST}->getPost(static::$internalModelName);"
        f' {REQUEST}->getPost("a{{$x}}"); {REQUEST}->get(); {REQUEST}->getPost(); }}'
    )
    assert (facts.queries, facts.posts) == ({}, {})


def test_scan_body_ignores_comments_and_strings() -> None:
    facts = _scan(
        f"{{ // {REQUEST}->get('inComment')\n"
        f"  $s = \"{REQUEST}->getPost('inString')\";\n"
        f"  /* {REQUEST}->getPost('inBlock') */ }}"
    )
    assert (facts.queries, facts.posts) == ({}, {})


def test_scan_body_keeps_the_first_filter_that_is_stated() -> None:
    facts = _scan(f"{{ {REQUEST}->getPost('n'); {REQUEST}->getPost('n', 'int'); }}")
    assert facts.posts == {"n": "int"}
    facts = _scan(f"{{ {REQUEST}->getPost('n', 'int'); {REQUEST}->getPost('n', 'string'); }}")
    assert facts.posts == {"n": "int"}


def test_a_literal_wrapper_read_still_counts_as_a_key_read() -> None:
    """The names are an addition: ``reads`` keeps its one-argument rule."""
    facts = _scan(f"{{ {REQUEST}->getPost('job'); {REQUEST}->getPost('flag', 'int', 0); }}")
    assert facts.reads == ["job"]
    assert facts.posts == {"job": None, "flag": "int"}


def test_follow_merges_the_names_of_the_methods_a_body_calls() -> None:
    action = _scan(f"{{ $this->helper(); {REQUEST}->get('own'); }}")
    helper = _scan(f"{{ {REQUEST}->get('own', 'int'); {REQUEST}->getPost('fromHelper'); }}")
    merged = follow("action", 0, [{"action": action, "helper": helper}])
    assert merged.queries == {"own": "int"}
    assert merged.posts == {"fromHelper": None}


# --- the parser ---------------------------------------------------------------------------


def _write(root: Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def _parse(root: Path, name: str = "Thing") -> dict[str, ApiEndpoint]:
    controllers = {c.controller: c for c in ControllerParser().parse_directory(root)}
    return {e.name: e for e in controllers[name].endpoints}


def _controller(root: Path, name: str, body: str, extends: str = "ApiControllerBase") -> None:
    _write(
        root,
        f"OPNsense/Demo/Api/{name}.php",
        "<?php\nnamespace OPNsense\\Demo\\Api;\n\n"
        f"class {name} extends {extends}\n{{\n{body}\n}}\n",
    )


def test_an_action_records_the_names_it_reads(tmp_path: Path) -> None:
    _controller(
        tmp_path,
        "ThingController",
        "    public function runAction($id)\n    {\n"
        f"        $q = {REQUEST}->get('filter');\n"
        f"        $n = {REQUEST}->getPost('count', 'int', 1);\n"
        f"        $other = {REQUEST}->getPost($dynamic);\n"
        "        return [];\n    }\n",
    )
    endpoint = _parse(tmp_path)["run"]
    assert endpoint.query_parameters == {"filter": None}
    assert endpoint.body_parameters == {"count": "int"}


def test_an_action_follows_helpers_and_parent_helpers(tmp_path: Path) -> None:
    _controller(
        tmp_path,
        "BaseThingController",
        "    protected function paging()\n    {\n"
        f"        return {REQUEST}->getPost('current');\n    }}\n",
    )
    _controller(
        tmp_path,
        "ThingController",
        "    public function listAction()\n    {\n"
        f"        $s = {REQUEST}->get('searchPhrase');\n"
        "        return $this->paging();\n    }\n",
        extends="BaseThingController",
    )
    endpoint = _parse(tmp_path)["list"]
    assert endpoint.query_parameters == {"searchPhrase": None}
    assert endpoint.body_parameters == {"current": None}


def test_the_wrapper_key_is_no_form_field(tmp_path: Path) -> None:
    _controller(
        tmp_path,
        "ThingController",
        "    public function addJobAction()\n    {\n"
        f"        $flag = {REQUEST}->getPost('flag');\n"
        '        return $this->addBase("job", "jobs.job");\n    }\n'
        "    public function setJobAction()\n    {\n"
        f"        $job = {REQUEST}->getPost('job');\n"
        '        return $this->setBase("job", "jobs.job", $uuid);\n    }\n',
    )
    eps = _parse(tmp_path)
    assert eps["addJob"].body_parameters == {"flag": None}
    assert eps["setJob"].body_parameters == {}


def test_an_alias_reads_what_its_target_reads(tmp_path: Path) -> None:
    hook = (
        "    public function __call($method, $args)\n    {\n"
        "        $fn = preg_replace('/Dot/', 'Forward', $method);\n"
        "        return $this->$fn(...$args);\n    }\n"
    )
    _controller(
        tmp_path,
        "ThingController",
        hook + f"    public function runForwardAction()\n    {{\n        {REQUEST}->get('a');\n"
        f"        {REQUEST}->getPost('b');\n    }}\n",
    )
    alias = _parse(tmp_path)["runDot"]
    assert (alias.query_parameters, alias.body_parameters) == ({"a": None}, {"b": None})


def test_the_name_hook_reads_the_names_of_its_body(tmp_path: Path) -> None:
    _controller(
        tmp_path,
        "LogController",
        "    public function __call($name, $arguments)\n    {\n"
        "        $module = substr($name, 0, strlen($name) - 6);\n"
        f"        $s = {REQUEST}->get('searchPhrase', null, '');\n"
        f"        $rows = {REQUEST}->getPost('rowCount', 'int', -1);\n"
        "        return [];\n    }\n",
    )
    endpoint = _parse(tmp_path, "Log")["{module}"]
    assert endpoint.query_parameters == {"searchPhrase": None}
    assert endpoint.body_parameters == {"rowCount": "int"}


_GRID = """<?php
namespace OPNsense\\Base;

class UIModelGrid
{
    public function fetchBindRequest($request, $fields = null)
    {
        $itemsPerPage = $request->get('rowCount', 'int', -1);
        $currentPage = $request->get('current', 'int', 1);
        if ($request->hasPost('sort')) {
            $sort = $request->get("sort");
        }
        return [];
    }
}
"""


def _grid_tree(root: Path, *, library: bool) -> Path:
    """A controllers tree whose ``search`` goes through ``searchBase`` and the model grid."""
    controllers = root / "app" / "controllers" / "OPNsense"
    _write(
        controllers,
        "Base/ApiMutableModelControllerBase.php",
        "<?php\nnamespace OPNsense\\Base;\n\nabstract class ApiMutableModelControllerBase "
        "extends ApiControllerBase\n{\n    public function searchBase($path)\n    {\n"
        f"        $q = {REQUEST}->get('searchPhrase', 'string', '');\n"
        "        $grid = new UIModelGrid($this->getModel());\n"
        "        return $grid->fetchBindRequest($this->request, [], null);\n    }\n}\n",
    )
    _controller(
        controllers,
        "ThingController",
        "    public function searchAction()\n    {\n"
        '        return $this->searchBase("things.thing");\n    }\n',
        extends="ApiMutableModelControllerBase",
    )
    if library:
        _write(root, "app/library/OPNsense/Base/UIModelGrid.php", _GRID)
    return controllers


def test_a_model_search_reads_the_paging_fields_of_the_grid(tmp_path: Path) -> None:
    controllers = _grid_tree(tmp_path, library=True)
    endpoint = _parse(controllers)["search"]
    assert endpoint.query_parameters == {
        "searchPhrase": "string",
        "rowCount": "int",
        "current": "int",
        "sort": None,
    }


def test_without_the_library_a_model_search_reads_only_its_own_names(tmp_path: Path) -> None:
    controllers = _grid_tree(tmp_path, library=False)
    assert _parse(controllers)["search"].query_parameters == {"searchPhrase": "string"}


def test_a_grid_without_the_method_adds_nothing(tmp_path: Path) -> None:
    controllers = _grid_tree(tmp_path, library=False)
    _write(tmp_path, "app/library/OPNsense/Base/UIModelGrid.php", "<?php\nclass UIModelGrid {}\n")
    assert _parse(controllers)["search"].query_parameters == {"searchPhrase": "string"}


# --- the generator ------------------------------------------------------------------------


def _spec(
    tmp_path: Path, endpoint: ApiEndpoint, *, model: bool = False, **kw: Any
) -> dict[str, Any]:
    controller = ApiController(
        module="Demo",
        controller="Thing",
        base_class="ApiMutableModelControllerBase",
        endpoints=[endpoint],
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
    spec: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
    return spec


def _endpoint(name: str, method: str = "POST", **kwargs: Any) -> ApiEndpoint:
    return ApiEndpoint(name=name, method=method, description="", parameters=[], **kwargs)


def test_query_names_become_optional_query_parameters(tmp_path: Path) -> None:
    endpoint = _endpoint(
        "run", "GET", query_parameters={"filter": None, "limit": "int"}, method_from_php=True
    )
    parameters = _spec(tmp_path, endpoint)["paths"]["/api/demo/thing/run"]["get"]["parameters"]
    assert parameters == [
        {"name": "filter", "in": "query", "required": False, "schema": {"type": "string"}},
        {"name": "limit", "in": "query", "required": False, "schema": {"type": "integer"}},
    ]


def test_every_method_and_path_variant_carries_the_query_parameters(tmp_path: Path) -> None:
    endpoint = ApiEndpoint(
        name="find",
        method="GET",
        description="",
        parameters=["uuid"],
        optional_parameters=["uuid"],
        methods=["GET", "POST"],
        query_parameters={"q": None},
    )
    paths = _spec(tmp_path, endpoint)["paths"]
    assert sorted(paths) == ["/api/demo/thing/find", "/api/demo/thing/find/{uuid}"]
    for item in paths.values():
        for operation in item.values():
            assert [p["name"] for p in operation["parameters"] if p["in"] == "query"] == ["q"]
    assert [p["in"] for p in paths["/api/demo/thing/find/{uuid}"]["get"]["parameters"]] == [
        "path",
        "query",
    ]


def test_a_name_that_is_a_path_parameter_is_not_repeated(tmp_path: Path) -> None:
    endpoint = ApiEndpoint(
        name="getRow",
        method="GET",
        description="",
        parameters=["uuid"],
        query_parameters={"uuid": None, "extra": None},
    )
    operation = _spec(tmp_path, endpoint)["paths"]["/api/demo/thing/getRow/{uuid}"]["get"]
    assert [(p["name"], p["in"]) for p in operation["parameters"]] == [
        ("uuid", "path"),
        ("extra", "query"),
    ]


def test_post_names_become_optional_body_properties(tmp_path: Path) -> None:
    endpoint = _endpoint("run", body_parameters={"count": "int", "label": None})
    body = _spec(tmp_path, endpoint)["paths"]["/api/demo/thing/run"]["post"]["requestBody"]
    assert body["content"]["application/json"]["schema"] == {
        "type": "object",
        "properties": {"count": {"type": "integer"}, "label": {"type": "string"}},
    }
    assert "required" not in body["content"]["application/json"]["schema"]


def test_a_get_operation_takes_no_body_properties(tmp_path: Path) -> None:
    endpoint = _endpoint("both", "POST", methods=["POST", "GET"], body_parameters={"count": None})
    item = _spec(tmp_path, endpoint)["paths"]["/api/demo/thing/both"]
    assert "requestBody" in item["post"]
    assert "requestBody" not in item["get"]


def test_a_free_form_body_gains_the_names_and_keeps_additional_properties(tmp_path: Path) -> None:
    endpoint = _endpoint("setThing", body_parameters={"flag": None})
    schema = _spec(tmp_path, endpoint)["paths"]["/api/demo/thing/setThing"]["post"]["requestBody"][
        "content"
    ]["application/json"]["schema"]
    assert schema["additionalProperties"] is True
    assert schema["properties"] == {"flag": {"type": "string"}}


def test_a_modelled_body_is_left_alone(tmp_path: Path) -> None:
    plain = _spec(tmp_path / "plain", _endpoint("setThing"), model=True)
    named = _spec(
        tmp_path / "named", _endpoint("setThing", body_parameters={"x": None}), model=True
    )
    path = "/api/demo/thing/setThing"
    assert (
        named["paths"][path]["post"]["requestBody"] == plain["paths"][path]["post"]["requestBody"]
    )
    assert "$ref" in json.dumps(named["paths"][path]["post"]["requestBody"])


def test_endpoints_without_names_publish_what_they_did_before(tmp_path: Path) -> None:
    spec = _spec(tmp_path, _endpoint("run"))
    assert spec["paths"]["/api/demo/thing/run"]["post"]["parameters"] == []
    assert "requestBody" not in spec["paths"]["/api/demo/thing/run"]["post"]


def test_the_names_keep_the_spec_valid_and_deterministic(tmp_path: Path) -> None:
    endpoint = _endpoint("run", query_parameters={"q": None}, body_parameters={"n": "int"})
    spec = _spec(tmp_path, endpoint)
    schema = yaml.safe_load(SCHEMA_FILE.read_text(encoding="utf-8"))
    assert list(Draft4Validator(schema).iter_errors(spec)) == []
    assert json.dumps(spec) == json.dumps(_spec(tmp_path / "again", endpoint))


# --- the real source ----------------------------------------------------------------------


@pytest.mark.requires_opnsense_source
def test_the_names_of_the_source_are_published(tmp_path: Path, opnsense_source: Path) -> None:
    root = opnsense_source
    controllers = ControllerParser().parse_directory(root)
    out = OpenApiGenerator(tmp_path).generate(
        controllers, "0.0", models_dir=root.parent.parent / "models"
    )
    spec = json.loads(out.read_text(encoding="utf-8"))
    paths = spec["paths"]

    def query(operation: dict[str, Any]) -> set[str]:
        return {p["name"] for p in operation["parameters"] if p["in"] == "query"}

    def body(operation: dict[str, Any]) -> set[str]:
        schema = operation.get("requestBody", {}).get("content", {}).get("application/json", {})
        return set(schema.get("schema", {}).get("properties", {}))

    # The paging fields come from the search helpers of the base controllers.
    # A model search hands the request to the grid, which reads them with ``get()``.
    grid = paths["/api/cron/settings/searchJobs"]
    for method in ("get", "post"):
        assert {"searchPhrase", "rowCount", "current", "sort"} <= query(grid[method])
    # A recordset search reads them with ``getPost()``.
    recordset = paths["/api/auth/priv/search"]
    assert {"current", "rowCount", "searchPhrase", "sort"} <= body(recordset["post"])
    # The log API reads its filters from the request.
    log = paths["/api/diagnostics/log/{module}/{scope}"]
    assert {"searchPhrase", "severity", "validFrom", "offset"} <= query(log["post"])
    assert {"rowCount", "current"} <= body(log["post"])
    assert "requestBody" not in log["get"]
    # A modelled body keeps its one wrapper key.
    add_job = paths["/api/cron/settings/addJob"]["post"]["requestBody"]
    assert list(add_job["content"]["application/json"]["schema"]["properties"]) == ["job"]
    # Every added name is optional and every document stays valid.
    for item in paths.values():
        for operation in item.values():
            assert all(not p["required"] for p in operation["parameters"] if p["in"] == "query")
    schema = yaml.safe_load(SCHEMA_FILE.read_text(encoding="utf-8"))
    errors = list(Draft4Validator(schema).iter_errors(spec))
    assert [f"{list(e.absolute_path)}: {e.message}" for e in errors[:5]] == []
