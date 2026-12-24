"""The live-firewall test is opt-in: only ``-m`` naming ``live_opnsense`` selects it."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from conftest import markexpr_names_live_marker, pytest_collection_modifyitems


class _Item:
    def __init__(self, live: bool) -> None:
        self.live = live

    def get_closest_marker(self, name: str) -> object | None:
        return object() if self.live and name == "live_opnsense" else None


class _Hook:
    def __init__(self) -> None:
        self.deselected: list[Any] = []

    def pytest_deselected(self, items: list[Any]) -> None:
        self.deselected.extend(items)


def _config(markexpr: str) -> tuple[Any, _Hook]:
    hook = _Hook()
    config = SimpleNamespace(getoption=lambda name, default=None: markexpr, hook=hook)
    return config, hook


@pytest.mark.parametrize(
    ("markexpr", "expected"),
    [
        ("", False),
        ("not requires_opnsense_source", False),
        ("benchmark", False),
        ("live_opnsense", True),
        ("live_opnsense and not benchmark", True),
    ],
)
def test_markexpr_names_live_marker(markexpr: str, expected: bool) -> None:
    assert markexpr_names_live_marker(markexpr) is expected


@pytest.mark.parametrize("markexpr", ["", "not requires_opnsense_source", "benchmark"])
def test_live_test_deselected_without_naming_marker(markexpr: str) -> None:
    live, other = _Item(True), _Item(False)
    items: list[Any] = [live, other]
    config, hook = _config(markexpr)

    pytest_collection_modifyitems(config, items)

    assert items == [other]
    assert hook.deselected == [live]


def test_live_test_kept_when_marker_named() -> None:
    live, other = _Item(True), _Item(False)
    items: list[Any] = [live, other]
    config, hook = _config("live_opnsense")

    pytest_collection_modifyitems(config, items)

    assert items == [live, other]
    assert hook.deselected == []


class _ItemWith:
    def __init__(self, *markers: str) -> None:
        self.markers = markers

    def get_closest_marker(self, name: str) -> object | None:
        return object() if name in self.markers else None


def test_all_bundled_specs_tests_are_opt_in() -> None:
    every, plain = _ItemWith("all_bundled_specs"), _ItemWith()
    items: list[Any] = [every, plain]
    config, hook = _config("not requires_opnsense_source")

    pytest_collection_modifyitems(config, items)

    assert items == [plain]
    assert hook.deselected == [every]


def test_all_bundled_specs_kept_when_marker_named_and_live_stays_out() -> None:
    every, live, plain = _ItemWith("all_bundled_specs"), _ItemWith("live_opnsense"), _ItemWith()
    items: list[Any] = [every, live, plain]
    config, hook = _config("all_bundled_specs")

    pytest_collection_modifyitems(config, items)

    assert items == [every, plain]
    assert hook.deselected == [live]
