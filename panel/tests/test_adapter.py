"""The OpsTend adapter: its panel follows panel v1 and names only actions that exist."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

ADAPTER = Path(__file__).resolve().parents[2] / "integration" / "opstend" / "adapter.yaml"
ACTION_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")
PAGE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")
FORMATS = {"text", "bool", "number", "datetime", "bytes", "list"}
SECTIONS = {"facts", "table", "form", "actions", "link"}
ACTION_KEYS = {
    "id", "label", "help", "service", "command", "read", "input", "role", "preview", "secret",
}  # fmt: skip


def load() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(ADAPTER.read_text())
    return data


def actions() -> dict[str, dict[str, Any]]:
    return {a["id"]: a for a in load()["actions"]}


def sections() -> list[dict[str, Any]]:
    return [s for page in load()["panel"]["pages"] for s in page["sections"]]


def test_the_adapter_parses_and_uses_the_directory_with_scope_manage() -> None:
    adapter = load()
    assert adapter["id"] == "directory-panel"
    assert adapter["category"] == "system"
    assert "provides" not in adapter
    assert adapter["uses"] == [{"slot": "directory", "scope": "manage", "required": True}]
    [service] = adapter["services"]
    assert service["name"] == "panel"
    assert service["image"].startswith("ghcr.io/grethel-labs/directory-panel:")
    assert service["command"] == ["directory-panel", "idle"]
    assert service["read_only"] is True
    assert "ports" not in service


def test_every_action_is_well_formed() -> None:
    for action in load()["actions"]:
        assert set(action) <= ACTION_KEYS, action["id"]
        assert ACTION_ID.fullmatch(action["id"])
        assert len(action["label"]) <= 80
        assert len(action.get("help", "")) <= 300
        assert action["service"] == "panel"
        assert action["command"] == ["directory-panel", action["id"]]
        if action.get("read"):
            assert "role" not in action
            assert "secret" not in action
            assert not action.get("preview")
        else:
            assert action["role"] in {"operator", "admin"}
            assert action["preview"] is True


def test_inputs_are_json_schema_objects() -> None:
    for action in load()["actions"]:
        schema = action.get("input")
        if schema is None:
            continue
        Draft202012Validator.check_schema(schema)
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) <= set(schema["properties"])


def test_every_section_names_actions_that_exist() -> None:
    known = actions()
    for section in sections():
        assert section["type"] in SECTIONS
        if "source" in section:
            assert known[section["source"]].get("read"), section["source"]
            assert "input" not in known[section["source"]], section["source"]
        for item in section.get("items", []) + section.get("columns", []):
            assert item.get("format", "text") in FORMATS
        if section["type"] == "table":
            columns = {c["key"] for c in section["columns"]}
            for row_action in section.get("row_actions", []):
                action = known[row_action["action"]]
                assert not action.get("read")
                properties = action["input"]["properties"]
                for field, column in row_action["args"].items():
                    assert field in properties
                    assert column in columns
        for button in section.get("actions", []):
            assert not known[button["action"]].get("read")
        if section["type"] == "form":
            assert not known[section["submit"]].get("read")


def test_pages_have_valid_ids_and_the_tables_a_key() -> None:
    pages = load()["panel"]["pages"]
    ids = [p["id"] for p in pages]
    assert len(set(ids)) == len(ids)
    assert all(PAGE_ID.fullmatch(i) for i in ids)
    for section in sections():
        if section["type"] == "table":
            assert section["key"]


def english_texts() -> set[str]:
    out: set[str] = set()
    for page in load()["panel"]["pages"]:
        out.add(page["title"])
        for section in page["sections"]:
            out.update(t for t in [section.get("title"), section.get("label")] if t)
            for item in section.get("items", []) + section.get("columns", []):
                out.add(item["label"])
            for button in section.get("row_actions", []) + section.get("actions", []):
                out.add(button["label"])
    for action in load()["actions"]:
        for field in (action.get("input") or {}).get("properties", {}).values():
            out.add(field["title"])
    return out


def test_every_panel_text_has_a_german_translation() -> None:
    german = load()["panel"]["texts"]["de"]
    assert sorted(english_texts() - set(german)) == []
    assert sorted(set(german) - english_texts()) == []


def test_the_adapter_names_no_hosts_but_public_ones() -> None:
    names = set(re.findall(r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}\b", ADAPTER.read_text()))
    assert names <= {"adapter.yaml", "ghcr.io", "github.com"}
