"""Names are matched by whole words, in the parser and in the generator (#270, #271)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from opnsense_openapi.generator.openapi_generator import OpenApiGenerator
from opnsense_openapi.parser import ApiController, ApiEndpoint, ControllerParser
from opnsense_openapi.utils import action_words, name_has_word


@pytest.mark.parametrize(
    ("name", "words"),
    [
        ("getItem", ["get", "item"]),
        ("toggleRuleset", ["toggle", "ruleset"]),
        ("set_item", ["set", "item"]),
        ("setconfig", ["setconfig"]),
        ("searchHTTPServer", ["search", "http", "server"]),
    ],
)
def test_action_words_split_the_spelling(name: str, words: list[str]) -> None:
    """camelCase and snake_case names split into lower-case words."""
    assert action_words(name)[: len(words)] == words


@pytest.mark.parametrize(
    ("name", "keywords"),
    [
        ("getItem", ("get",)),
        ("setconfig", ("set",)),
        ("addroute", ("add",)),
        ("rawDump", ("rawdump",)),
        ("isEnabled", ("isenabled",)),
        ("is_enabled", ("isenabled",)),
        ("deleteBackup", ("delete", "del")),
    ],
)
def test_a_keyword_starting_a_word_matches(name: str, keywords: tuple[str, ...]) -> None:
    """A keyword matches at the start of a word, or of two neighbouring words."""
    assert name_has_word(name, *keywords)


@pytest.mark.parametrize(
    ("name", "keywords"),
    [
        ("reset", ("add", "set", "update")),
        ("toggleRuleset", ("add", "set", "update")),
        ("storePresets", ("set",)),
        ("saveWidgets", ("get",)),
        ("updateBlocklist", ("list",)),
        ("carpStatus", ("arp",)),
    ],
)
def test_a_keyword_inside_a_word_does_not_match(name: str, keywords: tuple[str, ...]) -> None:
    """``reset`` is not a ``set``, ``Blocklist`` is not a ``list``."""
    assert not name_has_word(name, *keywords)


def test_the_end_of_a_lowercase_name_counts_only_when_asked() -> None:
    """``upgradestatus`` ends in a noun; ``reset`` ends in ``set``, which is no verb."""
    assert name_has_word("upgradestatus", "status", suffix=True)
    assert not name_has_word("upgradestatus", "status")
    assert not name_has_word("reset", "set")


def _operation(
    tmp_path: Path, action: str, method: str = "POST", *, model: bool = True
) -> dict[str, Any]:
    """Return the generated operation of ``action`` on a demo controller."""
    controller = ApiController(
        module="Demo",
        controller="Thing",
        base_class="ApiMutableModelControllerBase",
        endpoints=[ApiEndpoint(name=action, method=method, description="", parameters=[])],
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
    spec = json.loads(out.read_text(encoding="utf-8"))
    return spec["paths"][f"/api/demo/thing/{action}"][method.lower()]  # type: ignore[no-any-return]


@pytest.mark.parametrize("model", [True, False])
@pytest.mark.parametrize("action", ["reset", "toggleRuleset", "storePresets"])
def test_a_name_that_merely_contains_set_takes_no_request_body(
    tmp_path: Path, action: str, model: bool
) -> None:
    """``reset``, ``toggleRuleset`` and ``storePresets`` are not ``set`` actions."""
    assert "requestBody" not in _operation(tmp_path, action, model=model)


@pytest.mark.parametrize("model", [True, False])
@pytest.mark.parametrize("action", ["setItem", "addroute", "updateThing", "set_item"])
def test_a_set_add_or_update_word_takes_a_request_body(
    tmp_path: Path, action: str, model: bool
) -> None:
    """The words ``set``, ``add`` and ``update`` still give a request body."""
    assert "requestBody" in _operation(tmp_path, action, model=model)


def test_response_patterns_use_whole_words(tmp_path: Path) -> None:
    """``saveWidgets`` is not a ``get``, ``testBlocklist`` is not a ``list``."""
    for action in ("saveWidgets", "testBlocklist", "reset"):
        assert "content" not in _operation(tmp_path, action)["responses"]["200"], action
    reply = _operation(tmp_path, "upgradestatus", "GET")["responses"]["200"]["content"]
    assert "status" in reply["application/json"]["schema"]["properties"]
    assert _operation(tmp_path, "listRules", "GET")["responses"]["200"]["content"]


# --- the three bodies whose key the PHP states -----------------------------------------


@pytest.mark.requires_opnsense_source
def test_keys_the_php_states_are_recorded_in_the_source(
    tmp_path: Path, opnsense_source: Path
) -> None:
    """``setGeoIP``, the ``Priv`` ``setItem`` and the cron ``setJob`` read their wrapper key.

    Each states it differently: a literal ``getPost('alias')``, the inherited ``set`` reading
    ``$internalModelName`` through ``parent::setAction()``, and ``getPost("job")``.
    """
    root = opnsense_source
    found = {
        (c.module, c.controller, e.name): e
        for c in ControllerParser().parse_directory(root)
        for e in c.endpoints
    }
    expected = {
        ("Firewall", "Alias", "setGeoIP"): "alias",
        ("Auth", "Priv", "setItem"): "priv",
        ("Cron", "Settings", "setJob"): "job",
    }
    for key, wrapper in expected.items():
        assert (found[key].body_key, found[key].body_key_from_php) == (wrapper, True), key
