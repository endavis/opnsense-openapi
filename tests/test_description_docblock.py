"""An action is described only by the docblock directly above it (#293)."""

from __future__ import annotations

from pathlib import Path

from opnsense_openapi.parser import ControllerParser


def _write(root: Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def test_action_without_a_docblock_does_not_borrow_the_previous_one(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ThingController.php",
        "<?php\nnamespace OPNsense\\Demo\\Api;\n\n/**\n * Class ThingController\n */\n"
        "class ThingController extends ApiControllerBase\n{\n"
        "    public function searchAction() { return []; }\n\n"
        "    /**\n     * Fetch one thing\n     */\n"
        "    public function getAction() { return []; }\n\n"
        "    public function setAction() { return []; }\n\n"
        "    /** Attribute above */\n    #[Route]\n"
        "    public function addAction() { return []; }\n\n"
        "    /** Abstract one */\n    abstract public function delAction();\n}\n",
    )
    controller = ControllerParser().parse_controller_file(
        tmp_path / "OPNsense/Demo/Api/ThingController.php"
    )
    assert controller is not None
    described = {e.name: e.description for e in controller.endpoints}
    assert described == {
        "search": "",
        "get": "Fetch one thing",
        "set": "",
        "add": "Attribute above",
        "del": "Abstract one",
    }
