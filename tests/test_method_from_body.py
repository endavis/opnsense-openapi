"""The HTTP method comes from the PHP body first and the action name second (#269)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from opnsense_openapi import get_spec_path, list_available_specs
from opnsense_openapi.downloader import SourceDownloader
from opnsense_openapi.generator.openapi_generator import OpenApiGenerator
from opnsense_openapi.parser import ApiEndpoint, ControllerParser
from opnsense_openapi.parser.method_gate import (
    ALL_METHODS,
    blank_literals,
    gate_of,
    methods_of,
    parse_chain,
    split_statements,
)
from opnsense_openapi.utils import to_snake_case

POST = frozenset({"POST"})
GET = frozenset({"GET"})
CHECK_POST = "$this->request->isPost()"
CHECK_GET = "$this->request->isGet()"


def _write(root: Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def _php(namespace: str, header: str, body: str) -> str:
    return f"<?php\nnamespace {namespace};\n\n{header}\n{{\n{body}\n}}\n"


def _actions(tmp_path: Path, body: str) -> dict[str, ApiEndpoint]:
    _write(
        tmp_path,
        "OPNsense/Base/ApiControllerBase.php",
        _php("OPNsense\\Base", "class ApiControllerBase extends ControllerRoot", ""),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ThingController.php",
        _php("OPNsense\\Demo\\Api", "class ThingController extends ApiControllerBase", body),
    )
    controllers = {c.controller: c for c in ControllerParser().parse_directory(tmp_path)}
    return {e.name: e for e in controllers["Thing"].endpoints}


def _gate(body: str) -> frozenset[str] | None:
    return gate_of(blank_literals("{" + body + "}"))


# --- body shapes -----------------------------------------------------------------------


def test_positive_post_gate_with_default_result_is_post() -> None:
    body = (
        "$result = ['result' => 'failed']; "
        f"if ({CHECK_POST} && $this->request->hasPost('w')) {{ $this->save(); }} return $result;"
    )
    assert _gate(body) == POST


def test_positive_get_gate_is_get() -> None:
    assert _gate(f"if ({CHECK_GET}) {{ return $this->read(); }} return null;") == GET


def test_negated_guard_leaves_the_other_method() -> None:
    assert _gate(f"if (!{CHECK_POST}) {{ return ['status' => 'error']; }} $this->work();") == POST


def test_negated_guard_with_extra_condition() -> None:
    body = f"if (!{CHECK_POST} || !$this->request->hasPost('p')) {{ return []; }} $this->work();"
    assert _gate(body) == POST


def test_guard_after_setup_call_still_gates() -> None:
    body = f"$this->throwReadOnly(); if (!{CHECK_POST}) {{ return []; }} $this->work();"
    assert _gate(body) == POST


def test_extra_work_on_post_lists_both() -> None:
    body = (
        f"$b = new Backend(); if ({CHECK_POST}) {{ $b->probe(); }} "
        "$product = json_decode($b->run('x'), true); if ($product == null) { $r = $b->fail(); } "
        "return $r;"
    )
    assert _gate(body) == ALL_METHODS


def test_accepting_both_methods_lists_both() -> None:
    assert _gate(f"if ({CHECK_GET} || {CHECK_POST}) {{ return $this->dump(); }}") == ALL_METHODS


def test_options_branch_does_not_hide_the_guard() -> None:
    body = (
        "if ($this->request->isOptions()) { return []; } "
        f"elseif (!{CHECK_POST}) {{ return $result; }} $this->work();"
    )
    assert _gate(body) == POST


def test_if_else_with_trivial_default_gates_what_follows() -> None:
    body = (
        f"if ({CHECK_POST}) {{ $this->log(); $p = $this->clean($p); }} else {{ $p = null; }} "
        "if (!empty($p)) { $this->run($p); }"
    )
    assert _gate(body) == POST


def test_literal_only_gate_is_the_whole_action() -> None:
    assert _gate(f"if ({CHECK_POST}) {{ return 1; }}") == POST


def test_http_error_response_is_a_rejection() -> None:
    body = (
        f"if ({CHECK_GET}) {{ return $this->answer(); }} "
        "$this->response->setStatusCode(400); $this->response->setContent(['s' => 400]);"
    )
    assert _gate(body) == GET


def test_no_check_states_nothing() -> None:
    assert _gate("return $this->getModel()->all();") is None
    assert _gate("") is None


def test_check_inside_comment_or_string_is_ignored() -> None:
    body = (
        f"// if ({CHECK_POST}) {{ x(); }}\n$s = 'if ({CHECK_POST}) {{ y(); }}'; return $this->go();"
    )
    assert _gate(body) is None


def test_check_that_is_not_a_condition_is_ignored() -> None:
    assert _gate(f"return {CHECK_POST};") is None


def test_gated_helper_governs_the_call() -> None:
    helpers = {"delbase": POST, "plain": None}
    body = blank_literals("{ $this->audit($x); return $this->delBase('g', $x); }")
    assert gate_of(body, helpers) == POST
    assert gate_of(blank_literals("{ return $this->plain(); }"), helpers) is None


def test_helper_limits_work_around_a_gated_block() -> None:
    body = (
        f"$names = []; if ({CHECK_POST}) {{ $this->lock(); }} "
        "$this->message($names); $r = $this->delBase('g', $u); $this->sync($names); return $r;"
    )
    assert gate_of(blank_literals("{" + body + "}"), {"delbase": POST}) == POST


# --- helpers of the module -------------------------------------------------------------


def test_blank_literals_keeps_length_quotes_and_attributes() -> None:
    text = '#[Attr] $a = \'x{y\'; // c }\n/* d } */ $b = "e\\"}";'
    blanked = blank_literals(text)
    assert len(blanked) == len(text)
    assert "#[Attr]" in blanked
    assert "}" not in blanked
    assert blanked.count("'") == 2
    assert "\n" in blanked


def test_blank_literals_unterminated_inputs() -> None:
    assert blank_literals("/* open") == " " * len("/* open")
    assert blank_literals("$a = 'open").startswith("$a = '")
    assert blank_literals("# c") == "   "


@pytest.mark.parametrize(
    ("condition", "possible", "definite"),
    [
        (CHECK_POST, POST, POST),
        (f"!{CHECK_POST}", GET, GET),
        (f"{CHECK_POST} && $x", POST, frozenset()),
        (f"{CHECK_POST} || $x", ALL_METHODS, POST),
        (f"!({CHECK_POST} && $x)", ALL_METHODS, GET),
        (f"({CHECK_GET} || {CHECK_POST}) && $x", ALL_METHODS, frozenset()),
        (f"!{CHECK_POST} or {CHECK_GET}", GET, GET),
        ("$this->request->isOptions()", frozenset(), frozenset()),
        ("$a != $b", ALL_METHODS, frozenset()),
    ],
)
def test_methods_of(condition: str, possible: frozenset[str], definite: frozenset[str]) -> None:
    assert methods_of(condition, definite=False) == possible
    assert methods_of(condition, definite=True) == definite


def test_split_statements_keeps_chains_and_closures_whole() -> None:
    inner = (
        "$a = 1; if ($x) { a(); } elseif ($y) { b(); } else { c(); } "
        "$f = function () { d(); }; do { e(); } while ($z); foreach ($l as $i) { f(); }"
    )
    assert [s.split()[0] for s in split_statements(inner)] == [
        "$a",
        "if",
        "$f",
        "do",
        "foreach",
    ]


def test_parse_chain_variants() -> None:
    assert parse_chain("$a = 1;") is None
    chain = parse_chain("if ($a) { x(); } else if ($b) { y(); } else { z(); }")
    assert chain is not None
    assert [c for c, _ in chain] == ["$a", "$b", None]
    single = parse_chain("if ($a) return 1;")
    assert single is not None
    assert single[0][0] == "$a"
    assert "return 1;" in single[0][1]


# --- parser: method, methods and method_from_php --------------------------------------


def test_save_and_blocklist_names_are_not_get(tmp_path: Path) -> None:
    eps = _actions(
        tmp_path,
        "    public function saveWidgetsAction() { return $this->go(); }\n"
        "    public function updateBlocklistAction() { return $this->go(); }\n"
        "    public function getAction() { return $this->go(); }\n"
        "    public function listItemsAction() { return $this->go(); }\n"
        "    public function carpStatusAction() { return $this->go(); }\n"
        "    public function upgradestatusAction() { return $this->go(); }\n"
        "    public function systemInformationAction() { return $this->go(); }\n"
        "    public function get_itemAction() { return $this->go(); }\n",
    )
    assert {n: e.method for n, e in eps.items()} == {
        "saveWidgets": "POST",
        "updateBlocklist": "POST",
        "get": "GET",
        "listItems": "GET",
        "carpStatus": "GET",
        "upgradestatus": "GET",
        "systemInformation": "GET",
        "get_item": "GET",
    }
    assert not any(e.method_from_php for e in eps.values())


def test_body_beats_name_and_is_recorded(tmp_path: Path) -> None:
    eps = _actions(
        tmp_path,
        "    public function saveWidgetsAction()\n    {\n"
        "        $result = ['result' => 'failed'];\n"
        "        if ($this->request->isPost() && $this->request->hasPost('w')) { $this->go(); }\n"
        "        return $result;\n    }\n"
        "    public function downloadAction()\n    {\n"
        "        if ($this->request->isGet()) { return $this->dump(); }\n    }\n"
        "    public function getThingAction()\n    {\n"
        "        if ($this->request->isPost()) { return $this->go(); }\n    }\n",
    )
    assert (eps["saveWidgets"].method, eps["saveWidgets"].methods) == ("POST", ["POST"])
    assert (eps["download"].method, eps["download"].methods) == ("GET", ["GET"])
    assert (eps["getThing"].method, eps["getThing"].methods) == ("POST", ["POST"])
    assert all(e.method_from_php for e in eps.values())


def test_both_methods_keep_the_name_primary(tmp_path: Path) -> None:
    eps = _actions(
        tmp_path,
        "    public function statusAction()\n    {\n"
        "        $b = new Backend();\n"
        "        if ($this->request->isPost()) { $b->probe(); }\n"
        "        $p = $b->run('x');\n"
        "        if ($p == null) { $r = $b->fail(); } else { $r = $b->ok($p); }\n"
        "        return $r;\n    }\n",
    )
    assert (eps["status"].method, eps["status"].methods) == ("GET", ["GET", "POST"])
    assert eps["status"].method_from_php


def test_search_without_check_keeps_both_from_the_name(tmp_path: Path) -> None:
    eps = _actions(tmp_path, "    public function searchItemAction() { return []; }")
    assert eps["searchItem"].methods == ["GET", "POST"]
    assert not eps["searchItem"].method_from_php


def test_api_endpoint_method_from_php_defaults_false() -> None:
    assert not ApiEndpoint(name="x", method="GET", description="", parameters=[]).method_from_php


def test_helper_in_the_same_file(tmp_path: Path) -> None:
    eps = _actions(
        tmp_path,
        "    protected function downloadBase()\n    {\n"
        "        if (!$this->request->isGet()) { return; }\n"
        "        return $this->dump();\n    }\n"
        "    public function downloadRulesAction() { return $this->downloadBase(); }\n",
    )
    assert eps["downloadRules"].methods == ["GET"]
    assert eps["downloadRules"].method_from_php


def test_helper_and_parent_action_from_a_parent_class(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "OPNsense/Base/ApiMutableModelControllerBase.php",
        _php(
            "OPNsense\\Base",
            "abstract class ApiMutableModelControllerBase extends ApiControllerBase",
            "    public function delBase($path, $uuids)\n    {\n"
            "        if ($this->request->isPost()) { return $this->remove($uuids); }\n"
            "        return ['status' => 'failed'];\n    }\n"
            "    public function setAction()\n    {\n"
            "        if ($this->request->isPost()) { return $this->store(); }\n"
            "        return ['result' => 'failed'];\n    }\n",
        ),
    )
    _write(
        tmp_path,
        "OPNsense/Base/ApiControllerBase.php",
        _php("OPNsense\\Base", "class ApiControllerBase extends ControllerRoot", ""),
    )
    _write(
        tmp_path,
        "OPNsense/Demo/Api/ThingController.php",
        _php(
            "OPNsense\\Demo\\Api",
            "use OPNsense\\Base\\ApiMutableModelControllerBase;\n"
            "class ThingController extends ApiMutableModelControllerBase",
            "    public function delAction($uuids)\n    {\n"
            "        $names = [];\n"
            "        if ($this->request->isPost()) { $this->lock(); }\n"
            "        $this->message($names);\n"
            "        $result = $this->delBase('group', $uuids);\n"
            "        $this->sync($names);\n"
            "        return $result;\n    }\n"
            "    public function setItemAction($id)\n    {\n"
            "        $result = parent::setAction();\n"
            "        $this->after($result);\n"
            "        return $result;\n    }\n"
            "    public function fetchRulesAction() { return $this->delBase('a', 'b'); }\n",
        ),
    )
    thing = {c.controller: c for c in ControllerParser().parse_directory(tmp_path)}["Thing"]
    eps = {e.name: e for e in thing.endpoints}
    assert eps["del"].methods == ["POST"]
    assert eps["setItem"].methods == ["POST"]
    # The helper's check outranks the GET-like name.
    assert (eps["fetchRules"].method, eps["fetchRules"].methods) == ("POST", ["POST"])
    assert all(eps[n].method_from_php for n in ("del", "setItem", "fetchRules"))


# --- the real source -------------------------------------------------------------------

_ISSUE_POST_ONLY = {
    "/api/core/dashboard/saveWidgets",
    "/api/core/system/dismissStatus",
    "/api/unbound/settings/updateBlocklist",
    "/api/unbound/diagnostics/testBlocklist",
    "/api/diagnostics/interface/carpStatus/{status}",
}
_ISSUE_GET_ONLY = {
    "/api/auth/user/download",
    "/api/diagnostics/dns/reverseLookup",
    "/api/diagnostics/firewall/log",
    "/api/diagnostics/firewall/stats",
    "/api/diagnostics/networkinsight/timeserie",
    "/api/diagnostics/networkinsight/top",
    "/api/dnsmasq/settings/downloadHosts",
    "/api/firewall/category/download",
    "/api/firewall/migration/downloadRules",
    "/api/firewall/migration/downloadOutbound",
    "/api/kea/dhcpv4/downloadReservations",
    "/api/kea/dhcpv6/downloadReservations",
    "/api/trafficshaper/service/statistics",
    "/api/trafficshaper/settings/downloadPipes",
    "/api/trafficshaper/settings/downloadQueues",
    "/api/unbound/settings/downloadHostOverrides",
}


@pytest.mark.requires_opnsense_source
def test_published_methods_match_the_method_gate_of_the_source(tmp_path: Path) -> None:
    """Fails when a path is published with a method its action does not act on.

    The spec is generated from the latest committed version's source (the bundled file is
    refreshed separately), then every action whose PHP states its method is compared to
    the operations published for it.
    """
    available = list_available_specs()
    if not available:
        pytest.skip("No committed specs available")
    latest = available[-1]
    try:
        root = SourceDownloader().download(latest)
    except (RuntimeError, OSError) as exc:
        pytest.skip(f"Unable to materialize OPNsense source for {latest}: {exc}")
    controllers = ControllerParser().parse_directory(root)
    OpenApiGenerator(tmp_path).generate(controllers, "0.0", models_dir=None)
    spec = json.loads((tmp_path / "opnsense-0.0.json").read_text(encoding="utf-8"))

    contradictions: list[str] = []
    stated = 0
    for ctrl in controllers:
        base = f"/api/{ctrl.module.lower()}/{to_snake_case(ctrl.controller)}"
        for ep in ctrl.endpoints:
            if not ep.method_from_php:
                continue
            stated += 1
            required = ep.parameters[: len(ep.parameters) - len(ep.optional_parameters)]
            path = f"{base}/{ep.name}" + "".join(f"/{{{n}}}" for n in required)
            published = sorted(m.upper() for m in spec["paths"][path])
            if published != sorted(ep.methods):
                contradictions.append(f"{path}: published {published}, PHP acts on {ep.methods}")
    assert stated > 100
    assert not contradictions, "\n".join(contradictions)

    for path in _ISSUE_POST_ONLY:
        assert list(spec["paths"][path]) == ["post"], path
    for path in _ISSUE_GET_ONLY:
        assert list(spec["paths"][path]) == ["get"], path
    assert sorted(spec["paths"]["/api/core/firmware/status"]) == ["get", "post"]
    # Bundled spec paths still resolve (the file is regenerated separately).
    assert get_spec_path(latest).exists()
