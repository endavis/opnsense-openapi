"""Tests for connection-free endpoint lookup."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest

from opnsense_openapi import endpoint_exists, list_spec_endpoints
from opnsense_openapi import endpoints as endpoints_mod
from opnsense_openapi.specs import find_best_matching_spec

VERSION = "26.1.6"


def test_issue_examples() -> None:
    assert endpoint_exists("core/tunables/addItem", "POST", version=VERSION) is True
    assert endpoint_exists("system/general/get", "GET", version=VERSION) is False


@pytest.mark.parametrize(
    "path",
    [
        "core/tunables/addItem",
        "/core/tunables/addItem",
        "api/core/tunables/addItem",
        "/api/core/tunables/addItem",
        "/api/core/tunables/addItem/",
        "/api//core//tunables/addItem",
        "/api/core/tunables/addItem?x=1#frag",
    ],
)
def test_path_forms_are_equivalent(path: str) -> None:
    assert endpoint_exists(path, "POST", version=VERSION)


def test_templated_paths() -> None:
    assert endpoint_exists("core/tunables/setItem/abc-123", "POST", version=VERSION)
    assert endpoint_exists("core/tunables/getItem/abc-123", "GET", version=VERSION)
    # setItem checks isPost(); getItem checks no method, so both are accepted (#290)
    assert not endpoint_exists("core/tunables/setItem/abc-123", "GET", version=VERSION)
    assert endpoint_exists("core/tunables/getItem/abc-123", "POST", version=VERSION)
    assert not endpoint_exists("core/tunables/getItem/a/b", "GET", version=VERSION)
    # getItemAction($uuid = null): the bare path is valid too (#168)
    assert endpoint_exists("core/tunables/getItem", "GET", version=VERSION)
    # setItemAction($uuid): the uuid segment is required
    assert not endpoint_exists("core/tunables/setItem", "POST", version=VERSION)


def test_method_handling() -> None:
    assert not endpoint_exists("core/firmware/reboot", "GET", version=VERSION)
    assert endpoint_exists("core/firmware/reboot", " post ", version=VERSION)
    assert not endpoint_exists("core/firmware/reboot", "PATCH", version=VERSION)
    assert not endpoint_exists("core/firmware/reboot", "", version=VERSION)


@pytest.mark.parametrize("path", ["", "/", "///", "?x=1"])
def test_empty_path_is_false(path: str) -> None:
    assert endpoint_exists(path, version=VERSION) is False


def test_security_patch_suffix_equivalent() -> None:
    assert list_spec_endpoints("26.1.6_2") == list_spec_endpoints("26.1.6")
    assert endpoint_exists("core/tunables/addItem", "POST", version="26.1.6_2")


def test_floor_and_newest_resolution(
    fake_specs: Callable[[dict[str, dict[str, dict[str, object]]]], Path],
) -> None:
    specs_dir = fake_specs(
        {
            "30.1.1": {"/api/a/only_old": {"get": {}}},
            "30.1.5": {"/api/a/only_new": {"get": {}}},
        }
    )
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs_dir):
        # Between the two specs: floor picks 30.1.1.
        assert endpoint_exists("a/only_old", version="30.1.3")
        assert not endpoint_exists("a/only_new", version="30.1.3")
        # Above the newest: resolves to the newest.
        assert endpoint_exists("a/only_new", version="30.1.99")


def test_template_prefers_more_literal_segments(
    fake_specs: Callable[[dict[str, dict[str, dict[str, object]]]], Path],
) -> None:
    specs_dir = fake_specs(
        {"31.1.1": {"/api/x/{id}/y": {"get": {}}, "/api/x/special/y": {"post": {}}}}
    )
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs_dir):
        assert endpoint_exists("x/special/y", "POST", version="31.1.1")
        assert not endpoint_exists("x/special/y", "GET", version="31.1.1")
        assert endpoint_exists("x/other/y", "GET", version="31.1.1")


@pytest.mark.parametrize("version", ["1.0.0", "garbage", "", "26", "26.x.1"])
def test_unresolvable_versions_raise(version: str) -> None:
    with pytest.raises(FileNotFoundError):
        endpoint_exists("core/tunables/addItem", version=version)
    with pytest.raises(FileNotFoundError):
        list_spec_endpoints(version)


def test_below_oldest_raises(
    fake_specs: Callable[[dict[str, dict[str, dict[str, object]]]], Path],
) -> None:
    specs_dir = fake_specs({"32.1.5": {"/api/a/b": {"get": {}}}})
    with (
        patch("opnsense_openapi.specs.get_specs_dir", return_value=specs_dir),
        pytest.raises(FileNotFoundError),
    ):
        endpoint_exists("a/b", version="32.1.1")


def test_list_spec_endpoints() -> None:
    result = list_spec_endpoints(VERSION)
    spec = json.loads(find_best_matching_spec(VERSION).read_text())
    assert result == sorted(result)
    assert all(m == m.upper() for _, m in result)
    assert len(result) == sum(len(ops) for ops in spec["paths"].values())
    assert ("/api/core/tunables/addItem", "POST") in result


def test_list_returns_copy() -> None:
    first = list_spec_endpoints(VERSION)
    first.clear()
    assert list_spec_endpoints(VERSION)


def test_spec_loaded_once() -> None:
    endpoints_mod._load_spec_paths.cache_clear()
    with patch.object(endpoints_mod.json, "load", wraps=endpoints_mod.json.load) as load:
        for _ in range(5):
            endpoint_exists("core/tunables/addItem", "POST", version=VERSION)
            list_spec_endpoints(VERSION)
    assert load.call_count == 1


def test_no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    import socket

    def boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    assert endpoint_exists("core/tunables/addItem", "POST", version=VERSION)


def test_package_root_exports() -> None:
    import opnsense_openapi

    for name in (
        "endpoint_exists",
        "list_spec_endpoints",
        "newest_spec_version",
        "is_version_covered",
    ):
        assert callable(getattr(opnsense_openapi, name))
        assert name in opnsense_openapi.__all__


def test_resolve_validation_spec_in_series_floor() -> None:
    assert endpoints_mod.resolve_validation_spec("26.1.6_2").name == "opnsense-26.1.6.json"


def test_resolve_validation_spec_cross_series_fallback(
    fake_specs: Callable[[dict[str, dict[str, dict[str, object]]]], Path],
) -> None:
    specs_dir = fake_specs({"33.1.1": {"/api/a/b": {"get": {}}}, "33.7.2": {"/api/a/c": {}}})
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs_dir):
        assert endpoints_mod.resolve_validation_spec("33.7.9").name == "opnsense-33.7.2.json"
        assert endpoints_mod.resolve_validation_spec("33.4.1").name == "opnsense-33.1.1.json"
        assert endpoints_mod.resolve_validation_spec("34.1.1").name == "opnsense-33.7.2.json"


@pytest.mark.parametrize("version", ["1.0.0", "garbage", "", "26.x.1"])
def test_resolve_validation_spec_unresolvable(version: str) -> None:
    with pytest.raises(RuntimeError):
        endpoints_mod.resolve_validation_spec(version)


def test_lookup_and_suggest_endpoints() -> None:
    spec = find_best_matching_spec(VERSION)
    assert endpoints_mod._lookup("core/tunables/setItem/x", spec) == (
        "/api/core/tunables/setItem/{uuid}",
        frozenset({"POST"}),
    )
    assert endpoints_mod._lookup("", spec) is None
    assert endpoints_mod._lookup("core/nope/nope", spec) is None
    assert "core/firmware/reboot" in endpoints_mod.suggest_endpoints("core/firmware/rebot", spec)
    assert endpoints_mod.suggest_endpoints("nomodule/x/y", spec) == []
    assert endpoints_mod.suggest_endpoints("core", spec) == []
    assert len(endpoints_mod.suggest_endpoints("core/firmware/rebot", spec, limit=1)) == 1


# === Path parameters from PHP signatures (#168), checked against 26.7.7 ===

SIGNATURE_VERSION = "26.7.7"


def test_required_path_parameter_without_uuid_name() -> None:
    assert endpoint_exists("core/firmware/install/os-helloworld", "POST", version=SIGNATURE_VERSION)
    assert not endpoint_exists("core/firmware/install", "POST", version=SIGNATURE_VERSION)


def test_optional_path_parameter_accepts_bare_and_parameterised() -> None:
    assert endpoint_exists("routing/settings/getGateway/abc", "GET", version=SIGNATURE_VERSION)
    assert endpoint_exists("routing/settings/getGateway", "GET", version=SIGNATURE_VERSION)


def test_operation_ids_are_unique() -> None:
    from opnsense_openapi import get_spec_path

    spec = json.loads(get_spec_path(SIGNATURE_VERSION).read_text(encoding="utf-8"))
    ids = [op["operationId"] for item in spec["paths"].values() for op in item.values()]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize(
    ("segment", "expected"),
    [("{id}", True), ("{id", False), ("id}", False), ("id", False)],
)
def test_is_param_requires_both_braces(segment: str, expected: bool) -> None:
    """A segment is a template parameter only when wrapped in both braces."""
    assert endpoints_mod._is_param(segment) is expected


# === Mutation-gap tests (#244) ===

SpecFactory = Callable[[dict[str, dict[str, dict[str, object]]]], Path]


def test_invalid_version_error_message_names_the_version() -> None:
    """A malformed patch component surfaces as 'Invalid version' naming the input."""
    with pytest.raises(FileNotFoundError, match=r"Invalid version '26\.1\.x': "):
        endpoints_mod._resolve_spec_path("26.1.x")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("core/a?x=1?y=2", "/api/core/a"),
        ("core/a#f1#f2", "/api/core/a"),
        ("core/a#frag", "/api/core/a"),
        ("core/a#frag?x=1", "/api/core/a"),
        ("core/a?x=1#frag", "/api/core/a"),
        ("core/a#f?x#y?z", "/api/core/a"),
        ("core/aX", "/api/core/aX"),
        ("core/X", "/api/core/X"),
        ("core/a//", "/api/core/a"),
        ("", ""),
        ("/", ""),
        ("?x=1", ""),
        ("api", "/api"),
        ("/api", "/api"),
        ("/api/", "/api"),
        ("apix", "/api/apix"),
    ],
)
def test_normalize_path_forms(raw: str, expected: str) -> None:
    assert endpoints_mod._normalize_path(raw) == expected


def _spec_file(specs_dir: Path, version: str) -> Path:
    return specs_dir / f"opnsense-{version}.json"


def test_match_template_prefers_most_literal_segments(fake_specs: SpecFactory) -> None:
    """Of two matching templates, the one with more literal segments wins."""
    specs_dir = fake_specs(
        {"34.1.1": {"/api/x/{id}/{z}": {"get": {}}, "/api/x/{id}/y": {"get": {}}}}
    )
    spec = _spec_file(specs_dir, "34.1.1")
    assert endpoints_mod._match_template("/api/x/q/y", spec) == "/api/x/{id}/y"
    # Only the all-param template matches a different last segment.
    assert endpoints_mod._match_template("/api/x/q/other", spec) == "/api/x/{id}/{z}"


def test_match_template_equal_literals_first_in_spec_wins(fake_specs: SpecFactory) -> None:
    """Templates with the same literal count tie; the first one in the spec is kept."""
    specs_dir = fake_specs({"34.2.1": {"/api/x/{a}/y": {"get": {}}, "/api/x/{b}/y": {"get": {}}}})
    spec = _spec_file(specs_dir, "34.2.1")
    assert endpoints_mod._match_template("/api/x/q/y", spec) == "/api/x/{a}/y"


def test_match_template_zero_literal_template_matches(fake_specs: SpecFactory) -> None:
    """A template made only of params still matches (zero literals beats no match)."""
    specs_dir = fake_specs({"34.3.1": {"{a}/{b}": {"get": {}}}})
    spec = _spec_file(specs_dir, "34.3.1")
    assert endpoints_mod._match_template("x/y", spec) == "{a}/{b}"


def test_match_template_param_rejects_empty_segment_and_keeps_searching(
    fake_specs: SpecFactory,
) -> None:
    """A ``{x}`` segment never matches an empty segment; later templates are still tried."""
    specs_dir = fake_specs({"34.4.1": {"/api/x/{id}/q": {"get": {}}, "/api/x//{z}": {"get": {}}}})
    spec = _spec_file(specs_dir, "34.4.1")
    assert endpoints_mod._match_template("/api/x//q", spec) == "/api/x//{z}"


def test_resolve_validation_spec_error_messages() -> None:
    with pytest.raises(RuntimeError, match=r"invalid version '26\.x\.1'"):
        endpoints_mod.resolve_validation_spec("26.x.1")
    with pytest.raises(RuntimeError, match=r"no bundled spec at or below version '1\.0\.0'"):
        endpoints_mod.resolve_validation_spec("1.0.0")


def test_resolve_validation_spec_fallback_includes_equal_version(
    fake_specs: SpecFactory,
) -> None:
    """A spec whose numeric version equals the request is at-or-below, not above."""
    specs_dir = fake_specs({"35.7.2": {"/api/a/b": {"get": {}}}})
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs_dir):
        # '35.07.2' misses the '35.07.' series prefix but its numeric key equals 35.7.2.
        assert endpoints_mod.resolve_validation_spec("35.07.2").name == "opnsense-35.7.2.json"


def test_suggest_endpoints_default_limit_is_three(fake_specs: SpecFactory) -> None:
    paths: dict[str, dict[str, object]] = {f"/api/m/item{n}": {"get": {}} for n in range(1, 6)}
    specs_dir = fake_specs({"36.1.1": paths})
    spec = _spec_file(specs_dir, "36.1.1")
    assert len(endpoints_mod.suggest_endpoints("m/item", spec)) == 3
    assert len(endpoints_mod.suggest_endpoints("m/item", spec, limit=4)) == 4


def test_suggest_endpoints_module_only_path(fake_specs: SpecFactory) -> None:
    """A bare module name ('/api/core') still draws suggestions from that module."""
    specs_dir = fake_specs({"36.2.1": {"/api/core/x": {"get": {}}}})
    spec = _spec_file(specs_dir, "36.2.1")
    assert endpoints_mod.suggest_endpoints("core", spec) == ["core/x"]


def test_diff_module_present_only_in_target(fake_specs: SpecFactory) -> None:
    specs_dir = fake_specs(
        {
            "37.1.1": {"/api/a/x": {"get": {}}},
            "37.1.5": {"/api/a/x": {"get": {}}, "/api/b/y": {"post": {}}},
        }
    )
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs_dir):
        result = endpoints_mod.diff_specs("37.1.1", "37.1.5", module="b")
    assert result.added == [("/api/b/y", "POST")]
    assert result.removed == []


def test_diff_module_present_only_in_baseline(fake_specs: SpecFactory) -> None:
    specs_dir = fake_specs(
        {
            "37.2.1": {"/api/a/x": {"get": {}}, "/api/b/y": {"post": {}}},
            "37.2.5": {"/api/a/x": {"get": {}}},
        }
    )
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs_dir):
        result = endpoints_mod.diff_specs("37.2.1", "37.2.5", module="b")
    assert result.removed == [("/api/b/y", "POST")]
    assert result.added == []


def test_diff_keeps_requested_versions_not_resolved(fake_specs: SpecFactory) -> None:
    """from_version/to_version echo the request; from_spec/to_spec are the resolved files."""
    specs_dir = fake_specs({"37.3.1": {"/api/a/x": {}}, "37.3.5": {"/api/a/x": {}}})
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs_dir):
        result = endpoints_mod.diff_specs("37.3.3", "37.3.9_2")
    assert result.from_version == "37.3.3"
    assert result.to_version == "37.3.9_2"
    assert result.from_spec == specs_dir / "opnsense-37.3.1.json"
    assert result.to_spec == specs_dir / "opnsense-37.3.5.json"


def test_endpoint_module_of_non_api_path_is_empty() -> None:
    assert endpoints_mod._endpoint_module("/health") == ""
    assert endpoints_mod._endpoint_module("/api/Core/x") == "core"


def test_diff_empty_module_selects_non_api_paths(fake_specs: SpecFactory) -> None:
    """Paths outside ``/api/`` have module ``""``, so ``module=""`` selects exactly them."""
    specs_dir = fake_specs(
        {
            "37.4.1": {"/api/a/x": {"get": {}}},
            "37.4.5": {"/api/a/x": {"get": {}}, "/health": {"get": {}}},
        }
    )
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=specs_dir):
        result = endpoints_mod.diff_specs("37.4.1", "37.4.5", module="")
    assert result.added == [("/health", "GET")]


# --- router-style matching (#284) ---------------------------------------------------

ROUTER_SPEC: dict[str, dict[str, object]] = {
    "/api/firewall/alias/searchItem": {"get": {}, "post": {}},
    "/api/firewall/alias_util/add/{address}": {"post": {}},
    "/api/ipsec/connections/delItem/{uuid}": {"post": {}},
    "/api/core/tunables/getItem": {"get": {}},
    "/api/core/tunables/getItem/{uuid}": {"get": {}},
}


@pytest.mark.parametrize(
    ("path", "method"),
    [
        ("firewall/alias/search_item", "GET"),
        ("firewall/alias/SearchItem", "GET"),
        ("firewall/alias/SEARCHITEM", "POST"),
        ("Firewall/Alias/searchItem", "GET"),
        ("fire_wall/alias/searchItem", "GET"),
        ("firewall/alias_util/add/x", "POST"),
        ("firewall/aliasUtil/add/x", "POST"),
        ("firewall/AliasUtil/add/x", "POST"),
        ("firewall/_alias__util/add/x", "POST"),
        ("IPsec/connections/del_item/abc", "POST"),
        ("api/firewall/alias/search_item/", "GET"),
    ],
)
def test_router_accepted_forms(
    fake_specs: Callable[[dict[str, dict[str, dict[str, object]]]], Path],
    path: str,
    method: str,
) -> None:
    with patch(
        "opnsense_openapi.specs.get_specs_dir", return_value=fake_specs({"31.1.1": ROUTER_SPEC})
    ):
        assert endpoint_exists(path, method, version="31.1.1")


@pytest.mark.parametrize(
    ("path", "method"),
    [
        # controller names are file names: only the first letter of a word is relaxed
        ("firewall/aliasutil/add/x", "POST"),
        ("firewall/ALIAS_UTIL/add/x", "POST"),
        ("firewall/alias/search-item", "GET"),
        ("firewall/alias/searchItem", "DELETE"),
        ("firewall/alias/searchItem/extra", "GET"),
        ("firewall/alias_util/add", "POST"),
        ("firewall/alias", "GET"),
        ("core/tunables/get_item/a/b", "GET"),
    ],
)
def test_router_refused_forms(
    fake_specs: Callable[[dict[str, dict[str, dict[str, object]]]], Path],
    path: str,
    method: str,
) -> None:
    with patch(
        "opnsense_openapi.specs.get_specs_dir", return_value=fake_specs({"31.1.1": ROUTER_SPEC})
    ):
        assert not endpoint_exists(path, method, version="31.1.1")


def test_parameter_values_are_not_converted(
    fake_specs: Callable[[dict[str, dict[str, dict[str, object]]]], Path],
) -> None:
    spec: dict[str, dict[str, object]] = {
        "/api/a/b/lit/{id}": {"get": {}},
        "/api/a/b/lit/fixed/{id}": {"post": {}},
    }
    with patch("opnsense_openapi.specs.get_specs_dir", return_value=fake_specs({"31.1.1": spec})):
        assert endpoint_exists("a/b/lit/My_Value", "GET", version="31.1.1")
        # a literal tail segment is still compared exactly
        assert endpoint_exists("a/b/lit/fixed/X_y", "POST", version="31.1.1")
        assert not endpoint_exists("a/b/lit/Fixed/x", "POST", version="31.1.1")


def test_strict_lookup_returns_spec_path_and_methods(
    fake_specs: Callable[[dict[str, dict[str, dict[str, object]]]], Path],
) -> None:
    with patch(
        "opnsense_openapi.specs.get_specs_dir", return_value=fake_specs({"31.1.1": ROUTER_SPEC})
    ):
        spec = endpoints_mod._resolve_spec_path("31.1.1")
        assert endpoints_mod._lookup("firewall/alias/search_item", spec) == (
            "/api/firewall/alias/searchItem",
            frozenset({"GET", "POST"}),
        )
        assert endpoints_mod.suggest_endpoints("Firewall/alias/nope", spec) == [
            "firewall/alias/searchItem"
        ]


def test_every_bundled_spec_keeps_endpoints_distinct() -> None:
    """No two published paths share a router key, so folding never merges methods."""
    specs_dir = Path(endpoints_mod.__file__).parent / "specs"
    for spec in sorted(specs_dir.glob("opnsense-*.json")):
        seen: dict[tuple[str, ...], str] = {}
        for path in endpoints_mod._load_spec_paths(spec):
            key = endpoints_mod._route_key(path)
            assert seen.setdefault(key, path) == path, f"{spec.name}: {seen[key]} vs {path}"


def test_every_bundled_path_matches_itself_and_its_snake_form() -> None:
    spec = find_best_matching_spec(VERSION)
    for path, methods in endpoints_mod._load_spec_paths(spec).items():
        assert endpoints_mod._lookup(path, spec) == (path, methods)
