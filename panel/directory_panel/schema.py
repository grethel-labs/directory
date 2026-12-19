"""Checks an action's input against its JSON Schema before anything runs.

OpsTend checks the input too; this is the panel's own check. It knows the few keywords
the panel's schemas use (an object of text fields) and refuses a schema with others.
"""

from __future__ import annotations

import re
from typing import Any

KNOWN = {"type", "title", "pattern", "minLength", "maxLength", "enum"}
OBJECT = {"type", "additionalProperties", "required", "properties"}


def problems(schema: dict[str, Any], value: Any) -> list[str]:
    """What is wrong with `value`, in words for a person; empty when it fits."""
    if set(schema) - OBJECT or schema.get("type") != "object":
        raise ValueError("the panel's schemas are objects of text fields")
    if not isinstance(value, dict):
        return ["The input is not a JSON object."]
    out: list[str] = []
    fields: dict[str, dict[str, Any]] = schema.get("properties", {})
    out += [f"{name} is missing." for name in schema.get("required", []) if name not in value]
    if schema.get("additionalProperties") is False:
        out += [f"{name} is not expected." for name in value if name not in fields]
    for name, rule in fields.items():
        if name not in value:
            continue
        if set(rule) - KNOWN or rule.get("type") != "string":
            raise ValueError(f"the schema of {name} is not a text field")
        text = value[name]
        if not isinstance(text, str):
            out.append(f"{name} must be a text.")
            continue
        if len(text) < rule.get("minLength", 0):
            out.append(f"{name} is too short.")
        if "maxLength" in rule and len(text) > rule["maxLength"]:
            out.append(f"{name} is too long.")
        if "enum" in rule and text not in rule["enum"]:
            out.append(f"{name} is none of {', '.join(rule['enum'])}.")
        if "pattern" in rule and not re.search(rule["pattern"], text):
            out.append(f"{name} does not have the expected form.")
    return out
