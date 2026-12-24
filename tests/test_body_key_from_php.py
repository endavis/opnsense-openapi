"""The body key, model file and item path come from the PHP first, the name second (#270, #291)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from opnsense_openapi import get_spec_path, list_available_specs
from opnsense_openapi.downloader import SourceDownloader
from opnsense_openapi.generator.openapi_generator import OpenApiGenerator
from opnsense_openapi.parser import ApiController, ApiEndpoint, ControllerParser
from opnsense_openapi.parser.body_facts import MethodFacts, follow, scan_body
from opnsense_openapi.parser.method_gate import blank_literals
from opnsense_openapi.utils import to_snake_case

BASE = "ApiMutableModelControllerBase"


def _write(root: Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def _php(namespace: str, header: str, body: str) -> str:
    return f"<?php\nnamespace {namespace};\n\n{header}\n{{\n{body}\n}}\n"


def _controller(tmp_path: Path, body: str, header: str = "") -> dict[str, ApiEndpoint]:
    """Parse ``ThingController`` with ``body`` under the model base class."""
    _write(
        tmp_path,
        "OPNsense/Base/ApiMutableModelControllerBase.php",
        _php(
            "OPNsense\\Base",
            "abstract class ApiMutableModelControllerBase extends ApiControllerBase",
            "    public function setAction()\n    {\n"
            "        $mdl->setNodes($this->request->getPost(static::$internalModelName));\n"
            "        return $this->save();\n    }\n"
            "    public function getAction()\n    {\n"
            "        $result[static::$internalModelName] = $this->getModelNodes();\n"
            "        return $result;\n    }\n",
        ),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ThingController.php",
        _php(
            "OPNsense\\Demo\\Api",
            "use OPNsense\\Base\\ApiMutableModelControllerBase;\n"
            "class ThingController extends ApiMutableModelControllerBase",
            header + "\n" + body,
        ),
    )
    controllers = {c.controller: c for c in ControllerParser().parse_directory(tmp_path)}
    return {e.name: e for e in controllers["Thing"].endpoints}


# --- the parser ------------------------------------------------------------------------


def test_defaults_state_that_nothing_came_from_the_php() -> None:
    """A hand-built endpoint carries no key: the generator falls back to the name."""
    endpoint = ApiEndpoint(name="add", method="POST", description="", parameters=[])
    assert (endpoint.body_key, endpoint.body_key_from_php) == (None, False)


def test_add_and_set_base_name_the_key(tmp_path: Path) -> None:
    eps = _controller(
        tmp_path,
        "    public function addJobAction()\n    {\n"
        '        return $this->addBase("job", "jobs.job");\n    }\n'
        "    public function setJobAction($uuid)\n    {\n"
        "        return $this->setBase('job', 'jobs.job', $uuid);\n    }\n",
    )
    for name in ("addJob", "setJob"):
        assert (eps[name].body_key, eps[name].body_key_from_php) == ("job", True)


def test_inherited_set_reads_the_model_name(tmp_path: Path) -> None:
    eps = _controller(tmp_path, "", header="    protected static $internalModelName = 'wizard';")
    assert (eps["set"].body_key, eps["set"].body_key_from_php) == ("wizard", True)


def test_inherited_set_without_a_model_name_has_no_key(tmp_path: Path) -> None:
    eps = _controller(tmp_path, "")
    assert (eps["set"].body_key, eps["set"].body_key_from_php) == (None, False)


def test_helper_of_the_class_is_followed(tmp_path: Path) -> None:
    eps = _controller(
        tmp_path,
        "    public function addRuleAction()\n    {\n        return $this->addRule();\n    }\n"
        "    private function addRule()\n    {\n"
        "        return $this->addBase('rule', 'rules.rule', ['x' => 1]);\n    }\n"
        "    public function loopAction()\n    {\n        return $this->loopB();\n    }\n"
        "    private function loopB()\n    {\n        return $this->loopAction();\n    }\n",
    )
    assert eps["addRule"].body_key == "rule"
    assert eps["loop"].body_key is None  # a call cycle ends instead of recursing


def test_parent_action_is_followed_through_parent_call(tmp_path: Path) -> None:
    eps = _controller(
        tmp_path,
        "    public function setAction()\n    {\n"
        "        $result = parent::setAction();\n        return $result;\n    }\n",
        header="    protected static $internalModelName = 'ids';",
    )
    assert eps["set"].body_key == "ids"


def test_base_call_in_a_parent_class_is_followed(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "OPNsense/Base/ApiControllerBase.php",
        _php("OPNsense\\Base", "class ApiControllerBase extends ControllerRoot", ""),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/KitBaseController.php",
        _php(
            "OPNsense\\Demo\\Api",
            "abstract class KitBaseController extends ApiControllerBase",
            "    public function addItemAction()\n    {\n"
            '        return $this->addBase("kit", "kits.kit");\n    }\n',
        ),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/KitController.php",
        _php("OPNsense\\Demo\\Api", "class KitController extends KitBaseController", ""),
    )
    kit = {c.controller: c for c in ControllerParser().parse_directory(tmp_path)}["Kit"]
    (item,) = kit.endpoints
    assert (item.body_key, item.body_key_from_php) == ("kit", True)


@pytest.mark.parametrize(
    "call",
    [
        "$this->addBase($key, 'rules.rule')",
        '$this->addBase("a$b", "rules.rule")',
        "$this->addBase()",
    ],
)
def test_a_key_that_is_not_a_literal_is_not_stated(tmp_path: Path, call: str) -> None:
    eps = _controller(
        tmp_path,
        f"    public function addItemAction()\n    {{\n        return {call};\n    }}\n",
    )
    assert (eps["addItem"].body_key, eps["addItem"].body_key_from_php) == (None, False)


def test_calls_in_comments_and_strings_are_not_calls(tmp_path: Path) -> None:
    eps = _controller(
        tmp_path,
        "    public function addItemAction()\n    {\n"
        '        // $this->addBase("ghost", "ghosts.ghost");\n'
        '        $note = \'$this->setBase("ghost", "g.g", $uuid)\';\n'
        "        return [];\n    }\n",
    )
    assert eps["addItem"].body_key is None


def test_only_the_models_own_key_counts_as_a_read(tmp_path: Path) -> None:
    eps = _controller(
        tmp_path,
        "    public function setThingAction()\n    {\n"
        '        return $this->save($this->request->getPost("thing"));\n    }\n'
        "    public function setFlatAction()\n    {\n"
        '        return $this->save($this->request->getPost("enabled"));\n    }\n'
        "    public function setFilteredAction()\n    {\n"
        '        return $this->save($this->request->getPost("thing", "int", null));\n    }\n',
        header="    protected static $internalModelName = 'thing';",
    )
    assert eps["setThing"].body_key == "thing"
    assert eps["setFlat"].body_key is None
    assert eps["setFiltered"].body_key is None


def test_declared_model_class_is_normalised(tmp_path: Path) -> None:
    for written, expected in (
        ("\\\\OPNsense\\\\Firewall\\\\DNat", "OPNsense\\Firewall\\DNat"),
        ("\\OPNsense\\Wireguard\\Server", "OPNsense\\Wireguard\\Server"),
        ("OPNsense\\Auth\\Group", "OPNsense\\Auth\\Group"),
    ):
        _controller(tmp_path, "", header=f"    protected static $internalModelClass = '{written}';")
        (controller,) = ControllerParser().parse_directory(tmp_path / "OPNsense/Demo")
        assert controller.model_class == expected


def test_single_file_parse_also_reads_the_keys(tmp_path: Path) -> None:
    path = tmp_path / "ThingController.php"
    path.write_text(
        _php(
            "OPNsense\\Demo\\Api",
            "class ThingController extends ApiControllerBase",
            "    public function addJobAction()\n    {\n"
            '        return $this->addBase("job", "j.j");\n    }\n',
        ),
        encoding="utf-8",
    )
    controller = ControllerParser().parse_controller_file(path)
    assert controller is not None
    assert controller.endpoints[0].body_key == "job"


def test_scan_body_reads_arguments_with_nested_brackets() -> None:
    raw = "{ return $this->setBase('vlan', 'vlan', $uuid, ['a' => f(1, 2)]); }"
    facts = scan_body(raw, blank_literals(raw))
    assert [(c.kind, c.key) for c in facts.calls] == [("set", "vlan")]


def test_follow_looks_up_helpers_from_the_concrete_class() -> None:
    """``$this->helper()`` finds the override in the nearest class, as PHP does."""
    caller = {"runaction": MethodFacts(own_calls=[("helper", False)])}
    parent = {"helper": MethodFacts(reads=["parent"])}
    assert follow("runaction", 0, [caller, parent]).reads == ["parent"]
    child = {"helper": MethodFacts(reads=["child"])}
    assert follow("runaction", 1, [child, {**caller, **parent}]).reads == ["child"]
    assert follow("missing", 0, [caller, parent]) == MethodFacts()


def test_follow_parent_call_starts_above_the_calling_class() -> None:
    child = {"setaction": MethodFacts(reads=["child"], own_calls=[("setaction", True)])}
    parent = {"setaction": MethodFacts(reads=["parent"])}
    assert follow("setaction", 0, [child, parent]).reads == ["child", "parent"]


# --- the generator ---------------------------------------------------------------------


def _model(root: Path, rel: str, items: str) -> None:
    _write(root, f"OPNsense/{rel}.xml", f"<model><mount>//x</mount><items>{items}</items></model>")


def _generate(tmp_path: Path, controllers: list[ApiController]) -> dict[str, Any]:
    models = tmp_path / "models"
    out = OpenApiGenerator(tmp_path / "out").generate(controllers, "0.0", models_dir=models)
    return json.loads(out.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _controller_for(
    module: str,
    name: str,
    endpoints: list[ApiEndpoint],
    model_class: str | None = None,
    base_class: str = BASE,
) -> ApiController:
    return ApiController(
        module=module,
        controller=name,
        base_class=base_class,
        endpoints=endpoints,
        model_class=model_class,
    )


def _endpoint(name: str, **facts: Any) -> ApiEndpoint:
    return ApiEndpoint(
        name=name,
        method="POST",
        description="",
        parameters=[],
        body_key_from_php=facts.get("body_key") is not None,
        **facts,
    )


def test_model_file_comes_from_the_declared_class_not_the_module(tmp_path: Path) -> None:
    """Four IPsec controllers declare Swanctl and must not get IPsec.xml (#270)."""
    models = tmp_path / "models"
    _model(models, "IPsec/IPsec", '<general type="TextField"/>')
    _model(models, "IPsec/Swanctl", '<Connections><Connection type="ArrayField"/></Connections>')
    spec = _generate(
        tmp_path,
        [
            _controller_for("IPsec", "Connections", [_endpoint("get")], "OPNsense\\IPsec\\Swanctl"),
            _controller_for("IPsec", "Pools", [_endpoint("get")], "\\OPNsense\\IPsec\\Swanctl"),
        ],
    )
    assert "OPNsenseIPsecSwanctl" in spec["components"]["schemas"]
    assert "OPNsenseIPsecIPsec" not in spec["components"]["schemas"]
    assert not [s for s in spec["components"]["schemas"] if s.endswith("Connections")]
    for path in ("/api/ipsec/connections/get", "/api/ipsec/pools/get"):
        schema = spec["paths"][path]["post"]["responses"]["200"]["content"]["application/json"]
        assert "OPNsenseIPsecSwanctl" in json.dumps(schema)


def test_declared_class_without_a_file_gets_no_model_and_no_guess(tmp_path: Path) -> None:
    models = tmp_path / "models"
    _model(models, "Demo/Thing", '<a type="TextField"/>')
    spec = _generate(
        tmp_path,
        [_controller_for("Demo", "Thing", [_endpoint("add")], "OPNsense\\Demo\\Missing")],
    )
    assert "OPNsenseDemoThing" not in spec["components"]["schemas"]
    body = spec["paths"]["/api/demo/thing/add"]["post"]["requestBody"]
    assert body["content"]["application/json"]["schema"]["additionalProperties"] is True


def test_a_class_that_cannot_name_a_file_is_ignored(tmp_path: Path) -> None:
    spec = _generate(
        tmp_path,
        [_controller_for("Demo", "Thing", [_endpoint("get")], "OPNsense\\..\\..\\etc\\passwd")],
    )
    assert set(spec["components"]["schemas"]) == {"StatusResponse", "OptionFieldObject"}


def test_undeclared_controller_uses_its_own_file_and_only_a_model_base_the_module_file(
    tmp_path: Path,
) -> None:
    models = tmp_path / "models"
    _model(models, "Demo/Demo", '<m type="TextField"/>')
    _model(models, "Demo/Own", '<o type="TextField"/>')
    spec = _generate(
        tmp_path,
        [
            _controller_for("Demo", "Own", [_endpoint("get")], base_class="ApiControllerBase"),
            _controller_for("Demo", "Svc", [_endpoint("get")], base_class="ApiControllerBase"),
            _controller_for("Demo", "Mod", [_endpoint("get")]),
        ],
    )
    schemas = spec["components"]["schemas"]
    assert "o" in schemas["OPNsenseDemoOwn"]["properties"]
    assert "OPNsenseDemoSvc" not in schemas
    assert "m" in schemas["OPNsenseDemoMod"]["properties"]


def test_body_key_comes_from_the_php_and_falls_back_to_the_controller(tmp_path: Path) -> None:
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
                    _endpoint("addJob", body_key="job"),
                    _endpoint("addOther"),
                ],
                "OPNsense\\Demo\\Thing",
            )
        ],
    )

    def body(path: str) -> dict[str, Any]:
        schema = spec["paths"][path]["post"]["requestBody"]["content"]["application/json"]["schema"]
        return schema["properties"]  # type: ignore[no-any-return]

    assert body("/api/demo/thing/addJob") == {
        "job": {"$ref": "#/components/schemas/OPNsenseDemoThing"}
    }
    assert body("/api/demo/thing/addOther") == {
        "thing": {"$ref": "#/components/schemas/OPNsenseDemoThing"}
    }


# --- the real source -------------------------------------------------------------------


def _refs(node: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref":
                found.add(value)
            else:
                found |= _refs(value)
    elif isinstance(node, list):
        for value in node:
            found |= _refs(value)
    return found


def _php_stated_keys(controllers_root: Path) -> dict[str, str]:
    """Map a published path to the key its own action passes to ``addBase``/``setBase``.

    Read with plain regular expressions over each controller file, independently of the parser.
    """
    import re

    stated: dict[str, str] = {}
    for php in sorted(controllers_root.rglob("*Controller.php")):
        text = php.read_text(encoding="utf-8")
        namespace = re.search(r"^namespace\s+OPNsense\\(\w+)\\Api;", text, re.M)
        cls = re.search(r"^class\s+(\w+)Controller\b", text, re.M)
        if not namespace or not cls:
            continue
        base = f"/api/{namespace.group(1).lower()}/{to_snake_case(cls.group(1))}"
        for action in re.finditer(r"function\s+(\w+)Action\s*\(", text):
            tail = text[action.end() :]
            end = re.search(r"\n\s*(?:public|protected|private)\s+function\s", tail)
            body = tail[: end.start()] if end else tail
            call = re.search(r"\b(?:addBase|setBase)\(\s*[\"']([^\"']+)[\"']", body)
            if call:
                stated[f"{base}/{action.group(1)}"] = call.group(1)
    return stated


@pytest.mark.requires_opnsense_source
def test_published_body_keys_match_the_php_of_the_source(tmp_path: Path) -> None:
    """Fails when a body is published under a key other than the one its action passes to
    ``addBase``/``setBase``, or under the controller's name.
    """
    available = list_available_specs()
    if not available:
        pytest.skip("No committed specs available")
    latest = available[-1]
    try:
        root = SourceDownloader().download(latest)
    except (RuntimeError, OSError) as exc:
        pytest.skip(f"Unable to materialize OPNsense source for {latest}: {exc}")
    models = root.parent.parent / "models"
    controllers = ControllerParser().parse_directory(root)
    OpenApiGenerator(tmp_path).generate(controllers, "0.0", models_dir=models)
    spec = json.loads((tmp_path / "opnsense-0.0.json").read_text(encoding="utf-8"))
    schemas = spec["components"]["schemas"]

    stated = _php_stated_keys(root)
    wrong: list[str] = []
    checked = 0
    for path, item in spec["paths"].items():
        action = "/".join(path.split("/")[:5])
        if action not in stated:
            continue
        for method, op in item.items():
            body = op.get("requestBody")
            if not body:
                continue
            properties = body["content"]["application/json"]["schema"].get("properties")
            if not properties:
                continue
            checked += 1
            if list(properties) != [stated[action]]:
                wrong.append(
                    f"{method.upper()} {path}: published {list(properties)}, PHP {stated[action]}"
                )
    assert checked > 100
    assert not wrong, "\n".join(wrong)

    # Every reference resolves, and a model-backed controller refers to its declared model.
    unresolved = sorted(r for r in _refs(spec) if r.rsplit("/", 1)[-1] not in schemas)
    assert not unresolved
    assert "OPNsenseIPsecSwanctl" in schemas
    add_job = spec["paths"]["/api/cron/settings/addJob"]["post"]["requestBody"]["content"]
    assert list(add_job["application/json"]["schema"]["properties"]) == ["job"]
    # The bundled file is refreshed separately and keeps resolving.
    assert get_spec_path(latest).exists()
