"""Golden-file test for ``OpenApiGenerator.generate`` output.

One fixed set of controllers and model XML is generated and compared, in full, with the
committed ``tests/fixtures/generator_golden/expected.json``. The controllers are built inline in
``_controllers()``; the model XML lives under ``tests/fixtures/generator_golden/models``.

Regenerating the golden file after an intended generator change::

    OPNSENSE_UPDATE_GOLDEN=1 uv run pytest tests/test_openapi_generator_golden.py

The test then rewrites ``expected.json`` and skips, so an update never reads as a pass. Review
the ``git diff`` of ``expected.json`` line by line against the generator. Never regenerate just to
make a failing test pass: a failure means the output changed, so decide whether the code or the
golden file is wrong.

Add an endpoint to ``_controllers()`` for each new heuristic keyword, so the golden file pins it.
"""

import json
import os
from pathlib import Path

import pytest

from opnsense_openapi.generator.openapi_generator import OpenApiGenerator
from opnsense_openapi.parser import ApiController, ApiEndpoint

FIXTURES = Path(__file__).parent / "fixtures" / "generator_golden"
MODELS_DIR = FIXTURES / "models"
GOLDEN = FIXTURES / "expected.json"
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


def test_generator_output_matches_golden(tmp_path: Path) -> None:
    """The generated spec equals the committed golden file, byte for byte."""
    output = OpenApiGenerator(tmp_path / "nested" / "out").generate(
        _controllers(), VERSION, models_dir=MODELS_DIR
    )
    actual = output.read_bytes()

    if os.environ.get("OPNSENSE_UPDATE_GOLDEN") == "1":
        GOLDEN.write_bytes(actual)
        pytest.skip("golden file rewritten; review git diff")

    expected = GOLDEN.read_bytes()
    # Parsed comparison first: it gives a readable diff when the bytes differ.
    assert json.loads(actual) == json.loads(expected)
    assert actual == expected
