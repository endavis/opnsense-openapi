"""Items are described with the item the PHP names, not the whole model (#291)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_body_key_from_php import (
    _controller,
    _controller_for,
    _endpoint,
    _generate,
    _model,
    _php_stated_keys,
    _refs,
)

from opnsense_openapi import list_available_specs
from opnsense_openapi.downloader import SourceDownloader
from opnsense_openapi.generator.openapi_generator import OpenApiGenerator
from opnsense_openapi.parser import ControllerParser
from opnsense_openapi.parser.body_facts import scan_body
from opnsense_openapi.parser.method_gate import blank_literals


# --- the parser ------------------------------------------------------------------------
def test_add_and_set_base_name_the_item_path(tmp_path: Path) -> None:
    eps = _controller(
        tmp_path,
        "    public function addJobAction()\n    {\n"
        '        return $this->addBase("job", "jobs.job");\n    }\n'
        "    public function setJobAction($uuid)\n    {\n"
        "        return $this->setBase('job', 'jobs.job', $uuid);\n    }\n",
    )
    for name, kind in (("addJob", "add"), ("setJob", "set")):
        assert (eps[name].base_call, eps[name].item_path) == (kind, "jobs.job")
        assert eps[name].response_key is None


def test_get_and_search_base_name_the_item(tmp_path: Path) -> None:
    eps = _controller(
        tmp_path,
        "    public function getJobAction($uuid = null)\n    {\n"
        '        return $this->getBase("job", "jobs.job", $uuid);\n    }\n'
        "    public function searchJobsAction()\n    {\n"
        '        return $this->searchBase("jobs.job", null, "description");\n    }\n',
    )
    assert (eps["getJob"].base_call, eps["getJob"].response_key) == ("get", "job")
    assert eps["getJob"].item_path == "jobs.job"
    assert (eps["searchJobs"].base_call, eps["searchJobs"].item_path) == ("search", "jobs.job")
    assert eps["searchJobs"].body_key is None
    assert not eps["searchJobs"].body_key_from_php


def test_an_action_without_a_stated_item_names_none(tmp_path: Path) -> None:
    eps = _controller(
        tmp_path,
        "    public function addItemAction()\n    {\n"
        '        // $this->addBase("ghost", "ghosts.ghost");\n'
        "        return $this->addBase($key, $path);\n    }\n",
    )
    assert (eps["addItem"].base_call, eps["addItem"].item_path) == ("add", None)
    assert eps["addItem"].body_key is None


def test_a_mutation_outranks_the_read_before_it(tmp_path: Path) -> None:
    eps = _controller(
        tmp_path,
        "    public function setRouteAction($uuid)\n    {\n"
        '        $node = $this->getBase("route", "route", $uuid);\n'
        '        return $this->setBase("route", "route", $uuid);\n    }\n',
    )
    assert (eps["setRoute"].base_call, eps["setRoute"].response_key) == ("set", None)
    assert eps["setRoute"].body_key == "route"


def test_inherited_set_names_no_item(tmp_path: Path) -> None:
    eps = _controller(tmp_path, "", header="    protected static $internalModelName = 'wizard';")
    assert eps["set"].base_call is None
    assert eps["set"].item_path is None


def test_scan_body_reads_the_item_arguments() -> None:
    raw = (
        "{ $this->setBase('vlan', 'vlan', $uuid, ['a' => f(1, 2)]);"
        ' $this->searchBase("rules.rule", null, "n"); $this->getBase("k", "p.q", $u); }'
    )
    facts = scan_body(raw, blank_literals(raw))
    assert [(c.kind, c.key, c.path) for c in facts.calls] == [
        ("set", "vlan", "vlan"),
        ("search", None, "rules.rule"),
        ("get", "k", "p.q"),
    ]


# --- the generator ---------------------------------------------------------------------


def test_get_item_is_one_item_not_a_search(tmp_path: Path) -> None:
    models = tmp_path / "models"
    _model(
        models, "Demo/Thing", '<jobs><job type="ArrayField"><cmd type="TextField"/></job></jobs>'
    )
    spec = _generate(
        tmp_path,
        [
            _controller_for(
                "Demo",
                "Thing",
                [
                    _endpoint("getItem", base_call="get", response_key="job", item_path="jobs.job"),
                    _endpoint("searchItem", base_call="search", item_path="jobs.job"),
                    _endpoint("getItem2"),
                ],
                "OPNsense\\Demo\\Thing",
            )
        ],
    )

    def response(path: str) -> dict[str, Any]:
        op = spec["paths"][path]["post"]
        return op["responses"]["200"]["content"]["application/json"]["schema"]  # type: ignore[no-any-return]

    assert response("/api/demo/thing/getItem")["properties"] == {
        "job": {"$ref": "#/components/schemas/OPNsenseDemoThingJobsJob"}
    }
    rows = spec["components"]["schemas"]["OPNsenseDemoThingJobsJobSearch"]["properties"]["rows"]
    assert response("/api/demo/thing/searchItem") == {
        "$ref": "#/components/schemas/OPNsenseDemoThingJobsJobSearch"
    }
    assert rows["items"] == {"$ref": "#/components/schemas/OPNsenseDemoThingJobsJob"}
    # With no PHP fact, a ``get*Item`` name is still a single object (not a search).
    assert "properties" in response("/api/demo/thing/getItem2")


def test_an_unresolvable_path_falls_back_to_the_whole_model(tmp_path: Path) -> None:
    models = tmp_path / "models"
    _model(models, "Demo/Thing", '<jobs><job type="ArrayField"/></jobs><x type="TextField"/>')
    spec = _generate(
        tmp_path,
        [
            _controller_for(
                "Demo",
                "Thing",
                [
                    _endpoint("addA", body_key="a", base_call="add", item_path="no.such.path"),
                    _endpoint("addB", body_key="b", base_call="add", item_path="x"),
                    _endpoint("addC", body_key="c", base_call="add", item_path="jobs.job"),
                    _endpoint("searchNope", base_call="search", item_path="nope"),
                ],
                "OPNsense\\Demo\\Thing",
            )
        ],
    )
    for action in ("addA", "addB", "addC"):
        schema = spec["paths"][f"/api/demo/thing/{action}"]["post"]["requestBody"]["content"]
        (ref,) = (p["$ref"] for p in schema["application/json"]["schema"]["properties"].values())
        assert ref == "#/components/schemas/OPNsenseDemoThing"
    search = spec["paths"]["/api/demo/thing/searchNope"]["post"]["responses"]["200"]["content"]
    assert search["application/json"]["schema"] == {
        "$ref": "#/components/schemas/OPNsenseDemoThingSearch"
    }
    assert set(spec["components"]["schemas"]) == {
        "StatusResponse",
        "OptionFieldObject",
        "OPNsenseDemoThing",
        "OPNsenseDemoThingSearch",
    }


def test_item_names_are_unique_and_stable(tmp_path: Path) -> None:
    """Two paths that spell the same name get distinct schemas, in a fixed order."""
    models = tmp_path / "models"
    _model(
        models,
        "Demo/Thing",
        '<a><b><c type="ArrayField"><one type="TextField"/></c></b>'
        '<bC type="ArrayField"><two type="TextField"/></bC></a>',
    )
    endpoints = [
        _endpoint("searchX", base_call="search", item_path="a.b.c"),
        _endpoint("searchY", base_call="search", item_path="a.bC"),
        _endpoint("searchZ", base_call="search", item_path="a.b.c"),
    ]
    first = _generate(
        tmp_path, [_controller_for("Demo", "Thing", endpoints, "OPNsense\\Demo\\Thing")]
    )
    second = _generate(
        tmp_path, [_controller_for("Demo", "Thing", endpoints, "OPNsense\\Demo\\Thing")]
    )
    assert first == second
    schemas = first["components"]["schemas"]
    assert "one" in schemas["OPNsenseDemoThingABC"]["properties"]
    assert "two" in schemas["OPNsenseDemoThingABC_2"]["properties"]

    def ref(action: str) -> str:
        op = first["paths"][f"/api/demo/thing/{action}"]["post"]
        return op["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]  # type: ignore[no-any-return]

    assert ref("searchX") == ref("searchZ") == "#/components/schemas/OPNsenseDemoThingABCSearch"
    assert ref("searchY") == "#/components/schemas/OPNsenseDemoThingABC_2Search"


# --- the real source -------------------------------------------------------------------


@pytest.mark.requires_opnsense_source
def test_items_of_the_real_source_have_schemas_of_their_own(tmp_path: Path) -> None:
    """Item actions refer to the item the PHP names, and every reference resolves."""
    available = list_available_specs()
    if not available:
        pytest.skip("No committed specs available")
    latest = available[-1]
    try:
        root = SourceDownloader().download(latest)
    except (RuntimeError, OSError) as exc:
        pytest.skip(f"Unable to materialize OPNsense source for {latest}: {exc}")
    controllers = ControllerParser().parse_directory(root)
    models = root.parent.parent / "models"
    OpenApiGenerator(tmp_path).generate(controllers, "0.0", models_dir=models)
    spec = json.loads((tmp_path / "opnsense-0.0.json").read_text(encoding="utf-8"))
    schemas = spec["components"]["schemas"]

    unresolved = sorted(r for r in _refs(spec) if r.rsplit("/", 1)[-1] not in schemas)
    assert not unresolved
    job = {"$ref": "#/components/schemas/OPNsenseCronCronJobsJob"}
    cron_get = spec["paths"]["/api/cron/settings/getJob/{uuid}"]["get"]["responses"]["200"]
    assert cron_get["content"]["application/json"]["schema"]["properties"] == {"job": job}
    add_job = spec["paths"]["/api/cron/settings/addJob"]["post"]["requestBody"]["content"]
    assert add_job["application/json"]["schema"]["properties"] == {"job": job}
    search = spec["paths"]["/api/cron/settings/searchJobs"]["post"]["responses"]["200"]["content"]
    assert search["application/json"]["schema"] == {
        "$ref": "#/components/schemas/OPNsenseCronCronJobsJobSearch"
    }
    # No ``*Item`` get action is described with a paginated search response.
    for path, item in spec["paths"].items():
        if path.split("/")[4:5] == ["getItem"]:
            for op in item.values():
                schema = op["responses"]["200"]["content"]["application/json"]["schema"]
                assert "$ref" not in schema, path
    # Bodies of an action that names its key are still published under it.
    stated = _php_stated_keys(root)
    for path, item in spec["paths"].items():
        action = "/".join(path.split("/")[:5])
        for op in item.values():
            body = op.get("requestBody")
            schema = body["content"]["application/json"]["schema"] if body else {}
            if action in stated and schema.get("properties"):
                assert list(schema["properties"]) == [stated[action]], path
