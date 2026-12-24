"""Golden-file tests for ``OpenApiGenerator.generate`` output.

Two fixed inputs are generated and compared, in full, with committed golden files:

* ``expected_parsed.json``: small PHP controllers and model XML under
  ``tests/fixtures/generator_golden/source`` go through the real ``ControllerParser`` and the
  generator. It pins the parser's output as the generator receives it: a multi-word controller,
  path parameters, ``__call`` actions, an action with no visibility keyword, inferred and
  ``isGet()``/``isPost()`` methods, body keys, query parameters, a grid search and model field
  types.
* ``expected.json``: controllers built inline in ``_controllers()`` with the model XML under
  ``tests/fixtures/generator_golden/models``. It pins the generator's name heuristics and the
  base-call paths one keyword at a time, which the PHP fixture does not repeat.

Regenerating the golden files after an intended generator or parser change::

    OPNSENSE_UPDATE_GOLDEN=1 uv run pytest tests/test_openapi_generator_golden.py

The tests then rewrite the golden files and skip, so an update never reads as a pass. An update
fails when ``CI`` or ``GITHUB_ACTIONS`` is set, so a stray variable cannot bless output there.
Review the ``git diff`` of the golden files line by line against the PHP and the generator. Never
regenerate just to make a failing test pass: a failure means the output changed, so decide
whether the code or the golden file is wrong.

Add an endpoint to ``_controllers()`` for each new heuristic keyword, so the golden file pins it,
and a PHP action under ``source`` for each new thing the parser reads.
"""

import json
import os
from pathlib import Path

import pytest

from opnsense_openapi.generator.openapi_generator import OpenApiGenerator
from opnsense_openapi.parser import ApiController, ApiEndpoint, ControllerParser

FIXTURES = Path(__file__).parent / "fixtures" / "generator_golden"
MODELS_DIR = FIXTURES / "models"
GOLDEN = FIXTURES / "expected.json"
SOURCE = FIXTURES / "source" / "app"
PARSED_GOLDEN = FIXTURES / "expected_parsed.json"
VERSION = "0.0-golden"


def _ep(
    name: str,
    method: str = "POST",
    description: str = "",
    parameters: list[str] | None = None,
    optional_parameters: list[str] | None = None,
    methods: list[str] | None = None,
    base_call: str | None = None,
    body_key: str | None = None,
    item_path: str | None = None,
    response_key: str | None = None,
) -> ApiEndpoint:
    """Build an endpoint with only the fields a case needs."""
    return ApiEndpoint(
        name=name,
        method=method,
        description=description,
        parameters=parameters or [],
        optional_parameters=optional_parameters or [],
        methods=methods or [],
        body_key=body_key,
        body_key_from_php=body_key is not None,
        base_call=base_call,
        item_path=item_path,
        response_key=response_key,
    )


def _ctrl(
    module: str,
    controller: str,
    endpoints: list[ApiEndpoint],
    model_name: str | None = None,
    base_class: str = "ApiControllerBase",
    model_class: str | None = None,
) -> ApiController:
    """Build a controller; the generator reads only these fields."""
    return ApiController(
        module=module,
        controller=controller,
        base_class=base_class,
        endpoints=endpoints,
        model_name=model_name,
        model_class=model_class,
    )


def _controllers() -> list[ApiController]:
    """Controllers covering every response-pattern branch of the generator."""
    service = _ctrl(
        "Golden",
        "ServiceController",
        [_ep(n, description=f"Do {n}") for n in ("start", "stop", "restart", "reconfigure")]
        + [_ep("status"), _ep("widgetStatus")],
    )
    diag = _ctrl(
        "Golden",
        "Diag",
        [_ep(n, "GET") for n in ("arp", "ndp", "log", "leases", "sessions", "states", "routes")]
        + [_ep("arpTable")]
        + [_ep(n) for n in ("isEnabled", "is_enabled", "stats", "info", "overview", "summary")],
    )
    ops = _ctrl(
        "Golden",
        "Ops",
        [
            _ep(n)
            for n in [
                "apply",
                "flush",
                "revert",
                "savepoint",
                "rollback",
                "upload",
                "generate",
                "kill",
                "connect",
                "disconnect",
                "export",
                "download",
                "dump",
                "rawdump",
                "providers",
                "accounts",
                "templates",
                "list",
                "aliases",
                "countries",
                "groups",
                "users",
                "categories",
            ]
        ],
    )
    plain = _ctrl(
        "Golden",
        "Plain",
        [_ep(n) for n in ["search", "find", "lookupItem"]]
        + [_ep(n) for n in ["addItem", "setItem", "delItem", "toggleItem"]]
        + [_ep("get", "GET")]
        + [_ep(n) for n in ["add", "set", "update", "remove", "del", "delete", "toggle", "setGet"]]
        + [_ep("setThing", "GET"), _ep("ping"), _ep("noDescription", description="")],
    )
    item = _ctrl(
        "Golden",
        "Item",
        [_ep(n) for n in ["list", "listAll", "search", "find", "getItem"]]
        + [_ep("get", "GET")]
        + [_ep(n) for n in ["add", "set", "update", "del", "toggle", "ping"]]
        + [_ep(n) for n in ["addItem", "setItem", "delItem", "toggleItem"]]
        + [_ep("setThing", "GET")],
        model_name="goldenwrap",
    )
    # A model base class may use the module's model file; a plain controller may not.
    settings = _ctrl(
        "Fallback",
        "Settings",
        [_ep("get", "GET"), _ep("set")],
        base_class="ApiMutableModelControllerBase",
    )
    plain_module = _ctrl("Fallback", "Other", [_ep("get", "GET"), _ep("set")])
    shared = _ctrl(
        "Golden",
        "Shared",
        [
            _ep("get", "GET"),
            _ep("set", body_key="shared"),
            _ep("addJob", base_call="add", body_key="job", item_path="jobs.job"),
            _ep("setJob", base_call="set", body_key="job", item_path="jobs.job"),
            _ep("getJob", "GET", base_call="get", response_key="job", item_path="jobs.job"),
            _ep("searchJobs", base_call="search", item_path="jobs.job"),
            _ep("addRule", base_call="add", body_key="rule", item_path="rules.rule"),
            _ep("searchRules", base_call="search", item_path="rules.rule"),
            _ep("searchSnat", base_call="search", item_path="snatrules.rule"),
            _ep("getPlain", "GET", base_call="get", response_key="plain", item_path="plain"),
            _ep("getGeneral", "GET", base_call="get", response_key="general", item_path="general"),
            _ep("searchFirst", base_call="search", item_path="a.b.c"),
            _ep("searchSecond", base_call="search", item_path="a.bC"),
            _ep("addOpaque", base_call="add", body_key="opaque", item_path="opaque"),
            _ep("addAbsent", base_call="add", body_key="absent", item_path="no.such.path"),
            _ep("searchAbsent", base_call="search", item_path="no.such.path"),
            _ep("getAbsent", "GET", base_call="get", response_key="absent", item_path="nope"),
            _ep("list", base_call="search", item_path="jobs.job"),
            _ep("setUnstated"),
        ],
        model_name="shared",
        base_class="ApiMutableModelControllerBase",
        model_class="OPNsense\\Golden\\Shared",
    )
    twin = _ctrl(
        "Golden",
        "Twin",
        [_ep("get", "GET"), _ep("searchJobs", base_call="search", item_path="jobs.job")],
        model_name="twin",
        base_class="ApiMutableModelControllerBase",
        model_class="\\OPNsense\\Golden\\Shared",
    )
    # Declares a class with no model file: the file named after the controller is not used.
    ghost = _ctrl(
        "Golden",
        "Ghost",
        [_ep("get", "GET"), _ep("set")],
        base_class="ApiMutableModelControllerBase",
        model_class="OPNsense\\Golden\\Nowhere",
    )
    broken = _ctrl("Broken", "Broken", [_ep("get", "GET")])
    params = _ctrl(
        "Golden",
        "Params",
        [
            _ep("get", "GET", parameters=["uuid"]),
            _ep("setValue", parameters=["name"]),
            _ep("fetch", "GET", parameters=["uuid", "page"], optional_parameters=["page"]),
            _ep("fetchAll", "GET", parameters=["a", "b"], optional_parameters=["a", "b"]),
            _ep("apply", methods=["POST", "GET"]),
            _ep("read", "GET", methods=["GET", "POST"]),
            _ep("updateRead", "GET", methods=["GET", "POST"]),
            _ep("ping", methods=["POST", "post"]),
            _ep("multi", methods=["POST", "post", "GET"]),
            _ep("setBoth", methods=["POST", "GET"]),
        ],
    )
    return [
        service,
        diag,
        ops,
        plain,
        item,
        settings,
        plain_module,
        shared,
        twin,
        ghost,
        broken,
        params,
    ]


def _check_golden(actual: bytes, golden: Path) -> None:
    """Compare generated bytes with a golden file, or rewrite it when asked to."""
    if os.environ.get("OPNSENSE_UPDATE_GOLDEN") == "1":
        if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
            pytest.fail("OPNSENSE_UPDATE_GOLDEN is set in CI; a golden file is never updated there")
        golden.write_bytes(actual)
        pytest.skip("golden file rewritten; review git diff")

    expected = golden.read_bytes()
    # Parsed comparison first: it gives a readable diff when the bytes differ.
    assert json.loads(actual) == json.loads(expected)
    assert actual == expected


def test_generator_output_matches_golden(tmp_path: Path) -> None:
    """The generated spec equals the committed golden file, byte for byte."""
    output = OpenApiGenerator(tmp_path / "nested" / "out").generate(
        _controllers(), VERSION, models_dir=MODELS_DIR
    )
    _check_golden(output.read_bytes(), GOLDEN)


def test_parsed_php_output_matches_golden(tmp_path: Path) -> None:
    """PHP controllers and model XML, parsed and generated, equal the committed golden file."""
    controllers = ControllerParser().parse_directory(SOURCE / "controllers" / "OPNsense")
    output = OpenApiGenerator(tmp_path / "out").generate(
        controllers, VERSION, models_dir=SOURCE / "models"
    )
    _check_golden(output.read_bytes(), PARSED_GOLDEN)


def test_update_is_refused_in_ci(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Asking for an update with ``CI`` set fails and leaves the golden file alone."""
    golden = tmp_path / "golden.json"
    golden.write_bytes(b"{}")
    monkeypatch.setenv("OPNSENSE_UPDATE_GOLDEN", "1")
    for name in ("CI", "GITHUB_ACTIONS"):
        monkeypatch.delenv("CI", raising=False)
        monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
        monkeypatch.setenv(name, "true")
        with pytest.raises(pytest.fail.Exception, match="never updated"):
            _check_golden(b'{"a": 1}', golden)
        assert golden.read_bytes() == b"{}"


def test_golden_mismatch_fails(tmp_path: Path) -> None:
    """A change in the output fails the comparison."""
    golden = tmp_path / "golden.json"
    golden.write_bytes(b'{"a": 1}')
    with pytest.raises(AssertionError):
        _check_golden(b'{"a": 2}', golden)
