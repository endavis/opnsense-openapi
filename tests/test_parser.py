"""Tests for PHP controller parser."""

from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from opnsense_openapi.parser import ApiController, ApiEndpoint, ControllerParser
from opnsense_openapi.utils import to_snake_case


@pytest.fixture
def sample_controller() -> str:
    """Sample PHP controller content for testing."""
    return """<?php
namespace OPNsense\\Firewall\\Api;

use OPNsense\\Base\\ApiControllerBase;

/**
 * Class AliasUtilController
 */
class AliasUtilController extends ApiControllerBase
{
    /**
     * Find aliases
     * @return array
     */
    public function findAliasAction()
    {
        return $this->searchBase("alias", $this->request->getPost());
    }

    /**
     * Add new alias
     * @param string $uuid
     * @return array
     */
    public function addAction($uuid)
    {
        return $this->addBase("alias", $uuid);
    }

    /**
     * Update alias settings
     * @return array
     */
    public function setAction()
    {
        return $this->setBase("alias");
    }

    /**
     * Get alias
     * @param string $uuid
     * @return array
     */
    public function getAction($uuid)
    {
        return $this->getBase("alias", "field", $uuid);
    }
}
"""


def test_parse_controller_basic(sample_controller: str) -> None:
    """Test parsing a basic controller file."""
    parser = ControllerParser()

    with TemporaryDirectory() as tmpdir:
        # Create temporary controller file
        api_dir = Path(tmpdir) / "Api"
        api_dir.mkdir()
        controller_file = api_dir / "AliasUtilController.php"
        controller_file.write_text(sample_controller)

        # Parse the controller
        controller = parser.parse_controller_file(controller_file)

        assert controller is not None
        assert controller.module == "Firewall"
        assert controller.controller == "AliasUtil"
        assert controller.base_class == "ApiControllerBase"
        assert len(controller.endpoints) == 4


def test_parse_endpoints(sample_controller: str) -> None:
    """Test parsing endpoint methods from controller."""
    parser = ControllerParser()

    with TemporaryDirectory() as tmpdir:
        api_dir = Path(tmpdir) / "Api"
        api_dir.mkdir()
        controller_file = api_dir / "AliasUtilController.php"
        controller_file.write_text(sample_controller)

        controller = parser.parse_controller_file(controller_file)

        assert controller is not None

        # Check findAlias endpoint
        find_endpoint = next(e for e in controller.endpoints if e.name == "findAlias")
        assert find_endpoint.method == "POST"
        assert find_endpoint.description == "Find aliases"
        assert find_endpoint.parameters == []

        # Check add endpoint
        add_endpoint = next(e for e in controller.endpoints if e.name == "add")
        assert add_endpoint.method == "POST"
        assert add_endpoint.description == "Add new alias"
        assert add_endpoint.parameters == ["uuid"]

        # Check set endpoint
        set_endpoint = next(e for e in controller.endpoints if e.name == "set")
        assert set_endpoint.method == "POST"
        assert set_endpoint.description == "Update alias settings"

        # Check get endpoint
        get_endpoint = next(e for e in controller.endpoints if e.name == "get")
        assert get_endpoint.method == "GET"
        assert get_endpoint.description == "Get alias"


def test_parse_directory() -> None:
    """Test parsing multiple controllers in a directory."""
    parser = ControllerParser()

    with TemporaryDirectory() as tmpdir:
        # Create multiple controller files
        firewall_api = Path(tmpdir) / "Firewall" / "Api"
        firewall_api.mkdir(parents=True)

        (firewall_api / "TestController.php").write_text(
            """<?php
namespace OPNsense\\Firewall\\Api;
use OPNsense\\Base\\ApiControllerBase;

class TestController extends ApiControllerBase
{
    public function getAction() {}
}
"""
        )

        system_api = Path(tmpdir) / "System" / "Api"
        system_api.mkdir(parents=True)

        (system_api / "InfoController.php").write_text(
            """<?php
namespace OPNsense\\System\\Api;
use OPNsense\\Base\\ApiControllerBase;

class InfoController extends ApiControllerBase
{
    public function versionAction() {}
}
"""
        )

        controllers = parser.parse_directory(Path(tmpdir))

        assert len(controllers) == 2
        modules = {c.module for c in controllers}
        assert modules == {"Firewall", "System"}


def test_parse_directory_returns_controllers_in_path_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Controllers come back in sorted path order, whatever order rglob yields (#138)."""
    for module in ("Alpha", "Beta", "Gamma"):
        api_dir = tmp_path / module / "Api"
        api_dir.mkdir(parents=True)
        (api_dir / "ItemController.php").write_text(
            f"""<?php
namespace OPNsense\\{module}\\Api;
use OPNsense\\Base\\ApiControllerBase;

class ItemController extends ApiControllerBase
{{
    public function getAction() {{}}
}}
"""
        )

    real_rglob = Path.rglob

    def reversed_rglob(self: Path, pattern: str) -> list[Path]:
        # Simulate a filesystem that lists entries in reverse order.
        return sorted(real_rglob(self, pattern), reverse=True)

    monkeypatch.setattr(Path, "rglob", reversed_rglob)

    controllers = ControllerParser().parse_directory(tmp_path)

    assert [c.module for c in controllers] == ["Alpha", "Beta", "Gamma"]


def test_to_snake_case() -> None:
    """Test snake_case conversion."""
    assert to_snake_case("findAlias") == "find_alias"
    assert to_snake_case("AliasUtil") == "alias_util"
    assert to_snake_case("get") == "get"
    assert to_snake_case("setItem") == "set_item"


def test_validate_version() -> None:
    """Test version validation."""
    from opnsense_openapi.utils import validate_version

    # Valid versions
    assert validate_version("24.7")
    assert validate_version("24.7.1")
    assert validate_version("v24.7")
    assert validate_version("25.1.10")

    # Invalid versions
    assert not validate_version("invalid")
    assert not validate_version("24")
    assert not validate_version("24.7.1.2")


def test_to_class_name() -> None:
    """Test snake_case to PascalCase conversion."""
    from opnsense_openapi.utils import to_class_name

    assert to_class_name("firewall_alias") == "FirewallAlias"
    assert to_class_name("test") == "Test"
    assert to_class_name("api_controller_base") == "ApiControllerBase"


def test_parse_controller_nonexistent_file() -> None:
    """Test parsing nonexistent controller file."""
    parser = ControllerParser()

    nonexistent = Path("/nonexistent/Controller.php")
    controller = parser.parse_controller_file(nonexistent)

    assert controller is None


def test_parse_controller_non_controller_file() -> None:
    """Test parsing non-controller PHP file."""
    parser = ControllerParser()

    with TemporaryDirectory() as tmpdir:
        # Create a PHP file that doesn't end with Controller.php
        php_file = Path(tmpdir) / "Api" / "Helper.php"
        php_file.parent.mkdir(parents=True)
        php_file.write_text(
            """<?php
namespace OPNsense\\Firewall\\Api;

class Helper
{
    public function helpAction() {}
}
"""
        )

        controller = parser.parse_controller_file(php_file)
        assert controller is None


def test_parse_controller_no_namespace() -> None:
    """Test parsing controller without namespace."""
    parser = ControllerParser()

    with TemporaryDirectory() as tmpdir:
        api_dir = Path(tmpdir) / "Api"
        api_dir.mkdir()
        controller_file = api_dir / "TestController.php"
        controller_file.write_text(
            """<?php
// Missing namespace

class TestController extends ApiControllerBase
{
    public function getAction() {}
}
"""
        )

        controller = parser.parse_controller_file(controller_file)
        assert controller is None


def test_parse_controller_no_class() -> None:
    """Test parsing controller without class definition."""
    parser = ControllerParser()

    with TemporaryDirectory() as tmpdir:
        api_dir = Path(tmpdir) / "Api"
        api_dir.mkdir()
        controller_file = api_dir / "TestController.php"
        controller_file.write_text(
            """<?php
namespace OPNsense\\Test\\Api;

// Missing class definition
function someFunction() {}
"""
        )

        controller = parser.parse_controller_file(controller_file)
        assert controller is None


def _endpoints_for(php_signature: str) -> list[ApiEndpoint]:
    """Parse a one-action controller with the given signature text."""
    content = (
        "<?php\nnamespace OPNsense\\Test\\Api;\n"
        "class DemoController extends ApiControllerBase\n{\n"
        f"    public function fooAction({php_signature})\n    {{}}\n}}\n"
    )
    return ControllerParser()._extract_endpoints(content)


def test_required_parameter() -> None:
    (ep,) = _endpoints_for("$pkg_name")
    assert ep.parameters == ["pkg_name"]
    assert ep.optional_parameters == []


def test_defaulted_parameter_is_optional() -> None:
    (ep,) = _endpoints_for("$uuid = null")
    assert ep.parameters == ["uuid"]
    assert ep.optional_parameters == ["uuid"]


def test_trailing_optional_only() -> None:
    (ep,) = _endpoints_for("$uuid, $enabled = null")
    assert ep.parameters == ["uuid", "enabled"]
    assert ep.optional_parameters == ["enabled"]


def test_default_before_required_is_not_optional() -> None:
    (ep,) = _endpoints_for("$a = null, $b")
    assert ep.parameters == ["a", "b"]
    assert ep.optional_parameters == []


def test_typed_default_parameter() -> None:
    (ep,) = _endpoints_for("string $type = 'secret'")
    assert ep.parameters == ["type"]
    assert ep.optional_parameters == ["type"]


def test_default_literal_containing_comma() -> None:
    (ep,) = _endpoints_for("$a = 'x,y', $b = 0")
    assert ep.parameters == ["a", "b"]
    assert ep.optional_parameters == ["a", "b"]


def test_multiline_signature() -> None:
    (ep,) = _endpoints_for("\n        $a = '',\n        $b = 0,\n        $c = -1\n    ")
    assert ep.parameters == ["a", "b", "c"]
    assert ep.optional_parameters == ["a", "b", "c"]


# --- Inheritance resolution (#171) ---------------------------------------------------------


def _write(root: Path, rel: str, body: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def _php(namespace: str, header: str, body: str = "") -> str:
    return f"<?php\nnamespace {namespace};\n\n{header}\n{{\n{body}\n}}\n"


@pytest.fixture
def inheritance_tree(tmp_path: Path) -> Path:
    """A synthetic controllers tree with Base classes, an abstract Api parent and subclasses."""
    _write(
        tmp_path,
        "OPNsense/Base/ApiControllerBase.php",
        _php("OPNsense\\Base", "class ApiControllerBase extends ControllerRoot"),
    )
    _write(
        tmp_path,
        "OPNsense/Base/ApiMutableModelControllerBase.php",
        _php(
            "OPNsense\\Base",
            "abstract class ApiMutableModelControllerBase extends ApiControllerBase",
            "    public function getAction() {}\n"
            "    public function setAction() {}\n"
            "    protected function searchBase() {}\n",
        ),
    )
    _write(
        tmp_path,
        "OPNsense/Base/ApiMutableServiceControllerBase.php",
        _php(
            "OPNsense\\Base",
            "abstract class ApiMutableServiceControllerBase extends ApiControllerBase",
            "    public function reconfigureAction() {}\n    public function statusAction() {}\n",
        ),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ThingBaseController.php",
        _php(
            "OPNsense\\Demo\\Api",
            "abstract class ThingBaseController extends ApiMutableModelControllerBase",
            "    protected static $internalModelName = 'thing';\n"
            "    public function applyAction() {}\n",
        ),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ThingController.php",
        _php(
            "OPNsense\\Demo\\Api",
            "class ThingController extends ThingBaseController",
            "    public function searchRuleAction() {}\n"
            "    public function getAction($uuid = null) {}\n",
        ),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ServiceController.php",
        _php(
            "OPNsense\\Demo\\Api", "class ServiceController extends ApiMutableServiceControllerBase"
        ),
    )
    return tmp_path


def _by_name(controllers: list[ApiController]) -> dict[str, ApiController]:
    return {c.controller: c for c in controllers}


def test_inherited_actions_all_from_parent(inheritance_tree: Path) -> None:
    controllers = _by_name(ControllerParser().parse_directory(inheritance_tree))
    assert [e.name for e in controllers["Service"].endpoints] == ["reconfigure", "status"]


def test_inherited_actions_order_override_and_protected(inheritance_tree: Path) -> None:
    thing = _by_name(ControllerParser().parse_directory(inheritance_tree))["Thing"]
    assert [e.name for e in thing.endpoints] == ["searchRule", "get", "apply", "set"]
    endpoints = {e.name: e for e in thing.endpoints}
    assert endpoints["get"].parameters == ["uuid"]
    assert endpoints["get"].optional_parameters == ["uuid"]
    assert endpoints["set"].parameters == []
    assert "searchBase" not in endpoints


def test_model_name_inherited_and_own_kept(inheritance_tree: Path) -> None:
    _write(
        inheritance_tree,
        "OPNsense/Demo/Api/OwnController.php",
        _php(
            "OPNsense\\Demo\\Api",
            "class OwnController extends ThingBaseController",
            "    protected static $internalModelName = 'own';\n",
        ),
    )
    controllers = _by_name(ControllerParser().parse_directory(inheritance_tree))
    assert controllers["Thing"].model_name == "thing"
    assert controllers["Own"].model_name == "own"


def test_abstract_and_base_classes_not_returned(inheritance_tree: Path) -> None:
    controllers = ControllerParser().parse_directory(inheritance_tree)
    assert sorted(c.controller for c in controllers) == ["Service", "Thing"]


def test_parse_controller_file_reports_abstract_and_any_parent(inheritance_tree: Path) -> None:
    parser = ControllerParser()
    base = parser.parse_controller_file(
        inheritance_tree / "OPNsense/Demo/Api/ThingBaseController.php"
    )
    assert base is not None
    assert base.is_abstract is True
    assert base.namespace == "OPNsense\\Demo\\Api"
    thing = parser.parse_controller_file(inheritance_tree / "OPNsense/Demo/Api/ThingController.php")
    assert thing is not None
    assert thing.is_abstract is False
    assert thing.base_class == "ThingBaseController"


def test_unresolved_parent_logs_once(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    for name in ("AController", "BController"):
        _write(
            tmp_path,
            f"OPNsense/Demo/Api/{name}.php",
            _php(
                "OPNsense\\Demo\\Api",
                f"class {name} extends MissingBase",
                "    public function ownAction() {}\n",
            ),
        )
    with caplog.at_level("WARNING"):
        controllers = ControllerParser().parse_directory(tmp_path)
    assert [[e.name for e in c.endpoints] for c in controllers] == [["own"], ["own"]]
    warnings = [r for r in caplog.records if "MissingBase" in r.getMessage()]
    assert len(warnings) == 1


def test_resolution_through_use_import_and_fqn(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "OPNsense/Base/XBase.php",
        _php("OPNsense\\Base", "abstract class XBase", "    public function xAction() {}\n"),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ViaUseController.php",
        "<?php\nnamespace OPNsense\\Demo\\Api;\nuse OPNsense\\Base\\XBase;\n\n"
        "class ViaUseController extends XBase\n{\n}\n",
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ViaFqnController.php",
        _php("OPNsense\\Demo\\Api", "class ViaFqnController extends \\OPNsense\\Base\\XBase"),
    )
    controllers = _by_name(ControllerParser().parse_directory(tmp_path))
    assert [e.name for e in controllers["ViaUse"].endpoints] == ["x"]
    assert [e.name for e in controllers["ViaFqn"].endpoints] == ["x"]


def test_extends_cycle_terminates(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "OPNsense/Demo/Api/AController.php",
        _php(
            "OPNsense\\Demo\\Api",
            "class AController extends BController",
            "    public function aAction() {}",
        ),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/BController.php",
        _php(
            "OPNsense\\Demo\\Api",
            "class BController extends AController",
            "    public function bAction() {}",
        ),
    )
    controllers = _by_name(ControllerParser().parse_directory(tmp_path))
    assert [e.name for e in controllers["A"].endpoints] == ["a", "b"]


# === HTTP methods of search/find actions (#172) ===


def _methods(tmp_path: Path, body: str) -> dict[str, ApiEndpoint]:
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ThingController.php",
        _php("OPNsense\\Demo\\Api", "class ThingController extends ApiControllerBase", body),
    )
    controllers = _by_name(ControllerParser().parse_directory(tmp_path))
    return {e.name: e for e in controllers["Thing"].endpoints}


def test_ungated_search_is_get_and_post(tmp_path: Path) -> None:
    eps = _methods(tmp_path, "    public function searchItemAction() { return []; }")
    assert eps["searchItem"].methods == ["GET", "POST"]
    assert eps["searchItem"].method == "POST"


def test_gated_search_and_find_are_post_only(tmp_path: Path) -> None:
    eps = _methods(
        tmp_path,
        "    public function searchItemAction()\n    {\n"
        "        if ($this->request->isPost()) { return 1; }\n    }\n"
        "    public function findReferencesAction()\n    {\n"
        "        if ($this->request->isPost()) { return 1; }\n    }\n",
    )
    assert eps["searchItem"].methods == ["POST"]
    assert eps["findReferences"].methods == ["POST"]
    assert eps["searchItem"].method == "POST"


def test_ispost_in_other_action_does_not_gate(tmp_path: Path) -> None:
    eps = _methods(
        tmp_path,
        "    public function searchItemAction()\n    {\n"
        "        if (true) { $x = ['a' => ['b']]; }\n        return $x;\n    }\n"
        "    public function setAction()\n    {\n"
        "        if ($this->request->isPost()) { return 1; }\n    }\n",
    )
    assert eps["searchItem"].methods == ["GET", "POST"]


def test_abstract_search_does_not_pick_up_next_body(tmp_path: Path) -> None:
    eps = _methods(
        tmp_path,
        "    abstract public function searchFooAction();\n"
        "    public function setAction()\n    {\n"
        "        if ($this->request->isPost()) { return 1; }\n    }\n",
    )
    assert eps["searchFoo"].methods == ["GET", "POST"]


def test_non_search_actions_keep_name_based_method(tmp_path: Path) -> None:
    eps = _methods(
        tmp_path,
        "    public function getAction() { return $this->request->isPost(); }\n"
        "    public function setAction() { return $this->request->isPost(); }\n",
    )
    assert eps["get"].methods == ["GET"]
    assert eps["set"].methods == ["POST"]


def test_inherited_search_keeps_declaring_body(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "OPNsense/Demo/Api/BaseController.php",
        _php(
            "OPNsense\\Demo\\Api",
            "abstract class BaseController extends ApiControllerBase",
            "    public function searchAction() { return []; }\n"
            "    public function searchOtherAction() { return []; }\n",
        ),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ChildController.php",
        _php(
            "OPNsense\\Demo\\Api",
            "class ChildController extends BaseController",
            "    public function searchOtherAction()\n    {\n"
            "        if ($this->request->isPost()) { return 1; }\n    }\n",
        ),
    )
    child = _by_name(ControllerParser().parse_directory(tmp_path))["Child"]
    eps = {e.name: e for e in child.endpoints}
    assert eps["search"].methods == ["GET", "POST"]
    assert eps["searchOther"].methods == ["POST"]


def test_api_endpoint_methods_default() -> None:
    ep = ApiEndpoint(name="x", method="GET", description="", parameters=[])
    assert ep.methods == ["GET"]


def test_to_controller_returns_none_when_class_has_no_parent() -> None:
    """A class in an Api namespace with no parent is not a controller."""
    from opnsense_openapi.parser.controller_parser import _ClassInfo

    info = _ClassInfo(
        path=Path("FooController.php"),
        fqn="OPNsense\\Core\\Api\\FooController",
        name="FooController",
        namespace="OPNsense\\Core\\Api",
        is_abstract=False,
        extends=None,
        uses={},
        endpoints=[],
        model_class=None,
        model_name=None,
    )
    assert ControllerParser()._to_controller(info, [], None, None) is None


def test_to_controller_returns_none_for_non_api_namespace() -> None:
    """A class outside an ``OPNsense\\<Module>\\Api`` namespace is not a controller."""
    from opnsense_openapi.parser.controller_parser import _ClassInfo

    info = _ClassInfo(
        path=Path("FooController.php"),
        fqn="OPNsense\\Core\\FooController",
        name="FooController",
        namespace="OPNsense\\Core",
        is_abstract=False,
        extends="ApiControllerBase",
        uses={},
        endpoints=[],
        model_class=None,
        model_name=None,
    )
    assert ControllerParser()._to_controller(info, [], None, None) is None


# --- Mutation-survivor coverage (#242) ------------------------------------------------------


def _api_controller(root: Path, name: str, header_extends: str, body: str = "") -> Path:
    return _write(
        root,
        f"OPNsense/Demo/Api/{name}.php",
        _php("OPNsense\\Demo\\Api", f"class {name} extends {header_extends}", body),
    )


_MODEL_BODY = (
    "    protected static $internalModelClass = 'OPNsense\\Demo\\Thing';\n"
    "    protected static $internalModelName = 'thing';\n"
)


def test_parse_controller_file_reports_model_class_and_name(tmp_path: Path) -> None:
    path = _api_controller(tmp_path, "ThingController", "ApiControllerBase", _MODEL_BODY)
    controller = ControllerParser().parse_controller_file(path)
    assert controller is not None
    assert controller.model_class == "OPNsense\\Demo\\Thing"
    assert controller.model_name == "thing"


def test_parse_controller_file_without_model_has_none(tmp_path: Path) -> None:
    path = _api_controller(tmp_path, "ThingController", "ApiControllerBase")
    controller = ControllerParser().parse_controller_file(path)
    assert controller is not None
    assert controller.model_class is None
    assert controller.model_name is None


def test_base_class_is_short_name_for_fqn_extends(tmp_path: Path) -> None:
    path = _api_controller(tmp_path, "ThingController", "\\OPNsense\\Base\\ApiControllerBase")
    controller = ControllerParser().parse_controller_file(path)
    assert controller is not None
    assert controller.base_class == "ApiControllerBase"


def test_parse_directory_reports_own_and_inherited_model(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "OPNsense/Base/ModelBase.php",
        _php("OPNsense\\Base", "abstract class ModelBase", _MODEL_BODY),
    )
    _api_controller(tmp_path, "OwnController", "ModelBase", _MODEL_BODY.replace("thing", "own"))
    _api_controller(tmp_path, "InheritController", "ModelBase")
    _api_controller(tmp_path, "NoneController", "Missing")
    controllers = _by_name(ControllerParser().parse_directory(tmp_path))
    assert controllers["Own"].model_name == "own"
    assert controllers["Own"].model_class == "OPNsense\\Demo\\Thing"
    assert controllers["Inherit"].model_name == "thing"
    assert controllers["Inherit"].model_class == "OPNsense\\Demo\\Thing"
    assert controllers["None"].model_class is None
    assert controllers["None"].model_name is None


def test_use_import_wins_over_base_namespace_fallback(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "OPNsense/Other/XBase.php",
        _php("OPNsense\\Other", "abstract class XBase", "    public function otherAction() {}\n"),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ViaUseController.php",
        "<?php\nnamespace OPNsense\\Demo\\Api;\nuse OPNsense\\Other\\XBase;\n\n"
        "class ViaUseController extends XBase\n{\n}\n",
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ViaAliasController.php",
        "<?php\nnamespace OPNsense\\Demo\\Api;\nuse OPNsense\\Other\\XBase as Aliased;\n\n"
        "class ViaAliasController extends Aliased\n{\n}\n",
    )
    controllers = _by_name(ControllerParser().parse_directory(tmp_path))
    assert [e.name for e in controllers["ViaUse"].endpoints] == ["other"]
    assert [e.name for e in controllers["ViaAlias"].endpoints] == ["other"]


def test_fqn_parent_keeps_leading_x_in_namespace(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "XDemo/XBase.php",
        _php("XDemo", "abstract class XBase", "    public function xAction() {}\n"),
    )
    _api_controller(tmp_path, "FqnController", "\\XDemo\\XBase")
    controllers = _by_name(ControllerParser().parse_directory(tmp_path))
    assert [e.name for e in controllers["Fqn"].endpoints] == ["x"]


def test_unresolved_parent_warning_text_names_import_and_child(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _write(
        tmp_path,
        "OPNsense/Demo/Api/AController.php",
        "<?php\nnamespace OPNsense\\Demo\\Api;\nuse OPNsense\\Other\\MissingBase;\n\n"
        "class AController extends MissingBase\n{\n}\n",
    )
    with caplog.at_level("WARNING"):
        ControllerParser().parse_directory(tmp_path)
    assert [r.getMessage() for r in caplog.records] == [
        "Parent class OPNsense\\Other\\MissingBase of OPNsense\\Demo\\Api\\AController "
        "not found; inherited actions are missing"
    ]


def test_gated_search_with_get_like_name_is_post(tmp_path: Path) -> None:
    path = _api_controller(
        tmp_path,
        "ThingController",
        "ApiControllerBase",
        "    public function searchStatusAction()\n"
        "    {\n        if ($this->request->isPost()) { return 1; }\n    }\n",
    )
    controller = ControllerParser().parse_controller_file(path)
    assert controller is not None
    endpoint = controller.endpoints[0]
    assert endpoint.method == "POST"
    assert endpoint.methods == ["POST"]


def test_gated_search_without_semicolons_is_post_only(tmp_path: Path) -> None:
    path = _api_controller(
        tmp_path,
        "ThingController",
        "ApiControllerBase",
        "    public function searchAction() { if ($this->request->isPost()) { } }\n",
    )
    controller = ControllerParser().parse_controller_file(path)
    assert controller is not None
    assert controller.endpoints[0].methods == ["POST"]


def test_ispost_after_nested_block_still_gates(tmp_path: Path) -> None:
    path = _api_controller(
        tmp_path,
        "ThingController",
        "ApiControllerBase",
        "    public function searchAction()\n"
        "    {\n        if ($a) { $b = 1; }\n        if ($this->request->isPost()) { }\n    }\n",
    )
    controller = ControllerParser().parse_controller_file(path)
    assert controller is not None
    assert controller.endpoints[0].methods == ["POST"]


def test_extract_method_body_exact_slices() -> None:
    parser = ControllerParser()
    content = "function a() { if (x) { y(); } z(); } tail"
    assert parser._extract_method_body(content, 0) == "{ if (x) { y(); } z(); }"
    assert parser._extract_method_body("function a();", 0) == ""
    assert parser._extract_method_body("function a()", 0) == ""
    assert parser._extract_method_body("function a() { }", 0) == "{ }"
    assert parser._extract_method_body("function a() { x(", 0) == "{ x("


@pytest.mark.parametrize(
    "action", ["list", "export", "show", "fetch", "info", "overview", "status"]
)
def test_get_keyword_alone_makes_get_endpoint(tmp_path: Path, action: str) -> None:
    path = _api_controller(
        tmp_path,
        "ThingController",
        "ApiControllerBase",
        f"    public function {action}Action() {{}}\n",
    )
    controller = ControllerParser().parse_controller_file(path)
    assert controller is not None
    assert controller.endpoints[0].method == "GET"


def test_non_get_name_defaults_to_post(tmp_path: Path) -> None:
    path = _api_controller(
        tmp_path, "ThingController", "ApiControllerBase", "    public function applyAction() {}\n"
    )
    controller = ControllerParser().parse_controller_file(path)
    assert controller is not None
    assert controller.endpoints[0].method == "POST"


def test_description_without_docblock_is_empty(tmp_path: Path) -> None:
    path = _api_controller(
        tmp_path, "ThingController", "ApiControllerBase", "    public function applyAction() {}\n"
    )
    controller = ControllerParser().parse_controller_file(path)
    assert controller is not None
    assert controller.endpoints[0].description == ""


def test_description_only_tags_is_empty() -> None:
    content = "/**\n * @return array\n */\npublic function applyAction() {}"
    assert ControllerParser()._extract_description(content, "applyAction") == ""


def test_description_missing_method_is_empty() -> None:
    assert ControllerParser()._extract_description("<?php", "applyAction") == ""


def test_description_keeps_leading_x_and_skips_tags_and_blank_lines() -> None:
    parser = ControllerParser()
    inline = "/** Xylophone sounds */\npublic function applyAction() {}"
    assert parser._extract_description(inline, "applyAction") == "Xylophone sounds"
    multi = "/**\n *\n * @deprecated\n * Real text\n */\npublic function applyAction() {}"
    assert parser._extract_description(multi, "applyAction") == "Real text"


def test_parse_directory_skips_without_stopping(tmp_path: Path) -> None:
    # Sorted first: an abstract class, a non-Controller file name, a non-Controller class name.
    _write(
        tmp_path,
        "OPNsense/Demo/Api/AAbstractController.php",
        _php("OPNsense\\Demo\\Api", "abstract class AAbstractController extends ApiControllerBase"),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/BHelper.php",
        _php("OPNsense\\Demo\\Api", "class BHelperController extends ApiControllerBase"),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/CThingController.php",
        _php("OPNsense\\Demo\\Api", "class CThing extends ApiControllerBase"),
    )
    _api_controller(tmp_path, "ZRealController", "ApiControllerBase")
    controllers = ControllerParser().parse_directory(tmp_path)
    assert [c.controller for c in controllers] == ["ZReal"]


def test_global_namespace_use_import_is_indexed(tmp_path: Path) -> None:
    """``use Foo;`` has no backslash; the import maps its own short name."""
    _write(tmp_path, "Foo.php", "<?php\nnamespace Lib;\n\nabstract class Foo\n{\n}\n")
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ThingController.php",
        "<?php\nnamespace OPNsense\\Demo\\Api;\nuse Foo;\n\n"
        "class ThingController extends Foo\n{\n    public function applyAction() {}\n}\n",
    )
    controllers = ControllerParser().parse_directory(tmp_path)
    assert [e.name for c in controllers for e in c.endpoints] == ["apply"]
